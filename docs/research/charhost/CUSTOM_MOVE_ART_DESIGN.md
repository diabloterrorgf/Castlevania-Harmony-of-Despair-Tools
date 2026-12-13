# Custom moves get their own art (T-charmods-move-art): design

Status (2026-12-13): built and tested offline (charbuild, recipe, page); the game check `C-charmods-move-art` is owed (kit
`work/gtc7/make_charmod_art.py`, not run: testing paused). Owner: the Character Builder custom-move session. Parents:
`docs/research/EM_TIMELINE_EDITOR_PLAN.md` §12 (custom moves), `CHARACTER_PARTS_DESIGN.md` §3 (host-body-art),
`docs/research/FROM_SCRATCH_ENEMY_DESIGN.md` 2.a (the art packer this reuses). Game check: `C-charmods-move-art`.

## 1. What the user gets

In "Make your own move" an **Own animations** box: *Add animation* takes a PNG strip (frames side by side, equal
width) or a single picture, a name, the frame width (default: the height, so square frames), the pivot (the point
placed at the character's feet; default bottom centre) and the frame time (1/60 s ticks, default 6; one per frame
can be edited). The anim track's animation picker lists them after the body's own ("+ name"), the preview plays
them (drawn straight from the PNG in the page) and Build puts them in the mod. The art is the author's own and ships
in the mod; the body art it is added to is still the player's own game files, made on the player's PC.

Scope: host characters only (the Character Builder's output). Base characters and the game's files are never
changed: the art goes into the host package's copy of the body (`data/opd/player/hostbody/`), which the
`host-body-art` recipe already makes per player. Frame authoring (drawing in the builder) is left for later: import
covers it (any paint program) and the packer is the same.

## 2. Data

Parts file (`hod-charparts/1`): `body.art` = `[{"name": "slash", "png": "<base64>", "fw": 48, "pivot": [24, 46],
"ticks": [6, 6, 4, ...]}]`, up to 16 animations, 64 frames each, a PNG up to 512 KB, 2 MB in all; names
`[A-Za-z0-9_]{1,15}` (the opd's 16-byte name field). A custom move's `anims` value is a body animation index (as
today) or `"art:<name>"`. The art belongs to the character, so two moves can share one; it survives a body change
(its index is worked out at build time).

## 3. Build (author's PC) and recipe (player's PC)

- `charbuild.build`: checks the art (decodes each PNG, frame count = width / fw, pivot inside, ticks 1-255), and
  resolves `"art:<name>"` to `len(donor animations) + k` (k: its place in `body.art`; the donor's count is pinned by
  the plan's sha256). Index past 254 is refused (motions take a u8). The PNGs go in the mod as
  `files/<slug>/move_art/<name>.png` and `files/<slug>/move_art/move_art.json` (the list without the PNG bytes); both
  `host-body-art` entries' params gain `"files": {"move_art.json": ..., "<name>.png": ...}` and the recipe reads them
  as carried files (the loader hands it the mod's files, as `item-icon-art`). The build runs the same merge on the
  author's PC too, so it refuses what a player's PC would and passes on its notes. The manifest's `charparts` copy
  keeps the art without the PNG bytes.
- `hodlib/moveart.py` (new; the recipe's second step after `hostparts.body_files`): packs every frame with
  `scratch/artpack.pack` (parts of at most 128x128 on 128x128 pages, palette rows of 15 colours + transparent),
  then merges into the donor's copy:
  - **names**: the game finds sprites, pages and palettes by file stem and caches textures under it
    (`scratch/stems.py`), so nothing changed may keep a stock name. The opd already goes to the seat's own
    `p_ch{seat}.opd`; the donor's pages are unchanged (byte-identical copies may share stock names, parts design
    §3). The changed palette and the new pages get stems from a hash H (6 hex digits of sha1 over the donor body's
    sha256 and the art spec and PNGs): `c_mv<H>.col`, `f_mv<H>00.csr`, `f_mv<H>01.csr`, ... (`STEM_RE`, within
    `hostparts.PAGE_RE`). Same art on the same body = same bytes under the same stems, so two seats may share them;
    other art = other stems;
  - **pages**: the packer's pages written by `scratch/csrcol.write_csr`, appended to the opd's page list;
  - **palette rows**: a copy of the donor's `.col` as `c_mv<H>.col` (the opd's palette name set to it) whose
    all-zero rows (unused: Simon has 9, the others measured 11-28) take the packer's rows. More rows than free: the
    whole art is reduced to 15 colours (one row) and the build notes the colour loss. Non-zero rows (the donor's
    parts or its code may use them) are never written;
  - **frames**: appended (`scratch/opdfile`), parts re-pointed to the new pages and rows; hit box 0 (the hurt box)
    copied from the donor's stand frame (animation 0, first key), so the player can still be hit; no attack box (the
    move's hit spans strike);
  - **animations**: appended in `body.art` order, keys (frame, ticks).
  Old frames, animations, pages and palette rows stay byte for byte. The outputs are the donor's (the `.opd` at its
  stock name, which the package takes at the seat's placeholder; pages; its own `.col`) plus `c_mv<H>.col` and the
  new pages, all in `hostbody/`, so the host package takes them as today.
- Same mod on every PC → the same bytes (the packer is deterministic): online copies draw the same art.

## 4. Checks and limits

Refused with a reason: a PNG that does not decode or is not RGBA/RGB/indexed, a width not a multiple of fw, an empty
frame set, too many colours for the free rows (after reduction to the free row count), more than 255 animations or
65535 frames in the opd, a name used twice. Noted: colours reduced (artpack's `reduced`), frames bigger than 256 px.
Unknown (the game check): whether the engine has a fixed limit on a player body's pages / frames, and whether
some effect (damage flash) recolours by row. Both are what `C-charmods-move-art` looks at.

## 5. Tests

Offline (`tools/hodlib/test_moveart.py`): a synthetic donor opd + col and Simon's real body (when the game is here):
the merged opd reads back (`sprites.Opd`, `opdfile.read`), the new animation renders (`sprites.Sprite`) pixel-equal
to the PNG for a ≤15-colour strip, old frames/anims/pages byte-equal, only zero rows of the col changed, the hurt box
copied; refusals. `test_charbuild.py`: a parts file with art builds, the motions point at the new index, the recipe
run through `resrecipes` gives the merged files. Page suite `charmoves.js`: import a PNG made in the page, the picker
lists it, the preview draws it, save/reload keeps it. Game (owed, kit at the end, testing paused): a host Simon with a
custom move on an imported 3-frame strip shows those frames in the game (LOOK, full-size shots), with the
span-stop and "hits by itself" checks folded in (`C-charmods-custom-move-span-stop`).
