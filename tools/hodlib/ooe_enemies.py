"""Order of Ecclesia's enemies as data, read from the player's own ROM (Enemy Import): the list, and through a test room of its own each enemy
whole, with castle_room.py's reading (docs/research/OOE_ENEMIES_FROM_ROM.md). Nothing of the game is in this file but places and layouts, all of the
USA release.

A row of the enemy table (36 bytes; the main program at 0x02000000):
  u32 what makes it, u32 what runs it each tick, u16 item, u16 rarer item (+1; 0 none), u8 ?, u8 ?, u16 hp, u16 exp, u8 ?, u8 its glyph (0 none),
  u8 its chance?, u8 ?, u8 ?, u8 attack, u8 defence, u8 magic defence
  (against fire, ice, lightning, holy and dark), u8 ?, u8 ?, u32 weak to, u32 resists (bits)
How it reckons (0x0205BDBC): docs/research/OOE_ENEMY_GUIDE.md, "Strength"
The room, and what an actor looks like: ds_room.py.
"""
from . import ds_room
from .ds_room import DsRoomError as OoeEnemyError

__all__ = ["OoeEnemyError", "GAME_", "Rom", "Stage", "catalogue", "keys", "name", "read", "watched", "pictures", "place_of", "ROWS"]

GAME_ = ds_room.Game(
    GAME="ooe", TITLE="Order of Ecclesia", CODE="YR9E", ROWS=121, BOSSES=frozenset(range(108, 121)),
    table=0x020B6364, stride=36, layout="<IIHHBBHHHBBBBBBBBII", fields="make run item rare _ _ hp exp _ _ _ _ attack defence magic_defence _ _ weak resist",
    # (the glyphs' own rows name them; in "weak" a state's bit says that it takes hold, always, and 0x8000 that it bleeds: only a spark, 0x02062010)
    elements={1: "strike", 2: "slash", 4: "fire", 8: "ice", 16: "lightning", 32: "holy", 64: "dark"}, states={0x100: "poison", 0x200: "curse", 0x400: "stone", 0x800: "stun"}, spark=0x8000,
    SURE={"stats": "code", "drops": "guess", "names": "code", "element": "code"},
    names=lambda i: 0x021FACC0 + 4 * (0x2DA + i), texts=(0,), files=0x020F2814, assets=0x020D8CEC, end=0x020ECA0C,
    own={22: (38,), 60: (38,), 65: (38,), 78: (38,), 94: (38,), 103: (29,)}, overlays=(1, 19, 22),                        # (24 to 85 are bosses, rooms and a few enemies, one at a time)
    shared=0x021DD280, block=None, bit=True, returns=False,
    pool=0x021092A0, actors=0xF2, enemies=0x2D, weapons=8, made=0x021011F4, sprites=0x0211E0C0, heads=0x0211DF80, boxes=0x02128BDC,
    counts=0x02129EA0, layers=0x0213A5C0, layer=None, player=0x020FFD20, partner=None, seed=0x021389C0, frames=0x020FFC54, free=0x022F0000,
    plain=0x0205B244, water=(0x021389E0, 2, 0x021389E4), moved=dict(angle=0x64),
    scenes=((290, 0, -0.5, 9, True, False, 480), (150, 60, 0, 10, True, False, 480)),       # (a player who comes from afar; one who leaps past)
    # (White Dragon's breath and his balls of fire each hit a player in front of his head; Tin Man's needles come only below half of his HP; Jiang Shi calls his
    # small ones after 1,000 ticks)
    more={42: ((320, 0, 0, 2, True, False, 320), (340, 0, 0, 4, True, False, 380)), 79: ((60, 0, 0, 11, True, "weak", 600),), 103: ((60, 0, 0, 1, False, False, 1400),)},
    thrown={42: (0x02052BC4,), 64: (0x02052BC4,)},                                                             # (White Dragon's and Jersey Devil's fire)
    composed={4: {0x2821F4}, 64: {0x052BC4}},                                                               # (the Banshee's scream, the fire)
    # (Tin Man: his arm, turned around that spot by the angle at +0x62, and his heart, big and small)
    off={79: (4, -33)}, over={79: (4, 31, 35, 36, 37, 38, 39), 70: (31,)},                   # (70: Evil Force's tongue, stretched out)
    loose={8: (0x262938,)},                                                                 # (Axe Knight's axe: out, a stop, and back)
    turns=4, unseen=0x8000, size_=0x54, common=(0x40, 0x50, 0x020C8E50),
    # (animations their code plays, found there by Enemy Import's part A: Spear Guard, Grave Digger, the two butchers, Tin Man, Nova Skeleton, Blade Master, Lizardman Blade)
    force_=(0x020306D8, 0x02030738, 0x0205B5DC), unseen_={13: (4, 7), 33: (6,), 60: (4,), 68: (2,), 79: (2,), 81: (1, 2), 98: (2,), 87: (2, 3, 4, 9, 10), 89: (5, 12)},
    spells=dict(found=0x0202F550, room=0x02027C9C, file=0x02032CBC, lists=((0x02148ED8, 800),), drops=(0x0206DFC0, 0x02063D40), attacks=0x2D),
    # (what they cast: its sprite, pages and palettes, which belong to the glyph)
    cast={35: ("so/p_ram08.dat", ("sc2/f_ram08.dat",), 0x020D5978), 69: ("so/p_ram07.dat", ("sc2/f_ram07.dat",), 0x020D5954),
          81: ("so/p_ram0b.dat", ("sc2/f_ram0b.dat",), 0x020D5A44)},
    coded={39: (0x022A6180,)},                                                               # (the sparks of Skeleton Hero's wave)
    chests=(0x02101142, 0x40, frozenset({77})), opens=tuple("sc/f_rune%02d.dat" % n for n in range(5)),
    voices=("data/sound_data.sdat", 0x40000000, 0x10000000),
    # (what ds_death.py needs: the last routines of drawing, a whole frame or one part of it; what asks whether something is on the screen; where the view
    # stands; the shared sheet of flames, puffs and dust, which the main program holds, and its first palette row; where an
    # actor keeps its place on the screen, its angles, its size, how solid it is, how it blinks, which part it shows)
    death_=dict(draws={0x02029084: False, 0x02029094: False, 0x0202A4B0: False, 0x0202A9AC: True}, seen=(0x0205B89C,), camera=0x020FFC58 + 0x470,
                sparks=(0x0203CB58,),
                # (whose other bodies fall with it: White Dragon, Stone Rose, Spectral Sword; who gets up again after each blow: Blood Skeleton;
                # who dies otherwise in water: Sea Stinger, only its bones are left)
                whole=frozenset({42, 67, 94}), rises=frozenset({75}), wet={6: 20}, sheet=0x020C4E24, colours=0x40, shown=0x24,
                angles=(0x60, 0x62, 0x64), scale=0x54, alpha=0x21, blink=0x1F, part=0x6E,
                sources={k: dict({"format": "ds-sprite", "sprite": {"ram": "0x020C4E24"}, "palettes": {"ram": "0x020C8E50"}, "code": ["arm9"],
                                  "pages": ["sc/f_com%s.dat" % n for n in ("00", "01", "02", "03", "04", "05_e", "06", "07")]}, **more)
                         for k, more in (("effect", {"part_palettes": True}), ("effect_one", {}))}),
    calls=dict(spawn=0x02028C58, kill=0x02028D00, tile=0x02033B08, sounds=(0x020AA508, 0x020AA4D4), load=(0x02064C08, 0x02065094), one=(0x02033074,),
               pages=0x0202F5B0, shown=0x0202F0B0, colours=0x0202E4A4, setups=(0x0203B5E4, 0x0203B4F0), tests=(0x02036A90,), clear=(0x02008C18,), copy=(0x01FF8554,),
               nothing=(0x02006F8C, 0x02063F54, 0x020AFA5C, 0x0209D1C8, 0x0206378C), empty=0x02028BA8, place=0x020642B0, ready=0x020330C8))
GAME_.dice = 0x02033298                          # (every chance of the game comes from here: r0, 32 bits. enemyimport_compare.py)
# (our names for what an enemy throws, where one of our scripts asks for it by name; one a line, so that branches merge)
GAME_.SHOT_NAMES.update({
    0x204FE0: "arrow",
    0x242C68: "flame",
    0x23FC28: "ink",
    0x264058: "scream",
    0x293E80: "wave",
    0x052BC4: "fire",
    0x0755C0: "darkness",
    0x074B94: "light",
    0x076CB4: "beam",
    0x262938: "axe",
    0x20E6E0: "needle",
    0x2604D4: "ice_breath",
    0x280288: "spit",
    0x2648A4: "seed",
    0x2821F4: "scream",
    0x2B785C: "small_one",
    0x2B8110: "orb",
    0x2850BC: "fireball",
    0x2861D4: "fireball",
    0x211C1C: "spit",
    0x207528: "signs",
})
GAME_.others = {"ooe:owl_knight_owl": (60, 65, "Owl Knight's Owl", 2, None),
                "ooe:jiang_shi_small": (103, 103, "Small Jiang Shi", 31, "small_one")}
Rom, Stage, ROWS = GAME_.Rom, GAME_.Stage, GAME_.ROWS
name, keys, catalogue, places = GAME_.name, GAME_.keys, GAME_.catalogue, GAME_.places
read, watched, pictures, place_of = GAME_.read, GAME_.watched, GAME_.pictures, GAME_.place_of
