# HoD Map Editor: start here (main coordinator)

**2026-12-06 ~15:30 KST, coordinator 14 -> coordinator 15 (user asked for a new main coordinator).**
- **Released:** 0.8.0-SUPERALPHA and 0.8.1-SUPERALPHA (v0.8.1, snapshot dcfeae1). The 0.8.1 fixes: Odyssey's
  hod.sprite per stage and Martial Arts footer, Ender Belmont's instance 2 mod items, and per-instance saves with
  Copy. All are game-checked. main is 388752f9; nothing since 0.8.1 is pushed.
- **In flight, the API batch:** the master `local_d351ca23` builds and commits on branch `api-batch-1206` in
  `work/itemname_wt`. That branch has item_name (v0.33, also on main), gravity, subweapon_cost, enemy keys and the
  save_slot menu-event fix.
  - Reserves 30-40 each write one call on their own `api-<call>` branch (`work/api_plans_1206/BUILD_BRIEF.md`).
    Some are done: grant_item 18478c02, menu_value e7e9766d, menu_draw part 1 b50e049b, parity 5d3b8aba, martial
    launcher ec889570.
  - The user's rule: one batch review after everything is built (Opus for the hook code; the first pass of 31-40
    was written on Sonnet). Then main, then one combined game-check brief, which needs the user's OK.
  - Plans and the audit: `work/api_plans_1206/`, `work/api_audit_1206/NOT_BUILT.md`.
- **Idle reserves:** 41 local_d5ec75f5, 42 local_92705b10, 43 local_315a0afa, 44 local_248fb9ee, 45 local_96ef574b,
  46 local_a0d8eb28, 47 local_1bb9d912. The cards for 48-50 are unstarted.
- **Done 12-06:**
  - Cleanup: the shared checkout and index were reset to HEAD; the backup is in `work/cleanup_1206/`.
  - The old hotfix worktree was removed, and Dana's PRs #1-3 were closed on GitHub (merged in our tree earlier).
  - Simon's whip research: `work/simon_whip_1206/FINDINGS.md`.
- **Open:** the netem matrix (skipped by the user) and ST6b. The `CHARACTER_PARTS_DESIGN.md` note still calls
  ctrl+608 "whip levels"; the user wasn't asked about fixing it.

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

- **Releases:** latest published 0.8.1-SUPERALPHA (2026-12-06; see the status block above and `RELEASES_START_HERE.md`).
  0.7.2 was published and then cancelled by the user but kept on GitHub. Earlier releases, the recipe and the outputs
  in `dist/`: `RELEASES_START_HERE.md`.
- **Pushes:** GitHub gets a cleaned snapshot per release (`publish/publish_snapshot.py`) only when the user says to
  push.
- **License: GNU GPLv3 or later** for code (since 2026-11-29); docs and research data CC BY-SA 4.0 (`LICENSE-docs`);
  releases up to 0.5.5 stay 0BSD. `NOTICE.md`: Dana's (danacrysalis) ported parts are under Dana's MIT License. The
  GitHub release leaves Dana's five ported `.hodmod` files out (`tools/make_github_release.py`).
- **Working tree:** `projects/test_level.json` is a local test level; leave it. `projects/ch1_remake.json`, the
  `zz_test_*` / `feat_test_*` projects and `tilesets/collision_shapes/`, `tilesets/zz_layout_test/` are local test
  files, never committed.
- **Test lock:** `C:\Users\<you>\Desktop\COMPUTER_TEST_LOCK.md`.
- **Shared index:** private-index commits leave git's shared index stale ("MM"/"D " in `git status`); ignore it and
  always build a private index from HEAD.
- **Open bugs:** `docs/research/proxy_notes/KNOWN_BUGS.md` (the one current list since 2026-12-06; old lists'
  verdicts in `KNOWN_BUGS_HISTORY.md`). **Untested features:** `docs/research/TEST_STATUS_INDEX.md`.

## 3. Area handovers (read the one for your task)

Each file's own status block is the current state; this table only says what is open there (checked 2026-12-06).

| File | Area | Open there |
|---|---|---|
| `RELEASES_START_HERE.md` | how releases are built, worktrees, release history | two players on two PCs online owed for 0.8.1 |
| `CVHDMODS_START_HERE.md` | Dana's mods (no longer shipped) and the **Lua/WebAssembly behaviour API** spec | the spec's own owed checks (`docs/research/behaviour_api/`) |
| `HOD_PROXY_START_HERE.md` | `dxgi.dll`: redirects, feature hub, behaviour engine, character host | its §5 open items (owed collision and clone tests, moving-platform self-check) |
| `EDITOR_MUSIC_AND_PLAY_START_HERE.md` | the save's per-chapter music key, Mod Loader "to update", Play's start setup, the "plain mod" rule | game tests PASS 2026-12-05; an XMA import as boss music not tried |
| `LEVEL_EDITOR_START_HERE.md` | the editor itself, Extended collision, Hard strength, survival layer, ROM tiles | two-player online for Extended collision; the survival-layer game check |
| `ENEMY_MAKER_START_HERE.md` | clones, from-scratch enemies, the clone kit | owed items 233-238, 207, 226/230/231 |
| `MUSIC_PACKS_START_HERE.md` | the Music tab, .hodmusic, XACT/xma2encode, ffmpeg, soundtrack packs | the xma2encode command-line flags unverified |
| `SOUND_MEMORY_START_HERE.md` | the Bigger sound memory mod | online voices, a track over 32 MiB, bosses at 160/192 MiB not tried |
| `CHARLOTTE_MODS_START_HERE.md` | triple jump and jump kick (behaviour scripts) | CM6, a remote Charlotte on a second machine |
| `MODLOADER_DLC_START_HERE.md` | DLC codes DLC-0..10, names over 42 chars, Steam Online | the two-PC Steam test |
| `DANA_REQUESTS_START_HERE.md` | Dana's requests after 0.6.0 | game checks listed there (Card Swap behaviour, request 2's Defensive Gear slot); nothing waits on Dana |
| `TIME_LIMIT_START_HERE.md` | the Custom time limit mod | online and the setup build not tried |
| `CHARACTER_VIEWER_START_HERE.md` | the Characters page | the game checks in `work/charviewer_1206/CHECKLIST.md` |

The guides for mod makers ship in the package's `docs\` folder: `docs/HODMOD_REFERENCE_FOR_AI.md` (every field, rule
and error of a `.hodmod`) and `docs/MARKUP_AND_BUILD.md`. Dana's hand-back is `docs/research/DANA_HANDBACK.md`
(section 3: what we fixed in each of Dana's mods). Other research notes are in `docs/research/`.

## 4. Open tasks, in rough priority order

1. **The API batch** (status block above).
2. **Game tests owed** (each needs the user's OK and the test lock): `docs/research/TEST_STATUS_INDEX.md` (rebuilt
   2026-12-06; owed and kit rows) and `docs/start_here/enemy_maker_scripts/owed-game-tests.md`.
3. **Online:** two players on two PCs (Windows Sandbox kit: `work/steam_sandbox`, `work/mp_sandbox`,
   `work/two_pc_1206/PLAN.md`).
4. **Known bugs and open design items:** `docs/research/proxy_notes/KNOWN_BUGS.md`.
5. **WASM:** pure functions on the compiled tier wait for the pure-function pool (`WASM_LOADTIME_COMPILE.md` §13);
   the `compile` key itself shipped.
6. **CotM enemies to the Enemy Maker** (later, the user's earlier plan; Dana's CotM port no longer ships).
7. **Catacombs stage:** not recreated (user's choice); the deliverable is the mod enemies and items in the editor.

## 5. Standing rules (from the user; Claude Code also keeps these in its project memory)

- **No pushing.** Commit locally only, and only when the task calls for it or the user asks.
- **Dana's mods are no longer shipped (user, 2026-12-02):** nathan, cotm-enemies, glyphs, shield-rod, familiars. A
  change they need goes as a PR to `github.com/DanaCrysalis/CVHDmods`; generic engine/loader features stay ours.
- **Shared checkout, partial commits:** use a private index (`GIT_INDEX_FILE=<temp>`, `git read-tree HEAD`, stage only
  your files or hunks, a plain `git commit`, then `git restore --staged -- <paths>`). Never `git commit -- paths`,
  never amend or reset the shared index.
- **Line endings:** CHANGELOG.md is CRLF; everything else is LF. Keep each file's endings.
- **Test status:** before re-checking a feature, look it up in `docs/research/TEST_STATUS_INDEX.md` (status,
  evidence section, what is still not covered) and in `game-test-results.md`; add a row when a check finishes.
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
