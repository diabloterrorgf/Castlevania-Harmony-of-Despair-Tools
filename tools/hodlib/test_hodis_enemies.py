"""Harmony of Dissonance's enemies as data (hodlib/hodis_enemies.py): a made-up ROM; with the player's own (HOD_HODIS_ROM or the .zip
beside the checkout) the real one, by number and hash. Nothing of the game stands here."""
import glob
import hashlib
import json
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import castle_room, dumps, hodis_enemies as he  # noqa: E402


def find_roms():
    if os.environ.get("HOD_HODIS_ROM"):
        return [os.environ["HOD_HODIS_ROM"]]
    d = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    out = []
    for up in (d, os.path.dirname(os.path.dirname(os.path.dirname(d)))):
        out += [p for r in ("USA", "Europe") for p in glob.glob(os.path.join(glob.escape(up), "Castlevania - Harmony of Dissonance (%s).zip" % r))]
    return out


ROMS = find_roms()


def digest(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True).encode()).hexdigest()


def text(s):
    out = []
    for c in s:
        out.append(0x8540 if c == " " else 0x8200 + ord(c) + 0x1F if c.isupper() else 0x8500 + ord(c) - 0x19)
    return struct.pack("<%dH" % (len(out) + 1), *out, 0xF006)


class MadeUp(unittest.TestCase):
    def rom(self, names=None, **bad):
        b = bytearray(0x1000 + 72 * 125 + 0x4000)
        at = 0x1000 + 72 * 125
        for i in range(he.ROWS):
            for t in (0, 1):
                struct.pack_into("<IIHHHHBBBB4H4BBBH", b, 0x1000 + 36 * (i + 125 * t), 0x08000101, 0x08000201, 0x0102, 0, 10 + i + 1000 * t, 7, 3, 4, 64, 8,
                                 5, 6, 6, 6, 1, 0x82, 0x82, 0x82, 2, 1, 0)
            s = text((names or {}).get(i, "Made Up"))
            struct.pack_into("<I", b, 4 * i, he.BASE + at)
            b[at:at + len(s)] = s
            at += len(s)
        r = he.Rom.__new__(he.Rom)
        r.data, r.release, r.table, r.names = bytes(b), "ACHE", 0x1000, 0
        r.rooms = (0, 0)
        return r

    def test_places(self):
        r = self.rom()
        d = bytearray(r.data) + bytes(0x200)
        room, held = len(r.data), len(r.data) + 0x40
        struct.pack_into("<6I", d, room, *[he.BASE + 4] * 4, he.BASE + held, he.BASE + 4)
        for k, e in enumerate(((10, 20, 1, 5, 0, 0, 3, 4), (30, 40, 0x41, 5, 0, 0, 0, 0), (0x7FFF, 0x7FFF, 0, 0, 0, 0, 0, 0))):
            struct.pack_into("<hhBBBBHH", d, held + 12 * k, *e)
        r.data, r.rooms = bytes(d), (room, room + 4)
        self.assertEqual(he.places(r), {5: [{"room": room, "x": 10, "y": 20, "variant": 0x40003}]}, "the second is no enemy")

    def test_animations(self):
        """The four forms of an animation, boxes where it holds them."""
        r = self.rom()
        for kind, body, want in (
                (0, struct.pack("<I", he.BASE + 12) + bytes(4) + b"\3\5" + bytes(14) + b"\4\6", [(3, 5, None, None), (4, 6, None, None)]),
                (1, b"\3\5\0\0\4\6\0\0", [(3, 5, None, None), (4, 6, None, None)]),
                (2, struct.pack("<HHbbBB", 3, 5, -1, -2, 3, 4) * 2, [(3, 5, (-1, -2, 3, 4), None)] * 2),
                (3, struct.pack("<HHbbBBbbBB", 3, 5, -1, -2, 3, 4, -5, -6, 7, 8) * 2, [(3, 5, (-1, -2, 3, 4), (-5, -6, 7, 8))] * 2)):
            r.data = struct.pack("<HH", 2, kind) + body + bytes(32)
            self.assertEqual(he.animation(r, 0), want, kind)
        r.data = struct.pack("<HH", 2, 4) + bytes(32)
        with self.assertRaises(castle_room.RoomError):
            he.animation(r, 0)

    def test_rows(self):
        c = he.catalogue(self.rom({3: "Ice Bat"}))
        self.assertEqual((len(c), c[3]["key"], c[3]["name"]), (100, "hodis:ice_bat", "Ice Bat"))
        self.assertEqual([c[i]["key"] for i in (0, 1, 2, 4)], ["hodis:made_up", "hodis:made_up_2", "hodis:made_up_3", "hodis:made_up_4"])
        self.assertEqual(c[3]["stats"], {"hp": 13, "attack": 5, "defence": 4, "exp": 7, "level": 3, "resist": ["ice"], "weak": ["fire"], "absorb": []})
        self.assertEqual(c[3]["attacks"], [{"power": 5, "elements": ["fire"]}, {"power": 6, "elements": ["ice", "unknown 128"]}])
        self.assertEqual(c[3]["drops"], [{"kind": 1, "item": 2, "chance": 0.0625}])
        self.assertEqual(he.catalogue(self.rom(), hard=True)[3]["stats"]["hp"], 1013)

    def test_damage_is_refused(self):
        r = self.rom()
        d = bytearray(r.data)
        struct.pack_into("<I", d, 0x1000 + 36 * 5, 0x08000100)          # (no function there)
        r.data = bytes(d)
        with self.assertRaises(he.HodisEnemyError):
            he.catalogue(r)
        r = self.rom()
        r.names = len(r.data) - 2
        with self.assertRaises(he.HodisEnemyError):
            he.keys(r)
        with self.assertRaises(he.HodisEnemyError):
            he.Rom(bytes(8 << 20))


@unittest.skipUnless(ROMS, "no Harmony of Dissonance ROM here")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = dumps.open_dump(ROMS[0], "gba-rom")
        try:
            cls.rom = he.Rom(d)
        finally:
            d.close()

    def test_three_whole(self):
        """The Skeleton (two bones), the Axe Armor and the Bat, read out of their own code."""
        for key, want in READ.items():
            d = he.read(self.rom, key)
            for f in ("stands", "flies", "touch", "rom"):
                self.assertIsNotNone(d[f], (key, f))
            for a in d["anims"]:
                self.assertTrue(all(0 <= f < len(d["frames"]) and n > 0 for f, n in a["keys"]), key)
            self.assertEqual(digest(d), want, key)

    def test_everyone_is_there(self):
        """Every enemy makes itself in the test room, is drawn by something and lives for a second."""
        for row in range(he.ROWS):
            st = he.Stage(self.rom, he.ACTORS[row], row, player=110)
            shown = False
            for _ in range(60):
                st.tick()
                shown |= any(a["sprite"] is not None for a in st.look())
            self.assertTrue(shown and st.actors, row)

    def test_the_same_names_as_the_first_room(self):
        from hodlib import cotm_enemies as ce
        names = {n for n in vars(ce.Stage) if not n.startswith("_")}
        self.assertEqual(names - set(dir(he.Stage)), set())
        st = he.Stage(self.rom, 5, seed=7)
        self.assertEqual(st.seed, 7)
        for n in ("root", "actors", "events", "player", "open", "cage", "floor", "t"):
            getattr(st, n)

    def test_the_list(self):
        for p in ROMS:
            d = dumps.open_dump(p, "gba-rom")
            try:
                r = he.Rom(d)
            finally:
                d.close()
            c = he.catalogue(r)
            self.assertEqual(len({e["key"] for e in c}), 100)
            self.assertEqual(digest(sorted(he.places(r).items())), PLACES, p)
            for e in c + he.catalogue(r, hard=True):
                e["source"].pop("release")
            self.assertEqual(digest(c), LIST, p)


LIST = "2d9d5565538d52071cb8706e0f8edd7a6f752a3a703082355d5d03d7d4e841bd"
PLACES = "0e26f38a87852dcf4a8d18119d0b5e9ea8b512114dde07a3ab709002d866eff1"
READ = {"hodis:skeleton": "756b1ad40aa39c1402a497a56e10e7589040ede357ef2a9275a56097593678f3",
        "hodis:axe_armor": "4135fb88d9ce3d94560063e635b2227827724c89ce2aef20af0c37fd197d2993",
        "hodis:bat": "33a73bcaae728080987af710f777748776fe6bbb8b3231aa817ffa2fb7d5fa8c"}

if __name__ == "__main__":
    unittest.main()
