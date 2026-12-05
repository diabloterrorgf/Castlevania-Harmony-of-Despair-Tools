# Soundtrack packs: music made from the player's own copy of a game

A soundtrack pack is a `.hodmusic` (format version 2) that holds only `manifest.json`: which songs to take from a
game, their loops and volumes, and each track's sha256. It carries no audio. When a player adds it in the Mod Loader's
Music page, their Mod Loader makes the music from their own copy of the game (a few seconds a track) and Install puts
that made copy in the game like any other music pack. Spec: `docs/research/ROM_ART_RECIPES.md` section 21; the Music
tab's "From a game" box makes them.

| File | Game | Tracks |
|---|---|---|
| `Aria of Sorrow (GBA) - soundtrack.hodmusic` | Castlevania: Aria of Sorrow (USA), `A2CE` | m4a songs 1, 2, 3 and 5, their own loops |
| `Dawn of Sorrow (DS) - soundtrack.hodmusic` | Castlevania: Dawn of Sorrow (USA), `ACVE` | sequences `SDL_BGM_ARR1_`, `ST01_`, `ST02_`, `BOSS1_`, their own loops |

Both are 22 kHz mono, so each track fits the game's stock music memory (no sound-heap mod needed). Their cues are
`BGM_EX_AOS_SONG_0n` and `BGM_EX_DOS_*`: once the pack is installed, a level's stage music or a music zone can name
one of them like any pack track.

Your copy can be the ROM, a `.zip` of it, or (Aria of Sorrow) the Castlevania Advance Collection's `game.exe`, or
(Dawn of Sorrow) the Castlevania Dominus Collection's. If your copy makes a track whose sha256 differs from the one in
the pack (another release of the game), the Mod Loader still makes it and says which tracks came out different.

Made again with:

```
python tools/hodlib/test_rommusic.py --write-examples
```

(`HOD_ROMS` names the folder holding `Castlevania - Aria of Sorrow (USA).zip` and `Castlevania - Dawn of Sorrow
(USA).zip`.)
