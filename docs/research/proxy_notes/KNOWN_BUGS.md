# Known bugs (current list)

**Status 2026-12-06:** the one list of bugs (`B-<area>-<slug>`): open bugs, accepted limits and watch items (limits and
watch items are "standing": neither open nor closed). Tasks and design decisions live in `docs/start_here/TASKS.md`,
owed checks in `docs/research/TEST_STATUS_INDEX.md` (`docs/research/TODO_TRACKING.md` §5). Fixed and obsolete items,
with how we know, are in `KNOWN_BUGS_HISTORY.md` next to this file.
Add a new bug with its id, the date and where it was first seen. When one is fixed, move it to the history file in
the fixing commit (`safe_commit.py --fixes B-...`).

## Open


- **B-api-screen-quads-zoom-transition** (open, minor, low priority, 2026-12-13, user's look of C-api-screen-quads-uv-zoom)
  The user, on the W3b shots (proxy e892a33e, run `wrex3b_rerun_20261213-174543`): "Z2 shows the render being a little
  weird while the zoom action occurs but it's minor." Only while the camera's zoom changes; at rest every zoom is right
  (the check passed). Cause not looked into; a guess: the screen route (`features.h` quads route, `bh_screenfit.h`)
  works out the size a quad lands at from the zoom it reads, while the zoom moves frame by frame, so a frame drawn
  mid-change can be a step behind (and screen-space draws still go through the world pass).
  - **Effect:** a slightly off look of screen-space textured draws during a zoom change; nothing at rest.
  - **Next (when wanted):** a burst of raw frames during an RS zoom change with the W3b observer, compared with the
    zoom read each frame.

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
