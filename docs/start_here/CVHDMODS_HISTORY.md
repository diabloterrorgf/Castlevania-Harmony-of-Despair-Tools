# CVHDmods support: history

Moved out of `CVHDMODS_START_HERE.md` on 2026-11-29 (the start-here keeps the current status).

## Phase 0 (done, 2026-11-22)
- **0a (in game, on a copy):** every game-data read goes through `rexruntime.dll`'s imports (about 9 of them), so
  redirects can catch them all.
- **0c (static):** all 43 exe functions Dana hooks can take entry jumps.
- **0b** was dropped.

## Phases 1 and 2 (approved; committed locally 2026-11-23: Mod Loader 82c5586, proxy 89e585c; not pushed)
- **Phase 1, Mod Loader side (built by this session):**
  - `tools/hodlib/dumps.py`: .iso, .cue/.bin, pure-Python CHD v5, NDS and GBA readers.
  - `tools/hodlib/resources.py`.
  - The `resources` capability in `hodmod.py`.
  - The "needs files" status, the gear dialog section and `/api/hodmods/resources/*` in the Mod Loader.
  - Selftest: `.venv/Scripts/python.exe -I tools/hodlib/test_resources.py`. It also reads the user's own SotN CHDs in
    the repo root; those are gitignored and must never be committed.
- **Phase 2, Mod Loader side (built here):**
  - The redirect table `loader_data/built/<hash>/redirects.txt` (`hodredirects 1`, `root game ...`, then
    `path\ttarget`).
  - `HOD_REDIRECTS` and `hodmods\redirects.keep`.
  - It switches on only when the tools' proxy contains the marker `hodredirects 1`.
- **Phase 2, proxy side:** the HoD Proxy session, as a dev-only build (`-DHOD_FEATURE_REDIRECTS`) in
  `work/proxy_dev/out`.
- **`enemyproxy.py`** must honour `redirects.keep`. That file belongs to the Make-new-enemy session, which has been
  asked.
- **Overnight notes** (choices made, JPN disc hashes, owed tests):
  `%APPDATA%\Claude\side-session-notes\local_c47badf5-...\cvhdmods-overnight-2026-11-23.md`.

## Phases 3+ (done and shipped, 2026-11-23 to 11-25)
- All five of Dana's mods ship as `.hodmod` files in `tools/modloader/mods/` (made by `tools/make_hodmods.py`):
  shield-rod, familiars, glyphs, nathan, cotm-enemies (Catacombs: the chapter is not recreated, user; the mod enemies
  and items in the Level Editor are the deliverable, 3f2e2df).
- Released in 0.5.0-SUPERALPHA (5758680), 0.5.1 (8d71c5f: Nathan's module sources in the package; the proxy's AOB
  fingerprints) and 0.5.2 (6173e70; abab642: chest chances a tenth, the Sword Card's arrows, the familiar cards' SotN
  icon). Releases: `docs/start_here/RELEASES_START_HERE.md`.
- This session's last commits: d352b51 (installed levels pick up a mod enemy's changed art), 731e6aa (bomber floor),
  68eb579 + e46fa9c (summon art), d0b2349 (Start waits for a module build), 2a45c16 (CotM DSS sounds), 2b2f679 (docs for
  Dana's AI: `docs/HODMOD_REFERENCE_FOR_AI.md`; credit first), 8e053c4 / 90fc532 / d2b65c2 (`docs/research/DANA_HANDBACK.md`).
- **Fixed, not open:** "an installed level keeps a mod enemy's old art until it's reinstalled" (MAIN_COORDINATOR §4
  item 3) was fixed in d352b51 (`_refresh_mod_art` in `tools/hodlib/customenemies.py`, called by `refresh_mod_hosts`;
  the user said "Yes, fix it", 2026-11-25). It has not been seen in game.
- Known bugs: `docs/research/DANA_HANDBACK.md` §3.4 (the Tackle stops dashing after one MP refusal; the bomber's
  kFeet=8 bomb offset); the HoD proxy session's KNOWN_BUGS (Start-wait limits).

## Behaviour API as of the 2026-11-28 handover (before v0.21)
The user (2026-11-25): mods must be able to bring their own behaviour without a rebuild ("Yes we must do this"),
as markup, not native code; "Let's support both LUA and WebAssembly"; and "Nothing that is specific to that attack,
character or spell should be hard-wired in our engine. If Shield Rod didn't exist, the LUA/WebAssembly/JSON should
have the capability to completely re-create it."
- **Spec:** `docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md`: the v0.2 body, then amendments v0.3 onward (later
  override earlier).
  - **v0.2-v0.17 are settled** (13 review rounds; rounds 12 and 13 both clean, high + max).
  - **v0.18-v0.20 are NOT settled:**
    - v0.18/v0.19: Charlotte's two mods (triple jump, jump kick) re-created on the API, with a hook catalogue as data
      (user: "convert the new Charlotte mods").
    - v0.20: debugging calls for mod makers (user: "consider ... what calls modders will need ... to debug their
      mods").
  - Round 2 on v0.19/v0.20 is not clean. The high reviewer found 2 majors and 9 minors; the max reviewer found 1
    major and 23 minors. Its major: handlers at a spot inside a function must not run game code. Both lists are at the
    end of the spec, under "Round 2 findings to apply in v0.21".
- **Evidence:** in the same folder:
  - `INVENTORY_GLYPHS_SHIELDROD.md`, `INVENTORY_FAMILIARS_CATACOMBS.md` and `INVENTORY_NATHAN.md`: every primitive
    Dana's C++ uses;
  - `FIELD_CATALOGUE.md`: named fields; its feature-specific text is a tracked to-do;
  - `RESEARCH_WASM_RUNTIME.md`: wasm3 is chosen;
  - `BEHAVIOUR_API_DRAFT.md` and `NATIVE_MODS_PLAN.md`: the history of the decisions.
  The proxy session's facts are in its own RESEARCH_BEHAVIOUR_FACTS.md (see HOD_PROXY_START_HERE.md).
- **Charlotte drafts:** `docs/research/behaviour_api/CHARLOTTE_MODS_LUA_DRAFT.md`.
  - The triple jump in Lua (or script-free, if v0.21 takes the high reviewer's declared forms) and the jump kick in JSON.
  - §5 covers the user's dive-kick report ("she tends to triple jump more than she wants to dive kick"). The likely
    cause, read in code but **not tested**: the runtime's SDL input history hands the game the oldest pad state per
    read, so Jump can arrive a read before Down.
  - The user: "This doesnt need to be solved now, we can do it when we can test LUA/WASM mods": only make sure the
    calls exist (`hod.input.history`, `hod.trace`, `hod.input.combo`).
- **Who builds what:** the engine (Lua 5.4 + wasm3, locks, tables, time guard) is the HoD proxy session's. Step 1 is
  committed as 682dcb1. This session's part: the `.hodmod` `behaviour` block, its parser and checks in `hodmod.py`, the
  loader's start-build parts (rows, icon and frame merge), and the author docs.
- **A new session starts with `docs/research/behaviour_api/V021_HANDOVER.md` (2026-11-28).** It covers:
  - the user's requests, verbatim;
  - which spec lines are settled;
  - the exact v0.21 to-do list (3 majors, the engine step 1 corrections from ed00b14, the minors);
  - how each of Dana's and Charlotte's mods maps onto the API;
  - the icon-sheet merge;
  - the order of work and the open questions.
- **Engine since the stop:** the proxy session's in-game boot check of step 1 passed (38a5238). The engine's 3 code
  majors are still unfixed (`HOD_PROXY_START_HERE.md` §5).
- **Next steps:**
  1. Write v0.21 from the handover's to-do list. One Sonnet reviewer, one round (the review rule since 2026-11-28,
     coordinator §5).
  2. The `behaviour` block, parser and loader parts.
  3. Proof: Refectio and Arma Custos in Lua, side by side with the compiled features; then one glyph in WASM.
  4. Shield Rod, the CotM enemies, Familiars, Nathan, then Charlotte's mods. The current `.hodmod`s keep shipping until
     each new version is checked side by side.
- Still to measure once the engine runs: the budgets with Nathan-sized scripts and 6 players, engine-wide caps, stack
  headroom on the worker threads, the hazard kill-byte lock, enemy AI online, call overlap.

## Uncommitted at the 2026-11-25 stop
- `projects/zz_test_catacombs.json`: a local test level, kept out of commits like the other `zz_test_*` projects.
- The `docs/research/behaviour_api/` spec copy includes the unsettled v0.18-v0.20 text; it is committed as notes,
  marked unsettled at its end.

## Open (Phases 1-2, older)
- **Reviews:** Phases 1 and 2 had four 3-reviewer rounds; rounds 3 and 4 were clean.
- **Proxy-only redirect test:** passed in game, on a copy (HoD Proxy session, 2026-11-23 00:22).
- **End-to-end test** (the Mod Loader starts a copy with the dev proxy): `work/cvhd_e2e/e2e.py` (prepare, run,
  cleanup).
- **Known limit:** starts outside the Mod Loader (Play, Steam) don't get the mods' changed files.

## Moved from START_HERE 2026-12-05

**Status (2026-11-29):**
- **2026-12-02: Dana's five mods no longer ship** (the user: fixes go to Dana as pull requests). Built into
`tools/dana_mods/` (never packaged); players add Dana's release; `hodlib/shippedmods.py` `FORMER` gives those files
the last shipped version's powers, never more (reference 11.2; `modloader/test_former_dana_mods.py`).
- The ports shipped in 0.5.0-0.5.2-SUPERALPHA; history (phases, older notes) is in `CVHDMODS_HISTORY.md`.
- Behaviour API spec **v0.2-v0.23 settled** (v0.21 = ad93e0a: script-free triple jump, read-only condition handlers,
  metered debug formatting, the item icon-sheet merge with `hod.icon` for Lua and WASM; v0.22 (2026-11-30) mod save
  data, stores next to the game save; v0.23 (2026-11-30) the character host, CHARACTER_HOST_DESIGN.md H0).
- Engine: step 1 and its 3 MAJOR fixes are the HoD proxy session's (`HOD_PROXY_START_HERE.md`). Next here: the
  `.hodmod` `behaviour` block, parser and loader parts (icon merge included).

## Open questions to the user
- None blocking. To decide after tests:
  - whether the triple jump or kick mod uses `hod.input.hold_for` (v0.21's name for `combo`) (a lone air jump up to one frame late);
  - whether Nathan's CotM card icon moves to the 0.5.2 icon route (cell 80, as Dana did).

## Old "Next" plan from the start-here file (moved 2026-12-06 by the old-version clean-up)

Verdict: steps (1) and (2) are built (behaviour mods ship; Refectio and Arma Custos were remade as behaviour mods,
`docs/research/behaviour_api/MODDING_NOTES.md`); step (3)'s ports are moot for shipping since Dana's mods no longer
ship (2026-12-02); Charlotte's mods are scripts (v7/v6). The measurements are carried in `KNOWN_BUGS.md`.

- **Next:** (1) the `behaviour` block, parser and loader parts; (2) proof on Refectio and Arma Custos in Lua, then one
  glyph in WASM; (3) Shield Rod, CotM enemies, Familiars (the icon-merge acceptance), Nathan, Charlotte. Today's
  `.hodmod`s keep shipping until each new version is checked side by side.
- Still to measure once the engine runs: budgets with Nathan-sized scripts and 6 players, engine-wide caps, stack
  headroom, the hazard kill-byte lock, enemy AI online, call overlap.
