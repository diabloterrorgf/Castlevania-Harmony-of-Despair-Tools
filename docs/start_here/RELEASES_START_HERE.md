# Releases and release fixes: start here

**Status 2026-12-10 ~15:45 KST: latest published release is 0.9.0-SUPERALPHA** (GitHub `v0.9.0-SUPERALPHA`,
prerelease; snapshot a923b3f; assets zip (sha256 772dbc6f...4318), 7z (sha256 19369a66...eecd), HODMOD_REFERENCE_FOR_AI,
MARKUP_AND_BUILD). Branch `release/0.9.0-superalpha` (worktree `work/release090`, junctions inside: unlink before
removing) = main 2c939d73 + 5b3f1819 (version, CHANGELOG, PDFs) + 2636fe65 (recorder source not packaged) + the
game-test-results scrub (f45d50cb on main). Proxy md5 8715d0dc boot-checked by GTC 6 (b4533744). Opus max review
0794697f..4a022ab4: 5 MAJOR fixed (1a15913b, 388a26e4, 2c939d73). Dana PRs #2-#6 got release comments.
Main's CHANGELOG has the 0.9.0 section under a new `## Unreleased` (9d562523). v0.7.2 stays on GitHub.
Open: `docs/start_here/TASKS.md` ## release; checks: `C-release-*` and the `C-online-*` rows; bugs: `KNOWN_BUGS.md`. Git Bash `sed -i` strips CHANGELOG.md's CRLF.
A new release needs a new OK from the user.
Test status of every feature once called untested: `docs/research/TEST_STATUS_INDEX.md` (check it before re-testing).

History: RELEASES_HISTORY.md (old status, handover, releases table 0.5.1-0.8.1, what was wrong in 0.5.x, not-tested list, release gate 2026-12-01).

**2026-12-02: Dana's five mods no longer ship** (the user: fixes go to Dana as pull requests). Since then (done): make_package refuses them and make_github_release no longer strips them; built into
`tools/dana_mods/` (never packaged); players add Dana's release; `hodlib/shippedmods.py` `FORMER` gives those files
the last shipped version's powers, never more (reference 11.2; `modloader/test_former_dana_mods.py`).
**2026-12-05: non-Castlevania art and sound sources stay built in while they add 10 MB or less** (the user: "Make all
the non-Castlevania games besides Rusty an optional download if it becomes more than 10mb"). Measured or estimated,
unpacked in the package (0.8.0: the FSB5 table ships at 172 KB, the Gal Guardians codec is inside `inti.py`; still well
under 10 MB): DxLib (Rosenkreuzstilette, Freudenstachel) 0.6 MB (dxlib.py compiled alone by Nuitka:
490 KB); Gestalt and Luna Nights (`pcgames.py`) about 0.8 MB, plus about 1 MB for the FMOD Vorbis setup-header table;
Cave Story+ and La-Mulana about 0.5 MB with the Organya synth; Bloodstained: Curse of the Moon 1 and 2 (`inti.py`)
about 0.5 MB. The total is about 3.5 MB, which leaves about 6.5 MB. None of them adds a third-party or native
library. Compressed audio (Ogg Vorbis; CRI ADX or HCA if a source uses them, which ffmpeg 5.1 and later reads) is
decoded by the tools' own on-demand ffmpeg (`hodlib/ffmpegtools.py`), never by a bundled decoder. Each source keeps its decode code in its own module, so it can move to an add-on.
**At each release**, re-add these numbers. If they pass 10 MB, build the optional add-on (a separate archive
installed into the tools folder; the Mod Loader names what to download when a mod needs a missing source).


**Compiled WASM tier (2026-12-01; shipped since 0.6.0):** every release ships it (user rule met: in-game B5 >= 2x). `build_exe.py`
needs `work\wamr_build_2.4.6\wamrc.exe` (built by `tools\hodproxy\behaviour\wamr\build_wamrc.cmd`; from a release
worktree the main checkout's is found, or pass `--wamrc`) and fills `tools\bin\wamr`; `make_package.py` stops without
it. The rebuilt proxy needs its boot check. WASM_LOADTIME_COMPILE.md section 12.

**Engine tests not in git:** `tools/hodproxy/tests/harness/test_bh_game/char/api.cpp`, `build_events.cmd` and
`wasm_test/defmod.c` (test_bh_timing's module) are only on disk (gitignored `/work`): copy them into a
review export (the 0.7.2 review did).

**Proxy reuse (0.7.3):** when `tools/hodproxy`, `tools/enemyai/*.h` and `tools/vsenv.cmd` are unchanged since
the last boot-checked release, copy its worktree's `tools/bin/hodproxy/dxgi.dll` and `dxgi.dll.sources`
(mtime kept) into the new worktree before build_exe: it keeps that dll ("the tested one is kept"), so no
new boot check is needed. Check the build log for "kept" and the packaged dll's md5.

**Release pattern since 0.5.4:** a release branch is cut from the **previous release's built tree**, not from main,
and only the fix commits are cherry-picked onto it. Main carries dev-only work under `## Unreleased` (the HoD proxy's
behaviour engine, behind `-DHOD_FEATURE_BEHAVIOUR`), which must not ship. On main the same fix and release commits go
in with `tools/safe_commit.py` (`docs/research/TODO_TRACKING.md` §4); main's CHANGELOG keeps `## Unreleased` on top and gets the release section under it.

## Open tasks

- Open: `docs/start_here/TASKS.md` ## release; checks: `C-release-*` in `docs/research/TEST_STATUS_INDEX.md`; bugs
  and limits: `docs/research/proxy_notes/KNOWN_BUGS.md` (mlscv symbols closed 2026-12-08, see its history). The item
  icon-sheet merge as a script capability is done (441b1420). To-do migration 2026-12-06.
- **Release drafts:** the 0.7.3 `docs/release_drafts/*_NEXT.md` (notes, Discord text, the 0.7.0-0.7.3 review) were
  retired 2026-12-06 (git: `git show 8cbbef5a:docs/release_drafts/<file>`); the review's 3 MAJORs were fixed before
  0.7.3 (97f9d50, 18a74f2, d252657). Start the next notes from the previous release's GitHub notes and CHANGELOG.

## Run every offline test suite (one command)

`.venv/Scripts/python.exe -I tools/run_all_tests.py` runs all of them and prints a pass/fail table (about 10 min;
report with the failing suites' output tails in `work/all_tests_report.txt`). Groups: `py-*` (every `test_*.py` under
tools/hodlib, modloader, charhost, hodproxy, cotmmodule, nathanmodule, examples/wasm, test_make_package), `drawing`
(examples/draw_helpers), `hodsense` (`--selftest all`, `run --check` over the kits), `harness` (engine tests,
`run_all.ps1`, builds with MSVC, runs first, after build_prep.cmd), `browser` (`tools/run_suites.py`:
headless Edge suites for the Level Editor / Enemy Maker / Mod Loader pages, servers on free ports, stopped by PID).
Words select suites (`run_all_tests.py hodlib kits`), `--list`, `-j N`, `--no-browser`, `--no-harness`,
`--harness-nobuild`, `--timeout S`, `-v`. py-other also holds the catacombs_online kit test and `gen_charhost.py --check`. The harness group first runs `build_prep.cmd` (makes `out/test_bh_inject.exe` for test_wasminject.py; a word filter naming wasminject adds it). With `--no-harness` that suite uses an earlier build if there is one, else shows SKIP.
pre-check for the Opus max review. Don't run two at once (shared projects/ and temp folders).

## How a release is made (works)

1. A worktree from the previous release's tree (`git worktree add -b release/<ver> work/<name> <last release commit>`),
   cherry-pick the fixes; junctions for `toolchain/{clang+llvm-*, ffmpeg, webview2}` and `external`, copies of
   `toolchain/soundfonts/TimGM6mb.*`; for .hodmod builds also `recomps`, `work/cvhdmods_dl`, the CHD/ROM hard links,
   `paths.json`, `tools/bin/hodxex.exe`.
2. Version (`tools/hodlib/version.py`) and the CHANGELOG heading `## X (date)` on top; `touch` the guide PDF.
3. `build_exe.py`, `build_host.py`, `make_package.py` (main .venv python), `7z -mx=9`, `make_github_release.py`; the
   GitHub description and HOW_TO from the previous one's; Discord text under 2000 characters.
   **Now tested (the user's standing rule, 2026-12-05):** "if we stated something wasn't tested before, if we tested it
   now, mention it." The notes and the Discord text get a "Now tested" list, and the release's CHANGELOG section a
   `### Tested since <last release>` block (Unreleased keeps a running one): every item an earlier release called
   untested that has passed a test since. Check the earlier notes' untested lists against `game-test-results.md`.
   **Refresh the CHANGELOG's "not tried" words from the index** (user, 2026-12-06; `TODO_TRACKING.md` §9 Q3): the
   player-facing "not tried in the game yet" words stay on CHANGELOG lines, but `docs/research/TEST_STATUS_INDEX.md`
   is the truth. Before the build, run `py -3 -I tools/todo_check.py --strict` (0 flags), then make every Unreleased
   line's "not tried" words match its index row: drop them for a PASS row, keep or add them for an owed one. The
   notes' untested list comes from the index rows that are not closed.
   **make_package's tracked-data check** stops a build whose package lacks a data file the tools read (0.8.0: the move
   library, ROM enemy tables, hod_names.json, the FSB5 table): add the folder to build_exe `DATA` (a `.bin` file needs
   `DATA_FILES`: Nuitka's data-dir include skips `.bin`) or skip it in make_package `DATA_SKIP`. publish_snapshot refuses a
   file that spells the user name in a form the placeholder misses (0.8.0: an escaped one in a work/ harness).
4. Check the packaged Mod Loader on a game copy: `hodtools.exe loader-server --port <free port>` (confirm the
   listener PID is yours), `GET /api/state`; POSTs need `X-HoD-Loader: 1`.
5. Commit on the branch, then onto main as a patch: `git diff --binary` of the branch's commits, `git apply` in the
   main checkout, then `tools/safe_commit.py --patch` (`docs/research/TODO_TRACKING.md` §4.2). Copy the outputs to
   main's `dist/`.
6. Publish the source to GitHub (from the next release on; the user's choice, 2026-11-29). Run
   `.venv/Scripts/python.exe -I publish/publish_snapshot.py --ref release/<ver>`, check the new commit in `work/publish`,
   then add `--push` when the user says to push. The script makes one cleaned snapshot commit per release in
   `work/publish`; GitHub never gets this checkout's history. The repo is
   `github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools`. Each snapshot drops third-party files (`EXCLUDE`
   in the script) and replaces the Windows user folder with `<you>`, and the script refuses if the name is left
   anywhere. Add new third-party files to `EXCLUDE`. It also adds the license notice for other people's AI
   assistants (`publish/ai_notice/AI_LICENSE_NOTICE.md`) as `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`,
   `.windsurfrules` and `.github/copilot-instructions.md`. These go in the snapshot only, never in this checkout,
   where our own sessions would load them.
