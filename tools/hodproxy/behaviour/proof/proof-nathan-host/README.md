# proof-nathan-host: Nathan on the Simon character host (H6)

**Status (2026-11-30, H6 proper):** step 1 is in `nathan.hodmod` (v6, the `--nathan-host` build: switched off in the
shipped mod, which stays v5, until the release that ships the behaviour engine; `make_hodmods.NATHAN_HOST_IN_MOD`)
as a second character, "Nathan Graves (host)",
beside the compiled Nathan: whip (native) + Tackle (script state, `command` table, named motion "tackle" = free id 193)
+ base voice. `offline\engine.cmd` loads the folder the Mod Loader writes into the real behaviour engine (28 checks);
`offline\run.cmd` is the older mock smoke (45). Owed: the game check (the coordinator's notes file
`h6_nathan_host_checks_2026-11-30.md`). The DSS (steps 2-8, `DSS_PLAN.md`) is not written yet; the host seat can
equip cards since G8 (55e7afa, Mod Loader side; runner 5 passed host cards 1-2).

By Dana (danacrysalis), ported with permission: her CVHDmods Nathan, re-created in Lua from the compiled port
(`tools/nathanmodule/src/`, `tools/hodproxy/nathan.h`). Design: `docs/research/CHARACTER_HOST_DESIGN.md` §12 H6.
This folder is H6's own; the rest of `tools/hodproxy` belongs to the HoD proxy session.

## Files

| File | What |
|---|---|
| `main.lua` | the Tackle state, the base voice edges, the Simon voice mute |
| `settings.json` | Dana's Tackle numbers (`nathan_dss_balance.json` "tackle", the CotM animation's 4/65 ticks) and his voice cue ids |
| `motions.json` | `tackle` -> body slot 26; the held spins 191/192 -> 28/29 (Simon's table has none) |
| `commands.json` | the `martial_query` answer: command 0 -> Martial Art 11, type 10 (Q2's proposed form) |
| `behaviour.txt` | as the loader writes it, with `character nathan 13 simon` (seat 13: beside the compiled Nathan on 12) |
| `smoke/` | the smallest H5 check for the game-test runner: one state ("push"), a log line per handler (header of its `main.lua`) |
| `offline/` | `run.cmd` builds a host from `tools/hodproxy/behaviour/lua` into `%TEMP%` and runs `test.lua` (a mock of the calls); `engine.cmd` writes the mod as the Mod Loader does (`write_mod.py`: `make_hodmods.nathan_host_behaviour` through `behaviourmod.write_mods`, seat 13) and loads it with the engine's own `load_mods` in `engine_test.cpp` (motions, commands, native_off, the Tackle frame by frame, the record's display, the voice) |

In `nathan.hodmod` (`tools/make_hodmods.py`: `nathan_host_behaviour`, `nathan_host_package`,
`nathan_host_overlays`): the host entry `{"character": <"character/nathan-host">, "host": "simon", "scripts":
["nathan"], "motions": "motions", "commands": "commands", "states": ["tackle"], "native_off": ["weapon_y"]}` (no
voice_bank: his cues are in the seat's own bank); the package "nathan-host" (seat_names): a def-clone from host simon
at seat 13 naming his own weapon row 0x95 ("Hunter Whip", Simon's whip row with the seat's bit and Simon's whip
sprites), his menu art for the seat, and the compiled package's body sprite and voice banks taken from the same runs
(`"take"`, modpackage) at `chost<seat>/p_body.opd`, `VX_CH<seat>`, `VXJ_CH<seat>`; overlays: Simon's armour and
sub-weapon rows also get the seat's bit (chained after the compiled Nathan's own bits on the same tables).

## Decisions (Opus, 2026-11-30; the user away)

- **H6-1 The whip stays native** (states 23-25, Simon's boxes, whip ATK, PAAT online), not a script state: design §3.2
  allows the template's swing, and it is what the compiled port does (Dana's whip is Simon's swing with Nathan's art;
  her hooks only add DSS effects to it). A script whip would re-make hit boxes, damage and online sync for nothing.
  The DSS's whip effects use `attack`/`attack_rule`/`weapon_clip`/`motion_map` (DSS_PLAN.md).
- **H6-2 The Tackle is the first script state** (slot 37): Simon's command handler always asks for state 37, and
  slots go in the manifest's `states` order. Its MP is the row's (15), paid by the module's command starter before
  the enter: the script never pays (Dana's double cost, fixed in the compiled port, stays fixed).
- **H6-3 One attack area per dash frame** (life 2/60 s, one `key`, repeat window 1 s): the built `hod.strike` has no
  `follow`; re-made each frame where he is, it hits each enemy once per Tackle, as Dana's single following collider.
- **H6-4 `native_off: ["weapon_y"]`**: his Y is Card Swap (the compiled port masks Y); the subweapon throw stays.
- **H6-5 Seat 13** for the side-by-side test with the compiled Nathan (12); the loader assigns the seat per start.

## H6 proper (Opus, 2026-11-30; the user away)

- **H6-6 The pose is the state's motion:** `hod.state{motion = "tackle"}` makes the enter thunk write id 193 before
  `enter`, on every copy (H5-16), so the script no longer calls `play_motion` there; the record carries it to copies.
- **H6-7 No ground test in the script:** TryHurt and the no-floor check run before the Tackle's update (Q1 built), so a
  ledge or a hit is the engine's and the update is skipped; the script's own `grounded` test went.
- **H6-8 A second character, not a swap:** the compiled Nathan stays (pinned 12) until the user drops it; the host one
  has its own UUID and package and prefers seat 13. One mod, two characters, two packages.
- **H6-9 The body sprite and voice banks are taken, never made twice:** a package-kind make entry may `"take"` one
  output of a run (modpackage), so the host package puts the compiled package's `p_nathan.opd` and `VX_NATHN` /
  `VXJ_NATHN` banks at the host's placeholders and `seat_names` moves them to the seat's names; the run happens once.
  Since 315c991 the sprite's pages and palette (`c_nath.col`, the 82 pages) go with it: a folder "take" puts them
  in `chost/`, and `seat_names` / reseat move every file of a placeholder's folder to `chost<seat>/` (an .opd names
  its pages without a folder, so they must sit beside the body). The held rules (whip_spin / whip_spin_crouch,
  spec v0.29) are built and the Mod Loader passes the host entry key `held`.
- **H6-10 His whip on the host is Simon's row:** the §12g pattern (the template's starting weapon with the seat's bit),
  index 0x95, named Hunter Whip; its sprite slot is Simon's whip art (a row recipe that copies another row's sprite
  slot is §12g's open item). His DSS whip clips come with the DSS.
- **Not on the host yet:** Card Swap as a start item (waits for G2 `hod.equip`), the DSS. (His name: G9, 8d22968;
  Mercury + Salamander and equippable cards: G8, 55e7afa.)

## Spec questions (sent to the HoD proxy session; recommendations in brackets)

- **Q1 (major) TryHurt in script states.** Every Simon state update first calls TryHurt (rva 0x1C760: knockback 26-30,
  death 31) and the no-floor check (rva 0x1C8B0: fall 15); state 37's own update does (0x117A8: on either, zero
  body+336..348, then state vt[4]). `state_replace` replaces the update outright, so a hit in a script state would
  neither knock back nor kill. [The engine's update calls a new template list `interrupts` (both, fingerprinted)
  before the script's `update`, and on a hit ends the state the native way, skipping the handler. A state may drop
  only the floor check (`air = true`, later air moves), never TryHurt.]
- **Q2 Where the `command` table lives.** [The host entry's `"commands": {"martial_query": [{"command", "art", "type"}]}`,
  `art` a number or an item reference, written into `characters.json` by the loader; type 9 or 10; an unlisted command
  gets the native answer. Needs a Mod Loader change in `behaviourmod.parse_characters`.]
- **Q3 The attack value.** The Tackle's power is the game's melee attack value (824519C8, owner + the whip's slot) x 1.75.
  [`p.atk`, a game-call field like `int`.]
- **Q4 Walk speed.** [`hod.get(p, "walk_base")` readable on hosts, and a read-only derived `walk_vx` with the native
  formula ((body+392 + body+388) x 0.01 + 1) x body+316 (boots). Dana's Tackle reads body+0x18C (396) for boots:
  C5 should check which.]
- **Q5 Velocity writes.** [`hod.set(h, field, v)` (WASM `set_num`); on a host `velocity.x` is body+336 and each write
  also zeroes body+344 (the x acceleration), as Dana's TackleVelocity and Simon's state 37 enter do.]
- **Q6 Leaving a script state.** [`hod.set_state` takes the template's native ids (1 idle, 15 fall at least); leaving a
  slot the engine does what state 37's exit does: vt[4] (attack fields +608=6, +612=3, +604=6), zero body+336..348.]
- **Q7 Named motions need motion ids.** `play_motion(p, "tackle")` must request a motion id in the 268-entry table.
  [A template list `free_motions` (193 first: Simon's table has 255 at 191-193, Dana used 193); names take them in
  `motions` order; an entry with `action` remaps that native motion instead (this folder's `motions.json`). The engine
  writes ctrl+584 as the module's own motion request does (Dana also set player bytes +7/+8).]
- **Q8 Handler arguments.** [`enter(p, from)`, `update(p, dt)`, `exit(p, to)`, `display(p, args)`; WASM the same order.]
- **Q9 The Tackle item.** Dana grants the Tackle (save byte 0x3E8 + 0x8B8 |= 3, then 82459868 into the actor's lists)
  so the Martial Arts page lists it. [The def-clone's start items for the first copy, and `hod.modify_item{kind =
  "martial"}` for the actor lists; R-check whether the command matcher needs it owned.]
- **Q10 Swing start (for the DSS).** Dana hooks Simon's swing start (rva 0x1BEF8 on Simon) to pay a swing's MP and spawn
  Diana's shot. The proof detects a whip motion change in `after_update` (one frame late). [A `swing` event from a
  `state`-kind notify on that function, or `attack_rule`'s swing count.]
- Minor: `states[0]` -> slot 37 confirmed by the engine, and a `hod.state` order that differs from the manifest's
  refused at load; `mute_native_voice` = the per-seat `voice_cue` answer "silent".
