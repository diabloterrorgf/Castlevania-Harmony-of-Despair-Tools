# Dana's requests: history

## Moved from START_HERE 2026-12-05

The full text of this start-here file as it stood on HEAD before the 2026-12-05 trim, unchanged.

# Dana's requests (2026-12-01): start here

**2026-12-02: Dana's five mods no longer ship** (the user: fixes go to Dana as pull requests). Built into
`tools/dana_mods/` (never packaged); players add Dana's release; `hodlib/shippedmods.py` `FORMER` gives those files
the last shipped version's powers, never more (reference 11.2; `modloader/test_former_dana_mods.py`).

Status, 2026-12-02: **0.6.1-SUPERALPHA (hotfix: A + B + modding docs and examples/wasm in the package) is being built from release/0.6.1-superalpha.** Dana (Discord danacrysalis) sent two notes after testing HoD Tools 0.6.0-SUPERALPHA. The originals
are in `side-session-notes\local_b0e9c068-7024-4ac9-8554-6566ed8f764f\dana_2026-12-01\`:
`HoD_loader_issue_dllShanoa.md` (one bug) and `HoD_mod_updates_for_tools_dev.md` (updates and requests). Two items are
already being worked on (see "Running"); the rest are open, most important first. Coordinator: coordinator 9
(local_28304885-065c-4688-a7fe-cfb75c2d0232).

## Running (don't start these again)

| Item | Session | What it does |
|---|---|---|
| A. **Bug:** `host-module-func` can't find dllShanoa functions ("function 83251310 not found in its library"), which blocks Shanoa's weapon glyphs | **DONE 2026-12-02, 5ec8b1b** (not in 0.6.0: next release). Cause: function bounds came only from `.pdata`, and leaf functions (about a third, including two of Shanoa's) have none; new `Exe.func_bounds`. All 12 modules checked; `test_module_func_map.py`. Answers in `dana_2026-12-01\answers_for_dana.md`: `cast` fires for weapons (but a mod's weapon row is pre-claimed `refuse`: claim it or list it native); **`attack` ignores `cancel`**; `p.x`/`p.y` are the body centre; sub-weapons go through cast/hurt, not attack. Not sent to Dana yet | Fixed the lookup. `MODULES["dllshanoa.dll"]` is already right (code 0x83250000), so the bug is in `Exe.host_func` / `resolve_host`. Check every player module, add a test, fix three doc gaps Dana hit, and answer Dana's API questions in `dana_2026-12-01\answers_for_dana.md` |
| B. **Add takes a newer version of a built-in mod** (same uuid and id, higher version), so Dana's Glyphs v8, Nathan v8 and Familiars v9 can reach players without a tools release | **DONE 2026-12-02: cc9f4da + 05535b5 (review fixes) + 1ae5747 (GitHub-package fix)**, cherry-picked for 0.6.1. Reviews: 3 rounds (round 3 MAJOR fixed, not re-reviewed). Open: the editor, Enemy Maker, items and music readers still use the shipped file, not the update (§11.1); mod lists don't carry updates; not game-tested; Dana's v8 files not tried | `tools/hodlib/shippedmods.py` + shipped.json identity; update kept in the added-mods store; tools update takes over; remove update in the UI. No compiled code may come back through an update |
| C. **Glyphs weapon gate** (Dana's note `HoD_glyphs_weapon_gate_request.md`, 2026-12-02 in Downloads) | **Built 2026-12-02 (main session):** glyphs **v9** ships `shanoa-weapon-glyphs` (5 writes 0x8A -> 0xA3 in dllShanoa, checked in the generated code: 137-138's glyph-shot path, no table indexed by weapon) + `needs:code-patch`; Dana's v8 update is superseded by v9, so Dana's full set must be **v10+**. Not game-tested | `make_hodmods.py` `SHANOA_GATE_WRITES`, `shanoa_gate_group()` |
| D. **Nathan host Card Swap** (`HoD_nathan_card_swap_request.md`) | **DONE 2026-12-02, commit "Nathan v9: Card Swap in the host Nathan's Y slot"** (not game-tested). nathan **version 9** (Dana's v8 goes on top as 10+). New generic host-table key `"utility"` (`recipes._host_table_row`, `equipment.package_make(utility=)`); row 0x96 = compiled utility row but the seat's mask; def `equip_1` 0xC9, mask stays 0x7FFC; `charsave.grant_hook` grants it once at Start. `dss.lua`'s "Y is not an item" comment left for Dana's v8. Tests `test_utility_rows.py`, `test_charsave_grant.py`; Sonnet review 2 clean rounds | weapon row 0x96 (item 0xC9) on the host table, def `equip_1`, one-time save grant, nathan version above Dana's v8 |
| F. **Rusty's art and sounds from the player's PC-98 disk** (request 9, its second bullet) | **Built 2026-12-02** (not game-tested; Dana's extractor was not available, so the formats were reversed from the user's two disks). `pc98-hdi` source (`dumps.Pc98Hdi`: HDI/NHD, PC-98 partition table, FAT12/16), releases told by sha256 with a per-release `folder` (Japanese `RUSTY\`, English patch at the root; same art/sound bytes); `rom-sprite` source `pc98-tbl`, `rom-sound` sources `pc98-voice` / `pc98-pps`, capability `pc98-convert`; formats in `docs/research/PC98_RUSTY_FORMATS.md`; tests `test_pc98.py`. Open: the game's per-frame draw offsets (in JO.EXE) are not read, frames use a bottom-centre origin + `move` ops | `hodlib/pc98.py`, `romart._Pc98Sheet`, `romsound._pc98_clip`, `resources.in_folder` |
| G. **Proxy parts of requests 2 and 7** | **Built 2026-12-02 (proxy writer, Opus; not game-tested):** `attack` `cancel` (7a), `hurt` arg `by` for native sub-weapons (7a, Pluto + Unicorn), `hod.camera()` (7b). **7c (online whip spin) built 2026-12-02** (request 7c session, Opus; generic, every host with `held` rules; no script change): the held record (kind 11 / sub 1, r9 0), keep-alive 0.5 s, 1 s fail-safe; owed: boot check + D7-4 on two machines online (local co-op has one local player, so no remote copy). Request 2: every 823E0410 caller is already hooked; needs a game capture (spec part E, check D7-5). Dana's PR blocked: her Lua v8 is not in her public repo; snippets in `side-session-notes\local_8ab32b44-...\dana_requests_2_7_proxy_2026-12-02.md` | Spec "Dana's requests 2 and 7" |
| E. **Script-made solid terrain** (open request 1, Cubus; Dana's `CUBUS_TECHNICAL.md` in Downloads) | **Built 2026-12-02, commit "Behaviour: script-made solid cells"** (not game-tested: boot check and the proof's standing test need the user's OK). `hod.solid_box(owner, x0, y0, x1, y1, ticks)`, `hod.solid_clear(owner [, box])`, `hod.cell(x, y)`, Lua + WASM (`bh_solid.h`); route 9.2, the game's overlay layer at stage +24 (always allocated with the map, `823C1DB8`), so Extended collision's ports see it too; route 9.1 (hook on 823C31D8, checked to catch all 169 direct calls) is the fallback. Only empty cells; freed on time / owner gone / mod off / stage start+end / unload; 64 per mod. No new probe call: `hod.floor_push` sees the cells. Spec "Solid cells", reference §10.3, proof `proof-solid-cells`. Dana's Glyphs update brings Cubus (item uuid reserved) | Generic calls for Dana's scripted Cubus |
| H. **Jump, dive kick and backdash from equip / de-equip scripts** (2026-12-03, passed on by the user; speed and a slide already worked) | **Answered 2026-12-03, not sent:** `side-session-notes\local_a372b2e4-...\equip_move_scripts_answer_2026-12-03.md`. Jump height: `stat = "jump"` (exists). **New stats `"air_jumps"`, `"backdash"`, `"kick"`**, then (the user: "i want this solved") **`"can_kick"`** (Charlotte, Yoko or anyone, per player; kick frames stay Mod Loader data: `charlotte-jump-kick`, and the new `yoko-dive-kick`) and **`"air_backdash"`** (built, not game-tested; spec "Equipment moves" and "Equipment moves 2"). The answer also warns that an `equip`-made modifier is dropped at the stage clear and no `equip` event comes for an item already worn, so it shows an `after_update` sync pattern | `hod.modifier` stats 11-15; owed EM1-EM15 |

## Open requests

1. **Script-made solid terrain (Glyphs' Cubus).** Built differently (the overlay layer, nothing synced): see row E above. The original request text: a behaviour call such as
   `hod.solid_box(owner, x0, y0, x1, y1, life)`, answered by the hub's handler for the tile lookup 823C31D8 (answer 0x03
   where a block is). Dana's test build hooked 823C31D8 directly (`SHANOA_GLYPHS_PORT.md` §8.1, in Dana's modding
   folder). Cubus's item uuid is reserved: `6ac77b74-279c-4c9d-96bc-002f8482296b`. Size: a generic proxy hook in the
   behaviour engine, Lua and WASM. Watch the collision lock and online sync (the box must exist on every machine).
   Owner: a proxy writer (Opus).
2. **Defensive Gear page's card slot.** The equipped card shows on the Offensive Gear page, but its slot is empty in
   the Defensive Gear page's right column (Nathan's and Alucard's). That page draws the slot through a call
   `menu_icons` doesn't hook. Size: proxy (generic `menu_icons` hook). Owner: a proxy writer (Opus); needs a game
   check.
3. **Nathan's hitboxes measured from the art.** The whip boxes (and Mercury's elemental whips) are one bounding box of
   the whip pixels, so a diagonal whip (Mercury + Manticore) misses most of its stroke. Dana asks for per-frame boxes in
   16-24 px bands along the stroke, made by the CotM art builder (`resrecipes` `cotm-nathan-art`). Mars hits already
   use `DRAW.mars_hit_box` in Dana's v8. Size: art builder + dss.lua.
4. **`chest-items` gets a `remove` parameter.** Dana wants Lapiste (weapon 133) and Pneuma (134) out of the Ch5 and
   Ch6 gold chests. The recipe can only add. Size: small. **DONE 2026-12-02** (requests-4-6 session): `remove`
   `[category, index]` list, `add` optional; stacks in any order (2 clean Sonnet rounds). Dana's mod writes
   `"remove": [[3, 133], [3, 134]]` in its gold-chest recipes. Not game-tested.
5. **Weapon index range for Shanoa's weapon glyphs.** Shanoa's module gate opens weapons 139-163. If the loader gives
   Arcus, Ascia or Scutum an index above 163, the gate fails silently. Dana asks for a way to pin them, or the assigned
   index as a write value. Size: small (item_slots). **DONE 2026-12-02**: `item_slots` `"max_index": 163` (numbered
   first, never above it, moved down from an older higher entry with a note; nothing free: the mod can't be on). 2
   clean Sonnet rounds, `test_max_index`. Not game-tested.
6. **Tooling for modders:**
   - Ship `pack_hodmod.py`, or add a CLI such as `hodtools check <file.hodmod>` / `hodtools build-hashes <file>` that
     runs `build_patch`, the checks and the recipes, so modders get real result hashes. Dana's 20 new overlays carry
     zero hashes and list as "potential". The 0.6.0 package has no `examples` folder: `examples/wasm` goes to GitHub
     only.
   - Ship the specs the docs cite: `BEHAVIOUR_API_SPEC.md`, `ROM_ART_RECIPES.md`, `CHARACTER_HOST_DESIGN.md`,
     `ITEM_SLOTS_SPEC.md`, `CHEST_POOLS.md`.
   - A Lua 5.4 syntax check at Add (`luac -p` equivalent): `dss.lua`'s main chunk is at Lua's 200-local limit, so one
     more top-level `local` breaks loading.
   - A list of `hod.draw` options (rotation exists but isn't documented) and of `hod.set` / `hod.get` fields. Item A
     may already add this to the docs: check its answers file first.
   - **DONE 2026-12-02** (except as noted): `hodtools check` / `hodtools build-hashes` (`hodlib/modcheck.py`, ref §11.0;
     resource recipes need the mod's files taken in the Mod Loader); Lua check at Add with the engine's own Lua 5.4.9
     (`tools/bin/luacheck/hodluac.exe` from `tools/luacheck/build.cmd`, run by `build_exe.py`, required by
     `make_package.py`; ref §11 item 6). Specs: already ship since 0.6.1. `hod.draw` options (`angle` is the rotation)
     and `hod.get`/`hod.set` fields: already in ref §10.3 (item A). `pack_hodmod.py` not shipped (the CLI replaces it).
7. **Nathan (host Lua) items Dana couldn't fix alone:**
   - **Online whip spin:** a remote copy has no buttons, so Simon's attack state ends its held spin. It needs the
     owner's held attack synced, or a call that keeps a copy's state, plus a two-player test. **Built 2026-12-02**
     (the proxy's held record, spec "Dana's requests 2 and 7" D; not game-tested: D7-4 needs two machines online).
   - **Summon area:** every summon hits a fixed 320 x 180 box. Dana prefers the camera bounds if a script can read
     them, otherwise at least 640 x 360.
   - **Pluto + Unicorn:** his own hits return `{cancel = true}` from `attack`, but item A found **`attack` ignores
     `cancel`**, and native sub-weapons go through cast/hurt, not attack. So this needs `cancel` support in the
     engine's attack answer (proxy), or another way.
   - **Charm (Astarte) crash:** no log yet; Dana will send one. Main suspect: status poses with Nathan's body-frame
     overrides.
8. **Chapter 6: Refectio / Arma Custos cast without art** sometimes (the heal and buff still work). In the compiled
   feature it was the art load failing when the stage filled the sprite pool. It may still apply to `hod.sprite` loads.
   A log is needed.
   **Checked 2026-12-02 (static RE, `OBJECT_HEAP.md` §12):** most likely not the heap and not a fixed pool. The art is
   a few KB, the one fixed table on the path (2048 file records) corrupts memory when full rather than failing
   quietly, and a heap that runs out crashes the stage load. Best fit: the proxy's `art_keep` stops looking about 4 s
   into a stage, with no log line, so art whose file is still queued in a busy stage stays missing for that stage.
   **Built 2026-12-02 (proxy `bh_art.h`, generic, offline-tested; not in the game yet):** it keeps looking for the
   whole stage, and logs once when the art is late (registry entry yes/no) and when it turns up (§12.4). No Mod Loader estimate change. Tester: Object memory
   32 MiB rules the heap out at no cost. Owed in game: Chapter 6 with the glyphs, before and after the change.
9. **Rusty as a character mod** (large; Dana keeps her native until these exist):
   - **A Julius character host template** (`tools/charhost/templates/julius.json`, beside simon, soma, charlotte,
     maria, shanoa). A Simon host loses the up and diagonal whips, the Magnes swing and the hold-Up pose.
     **Template built 2026-12-02** (`host:julius`, RE `docs/research/charhost/JULIUS_TEMPLATE_RE.md`, test
     `test_julius.py`, test character `charhost-julius13`): his whips, whip hold (39), Magnes swing (40/41) and two
     command specials (37/38) stay native; slots 42-52. **Not in the game yet:** the HoD proxy needs its `julius` line
     in `gen_charhost.py` (proxy owner) and game checks J1/J6-J12 need the user's OK.
   - **A `pc98-hdi` resource source** (**built 2026-12-02**, row F above): FAT12 files by path, sha256-checked, plus a sprite kind for the TBL format (1bpp
     mask + 4 planes, `*.RGB` palettes) and 4-bit linear 16 kHz sounds into `rom-sound`. Dana's extractor documents
     every format: `research/rusty_tools/rusty_extract.py` in Dana's folder.
   - **Her four sub-weapons:** custom shot modules today. The shot pool only takes `module-clone`s from added mods, so
     either a built-in mod may bring custom modules, or they get rewritten as Lua actors. The user rule (no compiled
     mod code) points to Lua actors.
     **Engine side built 2026-12-02 (not in the game yet):** the gap list (spec "Dana's request 9") found one gap, the throw frame: new event `cast_fire` gives a handled cast's moment, place and facing; `hod.claim_skill` takes `"subweapon"`. Worked example `examples/lua/thrown_subweapon/` (README maps all four). Owed: game checks R9-1..R9-6; Dana writes her four.

## Dana's updated mods

Dana has built new versions of three built-in mods on Dana's PC: **Glyphs v8** (Arcus, Ascia, Scutum, Umbra; Arma
Custos halved; OoE ROM required), **Nathan v8** (Dana's balance numbers from 2026-11-26 and fixes to the tester's
notes) and **Familiars v9** (Ghost card changes). Item B lets players add them as updates. Whether the tools should
also take Dana's changes into their own built-in versions (`make_hodmods.py`) for the next tools release is the user's
decision. Dana's builder scripts (`glyphs_v8.py`, `nathan_v8.py`, `familiars_v9.py`) list every edit, and Dana can send
them.

## Dana's GitHub update and our PR (2026-12-03)

- **Dana published her `.hodmod` versions** (CVHDmods 67001d4, 2026-12-02): `hodmods/` holds Nathan v8, Glyphs v8
  (weapons off, Umbra added), Familiars v9, Shield Rod v7, the builders (`*_v*.py`, `replace_once` on the 0.6.1 shipped
  files) and `hodmod_dropin.py` (re-implements our 0.6.1 update rules). Also d9f9eb2: a native C++ **Rusty**
  (`mods/rusty`, test install only) and the C++ Shanoa glyph pack. No releases.
- **PR [DanaCrysalis/CVHDmods#1](https://github.com/DanaCrysalis/CVHDmods/pull/1) updated, not closed:** her v8 still had
  the whip bug (Simon's row sprites, `weapon_clip` 0x91, `p_wpf*` overlays) and no Pluto + Unicorn sub-weapon cancel. The
  PR is rebased on her main (head 10dbbd8) and now **changes her files**: `hodmods/tools/nathan_v9.py` (reuses
  `nathan_v8.change()`) and `hodmods/nathan/` v9, the same package as our v10 except Card Swap. Two Sonnet rounds clean;
  her checker passes; our offline `test_dss.lua` matches her v8 except the two intended checks. **v9 needs tools after
  0.6.1** (0.6.1's `_host_table_row` refuses `sprites`). The notes were rewritten against her code: summon area (her
  summon is particle-based now), Card Swap via `"utility"`, Rusty (Julius template, `pc98-hdi`, Lua sub-weapons cover
  her three blockers), glyphs weapon gate.
- **Affects us:** (1) Dana's glyphs may carry the gate: her v8 manifest plus `needs` code-patch plus the exact group
  from `tools/dana_mods/glyphs.hodmod` passes `shippedmods.former_problem` (checked offline). Keep `FORMER["glyphs"]`'s
  five code-writes as they are, or her weapons break. (2) Her `hodmod_dropin.py` copies our 0.6.1 rules; any change to
  the update/FORMER rules or reference §11 should be told to her. (3) Her open list still has: online spin, summon
  area, DSS power rework, Charm crash, Defensive Gear card icon (our open request 2), Card Swap item. (4) Our offline
  `proof-nathan-host/offline/test_dss.lua` mock keeps one handler per event, so it fails on a mod with two `hurt`
  handlers (the engine allows several). Our own proof `dss.lua` never got patch B (still 0x91); it doesn't ship.

## Second GitHub check (2026-12-03, r5)

- **Dana merged PR #1 herself** (2b0c7fc, 12-03 02:05 KST; no comment from her) and added 79f98c2 (docs: Nathan v9
  "needs HoD Tools after 0.6.1", v8 for 0.6.1). Nothing else: no issues, releases or discussions; her checker, native
  Rusty/Shanoa, Glyphs, Familiars, Shield Rod and README open list unchanged since 67001d4. Nothing asked of us.
- **Her four files pass 0.7.0's rules** (main): `former_problem` None, `privileged` empty, `hodtools check` loads all
  Lua (needs-files only), all have a `builds` list. Versions: nathan 9, glyphs 8, familiars 9, shield-rod 7.
- **PR [DanaCrysalis/CVHDmods#2](https://github.com/DanaCrysalis/CVHDmods/pull/2) opened (user asked; fork branch
  `tools-070`, e6f9b40, docs only):** `contrib/hod-tools/tools-0.7.0/README.md`. 0.7.0 ships none of her mods, and the
  0.6.1 downloads were repacked without them, so `hodmod_dropin.py` `base`/`pack` and her four builders (they read
  the tools' shipped file) stop on a fresh install and work only from a kept `hodmods/_shipped/`. The note also says
  what 0.7.0 checks instead (FORMER rules, higher version wins, added one on a tie), and suggests building from her
  own `hodmods/<id>/` and using `hodtools check`. The contrib README now says "0.7.0-SUPERALPHA or later". Reviews:
  3 Sonnet rounds (round 1 MAJOR fixed, round 2 one fix, round 3 clean).
- **Correction:** the earlier "Glyphs must be v9+" point was wrong and is not in the PR. 0.6.1 shipped nathan 7,
  glyphs 7, familiars 8, shield-rod 7; FORMER's 9s are dev builds after 0.6.1, so her v8 already beats any leftover
  file. Still unsent: request H's equipment-move answer (stats in 0.7.0).

## Rules that apply (user, 2026-12-01)

- No compiled mod code ships; nothing mod-specific goes in the proxy. Everything new goes in Lua/WASM.
- A `.hodmod` never carries .dll/.exe/.o/.aot.
- Mods never write into the game install.
- Game tests only with the user's OK, through the shared test lock.
- Each change gets a Sonnet high review (2 clean rounds, at most 3) and private-index commits.
