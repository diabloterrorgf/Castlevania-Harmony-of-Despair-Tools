# Known bugs (current list)

**Status 2026-12-06:** the one list of bugs (`B-<area>-<slug>`): open bugs, accepted limits and watch items (limits and
watch items are "standing": neither open nor closed). Tasks and design decisions live in `docs/start_here/TASKS.md`,
owed checks in `docs/research/TEST_STATUS_INDEX.md` (`docs/research/TODO_TRACKING.md` §5). Fixed and obsolete items,
with how we know, are in `KNOWN_BUGS_HISTORY.md` next to this file.
Add a new bug with its id, the date and where it was first seen. When one is fixed, move it to the history file in
the fixing commit (`safe_commit.py --fixes B-...`).

## Open

- **B-em-dlc-variant-colours** (open, 2026-12-12, from B-em-variant-colours-not-applied, Reserve 282)
  A DLC enemy's variant (no module) draws with the official DLC's sprite files in the game: GTC 7's run log shows the
  two FCskl variants' sprites opened from `DLC09:` (Origins) and never from the level's package (`DLC15:`). The module
  is shared by its lower-cased name and its data holds the literal `DLL_FCskl` (stored at obj+0x38), so its sprite
  drive is most likely found from that name (not confirmed in the exe). So the level's per-folder colours
  (`enemy_art`, the Custom enemies dialog's colours on a DLC variant) never show. Quick variants now refuse colours on
  a DLC variant and default to an own module (fixed under B-em-variant-colours-not-applied).
  - **Effect:** recoloured DLC variants placed through the Level Editor look stock in the game.
  - **Next:** confirm the drive source in the exe (who reads obj+0x38 / the `+92` map for DLC sprite paths); then
    either refuse colours on DLC variants in the Level Editor too, or make a recoloured DLC variant an own module.

- **B-charhost-counter-knockback-offline** (open, 2026-12-12, seen by the T-charmods-behaviour-graph owner)
  `tools/charhost/moves/offline/engine.cmd` fails 1 of 42: "counter: X during the knockback (28) -> state 42"
  (engine_test.cpp line 330). It fails the same with the committed `runner.lua`, so the cause is elsewhere (likely
  uncommitted `tools/hodproxy/behaviour/bh_*.h` edits of other sessions, or the test's own expectation).
  - **Effect:** the counter move's offline engine check is red; nothing seen in game.
  - **Next:** find which change makes X in state 28 not enter the counter state (bisect the behaviour headers
    against HEAD).

- **B-api-screen-quads-uv-zoom** (open, minor, 2026-12-12, found while fixing B-api-screen-text-zoom, Reserve 286)
  A screen-space `hod.draw_quads` (space "screen", v0.66; `features.h` `behaviour_art_one`, the quads route) still
  draws its frame at scale 1 and takes u0..u1 / v0..v1 from the packet. The game's sprite draw 823D2648 moves a
  frame's u / v by `c / (frame size * scale * zoom)`, so with the view zoomed out (0.68) a textured quad's sampling
  window sits about a quarter texel off (more for a quad stretched well above or below one texel a pixel).
  - **Effect:** none seen. Solid-colour quads (the debug panel's backing, the overlay's boxes and swatches) are
    unaffected; a point-sampled textured frame drawn as a screen-space quad at zoom != 1 could lose or repeat an
    edge row or column of texels.
  - **Next:** take the game's move off again: subtract `c / (frame size * zoom)` (the draw's scale 1) from the
    packet's u / v before spanning them, once `c` is read from the exe (the float at 0x82103838; 0.5 assumed in
    `test_bh_screenfit.cpp`); offline test like test_bh_screenfit's.

## Accepted limits

- **B-stage-boss-normal-class** (accepted limit 2026-12-07, Opus decision: by design, the allow-list is the rule; a transient-byte fix would owe a live check per class) An exe enemy whose class is not on the boss-byte allow-list `tools/hodproxy/bossbyte.h`
  (a stock placement with "Stage boss", or a base-game copy with `boss`) gets no boss HP scaling and no boss slot: the
  game's shared base update `82241300` skips a boss's pending damage, so with the boss byte set it could never be hurt
  (live AB-1/AB-2, 2026-12-06). The same rule applies to both paths: P2 gives the byte, and the copy path writes
  `poke <copy> EC 01`, only for a listed class (Dullahan, game-tested; the exe bosses, untested as Stage boss
  placements); any other class keeps the setting, but not the byte. Its Target tag, clear and boss music still work.
  For boss HP use a DLC clone or an enemy made from scratch. The editor and the Enemy Maker say so next to the box.

## Watch items (no bug seen)

## Moved out (to-do migration, 2026-12-06)

The untested items carried from old releases, the owed checks listed only in research docs and the open design
items moved to their ledgers: checks are rows of `docs/research/TEST_STATUS_INDEX.md` (the research-doc ones under
Release "(research doc)"; old owed 177/179 closed in M4), design items rows of `docs/start_here/TASKS.md`. The
text as it stood is in `KNOWN_BUGS_HISTORY.md`, "Moved out by the to-do migration".
