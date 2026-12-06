# CVHDmods support: start here

**Purpose.** Make DanaCrysalis's Harmony of Despair mods (https://github.com/DanaCrysalis/CVHDmods: Shield Rod,
Familiars, Glyphs, Nathan, Catacombs) work through the Mod Loader on Wrexxial HarmonyRecomp v0.6.0.
- **No copyright:** a mod never carries another game's files. The Mod Loader takes them out of the player's own disc
  or ROM.
- **No install changes:** nothing in the game install is ever changed.

Dana has given permission to port, clean up and fix the mods; the repo has no LICENSE file.

**Full detail:** [docs/research/CVHDMODS_PLAN.md](../research/CVHDMODS_PLAN.md). Read §10 (decisions) and §8 (phases)
first.

**Status (2026-12-05, checked on HEAD):**
- Dana's five mods no longer ship (2026-12-02): `tools/dana_mods/`, never packaged; fixes go to Dana as pull requests. Ports shipped in 0.5.0-0.5.2-SUPERALPHA.
- Behaviour API spec v0.2-v0.30 settled (v0.21 done 2026-11-29); engine is the HoD proxy session's (`HOD_PROXY_START_HERE.md`).
- The `.hodmod` `behaviour` block, parser and loader parts are built and shipping (behaviour mods since 0.5.4/0.6.0); the 2026-12-05 build check under v0.21 lists what is still to build. The old "Next" plan is in `CVHDMODS_HISTORY.md` (moved 2026-12-06).
- History (older status, open questions): `CVHDMODS_HISTORY.md`.

## Decisions (user)
- **Runtime only.** New files may be added to the install folder. No existing file may change, even temporarily,
  except the DLC list. Edits to game files are served at run time by the HoD proxy's file redirect (M1). Dana's
  packages install the way chapters do.
- **Dana's C++ is ported as little as possible.** Try, in order:
  1. game data (recipes);
  2. `.hodmod` memory patches;
  3. calling the game's own functions;
  4. proxy features, entered through 14-byte jumps written in memory (M4).

  Each port starts with a written design review.
- **Inputs:** what Dana supports (USA SotN disc, USA CotM ROM, USA OoE ROM), plus CHD for the SotN disc. JPN SotN
  discs come later, if there's time.
- **Sounds:** our own Python ports; no helper programs. CotM audio is deferred.
- **Packages:** not merged; the Mod Loader assigns numbers on the fly.
- **Resources folder:** `loader_data/hodmods/<id>-RESOURCES-<hash>`, deleted only when the mod is deleted.
- **First targets:** the SotN mods (Shield Rod, then Familiars).
- **Set code:** includes resource variants, and the proxy feature build when M4 is used.
- **`MARKUP_AND_BUILD.md`** (a .hodmod authoring guide for other people's AIs) is the very last step, after the
  integration.

## Behaviour API: Lua + WebAssembly mods (the current work)
The user (2026-11-25): mods bring their own behaviour without a rebuild, as markup, not native code; "Let's support
both LUA and WebAssembly"; "Nothing that is specific to that attack, character or spell should be hard-wired in our
engine." Icon sheets: "make sure the new LUA/WebAssembly version can and does it."
- **Spec:** `docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md`, the v0.2 body then amendments v0.3-v0.23 (later
  override earlier). All settled; v0.23's section and STATUS are at the end. `V021_HANDOVER.md` there maps each of
  Dana's and Charlotte's mods onto the API (§5) and the order of work (§7).
- **Evidence** (same folder): the three `INVENTORY_*.md`, `FIELD_CATALOGUE.md`, `RESEARCH_WASM_RUNTIME.md`,
  `BEHAVIOUR_API_DRAFT.md`, `NATIVE_MODS_PLAN.md`; Charlotte drafts in `CHARLOTTE_MODS_LUA_DRAFT.md` (update its §1 to
  v0.21's script-free form and its §3 table header when the docs are written).
- **Who builds what:** engine = the HoD proxy session (`HOD_PROXY_START_HERE.md` §8). This area: the `.hodmod`
  `behaviour` block (scripts, data, checks, state rules, motions, icons, claims), its parser and checks in
  `tools/hodlib/hodmod.py`, the loader's start-build parts (rows, the icon and frame merge of v0.21 G into the
  loader-owned `hod-icons` package, `behaviour/icons.json`), build-time checks, `hodmod test`, the author docs.
- **Open:** the measurements once listed here (budgets with large scripts and 6 players, engine-wide caps, stack
  headroom, the hazard kill-byte lock, enemy AI online, call overlap) are carried in
  `docs/research/proxy_notes/KNOWN_BUGS.md` "Not re-checked" (2026-12-06). The old step plan is in the history file.

## Notes and side files
- CVHDmods working notes, copied from the side-notes folder: `docs/research/cvhdmods_notes/`. That covers:
  - pending changelog text, the Catacombs mod enemies, Nathan's DSS numbers and sounds;
  - the 0.5.0 changelog draft, known bugs and "Nathan can't install" investigation were retired 2026-12-06: their
    verdicts and facts are in `docs/research/proxy_notes/KNOWN_BUGS_HISTORY.md`;
  - the 2026-11-23 overnight notes.
- Not copied: `NATHAN_DSS_HEADERS/` (2.2 MB of headers generated from Dana's assets; remade by the tools).
- Side-notes folder (other sessions' notes too):
  `%APPDATA%\Claude\side-session-notes\local_c47badf5-ccb1-446a-9e12-c0ecf4d1d9b7\`; the proxy session's is
  `...\local_dff61272-9645-448b-883a-2cf0aaed6dc1\`.

## Rules
- No exe or runtime rebuilds; the proxy is the only native code, and the HoD Proxy session owns it.
- No game launches without the user's go-ahead (or an agreed test window via `Desktop\COMPUTER_TEST_LOCK.md`).
  Close the game and servers by PID.
- Ask before committing.
- Reviews: as `MAIN_COORDINATOR_START_HERE.md` §5 (since 2026-11-28):
  - code that ships: one high reviewer (Sonnet) on each change's diff, until 2 clean rounds, at most 3; the max
    reviewer (Opus) runs only when reviewing to ship a build, over every change since the last release;
  - docs and specs: one Sonnet reviewer, one round.
- Token budget: helper agents on Sonnet; one fresh session per task, started from these files.
- Never edit or hook base-game enemy AI (clones and gameplay interactions such as hitting or blocking are fine).
- Line endings: LF, except CHANGELOG.md (CRLF).
- Never run downloaded binaries. **Dana's repo** is a zip and an extracted copy in `work/cvhdmods_dl/`: source only,
  never executed. **MAME CHD reference sources** are in `work/mame_ref/`.
