# Dana's requests (2026-12-01): start here

Status, 2026-12-05 (checked on HEAD 828b96d): requests A-H and 4-9 are built (see the CHANGELOG for which release each entered).
Tried in the game so far: familiar-card remap, ROM and PC-98 icons, Julius host whip art, OoE glyph art, R9 thrown sub-weapon (R9-6a-c PASS, R9-6d FAIL in the example as written).
Also game-tested PASS since (game-test-results.md, 2026-12-04 sweep): script-made solid cells, the Julius host, equipment-move stats EM2, EM6, EM9, EM10, EM12-EM14. Not game-tested: Card Swap behaviour (only the menu entry was seen), PC-98 art/sound; two-player online checks still owed.
Dana's five mods no longer ship; her PRs #1 (merged by her) and #2 (docs) are on github.com/DanaCrysalis/CVHDmods; nothing is waiting on us from her side.

History: DANA_REQUESTS_HISTORY.md (everything moved out of this file, word for word). 

## What this is

**2026-12-02: Dana's five mods no longer ship** (the user: fixes go to Dana as pull requests). Built into
`tools/dana_mods/` (never packaged); players add Dana's release; `hodlib/shippedmods.py` `FORMER` gives those files
the last shipped version's powers, never more (reference 11.2; `modloader/test_former_dana_mods.py`).

Dana's two original notes: `side-session-notes\local_b0e9c068-7024-4ac9-8554-6566ed8f764f\dana_2026-12-01\`
(`HoD_loader_issue_dllShanoa.md`, `HoD_mod_updates_for_tools_dev.md`). The requests, in the order they were worked:

- A: `host-module-func` dllShanoa lookup (`Exe.func_bounds`, `test_module_func_map.py`); answers in `dana_2026-12-01\answers_for_dana.md`.
- B: Add takes a newer version of a built-in mod (`tools/hodlib/shippedmods.py`, reference 11.1); C: glyphs weapon gate (`make_hodmods.py` `SHANOA_GATE_WRITES`).
- D: Nathan host Card Swap (`"utility"` host-table rows); E: script-made solid cells (`hod.solid_box`, `bh_solid.h`, spec "Solid cells").
- F: Rusty's art and sound from a PC-98 disk (`hodlib/pc98.py`, `docs/research/PC98_RUSTY_FORMATS.md`); G: proxy parts of requests 2 and 7 (spec "Dana's requests 2 and 7").
- H: equipment-move stats (`air_jumps`, `backdash`, `kick`, `can_kick`, `air_backdash`); answer not sent to Dana.
- Requests 4-6 (`chest-items remove`, `item_slots max_index`, `hodtools check`), 8 (art_keep, proxy `bh_art.h`) and 9 (Julius host, `pc98-hdi`, `cast_fire`, `examples/lua/thrown_subweapon/`)
  are built; the full per-item text is in the history file.

## Still open

- Request 2: the Defensive Gear page's card slot (proxy `menu_icons` hook, needs a game check).
- Request 3: Nathan's hitboxes measured from the art (art builder + dss.lua).
- Request 7: summon area (camera bounds or at least 640 x 360); Charm (Astarte) crash (waiting for Dana's log); online whip spin needs two machines.
- Owed game checks: R9-5 (two machines), the EM items not yet PASS in game-test-results.md (EM2, EM6, EM9, EM10, EM12-EM14 passed), Chapter 6 art_keep before/after.
- Request H's equipment-move answer is still unsent.

## Dana's GitHub (CVHDmods)

- **Affects us:** (1) Dana's glyphs may carry the gate: her v8 manifest plus `needs` code-patch plus the exact group
  from `tools/dana_mods/glyphs.hodmod` passes `shippedmods.former_problem` (checked offline). Keep `FORMER["glyphs"]`'s
  five code-writes as they are, or her weapons break. (2) Her `hodmod_dropin.py` copies our 0.6.1 rules; any change to
  the update/FORMER rules or reference §11 should be told to her. (3) Her open list still has: online spin, summon
  area, DSS power rework, Charm crash, Defensive Gear card icon (our open request 2), Card Swap item. (4) Our offline
  `proof-nathan-host/offline/test_dss.lua` mock keeps one handler per event, so it fails on a mod with two `hurt`
  handlers (the engine allows several). Our own proof `dss.lua` never got patch B (still 0x91); it doesn't ship.
- **PR [DanaCrysalis/CVHDmods#4](https://github.com/DanaCrysalis/CVHDmods/pull/4) opened 2026-12-05 (user asked;
  fork branch `rusty-v2-builds`, c8aa9b7):** Rusty v2 lists `wrexxial-v0.6.0-2d977c2` beside `wrexxial-v0.6.0`
  (v1 was refused there: "made for Wrexxial v0.6.0 only"). The PR also notes, as latent, her def's raw starting
  sub-weapon ids 1571-1574: a package def-clone takes no item refs yet (a possible tools task). Review:
  work/char_review_1205/REPORT.md.
- **PR [DanaCrysalis/CVHDmods#5](https://github.com/DanaCrysalis/CVHDmods/pull/5) opened 2026-12-05 (user asked;
  fork branch `fix-uranus-key`, 2864ea8): Nathan v12**, the Uranus view strike key 4 -> 3, particles 0-2 (key 4 raised
  on proxies up to 0.7.3 and turned the mod off). Our proxy takes keys 0-127 since a6dcaaac; v12 works on both.

## Rules that apply (user, 2026-12-01)

- No compiled mod code ships; nothing mod-specific goes in the proxy. Everything new goes in Lua/WASM.
- A `.hodmod` never carries .dll/.exe/.o/.aot.
- Mods never write into the game install.
- Game tests only with the user's OK, through the shared test lock.
- Each change gets a Sonnet high review (2 clean rounds, at most 3) and private-index commits.
