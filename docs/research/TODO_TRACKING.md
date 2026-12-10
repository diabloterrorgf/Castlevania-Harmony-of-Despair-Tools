# To-do tracking and safe commits in the shared checkout

**Status 2026-12-06 ~21:30: migrated** (M1-M7 and M10 by the migration session, a9ed4fd3..da4da4be; M8's notes part
and M9's rule text are the coordinator's, M9 waiting for the user's approval). The ledgers are live: `TASKS.md`,
`TEST_STATUS_INDEX.md` (ID column), `KNOWN_BUGS.md` (`B-` ids); `todo_check.py --strict` gives 0 flags. The design
text below is unchanged. Two kinds of drift: To-dos have about 15 homes, and a closed
item stays open in the others. Commits drop or revert other sessions' work: about 12 repair commits since 11-30,
three of them on 12-06. Proposal: one ledger per kind, with ids, closed in the same commit as the work (§5). The
commit part (§4) is in use since 12-06 ~20:30: `tools/safe_commit.py`, its pre-commit hook and the `CLAUDE.local.md`
rule. Built and tested, not wired: `todo_check.py` and the guard `tools/guards/block_shared_index_git.py`. The user
decides the rest (§9) before the migration (§7).

## 1. Why

**To-dos.** Finished work gets recorded in one place, but the other copies still say "open":

- 2026-12-06: a session was briefed to build the WASM pure-function pool from the coordinator's §4. That work had been
  done since 2026-12-02 (`WASM_LOADTIME_COMPILE.md` §14). A Mod Loader item done on 2026-11-30 was still open in
  `MODLOADER_DLC_START_HERE.md` §5 (fixed in 9640405c).
- Until 2026-12-06 18:25, the coordinator's §3 table listed Enemy Maker "owed items 233-238, 207, 226/230/231". 207
  had passed (the owed file's "Results 2026-12-05" section), and so had 230 (online, runner 5, GT-2b3).
  `HOD_PROXY_START_HERE.md` §5 still lists "collision 226/230/231" at 56d30167. For 233-238 the sources disagree:
  - the 12-05 triage says "done later";
  - the Enemy Maker file and the coordinator say owed;
  - for 236, `game-test-results.md` itself says both "3 copies ... PASS" (12-03, runner 26) and "3 copies and a
    second stage start still owed" (12-05 00:06).
- In `owed-game-tests.md`, the marks of items 16, 19, 20, 207 and 246 still say "STILL OWED". Their PASS is only in a
  section at the end of the file.
- On 12-06, `KNOWN_BUGS.md` re-opened owed items 177/179 ("not run"), which the 12-05 triage had closed. Its "Any
  enemy as the boss: research started" line fell behind: the research was done in 0ac0f88c, and the build is now
  running.
- The top list of the notes file `AFTER_BATCH_1206.md` still has "game_cs is never incremented: remove". d3a324b7
  removed it, and the file says so only in a later paragraph.
- Memory `behaviour-api-status.md` says "spec v0.2-v0.30 ... the v0.21 build check lists what's left". The spec is at
  v0.52.

**Commits.** The checkout and git's index are shared by every session. Here is what each kind of mistake costs:

| What went wrong | Commits (the repair in brackets) |
|---|---|
| **Stale base.** The tree was built from an index read before another commit landed. `git commit` then took the newer HEAD as parent, so the new commit reverted that one. | 11-29 91967b7 reverted eed15d3 (4b7a551). 12-06 18:32:17: 751e7279 deleted the 1,700-line `hs_act.py` that 209499e5 had added 5 s earlier; main was moved from 751e7279 to the re-made dbfe06b4 17 s later, a ref rewrite that would have dropped any commit made on top in between. 12-06 18:42:05: cf2c9825 dropped 3 coordinator lines "(HEAD moved while it was committed)" (03a42cad). |
| **Swept in.** `git add` of a whole shared file, or another session's staging in the shared index, put that session's uncommitted lines into the commit. | 11-22 a6531e0; 12-04 d506cfd (48135e02); 12-06 80389fe0 (1dcb5f67) |
| **Stale copy.** A whole file was written from an older copy, so other sessions' lines were dropped or the file was emptied. | 11-30 b1ba9af (57d583bb); 12-01 6839ed2 (b6c65ab1), 4645875 (153ac708); 12-04 the patrol paths commit (df25bdfd); 11-30: three commits wiped 1,250 lines of test history and reverted a proxy commit (`CLAUDE.local.md`) |
| **Line endings.** A tool's write normalised a file's endings, so the whole file changed. | 12-01 165aa0cf, 6e5b257a, aa4b0b82 |
| **Shared-index side effect.** `git restore --staged` after a private-index commit undid another session's staging. | 12-06 proxy follow-ups (TEST_STATUS_INDEX.md) |

The rules exist: "private index from HEAD; commit only if HEAD unchanged" has been in memory since 2026-11-22.
`CLAUDE.local.md` has said "check `--stat`" since 11-30. Yet each of 9 start-here files carries its own copy of the
recipe (`git read-tree HEAD`, stage, plain `git commit`, then `git restore --staged`), and none of these copies closes
the race between reading HEAD and committing. At least four sessions wrote their own compare-and-swap scripts
(`work/game_testing/commit_section.py`, `work/gameport_build/commit.py`, and two scripts in old notes folders). Those
fixes stayed with the sessions that wrote them.

**The same cause, twice:** one thing has several free-text copies (an item's status, a commit recipe). Nothing checks
the copies against each other, so each session updates the copy it knows.

## 2. Where to-dos live today

| Place | Kinds held | Added by | Closed by | Copies | How it goes stale |
|---|---|---|---|---|---|
| Coordinator start-here status block | running work, gates | coordinator | coordinator, at each start/end | area files, notes | a session ends while the coordinator is busy; no link to the evidence |
| Coordinator §3 table, "Open there" column | owed checks and tasks per area | coordinator, copied from area files | nobody (no rule) | area files, owed file | copied once, re-synced by hand (above) |
| Coordinator §4 open tasks | tasks | coordinator | coordinator, if told | area files, notes | WASM pool: done 12-02, still briefed 12-06 |
| 13 area `*_START_HERE.md` open sections | tasks, owed numbers, known issues, decisions | area sessions | the area session, if it remembers; `~~struck~~` and kept | coordinator §3, owed file, KNOWN_BUGS | struck items pile up (Releases 6, Mod Loader 2); owed numbers copied |
| `TEST_STATUS_INDEX.md` (78 rows) | owed checks per feature, status words, evidence, "still not covered" | builder or check runner | check runner (its "How to use") | CHANGELOG, owed file, area files, KNOWN_BUGS | the only list with a closing rule and evidence |
| `owed-game-tests.md` (837 lines, 304 items) | owed checks (Enemy Maker, collision, patrol, hosts) | builder (append) | a "(tested ...)" mark in front, or a later "Results" section | coordinator §3, area files, KNOWN_BUGS, index | closings land at the end; marks contradict them |
| `game-test-results.md` (4,800 lines) | results (evidence) | runner | n/a | - | the only place some PASSes are; contradicts itself (236) |
| `KNOWN_BUGS.md` | bugs, limits, watch items, design items, owed checks from research docs | anyone | move to `KNOWN_BUGS_HISTORY.md` | RELEASES, area files | three kinds in one file; disagrees with the owed file (177/179) |
| CHANGELOG `## Unreleased` (30 of 102 lines say owed / not tried / untested) | changes, plus "not tried in the game" | the changing session | batch corrections (2a96487f) | index | a pass is written in the index, not on the line |
| specs and research docs (spec: 113 "owed"; 50 research files) | owed checks per version or finding | spec and research sessions | rarely | index, KNOWN_BUGS | "Game check owed" stays after the pass |
| `work/*/CHECKLIST.md` (5 kits, gitignored) | check procedures | kit builders | n/a | index "owed (kit)" | fine as procedures |
| notes folders (one per coordinator) | after-batch lists, follow-ups, queues, briefs | coordinator, sessions | an appended "DONE" paragraph | start-here, briefs | outside git; each coordinator starts a new folder; items close only at the bottom |
| memory (`MEMORY.md` + 56 files) | rules, facts, some status | sessions | rarely | start-here | status written into fact files |
| session briefs | the task | coordinator | the session's report | the source | written from a stale source (WASM pool) |

`py -3 -I tools/todo_check.py` reads the old owed numbers today. At 56d30167 it gives 33 leads:
- 5 items in `owed-game-tests.md` whose own mark says "still owed" while a later section passes them;
- 20 item numbers on 6 lines (`ENEMY_MAKER_START_HERE.md` :5 :73 :74, `HOD_PROXY_START_HERE.md` :95, the
  coordinator's §3 Enemy Maker row and `KNOWN_BUGS.md` :66) called owed although the owed file closes them;
- 8 open items with PASS rows in the results.

They are leads, not verdicts: for 233-238 the sources disagree, and only someone who reads the results can settle it.

## 3. How a commit goes wrong in a shared checkout

- **The race.** `git read-tree HEAD` (or the shared index) records a tree at time T0, and `git commit` writes a
  commit at T1 with parent = HEAD at T1. If another commit landed between T0 and T1, the new commit's tree lacks it,
  so the commit reverts it. "Check HEAD, then commit" narrows the window but does not close it. Commits here come
  seconds apart (18:24:56, 18:24:58, 18:25:03 on 12-06).
- **Shared staging.** The shared index belongs to nobody. Whatever is staged there when someone runs `git commit` goes
  in. Since private-index commits never update it, it drifts from HEAD: `git status` shows "MM" and "D " for files
  that are fine. A session that trusts it, or commits from it, reverts work.
- **Whole-file staging of a shared file.** The working file holds every session's uncommitted lines. Committing it
  whole commits theirs; committing a copy that lacks theirs deletes them.
- **Rewrites.** Amend, reset, or `update-ref` without an old value can drop commits others already built on.

## 4. Part A: the commit protocol

### 4.1 One way to commit in the main checkout: `tools/safe_commit.py`

```
py -3 -I tools/safe_commit.py -m "Subject" [-m "Body"] --file tools/new_thing.py \
    --grep-hunks "CHANGELOG.md=new thing" --closes T-editor-new-thing \
    --trailer "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Each attempt:
1. Sets `base` to the branch tip now.
2. Reads a fresh private index from `base`.
3. Stages only the named paths.
4. Runs the checks below.
5. Runs `git commit-tree <tree> -p base`, then `git update-ref <branch> <new> <base>`. Git refuses the second step
   if the branch moved after step 1.
6. If git refuses, starts again from the new tip (up to 6 attempts).

The tree is always "base + my changes", so a commit that landed meanwhile stays. This closes the race. The working
tree is never touched. Afterwards it sets the shared index entries of the committed paths to the branch tip as it is
then (not to its own commit: another commit on the same paths may have landed in between), so `git status` stays true
for them. Paths, `--patch` and `--msg-file` are read from the folder it runs in. Names with brackets, spaces or
non-ASCII letters work, because pathspecs are literal and `core.quotepath=off`.

How to name what goes in:
- **`--file PATH`:** the whole working file. Use it for new files and for files only you edit.
- **`--grep-hunks PATH=REGEX`:** for shared files (CHANGELOG, start-here files, logs, ledgers).
  - A line is yours when it matches REGEX. The tool starts from `base`'s copy of the file: your matching new lines go
    in, your matching base lines come out, and every other line stays as in `base`. Another session's added, removed
    or edited lines never go in, and lines missing from your copy are not deleted.
  - To edit a line of your own, REGEX must match its old text too. A task id in the row does.
  - Your new lines may meet changed base lines that don't match REGEX. Then it can't tell whose change those are, so
    it refuses and says so. You can make REGEX match them, wait for the other session's commit, or pass
    `--allow-mixed`, which keeps those base lines and adds yours next to them.
  - A changed block whose new lines only partly match REGEX is refused and shown (`+` matches, `?` doesn't): taking
    only the matching lines cut a new function (3dea1491, ed1459bc) and entries' next lines. `--whole-hunks` takes
    every changed block with a match whole, as in your working file, except base lines REGEX doesn't match: a block
    that would drop them is unclear as above (`--allow-mixed` keeps them); `--line-only` takes only the matching
    lines (when the `?` lines are another session's, added at the same spot).
  - `--list-changes PATH` shows the numbered changes first.
- **`--patch DIFF`:** a unified diff against HEAD. Renames and binary files work if the diff is made with
  `git diff --binary`. If HEAD moved and the patch no longer applies, it stops.
- **`--delete PATH`:** removes a tracked file.

Checks before the commit; each one refuses it:
- **The tree:** a path you did not name is staged (asserted; cannot happen).
- **Big loss:** a path loses at least 40 lines and more than twice what it gains (`--allow-removals N`).
- **Logs:** an append-only log (CHANGELOG, `game-test-results.md`, `*_HISTORY.md`) loses more lines than it gains.
- **Line endings:** a file whose lines all ended in LF, or all in CRLF, gets other endings (`--allow-eol`).
- **Ignored files:** a new path, from `--file` or `--patch`, is gitignored (`--force-ignored`).
- **Case:** a new path, or a folder on its way, differs from a tracked one only in case. Windows sees one file, and a
  tree with both can't be checked out there.
- **Python:** a staged `.py` file no longer compiles where its base copy did (only compiled, never run;
  `--no-py-check`).
- **Ledgers:** a trailer does not match the staged ledger (§5.4).

Exit codes: 0 committed, 1 nothing to commit, 2 refused, 3 the branch kept moving or a patch went stale. `--dry-run`
prints what would go in.

**The pre-commit hook.** `py -3 -I tools/safe_commit.py --install-hook` writes `.git/hooks/pre-commit`.
- It refuses a plain `git commit` in the main checkout, whatever runs it: a session, a script or a tool.
- `safe_commit.py` is not affected: it builds commits with `commit-tree`, which runs no hooks.
- Commits in linked worktrees pass.
- `HOD_ALLOW_PLAIN_COMMIT=1 git commit ...` is the emergency way through.
- It doesn't cover commands that commit without `git commit` (merge, cherry-pick, revert, am). The rules and the
  guard (§4.3) cover those.

**Tested** on a throw-away repo with `py -3 -I tools/test_safe_commit.py` (86 checks):
- the basics: a plain commit, trailers, the shared index refreshed;
- **the race:** a commit lands between commit-tree and update-ref; it retries, both commits are kept, and ours is on
  top;
- grep-hunks on a CRLF file with two sessions' lines at one spot and another change elsewhere: only ours goes in, the
  CRLF endings are kept, and the working file is untouched;
- grep-hunks next to other sessions' changes:
  - their removal next to my edit;
  - my edit next to theirs;
  - my row removal next to their new row;
  - my new row next to their rewritten row (refused as unclear);
  - `--allow-mixed`;
  - a block only partly mine refused and shown; `--line-only`, `--whole-hunks` (a new function goes in whole);
- the Python compile check: a cut function or a half-done file refused, a file already broken at base passes;
- an append-only log that lost lines is refused, and grep-hunks keeps those lines;
- refusals: removal, line endings (including LF lines put into a CRLF file), ignored, case clash, bad patch, nothing
  to commit, detached HEAD;
- a late index refresh is set to the tip;
- staged junk in the shared index is not committed;
- names with brackets, spaces and non-ASCII letters;
- paths and `--msg-file` from a subfolder, a UTF-16 message file included;
- a rename patch;
- a file without a final newline;
- the hook:
  - a plain commit is refused;
  - `HOD_ALLOW_PLAIN_COMMIT=1` and worktree commits pass;
  - safe_commit still commits;
  - a hook that isn't ours is not replaced;
- ledger trailers: refused while the row is open (or says NOT PASS), accepted once it is closed.

### 4.2 The rules that go with it

- **Main checkout:** commit only with `safe_commit.py`. The hook refuses a plain `git commit`, even with a private
  index: that recipe still reads its tree before it commits, which is the 751e7279 race. Never use `git add`, amend,
  stash, a reset that moves the branch or the working files, checkout, switch, restore of working files, clean -f,
  rebase, merge, pull, cherry-pick, or a ref update without an old value.
- **Big or long work goes in a worktree,** where git works as usual. It lands on main as a patch:
  1. `git -C <worktree> diff --binary main...HEAD > x.patch`;
  2. in the main checkout, `git apply x.patch`, which writes the working files and stops if they changed under it;
  3. `py -3 -I tools/safe_commit.py --patch x.patch -m ...`.

  Apply before you commit: a commit whose change the working files lack shows up as a revert in `git status`, and the
  next whole-file commit of those files undoes it. There is no merge into main: main is checked out in the main
  checkout, and a merge there writes the shared index and working tree.
- **Shared files:** edit with Edit, never Write the whole file. Commit them with `--grep-hunks` (or `--patch`).
- **A bad commit is fixed forward**, with a new commit made by `safe_commit.py`. Never rewrite main: a rewrite drops
  whatever landed on top meanwhile.
- **Nobody stages in the shared index.** `git reset -q` (index only, to HEAD; the working files are untouched) brings
  it back to HEAD. `git status` then shows only real changes, and the "staged reversals" a stale index shows are gone.
  The guard allows this index-only reset, and it is safe once nobody stages there. The coordinator runs it after M0,
  and again whenever `git status` shows staged entries.
- **The recipe has one home:** this section and the helper's help text. The 9 start-here copies become a one-line
  pointer.

### 4.3 The guard (optional, the user wires it)

`tools/guards/block_shared_index_git.py` is a PreToolUse hook, like the driver guard. In this project's main checkout
it refuses the commands below. Linked worktrees, and other clones inside the project (`work/publish`,
`work/cvhdmods_pr`), are not checked.
- every plain `git commit`, even with a private index (`HOD_ALLOW_PLAIN_COMMIT=1` lets one through), plus amend and
  `--no-verify`;
- `add` / `rm` / `mv` / `read-tree` / `update-index` / `apply --cached` without a private `GIT_INDEX_FILE`;
- stash (except `list` and `show`), and a reset that moves the branch or the working files. An index-only
  `git reset -q [HEAD] [PATHS]` passes;
- checkout, switch, checkout-index, restore of working files, `clean -f`, rebase, merge, pull, cherry-pick, revert
  and am;
- `update-ref` without an old value, `symbolic-ref` with a target, and forced branch moves;
- the Write tool on an existing shared log or ledger.

It reads commands the way the shells do:
- quotes, heredoc and here-string bodies, and comments;
- `$(...)` and backticks;
- `bash -c`, `powershell -Command`, `cmd /c`;
- loops, and subshells, so a `cd` inside one ends with it;
- `pushd` / `popd`, a redirection after `cd` (`cd work/publish 2>/dev/null`), and Git Bash `/c/...` paths.

A place it can't work out, such as `cd $VAR` or `Set-Location (Join-Path ...)`, counts as the main checkout, so it
fails safe there.

It catches mistakes, not intent: the pre-commit hook is the backstop. Read-only git commands pass, and an error inside
the guard lets the call through. Its self-test passes 132 cases (`--selftest`).

To wire it, add to `.claude/settings.json`: PreToolUse, matcher `Bash|PowerShell|Write`, command
`py -3 -I tools/guards/block_shared_index_git.py`. Until then it is only a file.

## 5. Part B: to-dos

### 5.1 One home per kind

| Kind | What it is | Its one home | Id |
|---|---|---|---|
| Task | work to build, fix, clean up or decide in the project | `docs/start_here/TASKS.md` | `T-<area>-<slug>` |
| Idea | worth doing some day, not planned | `TASKS.md`, status `idea` | `T-<area>-<slug>` |
| Needs the user | a task waiting on the user's decision or action | `TASKS.md`, status `needs user: <question>` | `T-<area>-<slug>` |
| Owed check | a game, boot, two-PC or static check of something built | `docs/research/TEST_STATUS_INDEX.md` | `C-<area>-<slug>` (old owed items: `C-em-<n>`) |
| Bug | a defect seen; also accepted limits and watch items | `docs/research/proxy_notes/KNOWN_BUGS.md` | `B-<area>-<slug>` |
| Result | what a check showed | `game-test-results.md` (log) + the `C-` row's Evidence | - |
| Change | what changed, for players | `CHANGELOG.md` | - |
| Decision | what the user decided | the area start-here "User decisions"; project-wide rules in memory | - |

Areas follow the start-here files:
- `coord`, `release`, `proxy`, `api` (the behaviour API), `editor`, `em` (the Enemy Maker);
- `loader` (the Mod Loader and DLC), `music`, `soundmem`, `charmods`, `dana`, `timelimit`, `charview`;
- `sense` (Game-sense), `online`, `docs`.

A new area needs a start-here file first. Slugs are a few short words (`T-proxy-bounded-waits`,
`C-api-textures-ingame`). They need no counter, so parallel sessions can't take the same number, and the check script
reports any duplicate.

### 5.2 Row formats

**`TASKS.md`:** a 3-5 line status, then one `## <area>` section per area, which spreads out the places where rows are
added. Each section holds this table:

```
| ID | Pri | Status | Task | Done when | Links |
|---|---|---|---|---|---|
| T-proxy-bounded-waits | 2 | done 2026-12-06 | Bounded waits on the 4 locks held across game calls | harness suites pass; C-proxy-bounded-waits-boot added | work/proxy_followups_1206/BOUNDED_WAITS_PLAN.md |
| T-sense-ship-in-tools | 1 | doing ship-game-sense-in-hod-t | Game-sense in HoD Tools.exe | package builds; C-sense-package-run added | ... |
| T-api-icon-merge-capability | 3 | needs user: still wanted as a Lua/WASM call? | ... | ... | ... |
```

- **Pri:** 1 now, 2 next, 3 later, `-` for ideas. The coordinator (or the user) sets it.
- **Status:** `open`, `doing <session name>`, `blocked: <what, with its id>`, `needs user: <question>`, `idea`,
  `done <date>` or `dropped <date>: <why>`.
- **Done when:** one line a reviewer can check. Work that ends in a build names the check it leaves ("C-x added").
- `TASKS_HISTORY.md` takes swept done and dropped rows.

**`TEST_STATUS_INDEX.md`:** gains an `ID` first column. Its status words, Evidence and "Still not covered" columns
stay as they are. The open old owed numbers become rows `C-em-<n>`. A check with sub-parts is one row, and its "Still
not covered" cell holds what is left.

**`KNOWN_BUGS.md`:** three sections, Open, Accepted limits and Watch items. Each bullet starts with
`**B-<area>-<slug>**`. Limits and watch items are "standing": neither open nor closed.

### 5.3 Life of an item

| Step | Who | When | What changes |
|---|---|---|---|
| Add | any session that finds the work | in the commit where it is found | a new row. A follow-up out of scope is a row, not a "Left:" paragraph in a note or start-here file |
| Start | the coordinator | when it briefs a session | status `doing <session name>`; the brief names the id |
| Close a task | the session that finishes it | **in the same commit as the work** | status `done <date>`, `--closes T-x`; follow-ups as new rows; owed checks as new `C-` rows |
| Close a check | the session that ran it | in the commit of its `game-test-results.md` section | the row's Status, Evidence (the section heading), "Still not covered"; `--checked "C-x PASS"` (or PARTIAL / FAIL). A FAIL adds a `B-` bullet |
| Fix a bug | the session that fixes it | in the commit of the fix | the bullet moves to `KNOWN_BUGS_HISTORY.md`; `--fixes B-x` |
| Drop | the user, or the coordinator on the user's word | when decided | `dropped <date>: <why>` for a task; a bug or limit moves to history; `--drops <id>` |
| Reopen | whoever finds it not done | when found | back to `open`, with why; `--reopens <id>` |
| Sweep | the outgoing coordinator | at each handover | done and dropped rows older than a day move to `TASKS_HISTORY.md`; `todo_check.py` is clean |

The coordinator never closes a row on a report alone. It closes what a commit shows (`todo_check.py --item <id>`).
Work on a branch or in a worktree closes its row on that branch, and the merge brings the closed row along.

### 5.4 Trailers: the evidence link, checked at commit time

`safe_commit.py` writes the trailers from its flags:
- `Closes: T-x`
- `Checked: C-x PASS` (or PARTIAL / FAIL)
- `Fixes: B-x`
- `Drops: <id>`
- `Reopens: <id>`

It also checks them against the staged ledgers:
- `--closes`, `--fixes` and `--drops` need the row closed (or moved to history) in the files being committed;
- `--checked "C-x PASS"` needs the staged row to say PASS as a word (not "NOT PASS") and to read closed. PARTIAL and
  FAIL only need the word;
- an unknown id is refused.

So "close in the same commit" is enforced, not only asked for. `todo_check.py` reads the trailers back:
- a row still open after a closing trailer is flagged as STALE;
- a later `Reopens:` cancels an older close;
- a PARTIAL or FAIL closes nothing, and it replaces an older PASS for the same id (a regression).

### 5.5 What every other file may say

Other files point at ids. They never keep their own list of open items, and they never put a status word ("owed",
"open", "still") next to an id; only the ledgers say that.

- **The coordinator start-here:**
  - The status block names running sessions with their ids.
  - §3 drops the "Open there" column, which was the stalest copy.
  - §4 becomes one line: "Open work: `TASKS.md` (Pri); owed checks: `TEST_STATUS_INDEX.md`; bugs: `KNOWN_BUGS.md`;
    run `tools/todo_check.py`."
- **Area start-here files:**
  - The status block may name the one or two ids that matter now.
  - The open section becomes one line: "Open: `TASKS.md` ## <area>; checks: `C-<area>-*`; bugs: `B-<area>-*`."
  - "User decisions", standing rules and how things work stay.
  - "Known issues" bullets move to `KNOWN_BUGS.md`.
  - The commit recipe becomes "Commits: `tools/safe_commit.py` (`TODO_TRACKING.md` §4)".
- **CHANGELOG:**
  - What changed, for players, with no ids.
  - "Not tried in the game yet" is player information, not the to-do.
  - The release session refreshes those words from the index at release time, so a check session edits one file
    instead of two.
- **game-test-results.md:** results only. A section's title names the ids it checked.
- **owed-game-tests.md:** frozen after the migration. A header line says its open items are `C-em-<n>` rows. Nothing
  is deleted.
- **Specs and research docs:**
  - New owed checks are `C-` rows, written in the doc as "Game check: `C-api-<slug>`".
  - The old "owed" lines stay as history.
  - One line at the top says "status of every check: `TEST_STATUS_INDEX.md`".
- **Kit checklists:** procedures. The `C-` row names the kit in Evidence.
- **Notes folders:**
  - Briefs, handovers and findings.
  - A to-do written there is also a row, or it is not a to-do.
  - "After the batch" lists become rows with `blocked: <condition>`.
- **Memory:** rules, preferences and lasting facts, never status. When a memory needs one, it points at an id.
- **Briefs:** name the ids (§8.2).

### 5.6 How the coordinator and briefs read it

- **Shift start and handover:** `py -3 -I tools/todo_check.py --notes <notes folder>`. Each flag is fixed in its
  ledger or sent to the session that owns it.
- **Choosing work:** `py -3 -I tools/todo_check.py --open [--area A]`, sorted by Pri.
- **Before a brief:** `todo_check.py --item <id>` prints the row and every commit that names the id. A `Closes:`
  commit means the work is done, so do not brief it. This is the check that would have caught the WASM pool.
- **Before a test window:** the owed list is the index rows whose status says owed. Nothing else counts.
- **Before a release build:** `todo_check.py --strict` returns 0, and the notes' "untested" list comes from the index.

### 5.7 The check script

`tools/todo_check.py` is read-only, uses only the standard library, and exits 0 unless `--strict`.

- **Part 1 (ledgers):** flags duplicate ids; rows still open after a closing trailer; trailers naming unknown ids;
  ids in start-here files, the ledgers and a notes folder that no ledger has ("dangling"); and lines that call a
  closed id open. History files count as known closed ids.
  - Tested on a throw-away repo (`py -3 -I tools/test_todo_check.py`). Flagged as they should be: a duplicate, a
    stale task, a stale check (PASS after PARTIAL), a stale bug under a sub-heading of Open, an unknown trailer id,
    a dangling id, and a pointer to a closed id.
  - No false flags for a swept task, a fixed bug, a reopen, or a regression (FAIL after PASS).
- **Part 2 (legacy, today):** reads the old owed numbers (§2). It goes away once `owed-game-tests.md` is frozen and
  no start-here line quotes its numbers.
- **Limits:** CHANGELOG lines carry no ids, so the script can't match them. The closing commit ties the line and the
  row together instead. Part 2 is text matching, so it gives leads only.

## 6. Why this shape

- **The test index already works:** it has a closing rule, an evidence column and a "still not covered" column.
  Making it the one owed list removes the second and third lists instead of adding a fourth.
- **Ids instead of numbers:** numbers needed a counter and were copied as bare ranges ("233-238") that nothing could
  check. A slug id reads well in a brief, and a script can find it.
- **Close in the same commit, checked by the committer:** the session that knows the item is done is the one making
  the commit. A later "sync" step is the one that gets skipped.
- **Compare-and-swap instead of "check HEAD first":** the check and the commit are one step in git
  (`update-ref <new> <old>`), so the commit has no window left. The shared index refresh afterwards is a separate step,
  so it reads the tip again rather than trusting its own commit. Rules alone did not hold: the memory rule existed
  from 11-22 on, and 9 more repairs followed. So the pre-commit hook enforces it.
- **Pointers, not copies,** for items and for the commit recipe alike: a pointer can't go stale.
- **Not chosen:**
  - An issue tracker: GitHub issues would publish internal notes and need network access in every session.
  - One file for every kind: tasks, checks and bugs need different columns and different closers.
  - A sync script that rewrites the copies: it would edit files other sessions are editing.
  - A worktree for every session: that is right for big work, but too heavy for the many small doc commits here.

## 7. Migration plan (after the user's OK, and after the start-here trim sweep is done)

One migration session. Opus medium decides the items whose evidence disagrees; Sonnet agents do the mechanical
steps. Each step is its own `safe_commit.py` commit.

**Freeze first.** M3-M7 rewrite files that other sessions append to while they work. Before each of those steps:
1. The coordinator tells the running sessions which files are frozen until the step's commit.
2. The migration session checks that `git diff HEAD -- <those files>` is empty, or commits around the other sessions'
   lines with `--grep-hunks`.
3. It re-reads the files from disk.

| Step | Work | Files | Who |
|---|---|---|---|
| M0 | Adopt the commit protocol first: `safe_commit.py --install-hook`; the `CLAUDE.local.md` commit and session-end blocks (§8.1); the common brief rules; the guard wired if the user wants it; then `git reset -q` once (§4.2). Every later step commits with the helper. **Done 12-06:** the hook, the commit rule and the session-end rule. **Open:** the brief rules (§8.2) and the guard | `.git/hooks/pre-commit`, `CLAUDE.local.md`, `.claude/settings.json` (user) | coordinator, user |
| M1 | Create `TASKS.md` (status, area sections, empty tables) and `TASKS_HISTORY.md` | 2 new files | Sonnet |
| M2 | Seed task rows. Sources: the coordinator status block and §4, the 13 area open sections, `KNOWN_BUGS.md` "Open design items", and the notes `AFTER_BATCH_1206.md`, `proxy_followups_1206.md` and `API_ROUND2_MERGED_1206.md` follow-ups. Each candidate is checked against `git log` and CHANGELOG first; done ones are not copied | `TASKS.md` | Sonnet gathers; Opus medium sets status and Pri |
| M3 | Freeze; add the `ID` column to the index's 78 rows; add rows for `KNOWN_BUGS.md` "Untested carried" and "Owed checks listed only in research docs" (one row per doc section) | `TEST_STATUS_INDEX.md` | Sonnet |
| M4 | Freeze; move the still-open owed items in as `C-em-<n>` rows. Sources: the 12-05 triage's "still owed" and "needs the user" lists, items 265-303 (added after it), and the `todo_check.py` leads. Each item's verdict comes from `game-test-results.md`; a part-pass keeps a row for the rest | `TEST_STATUS_INDEX.md` | Sonnet reads; Opus medium decides mixed ones |
| M5 | Freeze `owed-game-tests.md` with one header line; nothing deleted | `owed-game-tests.md` | Sonnet |
| M6 | Freeze; put `B-` ids on the remaining bullets; take out the moved sections; bring in the area files' "Known issues" | `KNOWN_BUGS.md` | Sonnet |
| M7 | Pointers: the 13 area open sections and the 9 commit recipes become pointer lines, and status blocks cite ids. The coordinator §3 drops "Open there" and §4 becomes the pointer. `RELEASES_START_HERE.md` gets the "untested words from the index" step, and the spec gets its top line | 13 `*_START_HERE.md`, `MULTI_INSTANCE_HARNESS.md`, `BEHAVIOUR_API_SPEC.md` | Sonnet |
| M8 | Memory: the status parts of `release-review-loop.md` and `behaviour-api-status.md` become pointers; `partial-commits-shared-files.md` points to §4; the `MEMORY.md` lines are updated. The notes folder's open lists get "moved to TASKS.md <date>" | memory files, notes | coordinator |
| M9 | The to-do rules (§8.1, second block) and the brief template (§8.2), once the user approves the text | `CLAUDE.local.md`, the common-rules note | coordinator |
| M10 | Check: `todo_check.py --strict` gives 0 flags (Sonnet); the coordinator runs `git reset -q` if `git status` shows staged entries (§4.2); one Sonnet review of the migration (docs: one round) | - | Sonnet, coordinator |

Size: about 60-80 task rows, 40-60 new check rows and about 25 bug bullets. M0, M1 and M5 touch no file the trim
sweep edits, so they can go first. M0 also helps everyone at once, even if the to-do part waits.

## 8. Proposed rule text (not applied; the user decides)

### 8.1 For `CLAUDE.local.md`

The commit block replaces today's "Shared files are appended to" bullet:

> **Commits in the main checkout go through `tools/safe_commit.py`** (user, <date>; `docs/research/TODO_TRACKING.md`
> §4). It builds your commit on the current tip and lands it only if the tip did not move, so it can't revert anyone.
> A pre-commit hook refuses a plain `git commit` there, even with a private index.
> - Files only you edit: `--file`. Shared files (CHANGELOG, start-here, logs, ledgers): `--grep-hunks PATH=REGEX`
>   (only lines that match are yours; to edit a line, match its old text too). Edit shared files with Edit, never
>   Write them whole.
> - Never `git add`, amend, stash, a branch-moving reset, checkout, restore of files, rebase, merge, or a rewrite of
>   main. Fix a bad commit forward. Big work goes in a worktree and lands as a patch (§4.2).
> - If it refuses, read why: a removal, line-ending or "unclear" refusal usually means your copy lost someone else's
>   lines, or another session is changing lines next to yours.

The session-end block (it adds the commit and ledger checks to the user's 12-06 rule):

> **When your task is done, report and wait; never rename yourself "DELETE ME"** (user, 2026-12-06).
> - The commit that finishes the work closes your row (`--closes T-x` and the other trailers). Your report to the
>   coordinator names the commit and the ids you closed and added.
> - Then wait. Before giving the OK, the coordinator checks three things:
>   - `py -3 -I tools/todo_check.py --item <id>` shows the item closed;
>   - the commit is on main;
>   - `git status` shows nothing of yours left uncommitted.
> - Only after that OK does the session, or the coordinator, rename it `DELETE ME - <title>`.

The to-do block:

> **To-dos have one home each, with an id** (user, <date>; `docs/research/TODO_TRACKING.md` §5).
> - Tasks and ideas live in `docs/start_here/TASKS.md` (`T-<area>-<slug>`). Owed checks live in
>   `docs/research/TEST_STATUS_INDEX.md` (`C-...`). Bugs live in `docs/research/proxy_notes/KNOWN_BUGS.md` (`B-...`).
> - Every other file points at ids and never keeps its own open list: start-here files, CHANGELOG, specs, notes,
>   memory and briefs.
> - Close your row in the same commit as the work: `--closes T-x`, `--checked "C-x PASS"` or `--fixes B-x`. New work
>   you find is a new row, not a note.
> - Before you start or brief an item, run `py -3 -I tools/todo_check.py --item <id>`. If a commit closed it, stop and
>   tell the coordinator.

### 8.2 For briefs (the common-rules note and each brief)

> - **Your item:** `T-<area>-<slug>` in `docs/start_here/TASKS.md` (done when: <its Done when>). First run
>   `py -3 -I tools/todo_check.py --item T-...`. If a commit already closed it, report that and stop.
> - **Commit** with `py -3 -I tools/safe_commit.py`. In the commit that finishes the work:
>   - set the row to `done <date>` and pass `--closes T-...`;
>   - add the checks you owe as `C-` rows, the bugs you saw as `B-` bullets, and follow-ups as `T-` rows.
>   Your report lists the commit and the ids you closed and added.
> - **When done,** report to the coordinator and wait for its OK. Never rename yourself "DELETE ME"; only after the
>   OK does the session, or the coordinator, rename it.

## 9. Questions for the user

1. **Guard:** the commit protocol (§4.2) is in use since 12-06 ~20:30: the hook is installed, and `CLAUDE.local.md`
   makes `safe_commit.py` the rule. Should the guard be wired too (`.claude/settings.json`)?
2. **Homes:** tasks and ideas in a new `docs/start_here/TASKS.md`; owed checks in `TEST_STATUS_INDEX.md`, which
   freezes `owed-game-tests.md` as history; bugs stay in `KNOWN_BUGS.md`. Agreed?
3. **CHANGELOG "not tried" words:** keep them as player information, refreshed from the index at each release, or
   drop them from Unreleased lines?
4. **Memory without status:** trim the status parts of `release-review-loop.md` and `behaviour-api-status.md` to
   pointers (M8)?
5. **Shared index:** the coordinator runs `git reset -q` (index only, to HEAD) after M0 and whenever staged entries
   show up (§4.2)?

**Answers (user, 2026-12-06, in chat to coordinator 15; all approved):**
- **Q1 guard:** wired. At the user's ask the coordinator put both hooks (driver guard and
  `block_shared_index_git.py`) in the user-level `~/.claude/settings.json`, tested live (2026-12-06).
- **Q2 homes:** agreed. Tasks and ideas in a new `docs/start_here/TASKS.md`; owed checks in `TEST_STATUS_INDEX.md`;
  `owed-game-tests.md` frozen as history; bugs stay in `KNOWN_BUGS.md`.
- **Q3 CHANGELOG:** keep the "not tried" words for players, refreshed from the index at each release (M7 adds the
  step to `RELEASES_START_HERE.md`).
- **Q4 memory:** done by the coordinator (M8's memory part).
- The migration (M1-M7, M10) runs in one session; M8's notes part and M9 stay with the coordinator, and M9's rule text
  waits for the user's approval.
