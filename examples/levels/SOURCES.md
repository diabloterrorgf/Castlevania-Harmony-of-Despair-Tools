# Where the example levels' own pictures and music come from

Everything in `assets/` and `music/` was made for these levels by the scripts named here. Nothing is taken from a game, a sample library or a font.
The levels themselves hold tile numbers of the game's Chapter 1, never its pictures: each player's own game draws them.
Where a level shows a part of Chapter 1 as it is there, the file only names the part (`game_pieces`: stage, rectangle, layers), and the Level Editor takes it from the player's own game.

| File | What it is | Made by |
| --- | --- | --- |
| `assets/long_rampart_night.png` | the night sky of Long Rampart Example | `examples/build_long_rampart_example.py` draws it |
| `assets/castle_brawl_walk_0..5.png`, `castle_brawl_down_0..3.png` | the Coffin Hound of Castle Brawl Example | `examples/castle_brawl_art.py` draws it, shape by shape |
| `assets/exploding_barrels_barrel.png`, `exploding_barrels_blast_0..7.png` | the barrel of Exploding Barrels Example and its explosion | `tools/hodlib/things_art.py` draws them |
| `assets/exploding_barrels_table.png`, `exploding_barrels_broken_0..4.png` | its table, whole and breaking | `examples/build_exploding_barrels_example.py` draws them |
| `music/BGM_U_BONES_HURRY.*` | "Bones in a Hurry", the tune of Castle Brawl Example, 43.6 s, looped | `examples/castle_brawl_music.py`: written for this level, every instrument computed there |

Castle Brawl's coins, counters and texts are drawn by its level script (`examples/castle_brawl.lua`) while it runs.
The tune has the same name on every PC, so that the level is the same for everybody in an online room.
