# proof-wasm-parity: the in-game check of the Lua/WASM parity work

The user asked that every engine call be available in both Lua and WebAssembly (2026-12-03). The engine work is in
parity stages 1-5 (`BEHAVIOUR_API_SPEC.md`, "Lua/WASM parity"); these three small WebAssembly mods let the game-test runner
see each new import and event run in the real game. They only log `wasm-parity: ...` / `wasm-host: ...` / `wasm-enemy: ...` lines to
`hodproxy.log`. The answers they give are neutral (the same value back), so play is unchanged apart from wasm-host's
small push (below).

| Folder | Mod id | What it checks |
| --- | --- | --- |
| `wasm-parity/` | `wasm-parity` | any character: frame, spawn / death / hit with `kind`, the answered events hurt / attack / mp_gain / mastery through `answer`, input, draw_body, `net_on` registration, the debug view (`collision_boxes`, `cells`, `cell_mask`, `ceiling_push`, `key`) |
| `wasm-host/` | `wasm-host` | a WASM host character on seat 13 (Simon's template, as `proof-nathan-host/smoke`): character_spawn, `character`, `grounded`, `get_num` of a host field, `native_off`, `motion_map`, `mute_native_voice`, `set` velocity.x, state_enter / state_exit / land |
| `wasm-enemy/` | `zz-wasm-enemy` | a WASM mod's own enemy and shot (stage 3): `think` (with `decl_id`, `kind`, `get_num`), `enemy_move`, `enemy_shot`, `dying`, and the shot's `shot_think` with `shot_owner` and `shot_end`. It needs cloned modules, so it ships as a test .hodmod: `tools/make_test_wasm_enemy_mod.py` |

`build.cmd` builds the three `main.wasm` files (they are committed). Offline, `tools/hodproxy/tests/harness` loads them on the
mocks: `test_bh_events` (`test_wasm_parity_proof`), `test_bh_char` (`test_wasm_host_proof`) and `test_bh_game`
(`test_wasm_enemy_proof`, with the behaviour.txt the Mod Loader writes for zz-wasm-enemy).

## Game run (runner)

A dev proxy with parity stage 5 (the coordinator's queue names the DLL and its md5). Copy the wasm-parity and wasm-host folders into the game
copy's behaviour folder as for the other proof mods, start with `HOD_BEHAVIOUR=wasm-parity` (any character), and then
`HOD_BEHAVIOUR=wasm-host` playing Simon (seat 13). Use `play_chapter.py --proxy <dll>` so the fast start doesn't put
tools\bin's proxy back. Play about a minute: walk, attack an enemy, take a hit, pick up a heart, and hold F9 for a moment.

Lines to look for (each piece logs its first few):

- `wasm-parity: loaded, handlers registered=1`, then `frame handlers run`.
- `spawn kind=1` (the player), `spawn kind=2` (an enemy), `spawn kind=4` (a shot), `hit attacker_kind=.. target_kind=..
  hp_lost=..`, `death kind=2` when an enemy dies.
- `hurt target_kind=1 ... answer=1` when the player is hit (and `target_kind=2` lines for enemies; the first 3 of each kind) (the damage unchanged), `attack player_kind=1 hit=.. answer=1`
  when attacking, `mp_gain amount=.. source=.. answer=1` (hearts), `mastery ...` (only on a mastery award).
- `input pressed=..` on button presses, `draw_body frame=..` once.
- `collision_boxes n=..` at frames 600, 601 and 1800. A call arms the capture for 500 ms (`bh_colview.h` `kArmMs`,
  as Lua's call), and it returns the last complete frame captured while armed. So 600 says `n=0` (the first call
  arms it), 601 lists boxes (`first kind=1..3 owner=0..2`; n is at most 64, the script's max), and 1800, 20 s after the last call, finds the capture
  off again and says `n=0` too: it only re-arms it. The pass is 601 with boxes. Runner 26 saw 0 / 64 / 0
  (2026-12-03), which is this. Then `cells around player n=.. w=.. h=.. mask_below=.. ceiling_push=num|nil`.
- `key F9 held` while F9 is held with the game in front.
- wasm-host: `loaded, handlers registered=1`, `spawn character=whost local=1 grounded=1 walk_x100=100`, `native_off
  weapon_y 1 -> 1 motion_map clear -> 1 mute_native_voice 0 -> 1`, two seconds later `native_off weapon_y 0 -> 1`,
  `state_enter ..` / `state_exit ..` / `land` as Simon moves and lands, and every 4 s while standing `set velocity.x 120
  -> 1 read back=120` (a small push right).

No `turned off` line for either mod, and no trap lines (`wasm trap` / `hod.answer` / `hod.on`).

## wasm-enemy (runner): a WASM enemy and its shot

`tools/make_test_wasm_enemy_mod.py` writes `work/test_mods/zz_wasm_enemy.hodmod` (as `make_test_shot_mod.py`'s shot
pool check): a Bat clone `DLL_ZzWsm` (slot 0x86C00000, 10 HP; its recipe's `"art": "template"` copies the Bat's
three sheets from your DLC 04 into the kit, so it is drawn and can be hit) declared as enemy `wbat`, think
**instead** (the script alone moves it), and a RegionHuman shot clone `dllshotZzWasm` (slot 0x86D00000, shot id
0x4052 = 16466) declared as shot `wball`, legion_body, think **beside** (the template still flies it). Add it to a
fresh kit's Mod Loader like the shot pool mod, **turn it on**, and place one `DLL_ZzWsm` in a test level (the Level
Editor's mod enemies) in an open room (any character).

Unlike the shot pool mod, this one has a behaviour block, so the game must start the way the Mod Loader starts it:
the Loader's Start or the Level Editor's Play (which passes the Loader's start, `--start-env`). That start writes
`behaviour\zz-wasm-enemy\behaviour.txt` and `main.wasm` into the feature data and sets `HOD_BEHAVIOUR=zz-wasm-enemy`;
`play_chapter.py --proxy <dll>` on its own sets neither, and swapping the DLL afterwards doesn't help. Put the dev proxy
(parity stage 5 or later) in the kit's own `tools\bin\hodproxy\dxgi.dll` (the kit's copy, never the checkout's)
before the start, as for the earlier behaviour checks; with a proxy without the behaviour engine the Loader refuses
the start. No `wasm-enemy: loaded` line at all means the
start didn't carry `HOD_BEHAVIOUR=zz-wasm-enemy` (check the proxy log's behaviour line).

The enemy holds itself: it sways 40 px/s left and right (turning every 1.5 s, never more than 60 px from where it
appeared) and is pulled back to that height, so it stays where the level put it. Every 3 s it fires one `wball`
(Legion's body request; it can hurt), and each shot ends after 4 s. Stand near it for about 10 s, then kill it.

Lines to look for:

- `wasm-enemy: loaded, handlers registered=1`.
- `think decl_id=wbat kind=2 x=.. y=.. hp=10`, then `enemy_move 40,0 -> 1` (or `-40`; the second number is the pull
  back to its height).
- after 3 s, `enemy_shot id=16466 -> 1 fired=1 refused=0` (then `fired=2`, ...). `-> 0` with `refused=..` means the
  proxy didn't take the request: note it.
- `shot_think decl_id=wball kind=4 owner_kind=2 owned=1` for the first shots (the owner is the bat).
- 4 s after a shot appears, `shot_end after 4 s -> 1 ended=1` (unless the template ended it first).
- when it is killed, `dying decl_id=wbat kind=2 answer=-1 (the template's own death)`, and the Bat's own death plays.

No `turned off` line for zz-wasm-enemy, no trap lines (`wasm trap`), no crash. Watching it: the bat stays within about
60 px of where it appeared (it doesn't chase), drawn as the Bat, and the player's hits lower its HP. The shots are not
drawn (the shot clone has no art: Legion's sheet is not in the kit package, its `DLL_region` lookup fails in the game
log and that is expected): judge them by the log lines.

Run 1 (runner 26, 2026-12-03, before the art fix): every line up to the kill passed, but the bat was invisible and
could not be hurt (its clone looked for `data\enemy\DLL_FCbat\p_FCbat.opd` in the level's package), so `dying` was
not reached. Rerun with a mod built after that fix (the kit then has `DLL_ZzWsm/sprites/DLL_ZzWsm/p_FCbat.opd`).

Not covered here (owed, offline-tested only): net delivery (needs two machines); `character_off`, which the
engine never emits (`subweapon_cost` is built since v0.35; its game check is in the spec).
