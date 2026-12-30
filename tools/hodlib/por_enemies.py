"""Portrait of Ruin's enemies as data, read from the player's own ROM (Enemy Import): the list, and through the DS games' test room each enemy whole
(docs/research/POR_ENEMIES_FROM_ROM.md). Nothing of the game is in this file but places and layouts, all of the USA release.

A row of the enemy table (32 bytes; the main program at 0x02000000): u32 what makes it, u32 what runs it each tick, u16 item, u16 rarer item, u8 ?,
u8 ?, u16 hp, u16 exp, u8 ?, u8 attack, u8 defence, 3 x u8 ?, u32 weak to, u32 resists (bits). Its palettes stand in its own code only.
Most of the game's state is one block of memory, whose address stands at 0x020CA580.
The room, and what an actor looks like: ds_room.py.
"""
from . import ds_room
from .ds_room import DsRoomError as PorEnemyError

__all__ = ["PorEnemyError", "GAME_", "Rom", "Stage", "catalogue", "keys", "name", "read", "watched", "pictures", "place_of", "ROWS"]

GAME_ = ds_room.Game(
    GAME="por", TITLE="Portrait of Ruin", CODE="ACBE", ROWS=155, BOSSES=frozenset(), PARTS=frozenset((21, 34, 92, 100)),
    table=0x020BE568, stride=32, layout="<IIHHBBHHBBBBBBII", fields="make run item rare _ _ hp exp _ attack defence _ _ _ weak resist",
    # (worked out from who is weak to them and who resists them: zombies, armours, slimes, the Frozen Shade)
    elements={1: "strike", 2: "whip", 4: "slash", 8: "fire", 16: "ice", 32: "lightning", 64: "dark", 128: "holy"},
    names=lambda i: 0x0221C500 + 4 * i, texts=(0, 1), files=0x020CD88C, assets=0x020CDAFC, end=0x020DF15C,
    overlays=(0, 1, 4, 5, 6, 7, 8),              # (43 to 77 are bosses and a few enemies, one at a time; 78 and on are rooms)
    shared=0x02222840, block=0x020CA580, bit=False, returns=True,
    pool=0x6290, actors=0xF6, enemies=0x31, weapons=7, made=0x61FC, sprites=0x3F90, heads=0x02132070, boxes=0x0213291C, counts=0x0213282C,
    layers=0x02133D20, layer=0x1C1E8, player=0x1BD28, partner=0x1BD2C, seed=8, frames=None, free=0x02310000, plain=0x021DB0A4,
    calls=dict(spawn=0x02012D20, kill=0x02012CBC, tile=0x02005A3C, sounds=(0x0204D5FC, 0x0205C76C), load=(0x021DCC40, 0x021DCA34), busy=(0x020078F0,),
               pages=0x02010654, shown=0x020102F0, colours=0x0200E954, setups=(0x020216D4, 0x020217E4), empty=0x02012DC0, place=0x021DD75C,
               ready=0x0201BA0C))
Rom, Stage, ROWS = GAME_.Rom, GAME_.Stage, GAME_.ROWS
name, keys, catalogue, places = GAME_.name, GAME_.keys, GAME_.catalogue, GAME_.places
read, watched, pictures, place_of = GAME_.read, GAME_.watched, GAME_.pictures, GAME_.place_of
