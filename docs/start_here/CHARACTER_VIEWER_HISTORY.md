# Character Viewer: history

Older status blocks of `CHARACTER_VIEWER_START_HERE.md`, newest first.

**Status 2026-12-05** (replaced 2026-12-06): the Characters page (`/characters`) shows the 12 base characters and
installed host characters: states -> motions -> animations, boxes, voices and SE, 30-144 fps, plus (new) weapons with
their art, hit clip and swing SE, the sounds each state's code starts, and motions by weapon class (design section 9;
offline tests pass). The weapon's swing starting with the body clip is game-checked (Soma's axe, 2026-12-05). Open:
"computed" sounds, Alucard's weapon pairing, host characters' weapons. History: `CHARACTER_VIEWER_HISTORY.md`.

**Status 2026-12-03:** v1 built and tested offline (coordinator 11's reserve session): the Mod Loader's **Characters**
page (`/characters`) shows the 12 base characters and installed host characters: states -> motions -> animations,
hurt/attack boxes, voices and player SE, frame rates 30-144. In game (runner 26): ids and timing pass; frames without a
hurt box show the default body box (PLAYER_DEFAULT_HURTBOX.md); open: per-state voices (design section 8).
Next (Character Maker steps): weapon art and clips, per-frame SE of base characters, more state -> motion reads.

## Status block replaced 2026-12-06 (kept word for word)

  v2 (moves borrowed from another character's module, user OK 2026-12-05): in progress; the probe facts are in
  that design's section 9, the handover and test kit in coordinator 14's notes folder `charparts_v2_kit`.
