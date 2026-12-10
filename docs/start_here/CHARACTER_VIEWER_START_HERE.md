# Character Viewer: start here

**Status 2026-12-06:** the Characters page (`/characters`) shows the 12 base characters and installed host characters
(states, motions, boxes, voices, SE, weapons with art and swing SE). New offline (design 9.1-9.2): no "computed" sounds
left (Dual Crush by partner), every character's swing per weapon (Alucard's by index, two hands), and host characters'
weapons (package row, overlay rows). Offline tests pass. Checks: `C-charview-*` in `docs/research/TEST_STATUS_INDEX.md` (cases in `work/charviewer_1206/CHECKLIST.md`).
History: `CHARACTER_VIEWER_HISTORY.md`.

## Files

- Design and facts: `docs/research/CHARACTER_VIEWER_DESIGN.md` (sources, gaps, data model `hod-charview/1`).
- Server side: `tools/hodlib/charviewer.py` (routes `/characters`, `/api/charview/{list,data,sheet,sound,weapons,weapon,weaponsheet}`, wired into
  `tools/modloader/modloader.py` next to modview; the button is `btn-characters` in `tools/modloader/static/index.html`).
- Our facts: `tools/hodlib/charviewer_states.json` (state ids, names, motion and voice ids per character from
  `docs/research/charhost/*_TEMPLATE_RE.md` section 4.3; ships through `tools/build_exe.py` DATA_FILES). The module's
  motion table, voice table and voice bank name are read from the player's own module (templates' rvas, `hodxex.exe`).
- Module scan (dev tool, needs capstone): `tools/charhost/scan_charview.py --write` refreshes the `"scan"` blocks
  of `charviewer_states.json` (states' vtables, code sounds, motions, weapon_motions; swing SE rule per character).
- Page: `tools/editor/static/charviewer.{html,js,css}`; the shared clock `spriteanim.js` (also the Enemy Maker's);
  the shared sheet maker `hodlib/sprites.sheet` (also `editor/enemymaker._sheet_of`).
- Tests: `tools/hodlib/test_charviewer.py` (scanners, tables, base data, a custom character in a temp mod folder);
  `tools/modloader/test_charviewer_page.py` (headless Edge, runs `editor/static/tests/charviewer.js`; also
  `run_suites.py`'s `py:test_charviewer_page`).
- **Build a character** (`/charbuild`, linked from the page header): a host character from parts of the 12 (frame +
  body art, voice, stats, movement). Design and files: `docs/research/charhost/CHARACTER_PARTS_DESIGN.md`.
  v2 (moves borrowed from another character's module, user OK 2026-12-05): built and tried in the game 2026-12-05 (CHANGELOG 0.8.0 "Build a character: another character's own moves"); the probe facts are in that design's section 9, the handover and test kit in coordinator 14's notes folder `charparts_v2_kit`.

## Rules

- Read-only; game files only from the install at run time; nothing of the game in the repo.
- A state without a known motion stays "motion not known" (never guessed); the All motions / All animations lists cover
  the art. Box roles: index 0 hurt, 1 attack (exe `8244A450`), others "other".
- Frame-rate model is inferred (the game measures time; the clock moves 60/fps ticks per shown frame): CV-G1 checks it.
