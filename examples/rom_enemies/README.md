# Enemies made from scratch with art from your own ROM

Two ready enemies for the Enemy Maker whose frames are drawn from the player's own copy of a GBA or DS Castlevania:

- `Skeleton__CotM_-zrcsk.hodenemy`: Circle of the Moon's Skeleton (USA ROM, `AAME`), walking the built-in patrol.
- `Bat__OoE_-zrobt.hodenemy`: Order of Ecclesia's Bat (USA ROM, `YR9E`), flapping in place.

The files hold no ROM bytes: the enemy's ROM block names the ROM files it reads and their sha256 values, each frame
is a reference into the ROM, and the body boxes are plain numbers. Each PC that builds or installs the enemy draws the
frames from its own ROM. Design: `docs/research/FROM_SCRATCH_ENEMY_DESIGN.md`, section "ROM art and sound for enemies
made from scratch".

## Use one

1. In the level editor, open the Enemy Maker and import the `.hodenemy` (Import…).
2. On its Art tab, click **From a ROM…**, pick the game, and click **Choose your copy…**. Pick your ROM: a `.gba` or
   `.nds`, or a `.zip` holding one. The files the enemies use are read from it once and kept on this PC (in the Mod
   Loader's data folder, never in a level or package).
3. Build it and place it in a level like any other enemy.

A chapter with such an enemy names the ROM it needs. In the Mod Loader, its card says so and has a **Choose your
copy…** button; Install refuses the chapter until the ROM is on that PC.

## Make your own

Start a new enemy made from scratch, then **From a ROM…** on its Art tab: every enemy of the game's table is shown
with its first frame drawn from your ROM. **Use** replaces the enemy's frames and animations with that enemy's. Each
frame gets a body box (box 0) from its drawn outline; adjust it on the Frames tab. The tables are
`tools/hodlib/rom_enemies/cotm.json` (20 Circle of the Moon enemies), `ooe.json` (12 Order of Ecclesia enemies) and
`oos.json` (13 enemies of Castlevania: Order of Shadows, a Java phone game: pick its `.jar`, or a `.zip` holding it).
Circle of the Moon keeps no enemy names, so its names are the commonly used ones.

Sounds: the same dialog lists the ROM's sounds. For Order of Ecclesia these are its enemy voice streams, by name
(`STRM_EN_*`); for Circle of the Moon they are song numbers, which hold both the music and the sound effects; for Order
of Shadows they are the numbers of its MIDI files. Listen,
name it and click **Add to its sounds**. The game doesn't record which sound belongs to which enemy, so pick by ear.

`make_examples.py` writes the two files again. It needs both ROMs taken on this PC, because the body boxes come from
the drawn frames.
