# HoD Map Editor: start here (main coordinator)

**2026-12-05 ~13:20 KST, coordinator 14, before a Windows restart (Windows Sandbox enabled, user OK):** after the restart, resume (SendMessage) v2 borrowed moves local_606f4acb (resume note in coordinator 14 notes charparts_v2_kit) and Reserve 1 = "Two-player tests: Windows Sandbox" local_99bb7a53 (on Opus; `work\mp_sandbox\RESUME.md`; phase 2 = prove two instances join a room, then CM6, hod.debug.net, online roster swap). Reserves 2-10 idle. Lock free; voice fast-start PASS (c22486c7).

**2026-12-05 ~12:55 KST, coordinator 14:** all DELETE ME sessions deleted by the user. New idle reserves (Sonnet; switch to Opus before design work; brief by SendMessage + rename): R1 local_99bb7a53, R2 local_b717e6be, R3 local_8410b0dc, R4 local_ea47a35a, R5 local_880d3021, R6 local_a84f96b9, R7 local_fdaaf36b, R8 local_027ee277, R9 local_f05c2a60, R10 local_358dddd7. Live: v2 borrowed moves in local_606f4acb (long; hand to a reserve if it runs out), voice fast-start slot 23 local_cb6873b4.

**2026-12-05 ~01:35 KST, coordinator 14 = local_f03d9725-5e80-4b6c-888e-7e4b05e40ec2** (CLAUDE.local.md updated). All 8 in-flight sessions told to report to it. Inti Creates brief (Bloodstained CotM 1/2, Gal Guardians) given to Reserve 1 (12-05) local_99fc368e. Idle reserves: Reserve 3 local_83dba59e, Reserve 5 local_b55cbdef; Reserves 2, 4, 6-10 (12-05) NOT started (app refuses starts on session-started turns; needs the user's word). Renamed DELETE ME (finished): local_b147c162, local_063f26d8, local_b0e6e00d, local_391c6611, local_443fcd07, local_a248e1ff, local_3408a64c. To-dos (1)-(3) below still open.

**2026-12-05 ~01:15 KST, coordinator 13 -> coordinator 14 (user asked: new coordinator + 10 new reserve sessions; old
sessions renamed "DELETE ME"; the user deletes them).** Released: 0.7.2 (published, then "cancelled" but kept) and
0.7.3-SUPERALPHA (v0.7.3, main b048674). Since 0.7.3 on main, NOT pushed, NOT released: Unreleased has "Tested since
0.7.3" (rule: memory release-notes-tested-since). Done tonight: ROM art for DS USA/JP/KR (1785fbe, b569797), OoE
glyphs e75f8bd, GBA all releases + Double Pack (984f732, 6d07385, eb122f2), music zones whole body 3ecff60, gamepad
on message boxes 7c38d7c/c461a87, group-switch example level d2cd8be, patrol 302 5a4f11e, characters key/cue_ja/VXJ_/
cell_height game PASS. Release proxy must be rebuilt (new proxy code). Dana PR: DanaCrysalis/CVHDmods#3 (Reserve 9
pushes updates to our fork branch tools-072-073-requests).
IN FLIGHT (old sessions finish their task, then are renamed DELETE ME): NES art Reserve 10 local_a8b02949 (game check
pending); Rosenkreuzstilette Reserve 7 local_33d5116b (game check pending; its ROM_ART section must be renumbered 15);
Getsu host wave grows with sword level Reserve 1 local_8cdf034a (game check pending, nothing committed); per-character
voice language mod Reserve 6 local_c09625fc; patrol fixes (Glasya Labolas walk/return, Succubus disguised) + 303
patrol-research local_438c6566; Castlevania collections (Dominus installed; Advance/Anniversary not) Reserve 2
local_8cb4737d; Gestalt + Touhou Luna Nights Reserve 8 local_ea3e8d10; Cave Story+/La-Mulana(2) via an Opus agent in
Reserve 9 local_f8923048. NOT STARTED: Bloodstained CotM 1/2 + Gal Guardians: brief in side-session-notes
local_de363c0a-.../BRIEF_inti_creates_art_sources_2026-12-05.md (give it to a fresh reserve).
TO DO for coordinator 14: (1) when all sessions are idle: back up the 37 working-tree files that differ from HEAD, then
update the checkout's files to HEAD (user OK'd), reset the shared index again (sessions re-stage into it), (2) then
regenerate the changelog + guide PDFs from HEAD (user asked), (3) owed online two-player tests need a second PC.
Today's game-test OK from the user stands (lock, --no-mnk, ViGEm). Defender false positive: user handles it.

History: MAIN_COORDINATOR_HISTORY.md (coordinator blocks 13 (14:00 and earlier) back to 10-12, runner notes, releases 0.7.0/0.7.1, old release list).

This is the entry point for any AI that picks up this project. Read the area handover for your task (section 3).

## 1. The project in one paragraph

An editor suite for **Castlevania: Harmony of Despair**, played on PC through **Wrexxial's HarmonyRecomp v0.6.0**
(the only supported runtime; **Dojutsu's build is unsupported since 2026-11-22**: never target or mention it as
supported). One window, **HoD Tools.exe**, has four tabs:
- **Level Editor:** new stages, installed as new DLC chapters;
- **Enemy Maker:** clones of base-game enemies, and enemies made from scratch;
- **Music Packs:** `.hodmusic` files;
- **Mod Loader:** chapters, music packs, `.hodmod` game mods, the official DLC's health, and starting the game.

Native code that runs in the game ships only as the **HoD proxy** (`dxgi.dll`, `tools/hodproxy`) and as clone modules
compiled on the player's PC. The game exe and runtime are never patched. No game files are in the repo: everything
is built from the player's own copy.

## 2. Current state

- **Releases:** latest published 0.7.3-SUPERALPHA (2026-12-04; main b048674). 0.7.2 was published and then cancelled by the
  user but kept on GitHub. Earlier releases, the recipe and the outputs in `dist/`: `RELEASES_START_HERE.md`.
- **Nothing pushed.** GitHub gets a cleaned snapshot per release (`publish/publish_snapshot.py`) only when the user
  says to push.
- **License: GNU GPLv3 or later** for code (since 2026-11-29); docs and research data CC BY-SA 4.0 (`LICENSE-docs`);
  releases up to 0.5.5 stay 0BSD. `NOTICE.md`: Dana's (danacrysalis) ported parts are under Dana's MIT License. The
  GitHub release leaves Dana's five ported `.hodmod` files out (`tools/make_github_release.py`).
- **Working tree:** `projects/test_level.json` is a local test level; leave it. `projects/ch1_remake.json`, the
  `zz_test_*` / `feat_test_*` projects and `tilesets/collision_shapes/`, `tilesets/zz_layout_test/` are local test
  files, never committed.
- **Test lock:** `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`.
- **Shared index:** private-index commits leave git's shared index stale ("MM"/"D " in `git status`); ignore it and
  always build a private index from HEAD.

## 3. Area handovers (read the one for your task)

| File | Area | State |
|---|---|---|
| `RELEASES_START_HERE.md` | how releases are built, 0.5.x fixes, worktrees | releases up to 0.6.1 and the recipe; 0.5.0-0.5.2 investigation log in `releases/` |
| `CVHDMODS_START_HERE.md` | Dana's mods ported into the Mod Loader; the **Lua/WebAssembly behaviour API** spec | spec v0.2-v0.17 settled; v0.18-v0.20 pending v0.21 (majors listed at the spec's end), in `docs/research/behaviour_api/` |
| `HOD_PROXY_START_HERE.md` | `dxgi.dll`: redirects, feature hub, Nathan/glyph/rod/familiar features, behaviour engine | engine, WASM AOT tier, character host; release proxy boot check owed (its status block) |
| `EDITOR_MUSIC_AND_PLAY_START_HERE.md` | the save's per-chapter music key, Mod Loader "to update", Play's start setup, the "plain mod" rule | done; 4 game tests owed |
| `LEVEL_EDITOR_START_HERE.md` | the editor itself, Extended collision, Hard strength | done; accepted limits listed |
| `ENEMY_MAKER_START_HERE.md` | clones, from-scratch enemies, the clone kit | M5 (own projectiles, sounds, bosses) open |
| `MUSIC_PACKS_START_HERE.md` | the Music tab, .hodmusic, XACT/xma2encode, ffmpeg | edits after import not heard in game; xma2encode untested |
| `SOUND_MEMORY_START_HERE.md` | the Bigger sound memory mod | release-build test pending |
| `CHARLOTTE_MODS_START_HERE.md` | triple jump and jump kick mods | the two mods together never tried |
| `MODLOADER_DLC_START_HERE.md` | DLC codes DLC-0..10, names over 42 chars, the content-folder box | upstream Wrexxial issue drafted; dropped by the user 2026-11-30 (not filed) |
| `DANA_REQUESTS_START_HERE.md` | Dana's notes after 0.6.0: bug A and item B done (0.6.1), open requests 1-7 | answers not sent yet |
| `TIME_LIMIT_START_HERE.md` | the Custom time limit mod | see its file |

The guides for mod makers ship in the package's `docs\` folder: `docs/HODMOD_REFERENCE_FOR_AI.md` (every field, rule
and error of a `.hodmod`) and `docs/MARKUP_AND_BUILD.md`. Dana's hand-back is `docs/research/DANA_HANDBACK.md`
(section 3: what we fixed in each of Dana's mods). Other research notes are in `docs/research/`.

## 4. Open tasks, in rough priority order

1. **Dana's requests** (`DANA_REQUESTS_START_HERE.md`): all built except 2 (Defensive Gear card slot: needs a game
   capture, D7-5), 3 (Nathan's per-frame whip boxes: Dana's mod, left to her) and 7's Charm crash (waiting for Dana's
   log). Fixes for her mods go to PR DanaCrysalis/CVHDmods#1; `answers_for_dana.md` not sent yet.
2. **Game tests owed** (each needs the user's OK and the test lock): the 0.6.x release proxy's boot check first (every
   proxy build gets one); then the lists in local_b0e9c068's runner19 handover and local_876cf27e's
   `release_game_check_2026-12-01.md`; built-in mod updates with Dana's v8 files; scripted CotM v4.
3. **WASM step C4** and the manifest `compile` key: session wasm-compile-c4 started 2026-12-02.
4. **CotM enemies to the Enemy Maker** (later; they ship scripted and untested in game).
5. **Online:** a real two-PC test over Steam with the user and a friend (`MODLOADER_DLC_HISTORY.md` section 8).
6. **Known bugs listed for players:** Nathan's Tackle stops dashing after an MP refusal; Nathan's shots near slopes and
   walls; the proxy's collision lock isn't proven deadlock-free (`docs/research/proxy_notes/KNOWN_BUGS.md`).
7. **Catacombs stage:** not recreated (user's choice); the deliverable is the mod enemies and items in the editor.

## 5. Standing rules (from the user; Claude Code also keeps these in its project memory)

- **No pushing.** Commit locally only, and only when the task calls for it or the user asks.
- **Dana's mods are no longer shipped (user, 2026-12-02):** nathan, cotm-enemies, glyphs, shield-rod, familiars. A
  change they need goes as a PR to `github.com/DanaCrysalis/CVHDmods`; generic engine/loader features stay ours.
- **Shared checkout, partial commits:** use a private index (`GIT_INDEX_FILE=<temp>`, `git read-tree HEAD`, stage only
  your files or hunks, a plain `git commit`, then `git restore --staged -- <paths>`). Never `git commit -- paths`,
  never amend or reset the shared index.
- **Line endings:** CHANGELOG.md is CRLF; everything else is LF. Keep each file's endings.
- **Changelog:** every change goes under `## Unreleased` in CHANGELOG.md, which ships as CHANGELOG.txt. Dana's mods
  are credited **first** in every entry: "By Dana (danacrysalis), ported with permission: ..."; for the triple
  jump, "Idea: Dana (danacrysalis)".
- **Local tool servers without asking (user, 2026-11-30):** start the Level Editor, Enemy Maker, Music and Mod Loader
  servers (and headless browser checks) for offline tests without asking the user; stop them by your own PID right
  after. Start them from the shell (`run_in_background`) and check with HTTP requests or headless Edge, never with
  the Browser pane (`preview_start`, `mcp__Claude_Browser__*`): those prompt the user. Put this rule in every brief.
- **Game launches only with the user's OK in chat.** Use the shared test lock (take it **before** writing into a game
  copy), test only on game **copies** under `recomps/wrexxial/` (never `game_fresh_v060`, the user's own install),
  close the game and any servers you started right after, and kill only your own PIDs (never by image name).
- **No exe/runtime changes.** Native code goes in the proxy or in clone modules only. Proxy rule: no `thread_local`
  (it crashed the game at boot). Every proxy build gets an in-game boot check.
- **Base-game enemies and AI are never edited or hooked**; reading them, cloning them and normal gameplay interactions
  are fine.
- **No online mod restrictions:** HoD's netcode doesn't need everyone on the same mods.
- **Reviews (since 2026-11-28):**
  - Each code change that ships gets **one high reviewer on Sonnet**, looking at the diff only. Rounds repeat until
    two in a row are clean, with **at most 3 rounds**; then note what's left.
  - The **Opus max reviewer runs only when reviewing to ship an actual build** (release or package). It reviews
    **every change since the last release** (the whole release diff), never after each change.
  - Docs, specs and notes get **one** Sonnet reviewer, one round.
  - Only MAJOR/CRITICAL findings count; wording and rare edge cases are minor.
  - Reviewers get ~5 minutes.
- **Token budget (user, 2026-11-28; the reasons are in `MAIN_COORDINATOR_HISTORY.md`):**
  - helper agents (search, research, inventories) run on Sonnet. The project's `.claude/settings.json` sets
    `CLAUDE_CODE_SUBAGENT_MODEL=sonnet`, so agents without their own model use Sonnet;
  - **deep reasoning needs at least Opus 5.5 at medium effort** (user, 2026-11-28). This covers design decisions, hard
    debugging or analysis, and especially questions you'd ask the user while they're away. Spawn such agents with
    `model: "opus"` and `effort: "medium"` or higher, never Sonnet or Haiku. These always start on Opus medium, so we
    don't spend several Sonnet passes on them:
    1. native and proxy code: `tools/hodproxy`, clone modules, the behaviour engine;
    2. reverse engineering the game: decompiled PowerPC, game functions to call, struct fields and collision bits;
    3. working out why a game test failed (Sonnet may still take the captures and memory reads);
    4. spec and design work: the behaviour API spec, and any plan that other sessions build from;
    5. fixing a MAJOR or CRITICAL review finding (the per-change reviewer stays Sonnet);
    6. escalation: if a Sonnet agent fails or comes back wrong once, the retry goes to Opus medium, never a second
       Sonnet try. Escalate before the first try when the task needs a game fact that isn't written down yet;
    7. logic that depends on how the game treats things, such as which entity counts as source, owner or target,
       timing, or state;
    8. shared helpers used by many parts (for example the clone kit, `make_hodmods.py` and the package builders);
    9. drawing conclusions from crashes, hangs or engine limits, such as a bisect (Sonnet may run the steps);
    10. the build or release review (the Opus max reviewer above).

    Sonnet keeps searches, inventories, file reading, changelog and doc edits, simple UI or Python tool fixes,
    applying an already-decided pattern part by part, following a written test checklist (failures go to Opus),
    build, packaging and install runs, and the per-change reviews (ideas 7-10 from the Playable Creatures session,
    2026-11-28);
  - sub-sessions report only when finished, blocked or needing the user;
  - **sessions start without asking** (user, 2026-11-28): every task the coordinator hands off is started at once as a
    fresh session whose brief points at its area's start-here file. When the coordinator gets long, it updates this
    file, starts a fresh coordinator from it, and tells the user to delete the old one;
  - start a fresh session per task from these start-here files, rather than running one session for days. After an
    idle pause of over an hour, start fresh rather than resuming: the prompt cache has expired, and the whole history
    is re-sent at the higher price;
  - **start-here files stay short:** current status in 3-5 lines at the top, and history goes into a
    `<AREA>_HISTORY.md` file next to it. Every session and agent brief reads these files. When you update an area's
    file, move its finished history out;
  - **never read a whole large file** (notes, logs, generated data, the spec): search for the section, then read only
    those lines. Cut long command output down with tail or grep;
  - **screenshots for tests** at about scale 0.5; zoom only where text has to be read;
  - **the rea MCP server is off for this project** (2026-11-28, in `~/.claude.json`, `disabledMcpServers`), because its
    ~250 tool names were listed on every turn. Turn it back on with `/mcp` (or `claude mcp` in a terminal) only for
    reverse-engineering work. It can't analyse the game's PowerPC code anyway.
- **Releases are rebuilt only when the user asks.** `make_package.py` refuses if any `tools/` source changed since
  `build_exe.py`, and it clears `dist/HoD Editor` first.
- **Don't ask "should I do the next step?":** do the planned next step. Ask only for real decisions, using the
  question UI.
- Write scripts with a file-writing tool, not long shell heredocs (they get cut and backslashes get mangled). Run
  Python as `.venv/Scripts/python.exe -I`.
