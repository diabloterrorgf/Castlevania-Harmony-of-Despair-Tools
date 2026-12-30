# Kit guide: write and check a game test kit without opening the code

A kit is a JSON file for `hodsense.py run`. This guide follows the code; "KITS.md: X" points at a longer text there.

## 1. Start here
1. Write or change a kit: sections 1, 2 and 7 here. Two games: section 5. An unclear result: section 3.
2. `KITS.md`: long explanations (folded play, clips, `setup.instances`). `README.md`: every `hodsense.py` command an `hs` step can run.
3. `docs/research/OPENHOD_GAME_API.md`: names and argument types for `api` steps and event names for `api_events`.
4. A kit of the same kind that has passed: copy its menu and lobby steps, not only its idea.
5. Section 8: which function to open when this guide isn't enough.

**Project rules:** a run needs the user's OK in chat and the test lock. No kit takes window focus, the pads are Game-sense's own (no virtual controller), nothing installs a driver. Tests run in custom levels. A kit is written and fixed by Opus medium or higher and says so in `made_by`. Needed checks go to the Pre-game test coordinator.

**Parts of a kit:** kit > `setup` (shared) > `launches` (one game start each, `setup` overrides) > `cases` (one result row each) > `steps`, then `skip_if`, then `expect`.
This example passes `run --check` (saved in `work/<area>/kits/`, so `base` is the checkout; `api_access` makes it OpenHoD only):

```json
{"kit": "guide_walk", "title": "Soma walks right on a flat floor", "base": "../../..",
 "made_by": [{"model": "opus 5.6", "effort": "medium", "date": "2026-12-22", "what": "written"}],
 "status_rows": {"C-example-walk": ["W1"]},
 "setup": {"copy": "game_guide", "source": "../hodfork/game_train7", "proxy": "none",
           "level": {"make": "work/guide/mklevel.py", "json": "work/guide/level.json", "chapter": 12},
           "start": {"direct": true, "character_id": 1},
           "api_access": {"file": "work/guide/run/access.json", "levels": ["read", "control"]}},
 "launches": [{"id": "L1", "title": "Solo, direct play", "cases": [
   {"id": "W1", "title": "Soma walks from his start to x 400",
    "steps": [{"wait": "stage", "timeout": 120}, {"read": "ctrl", "fields": ["x", "state"], "as": "a"},
              {"hs": "walk --to 400"}, {"read": "ctrl", "fields": ["x", "state"], "as": "b"}, {"shot": "w1_end"}],
    "expect": [{"expr": "a['x'] < 350", "what": "SET-UP: he starts left of x 350", "show": "a"},
               {"expr": "approx(b['x'], 400, 8)", "what": "he stands at x 400", "show": "b"},
               {"log": "game", "re": "openhod: play: request \\d+ started", "since": "launch"},
               {"eyes": "Soma stands on the floor, no wrong tiles", "shot": "w1_end"}]}]}]}
```
## 2. Every key
### 2.1 Kit, launch and case keys
| Where | Key | Meaning, default, refusal |
|---|---|---|
| kit | `kit`, `title`, `launches` | needed |
| kit | `base` | folder all relative paths start at, relative to the kit file; default the kit's own folder; absolute is refused. (`checklist`, `status`, `needs` of a kit are text for people) |
| kit | `made_by` | list of {`model` lower case, `effort` low/medium/high/xhigh/max/unknown, `date`, `what`}, oldest first; only a warning when missing |
| kit | `status_rows` | {index row's Feature text or `C-` id: [case ids]}; an unknown case is refused |
| kit | `alone` | "why" or true: never beside another run. false: speed readings don't force it alone (section 3.2) |
| kit | `case_mod` | {`next`, `run`, `order`, `run_re`, `pick_re`, `log`, `timeout`} for `kitcase`. KITS.md: Shape, case_mod |
| kit, launch, case | `record`, `size` | true: a video per case; `size` [w, h] or "native", default 1920x1080; the nearest wins. KITS.md: Videos of cases |
| launch | `id`, `title`, `setup`, `cases` | `id` and `cases` needed. `setup` is merged key by key at the TOP level only: a launch's `env` or `start` replaces the kit's whole one; null drops a key (not for `source` or `cleanup`: write their value) |
| case | `id`, `title`, `steps`, `expect`, `skip_if` | the id is unique in the whole kit; one of steps, expect, needs must be there |
| case | `needs` | user, two-pc, eyes, build, learn: never run, recorded as NEEDS with `note` |
| case | `needs_api` | N: SKIP on a build with an older game API; only with `setup.api_access` |
| case | `note`, `clips` | `clips`: {`as`, `when`, `question`, `label`, `ask`, `pre`, `post`, `max`, `cap`, `window`}, for a recorded case. KITS.md: Review clips |

| case | `may_end` | [2] or true: instances whose game the case's own background script ends while other steps run. Without it any end with an exit code but 0 is a crash (3.4). `run`, `ml`, `inst_stop` and `close` steps may end games by themselves |

An unknown key is refused everywhere. Text for people goes under `note` (also allowed: checklist, status, needs, rule, cause, compare, minutes, owners, not_proven, source_commit, source_texts).
### 2.2 `setup` keys
| Key | Meaning, default, refusal |
|---|---|
| `copy` | needed (only `--plan` and the run say so): a plain name for the launch. The folder is always `work/hodsense_copy/game` (`_2`, `_3` in other slots). A source install's name is refused |
| `source` | install to copy, relative to the config's `games_dir` (OpenHoD: `../hodfork/game_x`); default `game` |
| `kit` | folder of the kit tools; default `<copy folder>/kit`. The tools come from `git archive HEAD`: uncommitted tool changes are NOT in it |
| `proxy` | a dxgi.dll, `"ask"` (then `--proxy PATH`), `"none"` (OpenHoD); default the checkout's tools/bin one |
| `prepare` | [[argv], ..] first of all, from `base`; `"py"` = this Python with -I; an exit code other than 0 stops the launch (ERROR). The place for a build check |
| `files` | [{`from`, `to`: `kit:REL` or `copy:REL`}], once after the copy is made |
| `level` | {`json`, `make` (script run first), `id`, `name`, `title`, `chapter` (default: first free), `play`, `extra_chapters` [12 and up; above 99 only on an OpenHoD build with `chapters-any`], `legacy_needs`}. null = none |
| `mods` | [{`file` or `id`, `on`, `settings`, `extract` {`source`, `path`}}]: exactly these are on, all others off; with a proxy `pad-message-box` is turned on too. On an OpenHoD game `collision-shapes`, `pad-message-box` and `sound-heap` are part of the game: naming one does nothing, a level that uses the first has it by itself |
| `music` | [{`file`, `package`}]; not with attach, data none, instances |
| `save_patch` | [{`at`, `hex`, `when`: "make" or "after_start"}] into the copy's save |
| `save_items` | [item UUIDs]: the save owns one of each (OpenHoD only) |
| `env` | start variables. `toml`: {table: {key: value}} written before each start; refused with `launch_by` |
| `features`, `kind_files` | extra ids in HOD_FEATURES; {"name.txt": path} for the start's `kinds` folder |
| `netplay` | {`enabled`, `name`, `server`, `when`: "make" or "after_start"}: the online lines of the copy's toml |
| `edit_at_start` | [{`file` in the copy, `re`, `to`}]: one change as the game process shows; no match is an error |
| `keep_alive` | true or {`every_s` 0.1-60, default 2}: a Lua mod heals the player; needs the proxy. {`mem`: true}: only with `ml_pads` or `instances`; with `api_access` it needs level "control" |
| `start` | {`fast` (default true), `direct`, `number`, `stage`, `character`, `character_id`, `difficulty` normal or hard, `exe_alone`}: section 4. `stage` must not be the level's `name` |
| `api_access` | {`file`, `grants` (default read, control), `levels` (default read only), `box` {`file`, `ml_port`}}: all reads go through the OpenHoD game API, never memory. Levels: read, control (player.hurt, player.equip ..), test (section 2.3's test steps, `stage.end`, `pictures save`). Refused with data none, exe_alone, attach, instances, `fast` false; no "test" with `launch_by` or online (listed beside read or control it is just left out, without a word) |
| `launch_by` | `"modloader"`: the set-up starts only the kit's Mod Loader; `ml` steps start the games |
| `ml_pads` | 2-6 (with ViGEm 2-4), needs `launch_by`: pads of its own for each game the loader starts (section 5) |
| `pad` | leave it out: Game-sense's software pads, no virtual controller. `"none"`: the same, but the game starts without a controller (`pad_line "plug 1"` puts one in). `"vigem"`: a virtual controller, only for a check of the real Windows path (the xinput or sdl3 driver, `HOD_PAD`, own pads as players have them, Steam Input). Taken by itself on an install without software pads (the older PC build, OpenHoD before train-18) and where the launch sets `hid.drivers` or `HOD_PAD` |
| `reuse` | true: the launch before's copy and kit, game restarted (section 3.1); refused in the first launch's own `setup` |
| `cleanup` | default true: copy and kit are removed at the end |
| `attach`, `exe` | steps on a game that already runs; nothing is set up |
| `data` | `"none"`: exe, DLLs and toml only. KITS.md: Shape, setup |
| `instances`, `instance_levels` | {`n` 2-6, `mods`, `hodmods`, `override` {`n`, `drop`, `env`}, `focus_watch_s`, `tile`, `tunnel`, `env`}: copies of game_mi. KITS.md: Multi-instance launches. Its env may not set HOD_FAKE_STEAM, HOD_TUNNEL_NETEM, HOD_START_NOACTIVATE, HOD_PAD_OWNER; its `level` also takes `modules`. Refused with it: `prepare`, `files`, `mods`, `reuse`, `save_patch`, `save_items`, `attach`. Refused at the start while game_mi's exe doesn't know hod.listen (--check warns): use `ml_pads` |

**Silently without effect:** with `launch_by`: `start`, `edit_at_start`, `features`, `kind_files`, and `netplay` "after_start" (the online lines stay off). With `instances`: `env`, `toml`, `start`, `source`, `features`, `kind_files`, `edit_at_start` (use `instances.env`). With `exe_alone`: `features`, `kind_files`, `edit_at_start`.
### 2.3 Steps: exactly one verb each
`"as": NAME` keeps the value. A failed step ends the case's steps. Only a whole string `"$name.key.0"` is replaced by a var, never a part of a longer text; --check refuses a name no earlier step of the launch gives.

| Verb | Value and extra keys |
|---|---|
| `hs` "CMD" | a hodsense command in this process (not `run`); value: its output lines. FAIL when its exit code isn't in `ok_rc` (default [0]) |
| `press` BTN | one menu press, `ms` 100. `until` COND + `tries` 4 + `timeout` 8: press again until the condition holds |
| `probe` BTN | a mod's own test key: `times` 1, `gap` 3 s |
| `pad_line` LINE | one line to the software pads (`softpad.py`): "unplug 1", "plug 2", "pad 2 set A,R", "raw A,LT LX LY RX RY LT RT" (sticks -1..1, triggers 0..1); `ms`: held that long, then let go; `inst`: instance n's |
| `pad` "U+X:120,_:40" | timed holds (section 3.3). `hold` "A+B": `ms` 300. `sleep` seconds |
| `wait` COND | `timeout` 30 s; section 2.5 |
| `read` KIND | section 2.4. FAIL when unreadable, unless `none_ok` true (then None). `player` slot or "all"; `on` "box" |
| `watch` KIND | ctrl, status, music, cues, dlc, start: `seconds` 3 (start 120), `every_ms` 30; value [{.., t}] (`start`: one value); no sample = FAIL. dlc and cues take `name` (also a list), not `tag` or `near`. `player` [1, 2] gives {1: [..], 2: [..]}: a player without any sample FAILs. `watch ctrl` with "all" FAILs on the game API: give a slot or a list. Meanwhile: `with_pad`, `with_box_pad`, `with_hs`, `with_box_hs`. A `with_hs` / `with_box_hs` that fails (`with_ok_rc` [0]) or a pad that doesn't play FAILs the step |
| `hits` S | [{kind, who, gt, ..}] hit, heal, kill .. events |
| `meter` S, `fps` S | sound level {t, p} at `hz` 20; frames a second (1-600 s), `window` as_is or minimized |
| `listen` "start", "stop" or S | needs `as`; the game's own sound {rate, pcm, wav, cap_t0} |
| `mark` NAME | a place in the logs for `since`, for this case only |
| `shot` NAME | picture in the run's `shots`: `scale` 0.5, but full size and plain when an `eyes` expect names it; `overlay` true keeps the debug layer |
| `kitcase` TITLE | picks and runs a case of the `case_mod` |
| `run` [argv] | a script from `base`, at most 900 s; value: output lines, or with `json` true the last line that is JSON (none = FAIL); `ok_rc` |
| `ml` PATH | POST to the kit's Mod Loader: `body`, `loader` host or box. FAIL on an HTTP refusal, no connection or an answer that isn't JSON; `ok_http` [400] wants one. **An answer {"error": ..} with HTTP 200 passes (run.log has a NOTE): expect `not v.get('error')`** |
| `api` NAME | one game API call: `args`, `timeout` (default 10 s), `expect_error` "bad args". Values `@local_player`, `@remote_player`, `@item:UUID` (also character, chapter, enemy) are looked up |
| `api_events` [names] | subscribes, waits `seconds` 0-600 (default 0); value {name: [data], dropped}: all since the first subscription of this launch. Put one with 0 s before the thing you watch |
| `player_hp` N, `shop_buy` ITEM | game API 31, `needs_api` 31. HP down to N (needs level control; `max_hits` 40, 1-200). Buys one on the open shop page |
| `end_stage` S or true | time-up in S s (at most 600; true = 5). Test step: OpenHoD needs level "test" |
| `boss_hp` V, `remove_enemy` NAME, `poison_kill` NAME | test steps on exactly ONE living match, else FAIL and nothing written. `boss_hp` only lowers a boss with max HP of 100,000 up. `poison_kill`: `pick` "last" or "all", `vt`; "all" and `vt` not on the game API |
| `box`, `box_pad`, `box_logs`, `box_hs` | the Windows Sandbox's game; `box_hs` takes `ok_rc`, `json` |
| `inst_hs` CMD, `inst_pad` SEQ, `inst_stop` N | instance `inst` N (section 5). `inst_hs "read KIND"` gives the JSON value, other commands their lines |
| `windows` S, `netem` {..} | only with `instances` (`sheet` NAME: one picture of all) / its `tunnel` |

**At the same time:** `with_inst_hs` {"2": CMD} on hs, inst_hs, inst_pad, watch, with `with_as` ({n: lines}), `with_ok_rc` [0], `with_wait` 900 s: here a failure DOES fail the step. `with_inst_pad` {"2": SEQ} on watch. `with_box_hs` on hs: `box_as`, `box_ok_rc`, `box_wait` 900 s.
`inst` also goes on watch, api, poison_kill, boss_hp, remove_enemy. The keys `char` and `items` are accepted and do nothing.

**Useful `hs` commands:** `goto`, `select`, `back`, `lobby` (section 4); `walk --to X`, `strike SEL`, `act ..`, `nav goto ..`; `play --until clear|boss|boss_dead|explored|time|room:N`, exit code 0 PASS, 1 FAIL, 2 GAVE UP; `overlay NAME`, `burst NAME --when-ctrl "state=28" --at-ms 50,180`; `replay ..`, `pictures ..`, `key F6`, `msgbox`, `close`. A feature check rides on a play with `--snap EVENT` and `--at "EVENT=COMMAND"` (events start, room[:N], boss, boss_dead, kill[:NAME], death, every:S, end; at most 40 commands): KITS.md: Folded kits.
### 2.4 `read` kinds
| Kind | Value |
|---|---|
| `status` | one player {tag, slot, x, y, hp, hpmax, mp, state, hurt_kind, hit_lock, invuln, local 1/2, char, dead}; "all": {slot: ..}. `y` is the feet |
| `ctrl` + `fields` | {field: value}. Memory: a name (number, local, x, y, box_l, box_t, box_r, box_b, hit_lock, state, prev, next, motion, attack_phase, frame_id, facing 1 = left, hurt_kind, gravity, ma_on, ma_state, ma_art, ma_cost, thief_ring, equip0, sound_queue; hp and mp are in `status`) or `entity/ctrl/body/equip+OFFSET:f/i/u/x`. Game API: x, y, state, prev, facing, hp, mp, hp_max, mp_max, hurt_kind, hit_lock, box_*, number; with `needs_api` 31 also next, motion, gravity, ma_*, vx, vy, body_ax, body_g, `equip+4n`, attack_phase; with 33 motion_anim (the animation of the motion running) and sound_queue. Any other field FAILs in the game, not in --check. `watch ctrl` there gives one sample every round(every_ms / 16.7) game frames, with `frame` |
| `save` | {gold, char, selected, equipped {char: [ids]}, owned {id: ..}, mastery}: use owned(), equipped(), mastery(), worn() |
| `scene` | {kind, presence, book, page, msgbox, mgr_state, stage_index, elapsed, limit, result, players, room, px, py, zoom} |
| `ui` | {type (page number), name, book, cursor, rows, row, sub, extra, msgbox, presence ..}; `select` on Character Select (OpenHoD) |
| `frame` | {entities: [{tag, kind P/E, name, x, y, face, hp, hpmax, state, dead, boxes ..}], records}; `boss`, `uuid`, `words` on the game API |
| `enemies` | {net id as text: {name, x, y, hp, dead}}, `names` filters: for host against guest. **A killed enemy stays listed while it falls, with `dead` 0 (the API: `dying` true): living = hp > 0 and neither** |
| `drops` | [{name, id, kind, x, y, armed, done}] on the floor |
| `dlc` | one enemy by `name` (part of its game name, or "@id" of a custom enemy), `tag`, `near` X: {x, y, face, parts, sprites, words ..}; `parts` N (3); with `seconds` + `every_ms` a `series`. `fields` and `side` are memory only. API 24 |
| `shots` | the shots that enemy fires in `seconds` 5: {total, max_per_60, offsets, tracks, vtables, polls ..}. A lower bound. API 31 |
| `watch foes` (no `read`) + `name` (a beginning, or a list; none: all; "brau" is Brauner and his shots, "brauner" only the shots) | [{frame, t, clock (stage seconds), foes: [{h, name, shot true/false, x, y, vx, vy, hp, dead, words}], cut}], one row a game frame for `every_ms` 16, all of one moment (a frame whose read failed has none: also check the number of rows; name is null for an enemy without one, such as the mummy). `words` by name: Harpy {state, sub_state, timer, windup_speed, carries}, LastBomb {state, timer}, Menace, Brauner ..; shots brauner_curse, brauner_poison, brauner_poison_drop, brauner_third, brauner_creature, harpy_shot {state, timer}. API 33 |
| `cues` + `name` | {gen, last, active, slots, hits}: sounds asked for by name; count with cue_starts(). API 31 |
| `banks` | loaded sound banks, API 24. `stats`, `shop`: game API 31 only; `shop` is null off the shop page |
| `start` | the next stage start within `seconds` 120, `restart` true: {clock, wait, stops, back, dropped}. OpenHoD only |
| `file` + `path` | raw bytes of a file, of a log source's name, or of "save" (the copy's save file) |
| `mem` + `addr` | memory only: `type` u8/u32/s32/f32, a pointer chain [base, off, ..], or `size` N as hex. Game API: only the voice-language word 0x8291CB84 |
| `music`, `text` + `what`, `prompt`, `handles`, `files`, `spawners` | memory only: refused with `api_access`. `spawners` + `seconds` waits for a respawn |

`prompt`, `cues`, `stats` and `shop` don't work through `inst_hs "read .."` or `"on": "box"` (no such choice in the command line). A read by `inst_hs` has text keys ("9", not 9); owned() and equipped() take both.
### 2.5 `wait` and `until` conditions
`stage` (players in it, clock moving), `loading`, `title`, `menu` (a menu page open), `page:N`, `presence:N`, `room-settled` (only after the room changes DURING this wait), `running`, `frozen` (clock stopped), `result`, `result-or-lobby` (use it online: a clear shows the results page there too, a time-up goes straight to the lobby), `msgbox`, `no-msgbox`, `expr:PYTHON` over `s` (the `scene` keys, no builtins; an error counts as "not yet").
Pages: 39 main menu, 40 Single Player, 30 Character Select, 32 chapter list, 17 Gear, 59 Shop, 2 Multiplayer, 14/12/13 lobbies, 34/35 loading, 37 after a stage. Presence: 0 title, 2 main menu, 3 single player, 4/5 stage, 6 chapter select, 7 lobby.
### 2.6 `expect` and `skip_if`
| Form | Passes when |
|---|---|
| `log` SOURCE + `re` or `text` | at least `min` (1) and at most `max` matches; `absent` true: none. Matched line by line (re.M). `since`: "case" (default), "launch" or a `mark` of this case; source `start` defaults to "launch". `as` keeps the groups. **A missing log file FAILs, also with `absent`**. A line that isn't there yet is waited for up to 2 s (not in `skip_if`) |
| `after_fail` true, in a `skip_if` only | this SKIP also counts after a failed step (3.4) |
| `expr` | the Python expression is true. An exception counts as not true, with its text. `what`: the words in the result. `show`: a value to write down |
| `eyes` + `shot` | never judged (LOOK), but FAIL when the picture isn't there. An earlier case's picture counts only when this case takes none of that name |

Sources: `proxy`, `game`, `box_proxy`, `box_game`, `start`, `path:REL`; `room`, `inst1_proxy`, `inst2_game` .. only with `instances`. With `launch_by` the games log inside the kit folder `<kit>` (`setup.kit`, else `work/hodsense_copy/kit`): use `path:<kit>/tools/modloader/loader_data/game_logs/1/OpenHoD.log`, and `../instances/N/` for N from 2.
Names in an expr: the vars, plus
- Python: len abs min max all any sorted round bool set list int float str sum range dict zip enumerate tuple isinstance map. No others (no `next`, no `type`).
- values: approx(a, b, tol 0.01), values(watch, field), at_state(watch, state, field), item(name), owned, equipped, worn, mastery, enemies(frame), player_in(frame, slot), hurt(frame, tag), size(box), last_json(lines)
- logs: n(as), first(as), matches(as). An `as` that never matched counts 0. Expects run in order: the `log` expect with that `as` comes first
- play: play_ok, snaps, snap, bosses, hooks_ran, hook_json, end_snap, alive_at_end (the "no crash" check; needs `--snap end`), meter_series, reached_at, flight
- sound: bursts, mean, has_seq, voice, voices, vscores, heard, tones, loud, find_in, cap_time, track_scores, mean_rms, se_copies, se_clusters, queued, cue_starts, crush_start, crush_stage, CRUSH_START_IDS, CRUSH_STAGE_IDS, box_wav, kit_file
## 3. How a run works
### 3.1 Launches
- Order: `prepare`, copy and kit made new, `files`, `netplay`, save changes, `level`, `mods` and `music`, pads, game start, cases in order, game stopped by PID, logs kept in `<run>/<launch>/logs`, copy and kit removed.
- Fresh in each launch: copy, save, kit tools, vars, log names, the selected `case_mod` case. NOT fresh between the cases of one launch: page, stage, HP, save, mods.
- `reuse`: keeps the copy and its SAVE. Done again only when the launch's own `setup` names them: `level`, `netplay`, and the mods (for any of mods, keep_alive, env, features, kind_files, music). `toml` is written before every start. `prepare`, `files`, `proxy`, `source`, `save_items` are not done again. The proxy log is kept for each launch; the game logs at the end of the chain, at most 10.
- `--launch L2` (or `--cases` only from L2) of a `reuse` launch needs the launch before it too. A launch whose cases all have `needs`, or all want a newer API, isn't started.
- An OpenHoD copy gets by itself: saves inside the copy, shader pre-compile off, a window that opens without focus, HOD_LISTEN=127.0.0.1, HOD_LOG_FULL=1 (the online log with addresses, a direct code's key and whole Steam ids; a player's has `<address 1>`, `<key>`, `..1234`. A kit that checks a player's log says `"HOD_LOG_FULL": "0"`; a script that starts a game outside the runner sets 1 when it reads the code there).
### 3.2 Two runs at once
- Each run holds a slot: its own copy folder, pad port (47615, then 47620 ..), pipe number. The config's `parallel` (default 2) says how many; four pads in all; free memory and disk are checked. `--wait MIN` waits for a slot.
- Alone by itself: `alone`, speed readings (`fps`, frame times), attach, instances, a source that is no OpenHoD build, data none, a kit that sets HOD_PAD, HOD_INSTANCE, HOD_IPC or toml `hid`, save tools. `"alone": false` lifts only the speed reason.
- One at a time, in slot 1: every kit with `launch_by`, `netplay` or the sandbox. Slot 1 only: kits whose script has the folder `hodsense_copy` or port 47615 written in it. One at a time in any slot: kits that share a script folder, an access file or the sandbox.
- Kit texts with `work/hodsense_copy` or `127.0.0.1:47615` follow the slot; scripts use HODSENSE_SLOT, HODSENSE_EXE, and HODSENSE_PAD (set only above slot 1), never "the" game by its name.
- `--lock-min MIN` takes the test lock for `--holder` and frees it after the holder's last run. Without it you take and free the lock yourself.
### 3.3 Pads
- Buttons: A B X Y LB RB LT RT L R U D (d-pad) START BACK LS RS LSU (left stick up). `_` = nothing held. `BTN+BTN:ms,..`: whole milliseconds, 100 when left out; everything is released at the end.
- `press` and the menu commands keep at least 1.0 s between presses (`press` takes ONE button). `pad` and `hold` have no such pause: faster menu presses get dropped, so write `A:120,_:1200`.
- `goto`, `select` and `lobby` re-read the screen and repeat a dropped direction, B or START; a dropped A only with `select --retry` (a second A can confirm twice), in `goto title` and in `lobby create`, `quick` and `start`. `press` repeats nothing: use `until`.
### 3.4 Results
| Result | Cause | Later cases |
|---|---|---|
| PASS | all steps and expects held | go on |
| FAIL | a step failed (the rest of the steps are left out, the expects are still judged), an expect didn't hold, or ANY game of the launch crashed or stands still | go on, in whatever state the game is |
| SKIP | a `skip_if` held and no step failed. After a failed step it only counts when all it asks was read BEFORE that step (a guard that said no; no log values), or with `after_fail` true; never after a crash or a standstill; `needs_api` too new; or the game crashed in an earlier case | go on |
| LOOK, NEEDS | everything held and an `eyes` waits for a person; the case has `needs` | go on |
| ERROR | the launch broke: prepare, copy, level, mods, start, no running stage after direct play, or the network guard | all cases left in the launch are ERROR, and so are `reuse` launches after it; a launch with its own copy still starts (not after the network guard) |

- NOT REACHED is no result of the runner: kits write it into a `skip_if`'s `what` (SKIP: the thing never came up, nothing was tested).
- Crash: the case is FAIL and only its log expects are read; later cases that need the game are SKIP; `run`, `ml` and box cases go on. With `ml_pads` every game is watched the same way, until it is started again with `launch_instance` n (instance 1 started again through Play gets a new number: later cases stay SKIP). Not watched: `setup.instances`, the box.
- Standstill: after the steps each running game is asked for a frame through the game API; none within 60 s = FAIL, whatever a `skip_if` says. Not checked without `api_access`.
- `NOTE` lines in a case's evidence judge nothing but want to be read: a game that closed by itself, a field a kit script asked an API answer for that never had it.
- `<run>/values/<case>.txt` holds what the checks looked at: judge a wrong expected value again from it, and take the answers of an offline fake from it, never from memory.
- The run's exit code is 1 on any FAIL or ERROR; LOOK and SKIP alone end with "PASS run". Index row: PASS only when every named case is PASS; any FAIL = FAIL (open); else PARTIAL (a LOOK too); untouched when all are SKIP, NEEDS or ERROR.
- **Cut off:** `show` = the first 200 characters of the value's repr; a log match 160; `api` and `ml` answers 200; a case's evidence in the results file 900 (`results.json` and `run.log` have the longer text). Show the few values that decide, not the whole object.
- `SET-UP:` at the start of a `what` is a kit custom: it tells a broken set-up from a game fault. The runner treats it like any expect.
- A guard: a `prepare` script that exits with 1 stops the launch before a game (ERROR). A `run` step that exits with 1 fails only its case: later cases go on unless they ask the same guard first.
### 3.5 Vars
- A var lives until its LAUNCH ends and later cases may use it. Another launch's vars are gone (--check refuses their names): write a file and read it back.
- After a failed step, names the case didn't get to set are hidden from its own checks: an old value never answers, the expr FAILs with a NameError.
## 4. Getting to the place
| Way | When |
|---|---|
| `"start": {"direct": true, "character_id": N}` | OpenHoD kits that don't check menus: straight into the kit level (or `number` / `stage`). Returns when the game log says the start began; a refusal is only logged. The first case then waits for the running stage by itself; an own `wait stage` is still clearer |
| `"direct": "auto"` or `run --direct-play` | direct play when the build has it, else the fast start; a refusal is ERROR |
| default (fast start) | play_chapter walks to the stage, retried once. `character` = its index (0 Soma), one less than the game's id |
| `"fast": false` | stops at the title: menu checks. Not with `api_access`: OpenHoD menu kits use `launch_by` |
| `"exe_alone": true` | a player's double click: no launcher variables, no arguments |
| `launch_by` + `ml` | the loader's own starts and every online start: `/api/forkonline/start`, `/api/launch`, `/api/launch_instance` |
| `api stage.play` | another stage in a running game: `chapter` and `character` are TEXT ("12"). Offline only. First go to the main menu or Single Player |

- `goto`: title, main, single, character, chapter, gear, offensive-gear, defensive-gear, shop, stage, system (START menu in a stage), or a page number. It knows the way over the menus' edges. From a stage it reaches only `system`; `goto title` and `goto main` FAIL there.
- `select "NAME"`, `--row N`, `--char-id N`, `--uuid U` (OpenHoD), `--move` (cursor only; exit code 3 = the game skips the row), `--colour`, `--look`. `back --times N` or `--to PAGE`.
- `lobby create`, `quick` (both `--mode`, `--difficulty`; `--chapter` works only for create), `chars --id N --pick`, `ready`, `start`, `check`; `lobby char --id N` is memory only.
- A time-out for a stage doesn't count the time it loads in `goto stage`, `lobby start` and the runner's own wait. A `wait stage` step counts everything: give it 90-240 s.
## 5. Online set-ups (two to six games on one PC; two PCs: the box steps, KITS.md: Steps)
- Set-up: `launch_by` "modloader", `ml_pads` N, `proxy` "none", `api_access` with levels read and control. The software pads take no XInput slot, so nothing has to be free (with `"pad": "vigem"`: slots 1 to N). Every game reads only its own pads, never the user's controller. A script of the kit finds instance n's pads in HODSENSE_PADS ("127.0.0.1:P1,127.0.0.1:P2").
- Instance 1: `ml /api/forkonline/start` with body {"mode": "ip-host", "name", "port", "upnp": false}. Instance n: `ml /api/launch_instance` {"n": n}. Numbers follow the start order; a game started again with `launch_instance` n keeps n. `inst_stop` n (2 up) ends one as a crash would.
- Order that works: start 1, `wait title`, start 2, `inst_hs "wait title --timeout 240"`, time for the group to form (online_hunt sleeps 45 s; `/api/forkonline/state` lists the members), `lobby create` on 1, `lobby quick` on 2, `lobby start`, then `wait stage` on both.
- **Who reads what:** hs, press, pad, read, watch and shot act on instance 1. For instance 2: `inst_hs "read status"`, `watch` or `api` with `"inst": 2`. `read` has no `inst`.
- **Slots:** online the host is player 9 and the guest 10 on both PCs. Steps use each game's own player by themselves; for the other one's copy take `"player": "all"` (not with `watch ctrl`), or the slot a read gave (`"$h.slot"`). Offline it is 1.
- Host against guest: `read enemies` on both (keys = net ids), `with_inst_hs` for the same moment. Positions are read, never judged from pictures.
- Access files: the kit's `file` for instance 1, `NAME.inst2.json` beside it for 2; they exist only after a step has read that game.
- **127.0.0.1 only:** HOD_LISTEN=127.0.0.1 does it, and the runner sets it for every OpenHoD game it starts. --check refuses another address and UPnP; a run refuses an exe that doesn't know hod.listen for a launch that can go online; in every launch but `attach`'s the games' sockets are read once a second. One on another address: all games end, the launch is ERROR, no later one starts.
- **Steam starts** (steam-host, steam-join) are refused: Steam's library opens sockets on every address. Only the user can allow it for a kit: ask them just this, then write their own answer into the setup, `"steam_sockets": {"user_said": "...", "date": "YYYY-MM-DD"}`. A coordinator's or a review's name is never enough.
- A kit's own guard on top: `env` HOD_LISTEN in the setup AND in every launch that has an `env`; `prepare` checks the build; after each start the game's log must say `IP joiners: listening on 127.0.0.1 only (hod.listen)`, before any room is made.
## 6. Offline checks, in this order
| Check | Catches | Doesn't catch |
|---|---|---|
| 1. Your own offline proof: every `expr` on hand-made good values (must pass) and on one wrong value for each thing it judges (must fail); every `re` on a real log line; the level read back | an expect that can't fail, a wrong field, a wrong regex | a wrong idea of the game |
| 2. `run --check KIT` | refused: unknown keys and names, `hs` commands their own options refuse, wrong buttons, pad strings and wait conditions, most value forms, API levels, `alive_at_end` without `--snap end`. WARN lines: the table below | missing files, memory field names, menu routes, **and any wrong expected value** |
| 3. `run --plan KIT` | set-up mistakes (no `copy`, a source's name, bad `extra_chapters`): a Python error here is the finding. Read the plan: level, mods, start, order | what the steps do in the game; keys that have no effect |
| 4. a second reader, Opus only (which effort: `CLAUDE.local.md`) | expected values, states left by the case before, untested claims | |

**The WARN lines of --check.** Each is a mistake that cost a run in the night of 2026-12-23. Correct it, or tell the reviewer why it is right:
| WARN | Do |
|---|---|
| this check can't fail | made-up values never made the expr false: `or True`, `len(w) >= 0`, `n('x') >= 0`, `min` 0. Ask for what must be seen |
| no change of any value breaks this check | the same, with the values of this kit's last run |
| both games are only compared with each other | both may be wrong alike: also expect the value itself, or that it changed |
| no text of this build gives .. | the wording changed, or you wrote it from memory: copy it from the source of the build that is installed. An `absent` with a wrong text always holds. A prefix that a log function takes away (`bcx: `) is not seen: use a real line of a log |
| this build's game API says .. | wrong function or argument; the list is read from the exe itself. It doesn't know which fields an answer has: read one real answer |
| "dead" alone | ask for `dying` or hp <= 0 too |
| 2 folders have one | two scripts with one name: import your own first, or rename it |
| wait stage has N s | 90 or more |

**What no tool sees:** (a) a wait that ends before the game is done: read in the code how long the game itself waits (a host waits 60 s for a guest: a script that ends him later proves nothing), wait for the state and give twice the longest time seen; (b) a press at 0-50 ms of a `watch`: read before the press, or start with `_:400`; (c) a strike within 1 s of the one before takes no HP; (d) one read between a move and its collision: judge the middle of several; (e) a rule of the original game that makes your expected value wrong; (f) a file an offline check or an older run left: delete it first and fail without it.

Proof in short: `g = dict(hs_run.Runner.env(None, vars, logs), __builtins__={})`, then `eval(ex["expr"], g)` for each expect of the kit; `logs` is {as: [groups]}. (voice, voices, vscores, heard and kit_file need a real runner.)
Commands: `py -3.12 -I tools/hodsense/hodsense.py run --check KIT`. Live: `run KIT --lock-ok --holder "TEXT" [--lock-min 45 --wait 60] [--launch L1] [--cases A,B] [--no-record]`.
## 7. What reviews found most often
| # | Rule | Example |
|---|---|---|
| 1 | Prove in the code that the game writes the value you read, in this very case | Cast words that Charlotte's spells never write; now her ctrl and her own shot (8bcfffe9) |
| 2 | Don't compare zeros or defaults: put a real value there first | Slot groups were only 0 == 0; a stored Hercules Ring must show ability 19 = 10 on both PCs (dcd87226) |
| 3 | Expect exact values, and choose them so that mixed-up fields differ | "STR > 0" became STR 7, INT 8, LCK 15 in chosen gear; row 2 is bought, not the row the cursor is on (ae1fb93f) |
| 4 | "None or ..." must not pass: ask that the thing was seen | `longest_ease is None or ..` became `ease_lines >= 1 and ..` (dcd87226) |
| 5 | A path the run may not reach gets a case of its own that says SKIP, and is named in `status_rows` | "The leftover socket was NOT tested" (35ab2775) |
| 6 | A `skip_if` for a known bug names every sign of it, and ends when the fix is in | MO5S skips only while the mod's script lacks the fix (1b351943) |
| 7 | Each case first goes where its first step works, whatever the case before left | NL2 ends on Character Select, where stage.play does nothing: `goto single` first (b5db209a) |
| 8 | A failed case must not take the next ones along: close pages, end the stage | `close-page` and `end-stage` steps that do nothing when nothing is open (632a4097) |
| 9 | Wait for the state, not for a moment | The Harpy flutters 80 px: strike when she is within 12 px of the stairs (1178da6c) |
| 10 | Limits leave room for the game's normal behaviour and for rounding | A frame is 0.0167 s, not 1/60: 12-22 updates, not 13-22 (47dc0081); a stock Zombie turns up to 4 times, not 2 (1178da6c) |
| 11 | Check with the boxes that the action can reach its target | Charlotte's book swings 31-40 px up, the Bomber is 28 px high: Soma strikes him (1b351943) |
| 12 | Give an API argument in the type it wants | `save.cleared` takes the chapter as a number, text is read as a UUID (a961b5f8); `stage.play` wants text |
| 13 | Know how often a log line comes | A stage writes 10 "command sent" lines, used up before the third join: read animations instead (2ee161b9) |
| 14 | Guard and build check in EVERY launch: a launch's `env` replaces the kit's | HOD_LISTEN in each launch, stamp, clean build and exe hash checked before the first start (632a4097) |
| 15 | A row closes only what was tested: the rest is a case with `needs` | BF2 `needs: build` keeps C-sense-base-feet PARTIAL (dcd87226) |
## 8. Where to look when this isn't enough
| Topic | File: function |
|---|---|
| what --check refuses | hs_run.py: validate, expr_name_errs, end_snap_errs, chapter_name_errs, look_scale_warnings; hs_mi.py: validate_launch, validate_step; hs_setup.py: the `*_errs` functions; hs_lint.py: errors, warnings; hs_break.py: can_fail, unfailed, twins |
| a step's exact behaviour | hs_run.py: Runner.step, Runner.read_sense, Runner.watch, LiveBackend; hs_testcmd.py: player_hp, shop_buy, stats, shop |
| expects, results, crash, vars | hs_run.py: Runner.expect, look_at, run_case, env, finish, _run_kit, results_section, row_status; hs_gone.py: GameWatch, GamesWatch |
| set-up, start, reuse | hs_setup.py: Setup.make, level, mods, _start, _start_modloader, direct_play_args; hs_run.py: launch_setup, reruns_mods |
| slots and alone | hs_slots.py: kit_need, refusal, measures_speed, localized |
| wait conditions | hs_scene.py: check, _kind, Watcher, wait_playable |
| pads, menus, lobby | hodsense.py: parse_seq, Pad, menu_press; hs_menu.py: ALIASES, ROWS, Driver.goto, select, online_start, lobby_start, lobby_chars |
| game API reads and fields | hs_api.py: ApiSense, CTRL_FIELDS, CTRL_FIELDS_31, RAW_CTRL; hs_api_play.py; memory fields: ctrlmem.py: FIELDS, parse_field |
| enemy parts, shots, sounds, stage start | hs_clone.py: read; hs_sound.py: cues, starts; hs_audio.py; hs_start.py: summary |
| several games | hs_mi.py: MlPads, step, MiSetup; hs_heal.py; 127.0.0.1: hs_net.py: kit_errs, online_why, refused, Watch |
| play, hooks | hs_play.py: add_parser, parse_event, Hooks, snap_dict |
| made_by, FAIL causes | hs_made.py: errors, cause_line (`hs_made.py cause KIT ..` after each FAIL) |
