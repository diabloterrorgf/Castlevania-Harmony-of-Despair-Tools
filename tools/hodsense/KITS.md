# Kit files for `hodsense.py run` (part 12, 2026-12-06)

Status: the runner has passed its offline tests (`hodsense.py --selftest run`); no kit has run against the game yet.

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
  - `games_dir`: the folder with the game installs a kit copies from (default `<checkout>/recomps/wrexxial`);
  - `lock_file`: a shared test-lock file (`## Current holder` line). When set, a run needs `--holder` with 12+
    characters of its own line. Unset: `--lock-ok` alone (one person, one PC);
  - `results` / `index`: the results file a run appends to and the status index whose kit rows it updates. Unset:
    `results.md` in the run folder, no index;
  - `runs_dir` (default `runs/` beside the kit), `kits_dir` (what `--check`/`--coverage` read with no kit named),
    `sandbox_dir` (the Windows Sandbox kit, two-PC kits only);
  - `sources`: `{"NAME": "path"}` for each `$source:NAME`.
- The user's OK in chat comes first; the runner refuses without `--lock-ok` and never takes a lock itself.

## Shape
```
{"kit": "name", "title": "...", "base": ".", "checklist": "CHECKLIST.md",
 "status_rows": {"<status index Feature cell, exactly, or the row's C- id>": ["case id", ...]},
 "setup": {...},                        every launch's set-up (below), overridden per launch
 "case_mod": {"next": "RS", "run": "LS", "log": "proxy", "order": ["case name", ...],
              "pick_re": "GC -> case {n} ", "run_re": "GC RUN {n} {title}"},
 "launches": [{"id": "L1", "title": "...", "setup": {overrides}, "cases": [CASE, ...]}]}
```
**setup:** `copy` (only a name for the launch: the game copy is ALWAYS `<checkout>/work/hodsense_copy/game` and the
default kit `.../kit`, removed and remade at that same path for every launch, so Windows' firewall question for
harmonyrecomp.exe comes once; config `copy_dir` moves the folder; a leftover there is cleared, unless a game runs from
it), `source`
(default `game`), `kit` (default `<copy_dir>/kit`), `proxy` (a dxgi.dll path, `"ask"` = `--proxy`, default
the checkout's tools/bin; `"none"` = no proxy at all: no fast start, the start menus are driven by our ViGEm pad,
never by keys or window focus), `prepare` ([argv, ...] run first from the base folder; `py` = this Python with -I),
`files` ([{"from", "to": "kit:REL"|"copy:REL"}]), `save_patch` ([{"at": "0x3E8+0x673", "hex": "10"}] into the copy's
savedata.dat; "when": "after_start" on an entry writes it after the Mod Loader's start (each launch that sets mods or env) instead of once into the new copy: a mod character's seat rows are rewritten by that start), `netplay` ({"enabled": true, "name": "hs", "server": "", "when": "make"}: the copy's
harmonyrecomp.toml online lines; Wrexxial's online co-op is off by default and the Multiplayer menus need it; `"when": "after_start"` writes netplay_enabled = false at make and before each launch's Mod Loader start, whose netplay_chapters_check refuses a chapter above 32 while online play is on, and the lines right after that start, before hodsense starts the game: no race, the game reads them at its boot), `level` ({"json", "make", "id", "name", "title", "chapter", "play"}; null = none), `mods` ([{"file"
(.hodmod or a mod folder), "id", "extract": {"source", "path": "$source:NAME"}, "settings": {...}, "on": true}]:
pad-message-box is always on (not with `"proxy": "none"`, where it can't run), every other mod off), `env` (extra start variables),
`edit_at_start` ([{"file": "REL in the copy", "re", "to"}]: one regex change to a file of the copy, made when the
game process shows, after the tools' syncs and before any stage; for hand-damaged-file checks), `keep_alive` (`true`
or `{"every_s": S}`, 0.1-60, default 2: the test-only Lua mod `data/keep_alive` goes on for the launch, never shipped;
a hit that would kill this machine's player is cut to leave 1 HP, smaller hits land in full so `hits` / snapshots
still see the HP drop, and every S seconds a hurt player is healed to max with the game's own heal; the run log says
"keep_alive: on, N heals, M killing hits cut" after the launch, and its proxy log lines `keep_alive heal` / `keep_alive
saved` can be expected; not with `"proxy": "none"` or `instances`; best kit-wide: a `reuse` launch that names
`mods`, `env` or `keep_alive` re-applies the mods from the merged setup, so a launch-only `keep_alive` goes off there), `start` ({"fast": true, "number",
"stage", "character" (play_chapter's index: Soma 0, Alucard 1, Jonathan 2, Julius 3, Richter 4, Shanoa 5, Charlotte
6, Yoko 7, Maria 8, Simon 9, Fuma 10, seat 12 = 11, seat 13 = 12)}), `reuse` (true: keep the launch before's copy
and kit, restart the game; re-apply only the `level`/`mods`/`env`/`keep_alive` this launch names), `cleanup` (default true: only
what this run made is removed), `attach` (true: steps against a running game, `--pid`), `launch_by` (`"modloader"`:
no game at the set-up; the kit's own Mod Loader starts on a free port (run log `kit Mod Loader pid N at URL`, its
output in `<launch>/modloader.out`) and the kit's `ml` steps go to it, so the loader's own starts are checked (Play,
Start Instance); reads, shots and `hs` steps use the first game of the copy it started, found when a
step first needs it; the launch's end stops every game of the copy started since, then the loader, by PID).

**case_mod** (a test mod whose cases are picked with one button and run with another): `pick_re` (optional, the
line the mod logs when a case is picked) makes the runner press `run` only once the wanted case is picked; without it
a dropped press is noticed from `run_re` after the wrong case already ran.

**CASE:** `id`, `title`, `steps`, `expect`, `skip_if` (expects that, when they pass, make the case SKIP), `needs`
(user | two-pc | eyes | build | learn: not machine-run, recorded as NEEDS with `note`; a launch whose picked cases
all have `needs` is not started).

**Steps** (one verb each; values go into vars by `"as"`, kept for the whole launch; `"$name.key"` in a step's
arguments is replaced by a var): `hs "<any hodsense command>"` (must PASS; `ok_rc`), `press BTN`, `probe BTN` (+`times`, `gap` s: a mod's own probe key, not a game ability), `pad
"U+X:120,_:40"`, `hold BTN` + `ms`, `sleep S`, `wait COND` + `timeout`, `read status|save|ctrl|scene|ui|drops|frame|
mem|file|banks|music|text|prompt|handles|files|dlc|shots` (`dlc`: an Enemy Maker DLC clone's sprite parts, by `tag` or `name` (a substring of its game name, or `"@id"`: the custom enemy the level places as `@id`, found by the game name its install gave it; a base-game copy is `zombi.<package><k>` in game, never its id), with `parts`, `side` and, for a series, `seconds` + `every_ms`; `shots`: the shots it fires over `seconds`, both in hs_clone.py) (`prompt`: the on-screen button prompts [{addr, text, reply, state, sender}], the string the game keeps, never its text id: "Enter mirror" / "Enter painting" / "Enter") (`music`: the music manager {state, fade, stage, boss, extra, slot, cue,
playing}: tracks of the stage/boss/extra slots, the playing cue's handle and track, hs_sound.music; `handles`: the 4,095 object handles {rows, cap, free, live, rows_in_use, ok,
why}; `files`: the 2,048 file records {count, cap, free, used, ok, why}; both walk the game's own free lists, facts in
hs_limits.py; `cues`: the game's cue slots {gen, last: the newest play's name, active: the names in use, slots, hits: [[start number, +0, name], ...] of the step's `name`, one name or a list, matched as a prefix since the game copies no NUL}: each play by name leaves the name it asked for, after the VX_ / VXJ_ swap, so a voice's language shows; not that a bank had it; slots are reused, so watch while the play runs; `cue_starts(value, name, before)` in an expect = the distinct starts, without those already in `before`, a `read cues` taken just before (a freed slot keeps its name), hs_sound.cues) (+ `fields`, `addr`/`type`, `path`, `player`, `name`), `watch ctrl|status|music|cues` (+ `fields`, `seconds`, `every_ms`, `with_pad` a pad sequence played while it samples, `player` one slot or a list such as [1, 2]: both sampled each tick, the value then {1: [...], 2: [...]}; `with_box_pad` the box's pad, ctl.py grammar "w 600; RT", played meanwhile too),
`hits S`, `meter S` (+ `hz`), `fps S` (+ `window`: `as_is` or `minimized`; the game's frames a second over S s from the stage clock, `{fps, clock0, clock1, wall, window, iconic, power}`; `minimized` minimizes the game window first without activating it and leaves it minimized; `power` is the process's power-throttling control/state, hs_fps.py, B-game-slow-unfocused), `listen "start"|"stop"|S` + `as` (records only the game process's own audio, Windows process loopback; `stop` or a number of seconds gives `{rate, pcm, wav}` and writes `audio_NAME.wav` in the run folder), `mark NAME`, `shot NAME`, `kitcase "<case name>"`, `box LINE`, `box_pad STEPS`,
`box_logs`, `box_hs "<hodsense command>"` (run in the Windows Sandbox on the box's game through the agent's `hs`
line; must PASS unless `ok_rc`), `ml PATH` (+ `body`, `loader` host|box), `run [argv]`, `end_stage S` (or `true`
= 5 s; at most 600: the running stage times up S seconds from now through the game's own time-up path, so a plain level
can reach its result page, e.g. `{"end_stage": 5}, {"wait": "result", "timeout": 60}`; it writes the stage manager's
limit float `*(0x8291D9C8)+0x64` = elapsed + S and FAILs without writing outside a running stage), `boss_hp V` (the one
live boss-byte enemy whose max HP is at least 100,000: its HP `+0x98` := V, 1 <= V < its HP, only lowering; a huge-HP
boss's death and clear in a bounded run, boss_checks AB5b), `remove_enemy NAME` (the one live enemy of that EnemyParam
name with no boss byte: its delete byte `+0x17` := 1, the game's own removal without dying as Dracula's minion sweep
does; boss_checks AB4b), `poison_kill NAME` (on a multi-instance launch `"inst": N` acts on instance N's game, as do boss_hp and remove_enemy; default 1) with optional `"vt": "XXXXXXXX"` (the one live, not dying enemy of that
name, and vtable word when given: HP `+0x98` := 1 when above 1, poison time `+0x210` := 2.0, tick timer `+0x214` := 0,
poison byte `+0x20C` := 1; the game's own poison tick in `822417E0` then kills it through vt+0x5C, so a boss form a fight
can't reach (Dracula's 1st form, x1dr00 vtable `821E21A0`) ends by its own death or change; PASS once its dying byte
`+0x1D2` is set within 4 s; C-proxy-dra3-walk). These four are the only guest writes a kit step makes; each FAILs
without writing unless its one target matches (outside steps, `lobby char` and `lobby create/quick --difficulty hard`
also write: the save's Hard unlock byte, set only when locked and put back afterwards; README "Limits"). A `read` step with
`read mem`'s `addr` may also be a pointer chain `[base, offset, ...]` (`["$st.obj", "0x9C8", 76]`: base + the first offset, then for each further offset the u32 read there + that offset; a null pointer fails the read). `"on": "box"` reads the box's game (every kind but `file`; the agent runs `hodsense.py read KIND --step JSON` there
and the value comes back as JSON). `read text` + `what` lists where a string sits in guest memory
(ascii, UTF-16 BE/LE: `count`, `addrs`). The box records its own game with `box_hs "listen --seconds S --wav
C:/share/out/audio/NAME.wav --detach"` (forward slashes: the agent splits the line POSIX-style); `box_wav(NAME)` is
that file on the host side. The box's kit must hold this HEAD's `tools/hodsense` (`stage.py box` after a commit).

`hs close` (+ `--timeout` s) posts WM_CLOSE (the game's own normal exit, which saves its runtime settings) and waits for the process to end; never a kill.

**Expects:** `{"log": proxy|game|box_proxy|box_game|path:REL, "text": "literal words" or "re": "regex", "min",
"max", "absent", "since": MARK|launch|case, "as"}` (`text` is the hand-written form: the words as they appear, any
spacing); `{"expr": "...", "what": "...", "show": "..."}` (Python over the vars; `show` is a second expression whose value is
written into the evidence; helpers approx, bursts, mean, has_seq, values,
owned, equipped, worn, item, hurt, size, enemies, player_in, n, first, matches; folded play steps: play_ok, snaps,
snap, bosses, hooks_ran; sound: voice, voices, vscores, heard, loud,
find_in, crush_start, crush_stage, CRUSH_START_IDS, CRUSH_STAGE_IDS, box_wav, kit_file, at_state); `{"eyes": "...", "shot": NAME}` (a LOOK: never judged).
`since: "launch"` covers the whole log of this game start.

LOOK shots are full size (user, 2026-12-12: "100% for all LOOK shots"). A shot that an `eyes` expect names anywhere
in the kit is taken at scale 1, the full window: a `shot` step, and an `overlay` / `burst` (also a play `--at` hook)
that gives no `--scale`. A burst frame `NAME_KK_II` counts for its burst `NAME`. Shots that no `eyes` expect names
keep their old size (`shot` step 0.5; `{"shot": N, "scale": S}` sets it). An explicit `--scale` or `scale` is kept
as written, but `run --check` prints `WARN look scale` when it is below 1 for a cited shot. It also warns when an
`eyes` expect names no shot, or names one that no step takes. The warnings never fail the check.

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
PASS, FAIL (a step or an expect failed: the evidence says which, with the value read), SKIP (skip_if matched, e.g.
a call not in the build), LOOK (all reads passed; a shot needs eyes), NEEDS, ERROR (the launch's set-up broke: the
case never ran; never written into the index). `results.json` goes to the run folder first, then the results section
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
the case still runs. **Size:** before a case is filmed, each game window's client area is set to 1920x1080 without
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
hs/inst_hs/watch (folded play on several instances at once), logs `inst<N>_proxy` / `inst<N>_game`. `setup.level`
(`json`, `make`, `id`, `name`, `title`, `chapter`) goes with `instances`: installed once by `work/mi_kit`'s Mod Loader
into game_mi's content folder (every instance links to it) before the starts, taken out at the end; the online lobby's
chapter row is not learned, so `windows` also reads each instance's chapter (`chapter`, `on_level`, `level_listed`)
for expects that fail by name off the level. `level.chapter` is 12-31, or 33-99 (needs work/mi_kit's tools refreshed
from HEAD and a `--proxy` with the chapters feature; Play's start names "chapters" in HOD_FEATURES and Start Instance
inherits it). A launch drops a kit-wide key that doesn't go with instances by setting it to null (`"mods": null`).
`setup.netplay` acts on game_mi's own harmonyrecomp.toml (kept, put back at the end): `"when": "make"` writes it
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
**Packet loss on one PC (`instances.tunnel: true`):** the Steam tunnel instead of the room server, as
`work/mi_harness.py --tunnel`: the kit Mod Loader runs with `HOD_FAKE_STEAM=1` (a test room on this PC alone) and
`HOD_TUNNEL_NETEM=<launch run folder>/netem.json` (written `{}` = off). Instance 1 starts through the loader's online
host + Steadier connection on + online launch, instances 2..n through "Add a local guest"; the game's own room steps
are unchanged, so the lead-in stays `lobby create` / `lobby quick` (no room-server log: check joins with `inst1_game`
expects). Step `{"netem": {"seed": 1, "default": {"delay_ms": 25, "loss": 0.05}, "links": {"1>2": {..}}}}` (or
`{"netem": "PATH.json"}`; `{}` = off; `as` gets the profile) rewrites that file at once (temp file + replace); the
bridge rereads it within 0.25 s. Format and keys: `tools/modloader/netem.py` (reliable traffic is resent, never lost;
unreliable is lost/doubled/reordered). Not with `override`, `setup.netplay` or a level chapter above 32. The kit's
Mod Loader must carry `netem.py` (checked). Not yet run live through Game-sense.
Design and gaps:
`docs/research/MULTI_INSTANCE_GAMESENSE.md`; kit `multi_instance.json`; tests `py -3.12 -I -B tools/hodsense/test_hs_mi.py`.

## The dev checkout's kits
`work/hodsense_1206/kits/*.json` are written by `make_kits.py` there (regexes escaped by code): edit that script, rerun it, then
`run --check`.
