# Kit files for `hodsense.py run` (part 12, 2026-12-06)

**Read `KIT_GUIDE.md` first** (dev checkout only): every key, step, read and expect, the results, menu routes, online set-ups, offline checks and the usual
mistakes in 250 lines, checked against the code. This file has the longer explanations.

A kit file is one game check, written so a session (or a mod author) runs it without judging anything:
`py -3.12 -I hodsense.py run <kit>.json --lock-ok [--holder "<text of your own lock line>"] [--proxy <dxgi.dll under
test>] [--launch L1,L2] [--cases ID,..]`. `--plan` prints what it would do; `--check` validates kit files;
`--coverage` counts cases by how they are judged. All three are offline.

## Kit files are shareable; this PC's paths are not in them

- Every relative path in a kit (level JSONs, `make` and `prepare` scripts, mod files, `files`, `path:` logs, `read
  file`, the `run` step's folder) starts at the kit file's folder, or at its `"base"` (a folder relative to the kit
  file). The dev checkout's kits (work/hodsense_1206/kits) say `"base": "../../.."` because they use its files.
- The player's own files (ROMs, collections, disk images) are named, never given as paths: `"$source:NAME"`.
- One file per PC holds the rest: `hodsense.local.json` beside hodsense.py (or `--config FILE`); its relative paths
  start at its own folder. Keys, all optional:
  - `games_dir`: the folder with the game installs a kit copies from (default `<checkout>/recomps/openhod`);
  - `lock_file`: a shared test-lock file (`## Current holder` line). When set, a run needs `--holder` with 12+
    characters of its own line. Unset: `--lock-ok` alone (one person, one PC);
  - `results` / `index`: the results file a run appends to and the status index whose kit rows it updates. Unset:
    `results.md` in the run folder, no index;
  - `runs_dir` (default `runs/` beside the kit), `kits_dir` (what `--check`/`--coverage` read with no kit named),
    `sandbox_dir` (the Windows Sandbox kit, two-PC kits only);
  - `sources`: `{"NAME": "path"}` for each `$source:NAME`.
- The user's OK in chat comes first; the runner refuses without `--lock-ok` and takes the test lock only with `--lock-min`.

## Shape
```
{"kit": "name", "title": "...", "base": ".", "checklist": "CHECKLIST.md",
 "status_rows": {"<status index Feature cell, exactly, or the row's C- id>": ["case id", ...]},
 "alone": "why" | false,                 never beside another run, or false: it may be (see below)
 "made_by": [{"model": "opus 5.5", "effort": "medium", "date": "2026-12-20", "what": "written"}, ...],
 "setup": {...},                        every launch's set-up (below), overridden per launch
 "case_mod": {"next": "RS", "run": "LS", "log": "proxy", "order": ["case name", ...],
              "pick_re": "GC -> case {n} ", "run_re": "GC RUN {n} {title}"},
 "launches": [{"id": "L1", "title": "...", "setup": {overrides}, "cases": [CASE, ...]}]}
```
**made_by:** which model wrote the kit, then one entry for every later change of its steps, reads, expected values, level or
scripts (a subagent that wrote it counts, not the session that started it). `--check` warns without it, and each results section
has a `Made by:` line. After a FAIL is understood, whoever judged it adds whose fault it was:
`py -3 -I tools/hodsense/hs_made.py cause KIT.json --run RUN --case ID --fault kit|tool|game|unknown --found "opus 5.5 max"
[--fixed "opus 5.5 medium"] --note "one sentence"`. Counts per model: `hs_made.py stats`.

**alone:** two runs may be up at once (README, "Two runs at once"). A kit whose result another game could change (frame
times, speed) says `"alone": "<why>"`. One that measures speed and says nothing runs alone anyway, and `--check` asks for the
mark; `"alone": false` lets it run beside another. Paths with `work/hodsense_copy` in the kit's own texts follow the slot; a
kit script with that folder or port 47615 written in it runs in slot 1 only (`hs_setup.copy_dir()` is right in every slot). Scripts a kit starts get `HODSENSE_SLOT`, `HODSENSE_PAD`
(`127.0.0.1:PORT`) and `HODSENSE_EXE`: use those, not fixed ports or "the" game.

**setup:** `copy` (only a name for the launch: the game copy is ALWAYS `<checkout>/work/hodsense_copy/game` (`hodsense_copy_2` in a second run beside another) and the
default kit `.../kit`, removed and remade at that same path for every launch, so Windows' firewall question for
OpenHoD.exe comes once; config `copy_dir` moves the folder; a leftover there is cleared, unless a game runs from
it), `source`
(default `game`), `kit` (default `<copy_dir>/kit`), `proxy` (a dxgi.dll path, `"ask"` = `--proxy`, default
the checkout's tools/bin; `"none"` = no proxy at all: no fast start, the start menus are driven by our pad (setup.pad: software by default),
never by keys or window focus), `prepare` ([argv, ...] run first from the base folder; `py` = this Python with -I),
`files` ([{"from", "to": "kit:REL"|"copy:REL"}]), `save_patch` ([{"at": "0x3E8+0x673", "hex": "10"}] into the copy's
savedata.dat; "when": "after_start" on an entry writes it after the Mod Loader's start (each launch that sets mods or env) instead of once into the new copy: a mod character's seat rows are rewritten by that start), `save_items` ([item UUID, ...], OpenHoD only: the new copy's save owns one copy of each mod item, extension ids too, so `player.equip` takes it where `save.give` is refused (online); the sandbox box: `{"box": "save_items UUID ..."}` with its game closed, before its start), `netplay` ({"enabled": true, "name": "hs", "server": "", "when": "make"}: the copy's
OpenHoD.toml online lines; the older PC build's online co-op is off by default and the Multiplayer menus need it; `"when": "after_start"` writes netplay_enabled = false at make and before each launch's Mod Loader start, whose netplay_chapters_check refuses a chapter above 32 while online play is on, and the lines right after that start, before hodsense starts the game: no race, the game reads them at its boot), `level` ({"json", "make", "id", "name", "title", "chapter", "play"}; null = none), `mods` ([{"file"
(.hodmod or a mod folder), "id", "extract": {"source", "path": "$source:NAME"}, "settings": {...}, "on": true}]:
pad-message-box is always on (not with `"proxy": "none"`, where it can't run), every other mod off), `env` (extra start variables; an OpenHoD game gets SDL_WINDOW_ACTIVATE_WHEN_SHOWN=0, so its window never takes the focus, unless `env` names it, and always HOD_LISTEN=127.0.0.1: hs_net.py refuses a kit that names another address or turns UPnP on, and an online launch whose exe doesn't know hod.listen, and ends the run's games when one listens elsewhere),
`toml` ({"gpu.xenos": {"present_filter": "nearest"}, "gpu": {...}}: settings keys written into the copy's OpenHoD.toml before each start of the launch, key lines replaced or added in their [table]; a value `null` takes the line out; the game saves its settings on exit, so a later launch that changes one of them names every key it relies on), `edit_at_start` ([{"file": "REL in the copy", "re", "to"}]: one regex change to a file of the copy, made when the
game process shows, after the tools' syncs and before any stage; for hand-damaged-file checks), `keep_alive` (`true`
or `{"every_s": S}`, 0.1-60, default 2: the test-only Lua mod `data/keep_alive` goes on for the launch, never shipped;
a hit that would kill this machine's player is cut to leave 1 HP, smaller hits land in full so `hits` / snapshots
still see the HP drop, and every S seconds a hurt player is healed to max with the game's own heal; the run log says
"keep_alive: on, N heals, M killing hits cut" after the launch, and its proxy log lines `keep_alive heal` / `keep_alive
saved` can be expected; not with `"proxy": "none"` or `instances`; best kit-wide: a `reuse` launch that names
`mods`, `env` or `keep_alive` re-applies the mods from the merged setup, so a launch-only `keep_alive` goes off there;
**memory form for the OpenHoD fork (no Lua engine): `{"mem": true, "every_s": 2}`** only with `instances` or `ml_pads`
(else a validate error): no mod at all, `proxy` may be `"none"`; a thread in the runner (`hs_heal.py`) writes, for every
instance, that game's OWN local player's HP (`body+4`, local flag `entity+0x930 == 1`) back to its own max every S
seconds, and at once when it is under 25% of max (a dead player is not revived; a hit from over 25% straight to 0 inside
one 0.2 s tick cannot be stopped from outside the game). Run log: "keep_alive(mem): on for N instance(s)" and at the end
"keep_alive(mem) instance n: on, H heals (G at once ...)" or "NOT SEEN" (no local player found in a stage). OpenHoD R1
compares a player's HP on its own PC with the other PC's copy ("player slot N has X HP on its own PC, Y in our copy, for
over 2 s"): a heal on one PC is visible to the other only after the fork's sync, so a brief gap is normal and the
alert needs the gap to last over 2 s), `music` ([{"file": a music pack, kit-relative, "package": N optional}]: each
added and installed by the kit's Mod Loader before the start, as its Music page does; run log "music pack F: entry E,
package P"; not with attach, data none or instances; log source `start` = the launch's Mod Loader start summary,
e.g. "stage_fp.txt: N chapters, X ms"; its `since` defaults to `launch`), `start` ({"fast": true, "number",
"stage", "character" (play_chapter's index: Soma 0, Alucard 1, Jonathan 2, Julius 3, Richter 4, Shanoa 5, Charlotte
6, Yoko 7, Maria 8, Simon 9, Fuma 10, seat 12 = 11, seat 13 = 12)}; OpenHoD: `"direct": true` = direct play,
`--play.chapter` straight into the stage, no title or menus, "character_id" the game's id; `"direct": "auto"` or
`hodsense run KIT --direct-play` = direct play when the copy's build stamp has it, else the fast start, with
"character" taken as id = index + 1; a direct start returns once the game log says `openhod: play: request N started`
(auto: a refusal or no start in 180 s is a set-up ERROR). Use it for every OpenHoD kit that doesn't check the menus;
restart a stage with an `api` step `stage.restart` / `stage.reload`), `reuse` (true: keep the launch before's copy
and kit, restart the game; re-apply only the `level`/`mods`/`env`/`keep_alive` this launch names; one that names any of these
gets the Mod Loader's start again, with exactly its mods: its own `mods` list, else the kit's), `cleanup` (default true: only
what this run made is removed), `attach` (true: steps against a running game, `--pid`), `data` (`"none"`: a no-game-data launch for the fork: only OpenHoD.exe, its DLLs and OpenHoD.toml are copied, the exe is started directly (no play_chapter, Mod Loader, proxy, level, mods or pad), and the steps read its native message box with `{"hs": "msgbox NAME --close"}` (hodsense `msgbox [NAME] [--close] [--timeout S]`: waits for a #32770 window of the game PID, prints its title and text, saves its PrintWindow picture as shots/NAME.png, closes it by WM_CLOSE; no focus); example: kit `work/recompfork_p4/kits/fork_p4_ui.json` launch L2), `start.exe_alone` (true: the copy keeps its data, but the exe is started alone as a player's double click: no play_chapter, no Mod Loader, no `HOD_LAUNCHER` / `HOD_LAUNCH_ID` in its environment, none of the fast-start or direct-play arguments; the setup's `env` and `toml` still apply; for the fork's standalone-launcher checks), `launch_by` (`"modloader"`:
no game at the set-up; the kit's own Mod Loader starts on a free port (run log `kit Mod Loader pid N at URL`, its
output in `<launch>/modloader.out`) and the kit's `ml` steps go to it, so the loader's own starts are checked (Play, the
fork online panel, Start Instance); reads, shots and `hs` steps use the first game of the copy it started, found when a
step first needs it; the launch's end stops every game of the copy started since, then the loader, by PID; `toml` is
never written with it, so `run --check` refuses the two together).

**case_mod** (a test mod whose cases are picked with one button and run with another): `pick_re` (optional, the
line the mod logs when a case is picked) makes the runner press `run` only once the wanted case is picked; without it
a dropped press is noticed from `run_re` after the wrong case already ran.

**CASE:** `id`, `title`, `steps`, `expect`, `skip_if` (expects that, when they pass, make the case SKIP), `needs`
(user | two-pc | eyes | build | learn: not machine-run, recorded as NEEDS with `note`; a launch whose picked cases
all have `needs` is not started), `needs_api` N (with `setup.api_access`: on an OpenHoD build whose newest game API is
below N the case is SKIP "needs game API N, this build serves M"; the number comes from the build's openhod.json, else from
the game, and a launch with only such cases is not started).

**Steps** (one verb each; values go into vars by `"as"`, kept for the whole launch; `"$name.key"` in a step's
arguments is replaced by a var): `hs "<any hodsense command>"` (must PASS; `ok_rc`), `press BTN`, `probe BTN` (+`times`, `gap` s: a mod's own probe key, not a game ability), `pad
"U+X:120,_:40"`, `hold BTN` + `ms`, `sleep S`, `wait COND` + `timeout`, `read status|save|ctrl|scene|ui|drops|frame|
mem|file|banks|music|text|prompt|handles|files|dlc|shots|spawners` (`spawners`: the stage's enemy spawners [{id, obj, box, respawns, total, slots: [{idx, waiting, timer, x, y: the last drawn respawn point, child}]}]; with `seconds` (+ `every_ms`) it waits for the first respawn and gives {spawners, respawns: [{t, spawner, idx, x, y, child}]}, hs_spawners.py) (`dlc`: an Enemy Maker DLC clone's sprite parts, by `tag` or `name` (a substring of its game name, or `"@id"`: the custom enemy the level places as `@id`, found by the game name its install gave it; a base-game copy is `zombi.<package><k>` in game, never its id), with `parts`, `side` and, for a series, `seconds` + `every_ms`; `shots`: the shots it fires over `seconds`, both in hs_clone.py) (`prompt`: the on-screen button prompts [{addr, text, reply, state, sender}], the string the game keeps, never its text id: "Enter mirror" / "Enter painting" / "Enter") (`music`: the music manager {state, fade, stage, boss, extra, slot, cue,
playing}: tracks of the stage/boss/extra slots, the playing cue's handle and track, hs_sound.music; `ui` on Sound Settings, page 21, by memory: `sub` options / chapters / tracks, `rows` in tracks = every music track's title; `handles`: the 4,095 object handles {rows, cap, free, live, rows_in_use, ok,
why}; `status`: one player {slot, x, y, hp, mp, state, local (1 this PC, 2 remote), char (character id), ..}, `player` "all": every player {slot: {..}}; `files`: the 2,048 file records {count, cap, free, used, ok, why}; both walk the game's own free lists, facts in
hs_limits.py; `cues`: the game's cue slots {gen, last: the newest play's name, active: the names in use, slots, hits: [[start number, +0, name], ...] of the step's `name`, one name or a list, matched as a prefix since the game copies no NUL}: each play by name leaves the name it asked for, after the VX_ / VXJ_ swap, so a voice's language shows; not that a bank had it; slots are reused, so watch while the play runs; `cue_starts(value, name, before)` in an expect = the distinct starts, without those already in `before`, a `read cues` taken just before (a freed slot keeps its name), hs_sound.cues) (+ `fields`, `addr`/`type`, `path`, `player`, `name`), `watch start` / `read start` (OpenHoD with `setup.api_access`: the next stage start within `seconds`, default 120, `"restart": true` restarts the stage first; {clock, wait: frames from the whole-map view's last one (the camera while a stage loads) until the stage clock counts, 0 when the camera never left it, stops: where the camera rested meanwhile [{cx, cy, l, r, z, frames}], back, dropped}; as a watch it can run beside `with_hs` / `with_inst_hs`, hs_start.py: keep player starts and Targets off the stage's left edge), `watch ctrl|status|music|cues` (+ `fields`, `seconds`, `every_ms`, `with_pad` a pad sequence played while it samples, `player` one slot or a list such as [1, 2]: both sampled each tick, the value then {1: [...], 2: [...]}; `with_box_pad` the box's pad, ctl.py grammar "w 600; RT", played meanwhile too),
`hits S`, `meter S` (+ `hz`), `fps S` (+ `window`: `as_is` or `minimized`; the game's frames a second over S s from the stage clock, `{fps, clock0, clock1, wall, window, iconic, power}`; `minimized` minimizes the game window first without activating it and leaves it minimized; `power` is the process's power-throttling control/state, hs_fps.py, B-game-slow-unfocused), `listen "start"|"stop"|S` + `as` (records only the game process's own audio, Windows process loopback; `stop` or a number of seconds gives `{rate, pcm, wav}` and writes `audio_NAME.wav` in the run folder), `mark NAME`, `shot NAME`, `kitcase "<case name>"`, `box LINE`, `box_pad STEPS`,
`box_logs`, `box_hs "<hodsense command>"` (run in the Windows Sandbox on the box's game through the agent's `hs`
line; must PASS unless `ok_rc`), `ml PATH` (+ `body`, `loader` host|box), `run [argv]` (its var is the output lines; `"json": true` makes it the last line that parses as a JSON object or array), `end_stage S` (or `true`
= 5 s; at most 600: the running stage times up S seconds from now through the game's own time-up path, so a plain level
can reach its result page, e.g. `{"end_stage": 5}, {"wait": "result", "timeout": 60}`; it writes the stage manager's
limit float `*(0x8291D9C8)+0x64` = elapsed + S and FAILs without writing outside a running stage), `boss_hp V` (the one
live boss-byte enemy whose max HP is at least 100,000: its HP `+0x98` := V, 1 <= V < its HP, only lowering; a huge-HP
boss's death and clear in a bounded run, boss_checks AB5b), `remove_enemy NAME` (the one live enemy of that EnemyParam
name with no boss byte: its delete byte `+0x17` := 1, the game's own removal without dying as Dracula's minion sweep
does; boss_checks AB4b), `poison_kill NAME` (+ `"pick": "last"`: of several live ones the one with the highest net id; `"pick": "all"`: every one, their deaths in one frame, memory route only; on a multi-instance launch `"inst": N` acts on instance N's game, as do boss_hp and remove_enemy; default 1) with optional `"vt": "XXXXXXXX"` (the one live, not dying enemy of that
name, and vtable word when given: HP `+0x98` := 1 when above 1, poison time `+0x210` := 2.0, tick timer `+0x214` := 0,
poison byte `+0x20C` := 1; the game's own poison tick in `822417E0` then kills it through vt+0x5C, so a boss form a fight
can't reach (Dracula's 1st form, x1dr00 vtable `821E21A0`) ends by its own death or change; PASS once its dying byte
`+0x1D2` is set within 4 s; C-proxy-dra3-walk; on an OpenHoD run it is the game API's `entity.kill`, the poison
tick's tail: the enemy's own kill path vt+0x5C, which for 58 of 60 built-in enemy classes and DLL stand-ins gives the
drops, the kill count and the online death mark, but no points, no per-character kill stat, no achievements and no
killer fields (those come only from a real hit's kill branch: for them a kit test mod strikes with `hod.strike`,
owner the local player, lethal power); the two Dracula classes start their own death or change instead, and class
`821E31D8` never sets its dying byte, T-sense-credited-kill). OpenHoD game API 31 only (`setup.api_access`, the case
says `"needs_api": 31`; hs_testcmd.py): `player_hp N` (+ `"player": S`, default this PC's live player; `"max_hits"`,
default 40: `player.hurt` in its poison form, never lethal and never below 1 HP, then a re-read, until HP <= N; the
game applies DEF and armour, so each hit asks for the rest and asks more while HP stays; N >= 1; FAILs when HP doesn't
move; the var is the final HP; levels need `"control"`; T-sense-player-hp), `read stats` (`player.stats` of `"player"`:
{str, int, lck, def, atk, weapon, weapon_uuid}, the game's own totals; T-sense-stat-totals), `read shop` (`menu.shop`:
null unless the shop's page 60 buy or 61 sell is on top; {type, mode, tab, cursor, gold, rows: [{row, item, item_uuid,
price, owned, buyable}], ...}) and `shop_buy ITEM` (page 60, ITEM a number, UUID or name as `item()` reads it, on the
open tab: D/U presses until menu.shop's cursor is on its row, A opens the count prompt, A buys the count shown (1),
then PASS when gold fell by the price and owned rose by 1; the var is {item, price, gold_before/after,
owned_before/after}; it FAILs without pressing when no shop page is on top, the item is not listed or not buyable;
T-sense-shop-rows). `api NAME` (OpenHoD with `setup.api_access` only; T-sense-fork-api-items-lobby): one game API call, `"args"` its object (`"@local_player"` as a value is this machine's live player's handle, `"@remote_player"` the first other player's: another PC's player's copy, e.g. `player.loadout` since game API 7), its "ok" value into `"as"`; `"timeout"` S waits longer than the client's 10 s for the answer (a game that takes seconds for a frame); `"expect_error": "bad args"` passes on that refusal instead (e.g. `{"api": "save.give", "args": {"item": "$ids.g", "n": 1}, "as": "g"}`; give / equip / owned / mastery take extension item ids since game API 5). These four (and the game API's own commands, not memory writes) are the only guest writes a kit step makes; each FAILs
without writing unless its one target matches (outside steps, `lobby char` and `lobby create/quick --difficulty hard`
also write: the save's Hard unlock byte, set only when locked and put back afterwards; README "Limits"). A `read` step
FAILs when its value can't be read, unless it says `"none_ok": true`: then the var is None and the expects judge it
(a file that must be absent: `{"read": "file", "path": "work/hodsense_copy/game/dxgi.dll", "as": "px", "none_ok": true}`).
On OpenHoD with `setup.api_access`, `read ctrl` and `watch ctrl` go through the game API's `player.get` (fields x, y,
state, prev, facing, hurt_kind, hp, mp, hit_lock, box_l/t/r/b and number, the keys player.get answers; local, next and
the others are an ApiGap naming them); `watch ctrl` there is a snapshot the game sends at its drain point every round(every_ms / 16.7) frames (every
frame for 16), frame-locked, each sample with its `frame` (hs_api.watch_ctrl). `read dlc` and
`read banks` there need game API 24 (the case says `"needs_api": 24`, --check asks for it). `read dlc` (any enemy, by `tag` or
`name`; a series too) gives `words` (its state words by name: stage.enemies in OPENHOD_GAME_API.md), `parts` [{anim, flip,
vis, done}] and `sprites` [{anim, flip, vis, playing}]; each series row has `anims`, `sprites` (animation numbers) and `words`;
raw `fields` / `side` are refused. `read banks` adds `sb_cap` / `wb_cap`, the lists' own sizes. With `ml_pads`, `"inst": N` on an
`api` step asks instance N's game, and an instance started again with `ml /api/launch_instance` keeps its number N.
A `wait` step right after a start keeps trying until its own timeout to find the game and to reach its API (with `launch_by`
modloader the Mod Loader may still be building its mods); any other step fails at once. A `read` step with
`read mem`'s `addr` may also be a pointer chain `[base, offset, ...]` (`["$st.obj", "0x9C8", 76]`: base + the first offset, then for each further offset the u32 read there + that offset; a null pointer fails the read). `"on": "box"` reads the box's game (every kind but `file`; the agent runs `hodsense.py read KIND --step JSON` there
and the value comes back as JSON). `read text` + `what` lists where a string sits in guest memory
(ascii, UTF-16 BE/LE: `count`, `addrs`). The box records its own game with `box_hs "listen --seconds S --wav
C:/share/out/audio/NAME.wav --detach"` (forward slashes: the agent splits the line POSIX-style); `box_wav(NAME)` is
that file on the host side. The box's kit must hold this HEAD's `tools/hodsense` (`stage.py box` after a commit).
When the box's game is OpenHoD too, `setup.api_access` takes `"box": {"file": "C:\\share\\out\\api\\box.json",
"ml_port": 8780}`: every `box_hs` / `with_box_hs` command and `"on": "box"` read then goes through that game's API, never
its memory. The box's Mod Loader must run from the box step `ml_start api`; it writes the file before each command. Leave
`--api-access`, `--access` and `--ml-port` out of the lines (`"box_hs": "api players"` is enough).

OpenHoD replays (game API 17, `setup.api_access`): `{"hs": "replay save --slot 1"}` on the results page (wait
`page:38` first) and `{"hs": "replay load --slot 1 --expect play|refused"}` from the main menu; read `replay.state`,
`menu.replays` and `ui.notices` with `api` steps (hs_replay.py; example kit `work/fork_rreplays/kits/fork_uuid_replays.json`).

OpenHoD pictures (game API 30, `setup.api_access` with `"grants": ["read", "control", "test"], "levels": ["read", "test"]`, so not with
`launch_by` modloader): `{"hs": "pictures save NAME --driver d3d12"}` on a still screen, then
`{"hs": "pictures compare A B --step N --pixels N --drivers d3d12,vulkan"}` (needs no game; the driver options fail a start that fell
back to the other driver). All cases of a run share one shots folder: give a path for
a picture of another run (hs_pictures.py; OPENHOD_VULKAN_PLAN.md A.8).

Fork-only `hs` commands (HarmonyRecomp fork with `HOD_TEST_KEYS=1` in `setup.env`): `key F6 [CTRL+INSERT ...]` (+ `--hold`, `--gap` ms; the names of `hod.key`, `+` for keys held together) posts each key to the game window as the fork's test-key message (`src/hod/test_keys.h`), which the game turns into the SDL key event a real press makes; SDL itself drops key messages for a window without focus, and kits never bring the game to the front. The game logs `[hod] test key vk 0x75 down`. Scripts' `hod.key` and the debug panel's CTRL+INSERT see posted keys too, without focus; an install older than that (no `(scripts)` in the log line of a key like HOME) knows only F1-F12 and ESCAPE. `HOD_TEST_SIGNIN_FRAMES=N` in `setup.env` makes the title see player 1's sign-in N frames late (a direct play start; the log says `signed in after N frames`). `close` (+ `--timeout` s) posts WM_CLOSE (the game's own normal exit, which saves its runtime settings) and waits for the process to end; never a kill. Example: `work/recompfork_p4/kits/fork_p4_ui.json`.

**Expects:** `{"log": proxy|game|box_proxy|box_game|start|path:REL, "text": "literal words" or "re": "regex", "min",
"max", "absent", "since": MARK|launch|case, "as"}` (`text` is the hand-written form: the words as they appear, any
spacing); `{"expr": "...", "what": "...", "show": "..."}` (Python over the vars; `show` is a second expression whose value is
written into the evidence; helpers approx, bursts, mean, has_seq, values,
owned, equipped, worn, item, hurt, size, enemies, player_in, n, first, matches, last_json (a command's output lines ->
its last line that parses as JSON: a `with_as` read); folded play steps: play_ok, snaps,
snap, bosses, hooks_ran; sound: voice, voices, vscores, heard, loud,
find_in, crush_start, crush_stage, CRUSH_START_IDS, CRUSH_STAGE_IDS, box_wav, kit_file, at_state); `{"eyes": "...", "shot": NAME}` (a LOOK: never judged, but it
FAILs when no picture NAME is in the run's `shots` folder, or when the case takes NAME itself and only an earlier case's picture
is there).
`since: "launch"` covers the whole log of this game start.

LOOK shots are full size (user, 2026-12-12: "100% for all LOOK shots"). A shot that an `eyes` expect names anywhere
in the kit is taken at scale 1, the full window: a `shot` step, and an `overlay` / `burst` (also a play `--at` hook)
that gives no `--scale`. A burst frame `NAME_KK_II` counts for its burst `NAME`. Shots that no `eyes` expect names
keep their old size (`shot` step 0.5; `{"shot": N, "scale": S}` sets it). An explicit `--scale` or `scale` is kept
as written, but `run --check` prints `WARN look scale` when it is below 1 for a cited shot. It also warns when an
`eyes` expect names no shot, or names one that no step takes. The warnings never fail the check.

LOOK shots are plain (user, 2026-12-14: menu LOOKs showed the collision overlay). A cited shot's `NAME.png` is the
game window alone; Game-sense's debug layer (collision cells, hit boxes, entity labels, the `cam=` title) goes to
`NAME_dbg.png` beside it. This covers a `shot` step and an `overlay` command (also in a play `--at` hook): the runner
adds `--plain` to an `overlay` that names a cited shot. A step with `"overlay": true` keeps the debug layer in
`NAME.png`, for a LOOK about the debug layer itself. Shots that no `eyes` expect names keep the layer, as before.

## Folded kits: feature checks ride an autoplay run (rule since 2026-12-06)

A feature or owed check runs **only inside a Game-sense autoplay run**: a `play` step plays the kit's custom test
level, and the feature's reads and expects are taken during that play or right after it. A feature-only hand-scripted
run (walk here, press that, read) is not a game check any more. Kits that test Game-sense itself (nav, act, play,
learn) are not folded.

1. **Put the feature on the play level**, where the play's goal must pass it: the item in a chest or drop on the
   route, the enemy or boss as a placement in a room the route crosses, the mod on in `setup.mods` (or the launch's
   `mods`), the gimmick in a room the play has to cross. Several features may share one level and one play step:
   map each status row to that case.
2. **Give the play a goal that reaches it:** `--until room:N` (the feature's room), `boss` (the boss area),
   `boss_dead`, `clear` (the stage ends with a clear) or `explored` (every reachable room). Bound it with `--minutes`
   and `--deaths`. `ok_rc` is `[0]` unless the feature itself keeps the goal out of reach (a 999,999 HP boss:
   `--until boss_dead --minutes 3`, `ok_rc: [2]`, the time limit is the planned end).
   A check that only needs N minutes of play (or standing) on a level with nothing to beat: `--until time`
   (PASS when `--minutes` is up; `boss_dead` / `clear` would give up as soon as nothing is left).
3. **Read the feature at hooks of the play step**, never in a separate walk:
   - `--snap EVENT`: a snapshot (room, the player's x/y/HP, up to 24 enemies with name/HP/max HP/boss flag/room) on
     the tick the event happens; `start` and `end` also hold the player's max HP/MP and the stage clock;
   - `--at "EVENT=COMMAND"`: one hodsense command at the event (`overlay NAME --scale 0.5` for a shot, `read KIND`,
     `save`, `status`, `pickup nearest`, an `act` command), run between two decisions with every button up (a
     `read status|music|ctrl|mem|banks|scene` at `start`, `room`, `boss` or `every` runs on the event's tick instead,
     unless another command for the same event is listed before it; so do `overlay` and `burst --bg` at `room`);
     `play`/`run` cannot nest; a crash is that hook's rc 1, never the run's; at most 40 per run (the `end` hook
     always runs); write paths in a hook command with forward slashes;
   - events: `start`, `room` (each room's first entry) or `room:N`, `boss` (each boss's first sight), `boss_dead`,
     `kill` (each kill) or `kill:NAME`, `death`, `every:S` (S >= 1 seconds), `end` (the play stops, any result);
   - the step's var (`"as": "r"`) holds the output lines; expects read them with `play_ok(r)`, `snaps(r, EV)` (all
     of an event; `"kill"` also matches `kill:NAME`), `snap(r, EV)` (the first, or None), `bosses(snap)` (its
     boss-flagged enemies) and `hooks_ran(r, EV)` ([{event, cmd, rc, last}]). Log expects with `since: "case"` cover
     the whole play. The `--report` JSON holds `snaps` and `hooks` too. A `read KIND` hook prints one JSON line:
   `hook_json(r, EV)` gives those values in order (None for a failed hook), e.g. `--at "room:3=read music"`.
   - **"No crash" is `alive_at_end(r)`**, never `snap(r, 'end') is not None`: a closed or crashed game still gets an end
     snapshot (kind `unreadable`: no player, no enemies, no clock). `end_snap(r)` is that snapshot only when the game was
     still there; use it for checks on its fields. A play step whose game was gone also FAILS by itself.
     Both need the play's `--snap end`: without it they are never true, and `run --check` refuses the kit.
4. **An input autoplay won't make** (use an item, cast, a dual crush, a pickup, a menu press in the stage) is an
   `--at` hook with one bounded command, or a short step between two play steps of the same case (`play --until
   room:N` -> one `act`/`press` step -> `play --until clear`). A sequence of moves that walks the player somewhere is
   not allowed: travel is the play's job; if play can't reach a spot, fix the level or extend play.
   A thrown sub-weapon: `--at "start=act cast Knife --face L"` (`--face L|R` turns away and back, then throws that way;
   several `--at start=` hooks run in the order listed). The cast's line ends with the flight: the throw's own box on its
   last watched frame, where the throw began, the collision cells under it and 8 px ahead of its leading edge, and
   "ended early" or "still flying". `flight(line)` in an expr gives {n, t, x0, x1, y0, y1, from_x, from_y, face, under,
   ahead: (col, row, code, room), ended}; the line is `hooks_ran(r, 'start')[i]['last']`. Example: kits/em_247_axe.json
   (C-em-247: a knife and an axe at one-way walls; made by work/hodsense_1206/kits/make_em_247_axe.py).
5. **Menu-only features** (title/menu pages, Survival set-up, an icon on an equipment page): the menu steps open the
   case and lead into the stage (a Survival arena), or sit in a `reuse: true` launch right after a play launch with
   the same copy, mods and toml, so that every feature in the kit ran through a played stage first.
6. **Two-PC checks** fold the same way (test window C); cases that need the user, eyes, a build or a learn run stay
   `needs` with a note saying how they will fold.
7. `--check` validates every play step's `--snap`/`--at` events and that no hook command is `play`/`run` (not the
   command's own options: try it with `--plan` or offline).
8. **Walk-through levels** (many enemies in one start, user 2026-12-08: "Tell game-sense not to fight but to just keep
   moving"): a straight line of small flat rooms, one enemy each, the player starting in an empty room 0. Set
   `"keep_alive": true` in the setup and walk with `{"hs": "play --no-fight --until room:N --snap room ...", "as":
   "r"}`. `--no-fight` never strikes and never picks a fight: no kill, hunt or boss goal, no back-off and no dodges
   (a "stop" or "guard" dodge stalls the walk); the player walks the route and takes the hits, and keep_alive keeps
   it alive. Goals: `room:N`, `explored`, `boss` (the boss area, no fight) or `time`; `--via` works. `clear` and
   `boss_dead` need a fight and are refused (also by `--check`, where play's default `--until clear` counts). Read
   each enemy with `--snap room:N` / `--at "room:N=read ..."` as the player enters its room.

Example (a stock Skeleton as Stage boss, AB-2):
```
{"id": "AB2", "steps": [{"wait": "stage", "timeout": 90},
   {"hs": "play --until clear --minutes 6 --deaths 3 --snap start --snap boss --snap boss_dead --snap end
           --at \"boss=overlay ab2_boss --scale 0.5\"", "as": "r"}],
 "expect": [{"expr": "play_ok(r)", "what": "the stage cleared", "show": "r[-6:]"},
            {"expr": "len(bosses(snap(r, 'boss'))) == 1", "what": "one boss-flagged enemy", "show": "snap(r, 'boss')"},
            {"log": "proxy", "re": "a player reached the stage boss", "since": "case", "min": 1, "max": 1}]}
```

## Results

**A crash of the game** (launches with one game; hs_gone.py): the runner watches the game's process. A wait, a
sleep or a reconnect ends when the game does; the case it hit is FAIL with "the game (pid N) crashed at HH:MM:SS (exit code ..,
report ..)" first and only its log checks read; later cases that need the game are SKIP with the same words. `run`, `ml` and box
cases still run, and a case whose `ml` step starts another game goes on with that one. A normal exit (code 0) is no crash. After any
failed step, values of earlier cases under the names the case did not get to read are hidden from its checks.
PASS, FAIL (a step or an expect failed: the evidence says which, with the value read), SKIP (skip_if matched, e.g.
a call not in the build), LOOK (all reads passed; a shot needs eyes), NEEDS, ERROR (the launch's set-up broke: the
case never ran; never written into the index). `results.json` goes to the run folder first (raw; Steam ids and account names are masked only in what goes into tracked files, `hs_private.py`), then the results section
is appended (only the new bytes) and each `status_rows` line of the index is rewritten in place (PASS when every
named case passed, FAIL (open) on any FAIL, else PARTIAL; the old evidence is kept after the new; a row that can't
be matched is reported and skipped; the columns are found by the table's header, so the `ID` column is fine). On this PC the config points at game-test-results.md and TEST_STATUS_INDEX.md:
commit those through a private index, only your lines.

## Videos of cases (`"record": true`)
`"record": true` on the kit, a launch or a case (the nearest wins; `run --video` records every case, never a `needs`
case; `run --record PATH` the same into a folder or `F.mp4`) films each case: one MP4 per case and per game window, `<launch>_<case>[_i<n>].mp4` in the run folder, with
`.json` (frames, fresh/repeated/dropped, audio) and `.frames.csv` (per-frame times) beside it; the case's evidence gets
one `video:` line. Only the game window (Windows Graphics Capture, works covered, never focused) and only the game's
own sound (process loopback); encoded live (NVENC when present, else x264). A recorder that can't start is logged and
the case still runs. Games that the kit's own Mod Loader starts (`launch_by`) are filmed from the moment their window shows, also
when a step of the case starts them: `_i<n>` with `ml_pads`, no label without; one started again in the same case adds `_2`. **Size:** before a case is filmed, each game window's client area is set to 1920x1080 without
focusing, raising or moving it (SetWindowPos NOACTIVATE|NOZORDER|NOMOVE, hs_record.set_client_size), so LOOK clips are
1920x1080 every run; `"size": [w, h]` on the kit, launch or case (nearest wins) picks another, `"size": "native"` leaves
the window as it is (the clip's size is logged: `video ...: window client WxH`). Outside kits: `hodsense.py record --window harmonyrecomp --seconds 60` (hs_record.py).

### Review clips (`"clips"` on a recorded case)
Only the pieces a person must watch or hear, not the whole case video. A case key
`"clips": [{"as": "m", "when": "anim_starts(m, 7)", "pre": 1.0, "post": 1.5, "max": 3, "cap": 30, "question":
"mimic_chomp", "ask": "Mimic chomp sound 205: once or twice?", "label": "COPY Mimic"}]`: `as` names a `read dlc` /
`read shots` with `seconds` (its result has `t0` and `series` rows {t, x, y, flip, flips, anims, mem}); `when` is an
expression giving seconds from that read's start, numbers (piece t - pre .. t + post) or [start, end] pairs (start - pre
.. end + post), with helpers `starts(read, pred)`, `spans(read, pred)`, `anim_starts(read, anim, part=0)`,
`field_starts(read, name, value)`, `between(read, pred_a, pred_b)`; `max` pieces (default 3; no overlaps), `cap` s a piece
(default 30), `window` an instance tag. After the run (games closed) entries of one `question` are joined in kit order
into `<run>/review/<question>.mp4` (1280x720, captions "label (k/n)" + `ask` burned in, 0.5 s black between pieces) and
`<run>/review/REVIEW.md` lists each question, its pieces (source video and times) and an Answer line; an entry whose
trigger never came says "not seen in this run". Read and video times share the system clock (the recording's
`t0_unix`). Redo the cutting from `review/clips.json`: `py -3 -I tools/hodsense/hs_clips.py RUN_DIR`. Put a control
(the same enemy with its own AI) in its own pen and give it its own entry ("CONTROL ...") next to the copy's ("COPY ...").

## Multi-instance launches (N game copies on this PC)
`"setup": {"instances": {"n": 2-6, "mods": {id: {"enabled": true}}, "override": {"n", "drop", "env"}}}` starts N
copies of `game_mi` through the old harness's pieces (room server, padd.py pads + pad-4 owner block, kit Mod Loader;
no focus taken, everything stopped by PID). Instance 1 is the launch's game; the others: `inst_hs CMD` + `inst N`
(a hodsense command on that instance, its own process), `inst_pad SEQ` + `inst N`, `windows S` (+ `sheet NAME`: up,
in front, minimized, PrintWindow picture lit, FPS, focus at start, local slot), `with_inst_hs {"N": CMD}` on
hs/inst_hs/watch (folded play on several instances at once; their output LINES go to `with_as` as `{N: lines}`, so a
`read` run that way is `last_json(var[N])` in an expect), logs `inst<N>_proxy` / `inst<N>_game`. Values: an
`inst_hs "read KIND"` step's `as` is its JSON (None when unreadable: `"ok_rc": [0, 1]` keeps the case going); an `hs`
step's value is always its output lines, so read the host with a `read` step or `inst_hs` + `"inst": 1`. Online the
players are not slot 1: the host is P9 and the guest P10 on both machines (player numbers 32/33); `inst_hs` and `read`
steps get each instance's own slot by themselves, and `"player": "$hA.slot"` reads another machine's copy at the slot a
read on its own machine gave (GTC 17 2026-12-15, fork_net_positions). `setup.level`
(`json`, `make`, `id`, `name`, `title`, `chapter`) goes with `instances`: installed once by `work/mi_kit`'s Mod Loader
into game_mi's content folder (every instance links to it) before the starts, taken out at the end; the online lobby's
chapter row is not learned, so `windows` also reads each instance's chapter (`chapter`, `on_level`, `level_listed`)
for expects that fail by name off the level. `level.chapter` is 12-31, or 33 and up (above 99 only on an OpenHoD
build with "chapters-any"; on the older game 33-99, needs work/mi_kit's tools refreshed
from HEAD and a `--proxy` with the chapters feature; Play's start names "chapters" in HOD_FEATURES and Start Instance
inherits it). A launch drops a kit-wide key that doesn't go with instances by setting it to null (`"mods": null`).
**A level per instance (`setup.instance_levels`, T-sense-mi-instance-level):** `"instance_levels": {"2": {"json": L.json,
"make", "id", "name", "title"}}` next to `setup.level` (needed; Start Instance only: not with `tunnel` or `override.n` of
that instance; key 2..n, never 1: instance 1 is Play and keeps the shared level; no `chapter`/`modules`). The shared level
is installed as before; each listed level is exported and installed into a scratch folder of the kit (`instance_levels/<n>`,
never game_mi) with the shared chapter's package number, and every file that differs becomes a row in
`loader_data/instances/<n>/level_rows.txt`; the Mod Loader's Start Instance n (`instances.redirects_env`) turns the rows
into `content:` rows of instance n's own redirect table, so only instance n's game reads its files. An instance level cannot use custom enemies built from DLC enemies (the scratch folder has no DLC: install refuses it).
Both levels need
the same kinds of files (a file the shared package has and the instance's level lacks, or a different level script, stops the
run); an online room with different stage data per instance is expected to desync (that is the point of C-fork-r1-k1c).
Kits without the key are unchanged (a leftover level_rows.txt of a crashed run is removed at launch). `--check` refuses
instance 1, an instance beyond n, a level file that is missing or not a JSON object, and the combinations above. The
fork build must list the `content-rows` feature; the game check (instance 2's log names its package replaced) is owed
(C-fork-r1-k1c needs a real second level). Example: `work/hodsense_1206/kits/mi_instance_levels.json`.
**Other packages for one instance (`packages.txt`, 2026-12-21):** a kit helper step writes `loader_data/instances/<n>/packages.txt`
(n 2 or more) before Start Instance n: `- <package folder>` leaves out one installed package, `+ <absolute folder>` adds one only that instance
has (its header beside it, `<folder>.header`). Each start makes `instances/<n>/content` again from hard links of the installed files and links instance n's game to it
(`instances.py package_rows`), so two games on one PC can have different mods. A `-` that isn't installed or a `+` that already is stops the
start. Files beside the exe (hodmods, textures, the modules) stay shared; without the file nothing changes. Remove the file to go back.
Example: `work/online_chars_1221/step.py`.
`setup.netplay` acts on game_mi's own OpenHoD.toml (kept, put back at the end): `"when": "make"` writes it
before Play; `"when": "after_start"` (required with a chapter above 32: Play refuses one while online play is on)
writes netplay_enabled = false before Play and the lines once instance 1's window is up, before Start Instance 2.
Decision (T-hodsense-netplay-after-start, 2026-12-08): Play's start and its game start happen inside one Mod Loader
call, so there is no gap to write between them; instance 1 therefore stays offline (single player) and an instance
2+ is the online host (Start Instance forces netplay on in its own toml copy). Race risk: the game reads its toml
before it makes its window (the window options are in it), so the write after the window is up should not reach
instance 1; if the game re-reads the file later, instance 1 comes up online too (an `inst1_game` expect shows it).
Example: `work/gtc_1208/sl99/sl99.json` launch LN.
`instances.env` `{"NAME": "value"}` (strings) goes into the kit Mod Loader's environment at its start, so the games it
starts inherit it (e.g. a dev-only `HOD_DEV_FEATURES`); the stack's own `HOD_FAKE_STEAM`, `HOD_TUNNEL_NETEM`,
`HOD_START_NOACTIVATE`, `HOD_PAD_OWNER` are refused.
**Packet loss on one PC (`instances.tunnel: true`; only with a kit copy whose Mod Loader is from before 2026-12-26: the tunnel was for
HarmonyRecomp v0.6.0 and is gone):** the Steam tunnel instead of the room server, as
`work/mi_harness.py --tunnel`: the kit Mod Loader runs with `HOD_FAKE_STEAM=1` (a test room on this PC alone) and
`HOD_TUNNEL_NETEM=<launch run folder>/netem.json` (written `{}` = off). Instance 1 starts through the loader's online
host + Steadier connection on + online launch, instances 2..n through "Add a local guest"; the game's own room steps
are unchanged, so the lead-in stays `lobby create` / `lobby quick` (no room-server log: check joins with `inst1_game`
expects). Step `{"netem": {"seed": 1, "default": {"delay_ms": 25, "loss": 0.05}, "links": {"1>2": {..}}}}` (or
`{"netem": "PATH.json"}`; `{}` = off; `as` gets the profile) rewrites that file at once (temp file + replace); the
bridge rereads it within 0.25 s. Format and keys: `tools/hodsense/hs_netem.py` (reliable traffic is resent, never lost;
unreliable is lost/doubled/reordered). Not with `override`, `setup.netplay` or a level chapter above 32. The kit's
Mod Loader must carry `netem.py` (checked). Not yet run live through Game-sense.
Design and gaps:
`docs/research/MULTI_INSTANCE_GAMESENSE.md`; kit `multi_instance.json`; tests `py -3.12 -I -B tools/hodsense/test_hs_mi.py`.

## The dev checkout's kits
`work/hodsense_1206/kits/*.json` are written by `make_kits.py` there (regexes escaped by code): edit that script, rerun it, then
`run --check`.
