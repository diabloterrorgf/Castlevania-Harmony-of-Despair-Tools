"""Aria of Sorrow's enemies as data (hodlib/aos_enemies.py): a made-up ROM; with the player's own (HOD_AOS_ROM or the .zip beside the
checkout) the real one, by number and hash. Nothing of the game stands here."""
import glob
import hashlib
import json
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import aos_enemies as ae, dumps  # noqa: E402


def find_rom():
    if os.environ.get("HOD_AOS_ROM"):
        return os.environ["HOD_AOS_ROM"]
    d = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for up in (d, os.path.dirname(os.path.dirname(os.path.dirname(d)))):
        got = glob.glob(os.path.join(glob.escape(up), "Castlevania - Aria of Sorrow (USA).zip"))
        if got:
            return got[0]
    return None


ROM = find_rom()


def digest(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()


def made_up(change=None):
    b = bytearray(0x6000)
    at = 0x3000
    for i in range(ae.ROWS):
        struct.pack_into("<II5H8BHH", b, 0x1000 + 36 * i, 0x08000101, 0x08000201, 7, 0, 10 + i, 5, 3, 9, 4, 2, 20, 30, 1, 6, 0, 2, 0x44)
        s = b"\1\0Bat %d\6\n" % i
        struct.pack_into("<I", b, 4 * i, ae.BASE + at)
        b[at:at + len(s)] = s
        at += 16
    if change:
        change(b)
    r = ae.Rom.__new__(ae.Rom)
    r.data, r.release, r.table, r.names = bytes(b), "A2CE", 0x1000, 0
    r.rooms = (0, 0)
    return r


class MadeUp(unittest.TestCase):
    def test_rows(self):
        c = ae.catalogue(made_up())
        self.assertEqual((len(c), c[3]["key"], c[3]["name"]), (113, "aos:bat_3", "Bat 3"))
        self.assertEqual(c[3]["stats"], {"hp": 13, "mp": 5, "attack": 4, "defence": 2, "exp": 3, "resist": ["ice", "poison"],
                                         "weak": ["fire"], "absorb": []})
        self.assertEqual((c[3]["drops"], c[3]["soul"]), ([{"item": 7}], {"kind": "guardian", "number": 6, "chance": 9}))

    def test_places(self):
        r = made_up()
        room, held = len(r.data) + 4, len(r.data) + 0x40
        d = bytearray(r.data) + bytes(0x200)
        struct.pack_into("<5I", d, room, *[ae.BASE + 4] * 3, ae.BASE + held, ae.BASE + 4)
        for k, e in enumerate(((10, 20, 1, 1, 5, 0, 3, 4), (30, 40, 1, 2, 5, 0, 0, 0), (0x7FFF, 0x7FFF, 0, 0, 0, 0, 0, 0))):
            struct.pack_into("<hhBBBBHH", d, held + 12 * k, *e)
        r.data, r.rooms = bytes(d), (room, room + 4)
        self.assertEqual(ae.places(r), {5: [{"room": room, "x": 10, "y": 20, "variant": 0x40003}]}, "the second is no enemy")

    def test_damage_is_refused(self):
        for at, v in ((0x1000 + 36 * 5, 0x08000100), (4 * 6, 0x08000000 + 0x9000), (4 * 7, 0x08003000)):   # (no function, no name, a name twice)
            with self.assertRaises(ae.AosEnemyError):
                ae.catalogue(made_up(lambda b: struct.pack_into("<I", b, at, v)))
        with self.assertRaises(ae.AosEnemyError):
            ae.Rom(bytes(8 << 20))


@unittest.skipUnless(ROM, "no Aria of Sorrow ROM here")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = dumps.open_dump(ROM, "gba-rom")
        try:
            cls.rom = ae.Rom(d)
        finally:
            d.close()

    def test_the_list(self):
        self.assertEqual(digest(ae.catalogue(self.rom)), LIST)
        self.assertEqual(digest(sorted(ae.places(self.rom).items())), PLACES)

    def test_three_whole(self):
        """The Skeleton (its bone), the Zombie Soldier (its knife) and the Bat, read out of their own code."""
        for key, want in READ.items():
            d = ae.read(self.rom, key)
            for f in ("stands", "flies", "touch", "rom"):
                self.assertIsNotNone(d[f], (key, f))
            self.assertEqual(digest(d), want, key)

    def test_nobody_is_hit_without_a_strike(self):
        """The player's weapon is off until it strikes: no enemy loses hit points and an arrow flies on."""
        for row in (1, 2, 5):
            st, arrows = ae.Stage(self.rom, row), {}
            was = st.hp(st.root)                 # (before its first tick)
            for _ in range(300):
                st.tick()
                for a in st.look():
                    if a["actor"] == 0xAF7EC:
                        arrows[a["at"]] = arrows.get(a["at"], 0) + 1
            self.assertEqual(st.hp(st.root), was, row)
        self.assertGreater(max(arrows.values()), 30)
        st.strike(5)
        st.tick()
        self.assertEqual(st.hp(st.root), was - 5)

    def test_everyone_is_there(self):
        """Every enemy makes itself in the test room, where the game places it so, is drawn by something and lives for half a second (Needles roll away)."""
        where = ae.places(self.rom)
        for row in range(ae.ROWS):
            st = ae.Stage(self.rom, ae.ACTORS[row], row, player=110, variant=where.get(row, [{"variant": 0}])[0]["variant"])
            shown = 0
            for _ in range(400):                 # (a Ghost waits up to 5 seconds: the place says how long)
                st.tick()
                shown += any(a["sprite"] is not None for a in st.look())
                if shown == 30:
                    break
            self.assertTrue(shown == 30, row)


LIST = "7f6b19376333c2f38d7968f87d29ac7edfff9f578e68d128ee5b0577575b7774"
PLACES = "6a75b39a3c70d57688a516d8c213fbbd4a55e100a7bf154250097c092a49e379"
READ = {
    "aos:skeleton": "7c5e93e872521b8510699a36a8fcc0ee588d8912840aa63849c8a7b9ba71e103",
    "aos:zombie_soldier": "54da1cdba7080607d6988263473c5394201ea3c03026907bca481ccff05e4654",
    "aos:bat": "6da10a03be6eba7607596f122958d2150f4251be93026185f9093ebd4344c03c",
}

if __name__ == "__main__":
    unittest.main()
