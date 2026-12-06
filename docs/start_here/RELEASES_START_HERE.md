# Releases and release fixes: start here

**Status 2026-12-06 ~04:40 KST: latest published release is 0.8.1-SUPERALPHA** (GitHub `v0.8.1-SUPERALPHA`, prerelease;
snapshot dcfeae1; assets zip, 7z and `HoD-Editor-0.8.1-SUPERALPHA-update-over-0.8.0.zip`). Branch
`release/0.8.1-superalpha` 3d6a9678 (worktree `work/release081`, junctions inside). Proxy md5 909112a7 (game-checked by
the gabriel session, unchanged since 5101c434). Owed: two players on two PCs online. The instance roster-rows fix
(2319b365) passed its game check (3e73242a); notes on GitHub updated. v0.7.2 stays on GitHub. Git Bash `sed -i` strips CHANGELOG.md's CRLF.
A new release needs a new OK from the user.
Test status of every feature once called untested: `docs/research/TEST_STATUS_INDEX.md` (check it before re-testing).

History: RELEASES_HISTORY.md (old status, handover, releases table 0.5.1-0.8.1, what was wrong in 0.5.x, not-tested list, release gate 2026-12-01).

**2026-12-02: Dana's five mods no longer ship** (the user: fixes go to Dana as pull requests). From the next release: make_package refuses them and make_github_release no longer strips them; built into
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


**Compiled WASM tier (2026-12-01):** the next release ships it (user rule met: in-game B5 >= 2x). `build_exe.py`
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
in with a private index; main's CHANGELOG keeps `## Unreleased` on top and gets the release section under it.

## Open tasks

- **Known minors** (all open bugs and limits: `docs/research/proxy_notes/KNOWN_BUGS.md`): ~~an installed package that ships `data/item/icon/iconNN_*.dds` hides the base-sheet card icon
  without a note~~ (note exists since bd256f47, test added 2026-12-06); ~15 rarely used mlscv symbols (∞ ≠ ≤ ≥ ...)
  move cells and lose a little smoothing; ~~`resrecipes.code_hash` keys by file names only in the compiled
  program~~ (fixed 2026-12-06: build_exe writes `code_hash.txt` next to hodtools.exe, code_hash() reads it); ~~`status()` refuses a broken install that still has a placed
  library~~ (fixed 2026-11-30).
- **Given to other sessions:** the item icon-sheet merge must be a capability of the Lua/WebAssembly behaviour API
  (user: "make sure the new LUA/WebAssembly version can and does it"; not re-checked 2026-12-06, carried in
  `docs/research/proxy_notes/KNOWN_BUGS.md` "Open design items"); ~~Nathan's CotM card icon can use `item_icons`~~
  (done: `rom-icon` `AAME`, game-tested, CHANGELOG "Item icons from Circle of the Moon and Rusty").
- **Release drafts:** the 0.7.3 `docs/release_drafts/*_NEXT.md` (notes, Discord text, the 0.7.0-0.7.3 review) were
  retired 2026-12-06 (git: `git show 8cbbef5a:docs/release_drafts/<file>`); the review's 3 MAJORs were fixed before
  0.7.3 (97f9d50, 18a74f2, d252657). Start the next notes from the previous release's GitHub notes and CHANGELOG.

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
   **make_package's tracked-data check** stops a build whose package lacks a data file the tools read (0.8.0: the move
   library, ROM enemy tables, hod_names.json, the FSB5 table): add the folder to build_exe `DATA` (a `.bin` file needs
   `DATA_FILES`: Nuitka's data-dir include skips `.bin`) or skip it in make_package `DATA_SKIP`. publish_snapshot refuses a
   file that spells the user name in a form the placeholder misses (0.8.0: an escaped one in a work/ harness).
4. Check the packaged Mod Loader on a game copy: `hodtools.exe loader-server --port <free port>` (confirm the
   listener PID is yours), `GET /api/state`; POSTs need `X-HoD-Loader: 1`.
5. Commit on the branch, then onto main with a private index (`GIT_INDEX_FILE`, `read-tree HEAD`, `checkout <commit>
   -- <paths>` or `add`, commit, `restore --staged`). Copy the outputs to main's `dist/`.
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
