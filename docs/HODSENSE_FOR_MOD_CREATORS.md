# Game-sense (hodsense): checking your mod in the game without judging screenshots

Game-sense reads the running game's memory and reports what is going on in it: where players and enemies stand, their
HP, hurt and attack boxes, every hit and its damage, which menu page and row is open, and what is equipped or owned.
It can also drive one virtual pad in the background to walk, attack and pick menu rows, and it ends each check with
one `PASS ...` or `FAIL ...` line. A whole test can be written down as a **kit file** (JSON) and run end to end:
`hodsense.py run`. Results come from reads and log lines, so they don't depend on someone looking at a picture.

The commands, the kit runner (`run`) and autoplay (`play`) are used for the tools' own game tests, on the older PC
build (HarmonyRecomp) and on OpenHoD. "What was checked in the game" and "Known gaps" below say what is confirmed and what isn't
covered.

## What you need

- Windows, and the game as HarmonyRecomp (the older PC build) with the HoD proxy, as the tools set it up, or as OpenHoD (no
  proxy; a kit reads it through OpenHoD's own game API with `"api_access"` in its `"setup"`, see
  `tools/hodsense/KITS.md`).
- **In the release package:** Game-sense is the `hodsense` command of the tools program: `hodtools hodsense COMMAND ...`
  (run it from the `tools` folder in "HoD Editor Files"; the command names below are the same, `hodtools hodsense`
  instead of `py -3.12 -I tools/hodsense/hodsense.py`). It needs no Python. The pad daemon is `hodtools hodsense-pad`.
  The kit runner (`run`) is not in the package: it copies the tools' Python files, so it needs the source folder.
- **From the source folder** (the GitHub copy, or this checkout): `tools/hodsense/`, with Python 3.12 and `pillow` and
  `vgamepad` (`py -3.12 -m pip install pillow vgamepad`). **Warning:** on Windows, installing `vgamepad` starts its
  bundled ViGEmBus driver installer (administrator prompts). Game-sense never installs drivers: install ViGEmBus
  yourself first, and cancel that installer if you don't want it. The `audio` selftest also needs `numpy`; the
  `record` command needs Build Tools for Visual Studio and `tools/ffmpeg/ffmpeg.exe` (both are left out of the
  release package, where `record` is refused). `--selftest all` reports each part as PASS, SKIP or FAIL.
- **OpenHoD needs no virtual controller:** `hodsense.py run` gives each game pads of its own
  (`tools/hodsense/softpad.py`), so `vgamepad` and the driver can stay away. The next two points are for the older PC build, and
  for driving a game you started yourself.
- For that pad input the **ViGEmBus** driver must be installed (it provides the virtual pad; install it
  yourself from its own project page. Reading the game needs no driver).
- For pad input, the pad daemon must be running (`hodtools hodsense-pad`, or from the source folder
  `py -3.12 tools/hodsense/paddaemon.py`, without `-I`: vgamepad is in your user site-packages). It serves one pad on 127.0.0.1:47615. The game reads it even when its window is in the
  background. Game-sense never brings the game window to the front.
- For the pad commands (`press`, `goto`, `select`, `walk`, `strike`), start the game the way the live check did: with
  the tools' mouse-and-keyboard mode off (`play_chapter.py --no-mnk`) and the built-in `pad-message-box` mod on (so a
  message box such as "Exit Game"'s can be answered by pad). `hodsense.py run` does all of this itself, pad daemon
  included.

Run every command as `py -3.12 -I tools/hodsense/hodsense.py [--pid N] COMMAND ...`. With no `--pid` it uses the one
running `OpenHoD.exe`. Options that apply to every command (`--pid`, `--player N`, `--pad HOST:PORT`, and on OpenHoD `--api-access FILE`: read through the game's
own API) go before the command name. `hodsense.py --selftest all` checks the tool offline.

## The main commands

| Command | What it gives |
|---|---|
| `sense --seconds 10` | every player and enemy: tag (P1, E\<n\>), kind name, x/y (feet), facing, HP, hurt and attack boxes; prints only changes |
| `status` | the players' HP/max, MP, state, hit lock, invulnerability, gold, stage clock |
| `hits --seconds 20` | one line per event: `hit E1(zombi) damage=9.9 by=P1`, `hurt P1 hit_lock=1`, `kill by=P1` |
| `strike SEL --move x` | walks up to enemy SEL, faces it, attacks when the attack box will reach: PASS when its HP drops |
| `walk --to X`, `face SEL` | walks there (jumps steps up to `--max-step` cells; FAIL at a higher wall), turns toward SEL |
| `ui` | the screen: title, main menu, a menu page with its cursor row name, the START system menu, message boxes |
| `goto title/main/single/character/stage/system`, `select NAME` | drives the menus there, re-reading after each press; picks a row by name and presses A |
| `wait COND --timeout S` | waits for stage, title, menu, msgbox, page:N, ... (PASS/FAIL) |
| `save --char N`, `save --out F` / `save --diff F` | equipped items by name, owned copies, gold; before/after difference |
| `map`, `overlay NAME` | the room grid and camera; a background window capture with cells and boxes drawn on it |
| `sound --seconds S` | the game's own audio peak (is a sound playing?) |

SEL is an enemy tag (`E12`), part of its kind name (`zombi`), or `nearest`. Moves: `x`, `y`, `b`, `rb`, `up-x`,
`simon`, `charlotte`, `axe`, or
`--seq "U+X:120,_:40,X:100"` (buttons held for milliseconds; `_` = nothing held). Menu presses are kept at least 1 s
apart: faster presses get dropped by the game. `select` and `goto` retry a dropped press once.

Positions are in game pixels. **An object's x in the level editor (a player start, an enemy) is twice its game x**
(a player start at editor x 300 stands at game x 150). Cells, walls and y are not doubled.

## Worked examples

All four use commands that were confirmed in the game (Soma in a plain test level with one zombie).

**1. Your enemy is listed, and an attack hits it.**
```
hodsense.py sense --seconds 3          (a line per player and enemy: E1 zombi, x, y, hp=8/8, hurt=[...](list))
hodsense.py strike zombi --move x      (PASS ... hp 8 -> -2 ... attack box overlapped at +0.38 s)
```
`(list)` means the hurt box is the one the game registered for that enemy. If `strike` says "attack box not seen", no
attack box was registered as touching the enemy's hurt box when its HP dropped; `census` shows what is registered.

**2. An attack's damage.** Start `hits` and fight (by hand, or `strike` in a second window):
```
hodsense.py hits --seconds 20
  hit E1(zombi) damage=9.9 by=P1
  kill by=P1
  hit P1 damage=6 by=E1
  hurt P1 hit_lock=1
```
`by=` names whose attack box touched the one hit. Add `--sound` to see the hit sounds on the same timeline.

**3. A menu row.**
```
hodsense.py goto character            (drives title -> main menu -> Single Player -> Character Select)
hodsense.py select "Charlotte"        (moves the cursor to that row, presses A, confirms the colour picker)
hodsense.py ui                        (the page, its cursor row and the row's name)
```
On Character Select, A opens a colour picker first. `select` presses A again for it and waits for the page to change.

**4. An item in the save.**
```
hodsense.py save --char 1             (Soma's loadout by name: Axe, Axe, Tailcoat, Skeleton; owned copies; gold)
hodsense.py save --out before.json    (then do the thing your mod does)
hodsense.py save --diff before.json   (what changed, by item name)
```
Items can be named, given as `kind#index` (`weapon#5`, `soul#23`), or given as a number.

## Writing a kit file

A kit names the game copy to set up, your mod, a test level and the cases. Paths are relative to the kit file. The
runner copies `<games_dir>/game` (or the folder the kit's `"source"` names) to `work/hodsense_copy/game` in the
checkout, made fresh for each launch, and never writes into the install it copies. `"copy"` is only a name for the launch. `games_dir` is `recomps/openhod` beside `tools/` unless `tools/hodsense/hodsense.local.json`
says `"games_dir": "<folder>"`. **On OpenHoD write `"proxy": "none"`:** without it the runner puts the HoD proxy (`dxgi.dll`, for the older
PC build) from `tools/bin/hodproxy` into the copy, unless `"proxy"` names another. The runner sets up a copy of the tools, installs the level and turns on exactly the mods the kit
names. It starts the game, runs each case's steps and
checks, records the results, stops the game by its own process id and removes the copies.

```json
{"kit": "my_enemy", "title": "My enemy takes hits and hurts the player",
 "setup": {"copy": "game_myenemy", "proxy": "none",
           "api_access": {"file": "my_enemy_access.json", "levels": ["read", "control"]},
           "level": {"json": "my_test_level.json", "id": "zzmyenemy", "name": "zz_myenemy"},
           "mods": [{"file": "my-enemy.hodmod", "id": "my-enemy"}],
           "start": {"direct": true, "character_id": 1}},
 "launches": [{"id": "L1", "title": "Soma vs my enemy", "cases": [
   {"id": "E1", "title": "an enemy is listed, alive",
    "steps": [{"wait": "stage", "timeout": 60}, {"read": "frame", "as": "f"}],
    "expect": [{"expr": "any(e['kind'] == 'E' and e['hp'] > 0 for e in f['entities'])", "what": "an enemy listed"}]},
   {"id": "E2", "title": "Soma's attack hits it",
    "steps": [{"hs": "strike nearest --move x"}]},
   {"id": "E3", "title": "its attack hurts Soma",
    "steps": [{"hits": 15, "as": "h"}],
    "expect": [{"expr": "any(e['kind'] == 'hit' and e['who'].startswith('P1') for e in h)", "what": "P1 was hit"}]},
   {"id": "E4", "title": "the mod logged its start",
    "expect": [{"log": "game", "text": "my-enemy ready", "since": "launch"}]}]}]}
```

- **Steps:** `hs "<any command above>"` (must end in PASS), `press BTN`, `pad "U+X:120,_:40"`, `wait COND`,
  `read status|save|ui|frame|scene|drops` (kept under `"as"`; more kinds in `KITS.md`), `hits S`, `watch status`, `sleep S`, `shot NAME`.
- **Checks:** `{"log": "proxy", "text": "words"}` (the words as your mod logs them with `hod.log`; any spacing), or
  `"re"` for a regular expression; `{"expr": "..."}` over what the steps read (helpers: `owned(save, "Axe")`,
  `worn(save, "Axe")`, `equipped(save, char, slot)`, `values(watch, "hp")`, `approx(a, b, tol)`); `{"eyes": "what
  to look at", "shot": NAME}` when a picture is the only proof: that case is recorded as LOOK, never PASS.
- **Results:** PASS, FAIL (with the value that was read), SKIP, LOOK, NEEDS (`"needs": "user"` and a `"note"` for
  a case only a person can do), ERROR (set-up broke; the case never ran).

Every kit should say who made it: `"made_by": [{"model": "...", "date": "...", "what": "written"}]`. Without it
`run --check` prints a warning, not an error.

`hodsense.py run my_enemy.json --plan` prints what it would do and touches nothing; `run --check my_enemy.json`
validates the file. `hodsense.py run my_enemy.json --lock-ok` runs it (`--lock-ok` says you are ready for the
game to be started). The run writes `results.md` and `results.json` into `runs/` beside the
kit. PC-specific paths (another games folder, your own ROMs named in a kit as `"$source:NAME"`) go into
`tools/hodsense/hodsense.local.json`, never into the kit, so kits can be shared. The full format is in
`tools/hodsense/KITS.md`.

## What was checked in the game

Confirmed in one game run (2026-12-06): player and enemy positions, HP and boxes; the enemy's own hurt box; the
player's attack box during a swing (an axe arc); `strike` (an HP drop with the attack box overlapping); `walk` to a
spot, and its stop at a wall too high to jump; the jump height (64.5 px, 4 cells); the room grid, the camera and the
overlay on a real capture; hits, damage, the hit lock, kills and the hit sounds on one timeline; the main menu, Single
Player, Character Select (with its colour picker), the chapter select, gear and status, and the shop entry pages;
the START system menu and "Exit Game" back to the title; the stage clock; `save` by item name; the audio meter.

Kits, `nav`, `act` and `play` have run in the game many times since. PASS results exist for `nav goto`, `warp`,
`break`, `calibrate`, `hop`, `divekick`, `backdash` and `dodge`; `act open`, `use`, `heal`, `cast` and `intercept`;
`pickup`; `ui learn-chat`; and `play`. No PASS is recorded for `nav block` and `act dualcrush`, or for a kit made by
`levelkit.py`.

## Navigation

`nav` moves the player for you, so a test can reach any spot of your level on its own:

- `nav goto --xy X Y` (or `--room N`, or `--enemy SEL --range 40`) plans a route over your level's collision for the
  character in play and drives it: walking, sliding under low ceilings (Down+A), jumping and air-jumping to ledges
  and up through one-way floors, dropping through them, falling off edges and taking warp mirrors (RT). Each landing
  is checked; a miss is planned again. On the way it dodges what would hit (stop, crouch, guard, jump, backdash,
  slide). The last line is `PASS ...` or `FAIL` with the reason (no route, stuck, died, timeout; with `--no-hits` a
  hit too).
- `nav plan --level my_level.json --from X Y --xy X2 Y2` prints the route offline, without the game: a quick way to
  see whether your level can be crossed at all with the stock jump.
- `nav dodge --seconds 15` stands and dodges; `nav block SEL` holds the guard (only Soma with a guardian soul and
  Alucard with a shield can guard).
- `nav calibrate` measures the character's walk, jump, air jump, slide and backdash on a flat floor and keeps them in
  `tools/hodsense/data/nav.json`; until then some values (slide speed and time, backdash time) are estimates.
  `nav model` lists every value and where it comes from.

- Water: routes swim (a jump in water is a stroke, as many as needed, then the air jump once out). `nav calibrate
  --water` on a pool floor measures the swimming values.
- Mirrors: `nav warps` lists them with your editor tags (hidden, automatic, "Enter" door, switched on); `nav warp M0`
  uses one. Routes take them too; an automatic mirror's end always warps, a switched one counts only with
  `--warps-on`.
- Breakable walls: `nav walls` lists them; `nav break W0` swings at one until it breaks, and a route through a closed
  one breaks it on the way (`--no-break` to forbid that).
- `nav backdash --times 3`, `nav hop zombi` (jump over an enemy), `nav divekick [zombi]` (Charlotte and Yoko need
  their dive kick mods and `--dive-mod`).

Give the level file with `--warps my_level.json --walls my_level.json` for the mirrors' tags and walls; without it
they are read from the game's own objects.

## Actions

`act` does the things a player does besides walking. Each action ends with `PASS ...` or `FAIL` and the reason.

| Command | What it does |
| --- | --- |
| `act chests` | every treasure chest: where it is, opened or not (and by whom), the boss chest |
| `act open [C<n>]` | goes to the chest (nearest by default), presses RT, PASS when it opened for you, with what changed in the save (item, gold) |
| `act items` | the equipped consumable (count, what it restores or cures) and the consumables you own |
| `act use [NAME]`, `act heal --hp` (or `--mp`) `--below 50` | uses the equipped consumable (hold LT, press RT): PASS when the count went down, with HP/MP before and after. Only the equipped one can be used in a stage; a potion at full HP is refused, because the game would use nothing |
| `act goto --xy X Y --heal-below 40` | `nav goto` that drinks the equipped consumable when HP falls below 40 % |
| `act attacks` | each equipped weapon, sub-weapon, soul, spell or glyph with its button and MP cost, whether your MP covers it, your MP and max MP, and whether a Dual Crush is possible now (or why not) |
| `act cast NAME` (or `--slot N`) `[--at E3] [--charge]` | fires it with the character's own button (B with a direction, X, Y, RB held): PASS when the MP cost was taken (or the swing showed) |
| `act dualcrush [--check]` | needs a second player: `--check` lists each condition (partner within 24 x 8 px, both players' MP, the crush's cost); without it, walks next to the partner and presses the prompt button |
| `act strike E3 --predict`, `act intercept E3` | aims at where the enemy will be: walkers, patrols, jumpers and floating enemies are tracked; `intercept` may also jump or dive kick. `act predict E3` scores the predictions |

Not yet settled: which stick direction picks which B slot (Up, Down or sideways), the Dual Crush button (RT is
assumed), and the time from the attack press to its hit box (0.12 s is assumed until a hit teaches the real one).

## A starting kit from your level (new, not yet checked in the game)

`levelkit.py` turns a level exported from the Level Editor into a kit file, so you do not write the walking by hand:

```
py -3.12 -I tools/hodsense/levelkit.py "my level.json" [-o my_level.kit.json] [--char 0] [--difficulty normal]
         [--mod my-mod.hodmod:my-mod] [--only enemies,items,chests,doors,warps] [--max 60] [--no-strike]
py -3.12 -I tools/hodsense/hodsense.py run --check my_level.kit.json
py -3.12 -I tools/hodsense/hodsense.py run my_level.kit.json --plan
```

The kit sets up a test copy of the game with your level installed, starts the character you name, and has one case
for the level loading (`R0`) and one per placed object, in a walking order (nearest next from the start): an enemy
(walk up with `nav goto --enemy`, then `strike`), a `setItem` pickup (`pickup`), a treasure chest (`act open`),
a door (`bossDoor`, `shutterV`, `shutterH`: walk to it) and a warp mirror (`nav warp`). Spawners and the boss room
are named in the first case's note and not walked to. A case after a failed one starts where the failed one
stopped, so read the first FAIL first. Treat the kit as a start: add your own `expect` checks (what your mod
should do) and cases, and run `nav plan` to see whether the stock jump can cross your level at all.
The kit installs your level by its path relative to the kit; its `nav` steps (which run from the checkout root) name the level by a checkout-relative path, or an absolute one when the level is outside the checkout (edit those before sharing the kit). Warp cases come from the normal-difficulty list only. `levelkit.py --selftest` checks the generator offline.

## Autoplay: a stage played by itself

`play` plays the stage from where your character stands until a goal is met, with no input from you:

```
py -3.12 -I tools/hodsense/hodsense.py play --stage                  what it knows: rooms, links, the boss area and why
py -3.12 -I tools/hodsense/hodsense.py play --until clear --minutes 25 --deaths 3 --report play.json
```

`--until` is `clear` (the stage's result screen), `boss` (in the boss area), `boss_dead`, `explored` (every room it
can reach), `room:N` or `time` (plays for `--minutes`, then PASS). In a kit: `{"hs": "play --until clear --minutes 25 --deaths 3"}`. Exit 0 = PASS, 1 = FAIL
(the stage ended another way), 2 = gave up inside its limits; the report says why, which rooms it reached, the
deaths, kills, heals and each boss fight.

It works on any stage, yours included. The rooms come from the game's collision grid, the boss area from the
game itself (the boss enemy, the stage's map marker, boss doors) or, for a test level, its Boss room setting
(`--level-json my_level.json`). It goes room by room toward the boss area (or explores the nearest room it has not
seen), kills enemies that are in its way and quick to kill, passes the others, dodges shots, uses the equipped
consumable below `--heal-below` (40 %), carries on after a death, and gives up on a room link it gets stuck on.
Against a boss it records where the boss's attacks land and picks the side and distance that were safest. It does not
walk through an attack that is on screen to reach a spot. When one more hit would kill it and it has no healing left,
it strikes only from places where it never saw an attack land. In single player a death ends the stage, so a strong
boss can end a run before anything is learned. In a test level, place a copy of the boss with a low Attack (a custom
enemy based on it, for example Astarte with attack 1). The copy keeps the boss's moves. Whether what it learns from the
copy carries over to the real boss is not checked yet: learning is kept per name the game shows for the enemy. When
the stage timer runs short it stops exploring and takes the fastest way. What it learns (enemy damage, travel times,
blocked links, boss attack maps) is kept in `tools/hodsense/data/stages.json`, so later runs are better.
It rides moving floors and lifts, and tries the switches it can reach when nothing else is left. `play --sim` runs the
same agent in a built-in simulator.

## Known gaps

- **Chat wheel** (BACK in a stage): `ui` reports `type chat` while the wheel is open, and B closes it. The word it
  reads is in the shipped `tools/hodsense/data/menus.json`; if your build's differs, run `hodsense.py ui learn-chat` in a
  stage once.
- **Other menu pages:** `goto` knows only the pages whose way is in `menus.json`. On a page whose cursor shows
  `unknown`, `hodsense.py ui learn` finds the cursor and `ui explore` also learns the pages below it. The co-op lobby
  has its own command (`lobby create`, `quick`, `chars`, `ready`, `start`).
- The chapter select's cursor goes back to row 0 after leaving a stage: pick the chapter again each time.
- Two machines: `multi` compares several game instances on one PC only; the other PC needs its own copy of the tool.
- Reads only, with these exceptions: `api NAME` with a call that changes something (`player.equip`, `save.give`); the kit steps `end_stage`, `boss_hp`, `remove_enemy` and `poison_kill` (each
  changes only its one checked target), and on OpenHoD `player_hp`; the kit setting `"keep_alive"` (heals your player); `lobby char` (writes the lobby character bytes, its purpose); and
  `lobby create` / `lobby quick` with `--difficulty hard`, which set the save's "chapter 6 cleared on Normal" byte
  (`0x82937C66`, what unlocks Hard) only when it reads 0. `lobby quick` puts it back when it returns; `lobby create`
  puts it back on any failure, and on success `lobby start --difficulty hard` puts it back to 0 once the stage is up.
  An unlock you earned (byte already 1) is never changed. If you leave a Hard team lobby without `lobby start
  --difficulty hard`, the byte stays 1 and the game may save it: close the game without saving. A box the game checks without registering it is not seen
  (`census` shows what is registered).
