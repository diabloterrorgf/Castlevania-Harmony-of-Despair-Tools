# hodsense: read the game instead of judging screenshots (2026-12-06)

**Writing or checking a test kit? Read `KIT_GUIDE.md`** (dev checkout only; this file lists the commands and modules).

Tool: `tools/hodsense/hodsense.py` (with `hs_*.py`, `ctrlmem.py`, `winshot.py`, `paddaemon.py` beside it; moved from
`work/game_testing` on 2026-12-06, where shims keep the old command lines working). For mod creators:
`docs/HODSENSE_FOR_MOD_CREATORS.md`; live results: `work/hodsense_1206/LIVE_RESULTS.md` (dev checkout).
Status: `--selftest all` passes offline (each part PASS, SKIP or FAIL: `audio` needs numpy, `record` Build Tools for
Visual Studio + `tools/ffmpeg/ffmpeg.exe`, and the package skips `setup` and `record`); parts 1-11 were checked in one live run (2026-12-06), with three facts fixed
there: the START system menu is a heap object (not a book page), the attack-box bit is 0x1, and Character Select opens
a colour picker. The kit runner (`run`, part 12) is what game tests use now. Known gaps: the chat wheel, drops/pickup.

## How to use (`py -3.12 -I tools/hodsense/hodsense.py ...`)

| Command | What it gives |
|---|---|
| `sense --seconds 10 [--hz 30] [--jsonl f]` | Every player and enemy: tag (P1, E<handle index>), kind name, x/y (feet), facing, HP, state, hurt box (and where it came from: `list` = the game's registered box, `default` = the player's default box, `guess`), attack and guard boxes. Prints only on change. `--all` adds other objects. |
| `census --seconds 5` | Every distinct (owner, side, flags, shape) of the game's collision records, with the role it is given. Run it once per new enemy or move to confirm which box is which. |
| `map [--cells CX0 CY0 CX1 CY1]` | Grid size, rooms and their pixel bounds, camera (zoom, scroll, view), cell codes. `--level JSON` reads a level file instead of memory. |
| `conv --world X Y` / `--screen SX SY` / `--cell CX CY` | Converts between world px, cells (16 px), room and screen (back-buffer) px. |
| `overlay NAME [--scale 0.5] [--win N]` | PrintWindow capture (never takes focus, never the full screen) with cells, boxes and position markers drawn; `shots/NAME.png`. `--no-capture` draws on black. |
| `walk --to X` / `walk --enemy SEL --range PX` | Holds left/right on the pad until there; jumps steps up to `--max-step` cells (default 3), stops with FAIL at a higher wall, a hazard, or when stuck. |
| `face SEL` | Turns toward the enemy (a 25 ms tap). |
| `strike SEL --move M` | Approach, face, fire M when its attack box will overlap SEL's hurt box, watch 0.8 s: **PASS** when the enemy's HP dropped. The line also says whether the player's attack box was seen and overlapped. The widest attack box seen per move is kept in `reach.json` and used next time. `--tries N`: after a swing that missed, re-approach and swing again (at most N swings within `--timeout`; default 1). |
| `press BTN` | One menu press, at least 1.0 s after the previous one (stamp file, works across calls). |
| `calib-jump` | One full jump: rise in px and cells (the value for `--max-step`). |
| `offsets` | Every address used, tagged. |

SEL is `E12` (handle index), part of a kind name (`zombi`), or `nearest`. Moves: `x`, `y`, `b`, `rb`, `up-x`,
`simon`, `charlotte`, `axe`, or `--seq "U+X:120,_:40,X:100"`. Act commands end with one `PASS ...`/`FAIL ...` line
and exit 0/1. Common options: `--pid N` / `--exe PATH`, `--player N`, `--pad HOST:PORT`, `--snapshot FILE` (offline,
ctrlmem format), `--save FILE`. The game memory's place is found in each process by itself (`ctrlmem.find_base`: it differs between two games at
once, or when the usual range is taken); `--base HEX` gives it by hand. Not found: "FAIL: the game's memory was not found", never a wrong value.

## Parts 5-11 (modules `hs_menu.py`, `hs_scene.py`, `hs_save.py`, `hs_status.py`, `hs_hits.py`, `hs_multi.py`, `hs_sound.py` beside hodsense.py)

| Command | What it gives |
|---|---|
| `ui [--watch S]` | presence (title, main menu, single player, stage, chapter select, lobby), message box, book state, page type and name, its update handler, cursor row and row name (characters from the character table, stages from the stage list, shop items by name) |
| `ui learn` | presses Down then Up; the page-data word that stepped is the cursor -> `menus.json` (per handler). Use on any page whose cursor shows `unknown` |
| `ui explore [--rows 1,2] [--depth N]` | from the open page: follows each row with A (a message box is answered B, never A; a row that starts a stage ends the walk), learns each new page's cursor and row count, comes back with B; saves the edges (`_edges`) and row counts in `menus.json`, which `goto` and `ui` then use |
| `ui learn-chat` | in a stage: snapshots of the game's window objects, BACK, B; the word that opens and closes with the chat wheel -> `menus.json` `_chat_wheel`; `ui` then says `type chat` while it is open |
| `compendium [--last\|--index N\|--pos P]` | the Monster Compendium (Gear row 3 -> list page 25 -> entry page 26): no option reads the open page as JSON; with one it goes to the list, puts the cursor on that entry, presses A and checks page 28 shows it (hidden = never-defeated entries are refused). Offsets are [code], not live-confirmed: `hs_comp.LIVE_CHECKS` |
| `msgbox [NAME] [--close] [--timeout S]` | the game process's native message box (class #32770): title and text, its picture as shots/NAME.png (PrintWindow, no focus), `--close` posts WM_CLOSE; for launches with `"data": "none"` (see KITS.md) |
| `windows [--words]` | the game's window objects (heap scan for 15 window vtables [code], tagged) |
| `read KIND [--step JSON]` | one kit `read` (status, save, ctrl, scene, ui, drops, frame, mem, banks) as JSON: what the box agent's `hs` line runs for a kit's box-side reads |
| `goto title/main/single/character/stage/<page>` | drives the known edges (main row 0 -> single player; SP rows -> pages 30/32/17/59/34; B -> back), re-reading after each press; one retry per dropped press; PASS/FAIL with the screen reached. `goto title` from a menu page goes up to the main menu and through its own exit box (B, then A); that box reads as `msgbox` (OpenHoD with `api_access`: only from T-fork-api-main-menu-box on; before that a D press that moves nothing shows it) and is closed before anything else. `back` never presses B on the main menu |
| `replay save --slot N` / `replay load --slot N [--expect play\|refused]` / `replay open` / `replay state` | OpenHoD with `--api-access` (game API 17; `hs_replay.py`): saves the stage's replay from the results page (X, the row of slot 1-20 / 101-120, A, yes, B), opens the main menu's Replay list and loads a slot (A, yes) until the replay's stage plays (mode 2) or the load is refused (load state -1, the stock error; the notice text is printed); every press is checked by `menu.replays` / `replay.state` reads, a dropped press is repeated only while nothing moved |
| `pictures save NAME [--driver D]` / `pictures compare A B [--step N] [--pixels N] [--drivers D,D] [--diff NAME]` | OpenHoD (`save`: `--api-access` with the test level, game API 30; `hs_pictures.py`): the game's own finished picture, before window scaling and without the overlay, as a file in the shots folder; two of them compared pixel by pixel (`--step`: how far a colour may be off, of 1023; `--pixels`: how many pixels may be further off). For still screens: graphics driver against driver, or before against after a change |
| `select NAME` / `select --row N` | moves the cursor to the row and presses A. `--row N --move`: no A; exit code 3 and `SKIPPED` when the game's cursor jumps over the row, 1 for a failure such as an unknown cursor. The Offensive / Defensive Gear pages' cursor is read from memory only: use a launch without `api_access` |
| `lobby create\|quick [--mode coop\|survival]` | one shot from the title: Multiplayer row (page 2) -> Match Setup (3) -> Create a Team (7 row 5) -> the team lobby (14), or Quick Match (3 row 0, page 5, waits for a team); every step checks the page and its learned row count; `lobby check` verifies the pages against `data/menus.json` offline |
| `act dualcrush --answer` | the guest instance of a two-PC Dual Crush: waits for the host's prompt (their state 34 with our handle), presses RT, PASS when states 34-36 were seen; the host runs `act dualcrush --partner N` |
| `lobby start [--presses N]` | the team lobby (page 14): presses row 1 (Finalize Team, then Ready, then Start the Game; never row 2 = Disband) until the stage loads; on the host's online lobby (page 12) it first closes the right column `lobby chars` leaves open; PASS/FAIL with the last screen |
| `lobby chars [--id N \| --uuid U] [--pick [--colour 0-7 \| --look U]]` | from the online lobby (page 12 or 13) to Character Select, the cursor on that character, and take it; the game refuses a character another member has in the same colour, so two players on one character need two `--colour`s or looks; `--look U` takes a mod's look by its UUID (game API 29, `looks.list`). `select --uuid U` takes `--colour` and `--look` too |
| `lobby ready [--timeout S]` | this player's Ready in the online lobby (page 12 or 13), e.g. `box_hs "lobby ready"` for the guest before the host's `lobby start`: closes the right column, left row 1, one A; PASS when the game shows Ready, or when it already was |
| `scene [--watch S]`, `scene tree` | title / menu / loading / stage / result, stage manager state, clock, FROZEN (clock stopped), room, message box |
| `wait COND [--timeout S]` | stage, loading, title, menu, page:N, presence:N, room-settled, running, frozen, result, msgbox, no-msgbox, `expr:...`; PASS/FAIL |
| `save [--char N] [--items NAME..] [--out F]`, `save --diff F [G]` | gold, equipped slots, owned copies by item name and mastery points (per character, by skill index); before/after diff |
| `status [--watch S]` | HP/max, MP, state, hurt kind, hit lock (i-frames), invulnerability bits, local/remote, dead; gold and clock; died/respawned events |
| `drops`, `pickup [SEL]` | field items on the floor (name, kind, x/y); walk onto one: PASS when it is gone |
| `hits [--seconds S] [--sound] [--jsonl F]` | one line per event on the stage clock (frame = elapsed * 60): hit (damage, attacker), heal, mp, hurt, kill, gone, spawn, death, respawn, pending, sound on/off |
| `instances`, `multi [--pids ..]` | every OpenHoD.exe with its presence/session/players; a back-to-back snapshot of each instance compared field by field (players by number, enemies by net id): DIFF lines, PASS/FAIL |
| `sound [--list] [--seconds S]` | per-process Core Audio peak (pure ctypes, no PowerShell) |
| `read banks` | the loaded sound-bank and wave-bank names (the game's two bank lists, as the Enemy Maker's sound runs read them) |

`hodsense.py --selftest [sense|menu|scene|save|status|hits|multi|sound|all]` runs the offline tests (a simulated menu
book with dropped presses, a stage clock that pauses, a drop picked up, a hit/kill sequence, two instances that
differ, a fake meter plus a live COM enumeration).

## Part 12: whole kits without steering (`hs_run.py`, `hs_setup.py`)

`hodsense.py run KIT.json --lock-ok --holder "<your lock line>"` sets up a copy + kit + level + mods, launches, and
runs each case's steps and checks with no judgement calls, then appends PASS/FAIL/LOOK/SKIP/NEEDS rows to
`game-test-results.md` and the kit's rows of `TEST_STATUS_INDEX.md`. `--plan`, `--check`, `--coverage` are offline.
Kit file format: `KITS.md`. Dev checkout only: the owed-check kits `work/hodsense_1206/kits/*.json` (from
`make_kits.py` there) and `work/hodsense_1206/COVERAGE.md`. `--selftest run`: a simulated game and case-runner mod (with a dropped press), the recording into
temp copies of both shared files, every kit file validated. This PC's paths (games folder, lock file, the two results
files, the sandbox, the player's own ROMs) are in `hodsense.local.json` beside hodsense.py (not in git); kit files hold none.

### Two runs at once (`hs_slots.py`)

Start the second `run` while the first is up, from the same session, with the same `--holder`:

`hodsense.py run KIT.json --lock-ok --holder "<your text>" --lock-min 45 --wait 60`

- **`--lock-min MIN`** takes the Desktop test lock for you and frees it when your *last* run ends. Use it for every run
  that may have another beside it: a script that frees the lock after its own run frees it under the other one. A lock
  you took by hand is never freed by a run.
- **`--wait MIN`** waits for a place. Without it, a run that can't start beside the other says why and launches nothing.
- **`slots`** shows who is running. Each run has a *slot*: its own game copy (`work/hodsense_copy`,
  `work/hodsense_copy_2`), pad, pad port (47615, 47620) and game API pipe. Results of both land whole in the shared files.
- **What runs alone:** kits that measure speed, kits with `"alone"`, `setup.instances`, games that are no OpenHoD build,
  `--attach`. `slots hold --why "emulator" -- COMMAND ..` runs any other program (the Android emulator) with no kit
  beside it.
- **What runs one at a time:** online kits (slot 1 only, so no new game exe ever listens on the network and Windows has
  no firewall question to ask), two kits that share a script folder or a file they need to keep.
- **A run that was killed:** the next one ends what it left running, by process id, start time and exe. Never end a game
  by its name: the other run's has the same one.
- **Settings** in `hodsense.local.json`: `"parallel": 1` switches all of this off (one run at a time, games started as
  before), `"parallel_spare_gb"` is the memory left free when a second run starts (6).

## Part 13: navigation (`hs_nav.py`; offline-tested, not yet run in the game)

| Command | What it gives |
|---|---|
| `nav goto --xy X Y` / `--room N` / `--enemy SEL [--range PX]` | plans a route over the collision grid for the character in play (walk, slide under low ceilings, jump and air-jump to ledges and through one-way floors, fall, drop through, warp mirrors with RT) and drives it, checking each landing and replanning on a miss. While moving it dodges damaging boxes (stop, crouch, guard, jump, backdash, slide). PASS arrived; FAIL no route / stuck / died / timeout, or hit with `--no-hits` |
| `nav plan --xy X Y` / `--room N` [`--from X Y`] | the route only; with `--level JSON --from X Y` fully offline |
| `nav map` | stand spots (and slide-only ones), rooms and the links between them, warp mirrors |
| `nav dodge --seconds S` | stands and dodges what comes: PASS when no hit landed |
| `nav block SEL [--seconds S]` | faces SEL and holds the guard (Soma: a guardian soul on RB; Alucard: a shield on X): PASS when a guard box or guard state showed and no HP was lost. Other characters have no guard [code] |
| `nav calibrate` | on a flat floor with 10 free cells each side: measures walk, jump rise and air time, the air jump, slide, backdash (and the guard) and saves them per character in `data/nav.json`; later runs use them |
| `nav model` | the movement model in use, every value tagged |
| `nav calibrate --water` | on a pool floor (4 cells of water over the feet, 3 free cells each side): water walk, stroke rise, water gravity, sink speed, merged into the same `data/nav.json` entry |
| `nav warps` / `nav warp M<n>` | the mirrors with their word-3 tags (HIDE, AUTO, DOOR, SWON) and the live objects' state; `warp` goes to the usable end and warps (RT; AUTO: steps into its zone): PASS at the other end. Routes use them too: an AUTO end's zone has the warp as its only way on, SWON mirrors only with `--warps-on` |
| `nav walls` / `nav break [W<n>]` | breakable walls (hits left, broken byte, live) and hidden walls (pictures, not solid); `break` stands before the wall and swings until it breaks. Routes through a closed wall become "break" moves (`--no-break`: never) |
| `nav backdash --times N` | LB N times: PASS when each moved over 8 px back and stayed on the floor |
| `nav hop SEL` | walks up to the enemy and jumps or air-jumps over it (its hurt box moving at its speed): PASS beyond it, no hit. A route's walk does the same when an enemy stands in the way |
| `nav divekick [SEL] [--straight] [--chain N] [--dive-mod]` | jump, air jump, Down+A: PASS on state 22; with SEL its HP drops or a bounce shows; `--chain` dives again after each bounce. Native for 10 characters; Charlotte and Yoko need their mods (and `--dive-mod`) |

Water: a jump in water is a stroke, unlimited, and the air jump is ready again on leaving the water [code]; the
stroke rise, water gravity and sink speed are [guess] until `nav calibrate --water` runs. Dodges also hop (toward the
threat, over it) and dive (jump, air jump, dive kick away). Facts for walls and mirrors (vtables, fields) are in the
`hs_nav.py` comments; whether gimmicks sit in the entity table is [guess] until the live kit runs.

Options: `--char N` (another character's model), `--warps JSON` / `--walls JSON` (mirrors / walls from a level file;
without one they come from the game's objects), `--warps-on`, `--no-break`, `--no-react`, `--no-hits`,
`--timeout S`, `--replans N`. The model's defaults come from the docs: walk
90 px/s, gravity 580, jump rise 64.5 px (live), air jump 43.8 px, one air jump for everyone, crouch box 16 px, slide
Down+A, backdash LB; slide speed and time and the backdash time are [guess] until `nav calibrate` runs. Mirror ends
from a level file are world px (both ends sit on floors in five levels). The live check is the kit
`work/hodsense_1206/kits/nav_gamecheck.json` (level from `work/nav_1206/mklevel_nav.py`).

## Where the facts come from

`hodsense.py offsets` prints the full table. In short:

- **[code]** (read in the recompiled code): the entity table and kind bits; player position x/y (entity+0x8D4/+0x8D8; the feet are y + the body box's bottom +0x98C + 1 for every character, `ctrlmem.feet_y`: a player's `y` is the feet, `pos_y` the position) and
  default hurt box (+0x980..+0x98C); enemy HP (+0x98/+0x9C); the collision lists `*(*(0x8291D918)+4)[area]` with one
  vector per side (+36, +52, +68), the 44-byte records (+4 flags, +8 area, +12 shape, +16 source, +20 owner), and the
  per-frame clear (823C4BA8); the cell grid (stage +16 header, +20 u16 cells: low byte code, high byte room; +24
  overlay); the camera projection (824731F0).
- **[proxy]** (the proxy's game-tested helpers): player ctrl/body, state, facing, HP/MP; shape layout (rect, circle,
  quad); hurt = flag 0x8 without 0x2 for enemies (the Familiars filter).
- **[data]** (earlier game-test scripts): enemy x/y at +0x58/+0x5C, kind name via +0xC0 -> +0x50, player x at
  body+328.
- **[docs]**: enemy facing +0x78, velocity +0x80, dead +0x17, dying +0x1D2.
- **[live 2026-12-06]** (LIVE_RESULTS.md): box roles (0x1 without 0x8 = attack, e.g. a swing 0x80020021; hurt with 0x1 =
  contact damage); the camera formula (overlay on a real capture); jump height 64.5 px (4 cells); the START menu object.
- **[guess]**: the list count at stage+8; move reach before `reach.json` learns it.

## Limits

- Reads only, with four exceptions (each a kit step in `hs_run.py`, refused unless its one target matches): `boss_hp V`
  lowers the one huge-HP (max >= 100,000) boss's HP float `+0x98`; `remove_enemy NAME` sets the delete byte `+0x17` of
  the one live non-boss enemy so named; `poison_kill NAME` (optional `"vt"`) sets the one live enemy's HP to 1 and starts
  a due poison tick (`+0x210`, `+0x214`, `+0x20C`), so the game's own tick kills it; and `end_stage S` writes the stage manager's time limit
  (`*(0x8291D9C8)+0x64`, one big-endian float) as elapsed + S while the stage runs (state 3), so the stage times up
  through the game's own path (TIME_LIMIT.md 2-3). It opens a separate short-lived write handle for that one float
  (`ctrlmem.Live.write`) and reads it back (the other three likewise). Outside kit steps, two commands write too:
  `lobby char` (GameData `+0xFC0`/`+0xFC1`/`+0x42E0`, the lobby character: its purpose), and `lobby create` / `lobby
  quick` with `--difficulty hard`, which set the save's Hard unlock byte (`0x82937C66`, chapter 6 cleared on Normal)
  only when it reads 0: quick puts it back on return, create on any failure, and after a successful create `lobby
  start --difficulty hard` puts it back to 0 once the stage is up (a note in %TEMP% names the game it was set in). An
  earned unlock (already 1) is never changed. Nothing else in guest memory is ever written.
- Boxes come from the game's registration lists. A box the game only queries with (never registers) is not seen;
  `census` shows what is there.
- The overlay scales the capture to the back buffer; a letterboxed window would be off by the bars.
- **Pictures go to the run's own folder** (2026-12-13): `hodsense.py --shots-dir DIR ...` saves every overlay, burst
  and msgbox picture in DIR; `hodsense run` passes `<run folder>/shots` for each case, so a later run's shot of the
  same name never overwrites an earlier run's (the C-fork-r1-k4c-boss K4C2 shot was lost that way). The printed path
  is the run-folder file; a copy is also written to `tools/hodsense/shots/` (the default folder, where older notes
  look; that copy is overwritten by the next shot of the same name).
- **Closed-loop burst:** `burst NAME --when-ctrl "state=28" --at-ms 50,180,330` waits (`--when-timeout`, default 10 s)
  until the player's control fields hold (`FIELD OP VALUE`, OP one of `=` `!=` `>=` `<=` `>` `<`, comma = and, e.g. `state>=37,state<=52`; the fields `read ctrl` takes),
  then shoots at those milliseconds after that moment, so a shot "0.18 s into the move" is tied to the move's start
  frame, not to the pad press. Without `--when-ctrl`, `--at-ms` counts from the burst's start.
