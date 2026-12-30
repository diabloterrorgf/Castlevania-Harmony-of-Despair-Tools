"""ROM frames made of parts and enemies with many frames (hodlib/scratch/ownedit.py, ownrom.py, artpack.py): made-up pictures only."""
import json
import os
import sys
import time
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib.scratch import artpack, csrcol, opdfile, ownedit, ownrom  # noqa: E402


class Source:
    """A ROM source of two pictures: a red bar 4 x 2 whose origin is its left end's middle, and a blue 2 x 2 block around its origin."""

    def image(self, n, flips=True):
        return (0, -1, 4, 2, [1] * 8) if n == 0 else (-1, -1, 2, 2, [2] * 4)

    def palette(self, k):
        return [(0, 0, 0), (31, 0, 0), (0, 0, 31 - k)] + [(0, 0, 0)] * 13


def part(frame, at=(0, 0), turn=0, flip=(False, False), palette=0):
    return {"src": "body", "frame": frame, "palette": palette, "at": list(at), "flip": list(flip), "turn": turn}


SRCS = {"body": Source()}


class Drawing(unittest.TestCase):
    def test_turning(self):
        """A quarter clockwise: the bar that pointed right points down; flipped it points left."""
        for turn, flip, box in ((0, (0, 0), (0, -1, 4, 1)), (0x4000, (0, 0), (-1, 0, 1, 4)), (0x8000, (0, 0), (-4, -1, 0, 1)),
                                (0xC000, (0, 0), (-1, -4, 1, 0)), (0, (1, 0), (-4, -1, 0, 1)), (0x4000, (1, 0), (-1, -4, 1, 0))):
            (img, x, y), = ownrom.draw_parts(SRCS, {"parts": [part(0, turn=turn, flip=[bool(v) for v in flip])]})
            self.assertEqual((x, y, x + img.shape[1], y + img.shape[0]), box, (turn, flip))
            self.assertEqual(tuple(ownrom.turned_box(0, -1, 4, 2, flip, turn)), box)
            self.assertTrue((img[..., 3] == 255).all(), "no hole in it")

    def test_every_angle_fits_its_box(self):
        for turn in range(0, 65536, 512):
            (img, x, y), = ownrom.draw_parts(SRCS, {"parts": [part(0, turn=turn)]})
            l, t, r, b = ownrom.turned_box(0, -1, 4, 2, (False, False), turn)
            self.assertEqual((x, y, img.shape[1], img.shape[0]), (l, t, r - l, b - t))
            self.assertTrue(5 <= (img[..., 3] > 0).sum() <= 11, turn)

    def test_the_first_is_in_front(self):
        img, pivot = ownrom.draw(SRCS, {"parts": [part(1), part(0, (-2, 0))]}, 0)
        self.assertEqual((img.shape[:2], pivot), ((2, 4), (2, 1)))
        self.assertEqual([tuple(c[:3]) for c in img[0]], [(255, 0, 0), (0, 0, 255), (0, 0, 255), (255, 0, 0)])

    def test_plain_pieces(self):
        """Flat pieces of one colour side by side, as a fan has them: each dot is of one of them, none is missing between them; and one is turned over and round as a picture is."""
        ring = [[round(20 * k * np.cos(a)), round(20 * k * np.sin(a))] for k in (1, 2) for a in np.linspace(0, 2, 9)]
        fan = [dict(part(0), plain={"colour": [130, 0, 200], "corners": [ring[i], ring[i + 1], ring[i + 10], ring[i + 9]]}, alpha=10) for i in range(8)]
        whole = dict(part(0), plain={"colour": [130, 0, 200], "corners": ring[:9] + ring[:8:-1]}, alpha=10)
        img, pivot = ownrom.draw(SRCS, {"parts": fan}, 0)
        one, at = ownrom.draw(SRCS, {"parts": [whole]}, 0)
        self.assertEqual(pivot, at)
        self.assertTrue((img == one).all())
        self.assertGreater((img[..., 3] > 0).sum(), 1000)
        self.assertEqual({tuple(c) for c in img[img[..., 3] > 0]}, {(130, 0, 200, 82)})
        bar = {"colour": [1, 2, 3], "corners": [[0, -1], [4, -1], [4, 1], [0, 1]]}          # (the red bar's shape)
        for turn, flip in ((0, (False, False)), (0x4000, (False, False)), (0, (True, False))):
            (a, x, y), (b, u, v) = ownrom.draw_parts(SRCS, {"parts": [dict(part(0, (3, 5), turn, flip), plain=bar), part(0, (3, 5), turn, flip)]})
            self.assertEqual((a.shape, x, y), (b.shape, u, v))
            self.assertTrue((a[..., 3] == b[..., 3]).all())
        for wrong in ({"colour": [1, 2], "corners": bar["corners"]}, {"colour": [1, 2, 256], "corners": bar["corners"]}, {"colour": [1, 2, 3], "corners": bar["corners"][:2]},
                      {"colour": [1, 2, 3], "corners": bar["corners"] * 3}, {"colour": [1, 2, 3], "corners": [[0, 0], [9999, 0], [0, 9]]}, [], dict(bar, more=1)):
            with self.assertRaises(ownedit.OwnEditError):
                ownedit._parts([dict(part(0), plain=wrong)], SRCS, "it")
        self.assertEqual(ownedit._parts([dict(part(0), plain=bar)], SRCS, "it")[0]["plain"], bar)
        for wrong in (None, "x", {"colour": "abc", "corners": bar["corners"]}, {"colour": [1, 2, True], "corners": bar["corners"]}, {"colour": [1, 2, -1], "corners": bar["corners"]}, {"colour": [1, 2, 3.5], "corners": bar["corners"]},
                      {"colour": [1, 2, 3], "corners": [[0, 0], [4, float("nan")], [4, 4]]}, {"colour": [1, 2, 3], "corners": [[0, 0], [4, 0, 1], [4, 4]]}, {"colour": [1, 2, 3], "corners": [[0, 0], 4, [4, 4]]},
                      {"colour": [1, 2, 3], "corners": [[0, 0], [ownedit.MAX_CORNER + 1, 0], [4, 4]]}):
            with self.subTest(wrong), self.assertRaises(ownedit.OwnEditError):
                ownedit._parts([dict(part(0), plain=wrong)], SRCS, "it")
        for more in ({"m": [0x8000, 0, 0, 0x8000]}, {"cut": [0, 2]}, {"light": 3}, {"piece": 0}, {"src": "nobody's"}):          # (none can make it larger than its corners)
            with self.subTest(more), self.assertRaises(ownedit.OwnEditError):
                ownedit._parts([dict(part(0), plain=bar) | more], SRCS, "it")
        for line in ([[0, 0], [9, 0], [5, 0]], [[3, 3]] * 3):              # (it encloses nothing: a dot, no empty picture)
            self.assertEqual((ownrom.draw(SRCS, {"parts": [dict(part(0), plain={"colour": [1, 2, 3], "corners": line})]}, 0)[0][..., 3] > 0).sum(), 1)

    def test_plain_pieces_count_as_drawn(self):
        """Large ones in many frames: refused by the limit on pictures, long before all of them are drawn."""
        n = 250                                          # (a frame is 512 to a side at the most)
        big = [dict(part(0), plain={"colour": [1, 2, i], "corners": [[-n, -n], [n, -n], [n, n], [-n, n]]}) for i in range(4)]
        frames = [{"rom": {"parts": big}, "palette": 0, "boxes": []}] * 50
        made = []
        with mock.patch.object(ownedit, "check_pixels", lambda *a: None), mock.patch.object(ownedit, "uses_game_art", lambda own: False), mock.patch.object(ownedit, "uses_rom_art", lambda own: True), \
                mock.patch.object(ownrom, "open_sources", lambda own: SRCS), mock.patch.object(ownrom, "join", side_effect=lambda parts, real=ownrom.join: made.append(1) or real(parts)), \
                mock.patch.object(ownedit, "MAX_FRAME_PIXELS", 10_000_000), self.assertRaisesRegex(ownedit.OwnEditError, "too large"):
            ownedit.frame_inputs({"frames": frames})
        self.assertLess(len(made), 12)


class Faint(unittest.TestCase):
    """See-through pictures: their pixels stay, in palette colours that are as see-through (the game's own ghosts have such)."""
    def test_faint(self):
        dot = np.zeros((4, 4, 4), np.uint8)
        dot[1, 2] = 200, 30, 10, 255
        for a in range(1, 32):
            got = ownrom._faint(dot, a)
            self.assertEqual((int((got[..., 3] > 0).sum()), int(got[1, 2, 3])), (1, round(a * 255 / 31)), a)

    def test_packed(self):
        """Solid blue before two red bars, one half see-through and one hardly there: the same red three times in one row, told apart by its level."""
        parts = [part(1), dict(part(0, (0, 0)), alpha=16), dict(part(0, (4, 0)), alpha=1), part(0, (8, 0))]
        items = ownrom.draw_parts(SRCS, {"parts": parts})
        img, (px, py) = ownrom.join(items)
        packed = artpack.pack([{"image": img, "pivot": (px, py), "parts": [(p, x + px, y + py) for p, x, y in reversed(items)]}])
        self.assertEqual(len(packed.rows), 1)
        self.assertEqual(sorted(artpack.level_of(c) for c in packed.rows[0] if c[0] == 255), [0, 7, 14])
        got, _ = artpack.render(packed, 0)
        self.assertEqual(got.shape, img.shape)
        self.assertLessEqual(int(np.abs(got[..., 3].astype(int) - img[..., 3]).max()), 9, "as see-through as asked, in steps of 17")
        self.assertTrue((got[:, :2] == img[:, :2]).all(), "solid where the block is")
        file = csrcol.rows_rgb(csrcol.write_col(packed.rows), [0])[0]
        self.assertEqual(sorted(c[3] for c in file if c[0] == 255), [0, 7, 14])

    def pack(self, *many):
        """Frames of draw_parts' parts, packed: with the patches and without them."""
        frames, kept = [], {}
        for parts in many:
            items = ownrom.draw_parts(SRCS, {"parts": parts}, kept)
            img, (px, py) = ownrom.join(items)
            frames.append({"image": img, "pivot": (px, py), "parts": [(p, x + px, y + py) for p, x, y in reversed(items)]})
        with mock.patch.object(artpack, "_lay_patches", lambda cuts, rows: None):
            bare = artpack.pack(frames)
        return frames, artpack.pack(frames), bare

    def test_see_through_over_something(self):
        """The game shows a frame's front pixel in place of the one behind it: patches hold the mixed colour, and the parts themselves stay."""
        frames, packed, bare = self.pack([dict(part(0), alpha=16), part(1, (1, 0))], [dict(part(0), alpha=16), dict(part(0, (2, 0)), alpha=8)],
                                         [part(0), dict(part(1), alpha=9)], [dict(part(0), alpha=16), part(1, (9, 0))])
        off = []
        for k, f in enumerate(frames):
            for p in (packed, bare):
                a, b = (v[..., :3] * (v[..., 3:] / 255) + 255 * (1 - v[..., 3:] / 255) for v in (artpack.render(p, k)[0], f["image"]))
                off.append(float(np.abs(a - b).max()))
            for p, q in zip(packed.frames[k].parts, bare.frames[k].parts):
                self.assertEqual((p.x, p.y, p.w, p.h, p.pal), (q.x, q.y, q.w, q.h, q.pal))
                self.assertTrue((packed.pages[p.page][p.v:p.v + p.h, p.u:p.u + p.w] == bare.pages[q.page][q.v:q.v + q.h, q.u:q.u + q.w]).all())
        self.assertLess(max(off[::2]), 18, "as wanted, to a step of the see-through levels")
        self.assertGreater(min(off[1], off[3]), 25, "without them it isn't")
        self.assertEqual([len(f.parts) for f in packed.frames], [3, 3, 2, 2], "only where something shines through")

    def test_a_strangers_file(self):
        """Very many large see-through parts over one another, all of other colours: it stays within the limits, in time and in what is added."""
        chance = np.random.default_rng(1)
        many = [np.dstack([chance.integers(0, 256, (600, 600, 3)), np.full((600, 600), a)]).astype(np.uint8) for a in (120, 90, 60)]
        frames = [{"image": many[0], "pivot": (0, 0), "parts": [(m, 7 * i, k) for i, m in enumerate(many)]} for k in range(12)]
        with mock.patch.object(artpack, "_lay_patches", lambda cuts, rows: None):
            bare = artpack.pack(frames)
        begin = time.perf_counter()
        packed = artpack.pack(frames)
        self.assertLess(time.perf_counter() - begin, 60)
        self.assertLessEqual(max(len(p.parts) - len(q.parts) for p, q in zip(packed.frames, bare.frames)), artpack.PATCH_PARTS)
        self.assertLessEqual(len(packed.pages) - len(bare.pages), 2 * artpack.PATCH_PIXELS // 128 ** 2)
        self.assertLess(len(packed.rows), artpack.MAX_ROWS)

    def test_nothing_to_patch_nothing_changes(self):
        """No see-through part before another one: the same pages, rows and frames."""
        _, packed, bare = self.pack([part(0), part(1)], [dict(part(0), alpha=16), part(1, (9, 0))])
        said = lambda k: [(p.x, p.y, p.page, p.u, p.v, p.w, p.h, p.pal) for f in k.frames for p in f.parts]  # noqa: E731
        self.assertEqual((packed.rows, said(packed)), (bare.rows, said(bare)))
        self.assertTrue(all((a == b).all() for a, b in zip(packed.pages, bare.pages)) and len(packed.pages) == len(bare.pages))

    def test_no_room_for_patches(self):
        """No palette rows left, or more than is weighed for one enemy: packed as it was without them, never refused."""
        parts = [dict(part(0), alpha=16), part(1, (1, 0))]
        for name, value in (("MAX_ROWS", 1), ("PATCH_WORK", 0), ("PATCH_PIXELS", 0), ("PATCH_PAIRS", 3), ("PATCH_PARTS", 0)):
            with self.subTest(name), mock.patch.object(artpack, name, value):
                _, packed, bare = self.pack(parts)
                self.assertEqual((packed.rows, len(packed.frames[0].parts)), (bare.rows, 2))

    def test_other_pictures_as_before(self):
        """A maker's picture with soft edges: solid from half on, else a hole."""
        img = np.zeros((2, 4, 4), np.uint8)
        img[:] = [[(9, 9, 9, a) for a in (40, 127, 128, 255)]] * 2
        packed = artpack.pack([{"image": img, "pivot": (0, 0)}])
        self.assertEqual(([(p.x, p.w) for p in packed.frames[0].parts], {len(c) for c in packed.rows[0]}), ([(2, 2)], {3}))


class ManyFrames(unittest.TestCase):
    def test_packed_and_read_back(self):
        """600 frames of two parts each: every picture is stored once, and the file says what was given."""
        kept, frames = {}, []
        for k in range(600):
            items = ownrom.draw_parts(SRCS, {"parts": [part(1, (k % 50, 0)), part(0, turn=512 * (k % 128), palette=1)]}, kept)
            img, (px, py) = ownrom.join(items)
            frames.append({"image": img, "pivot": (px, py), "hitboxes": [(0, 0, 2, 2)], "name": "f%d" % k,
                           "parts": [(p, x + px, y + py) for p, x, y in reversed(items)]})
        self.assertEqual(len(kept), 129)
        own = {"stem": "parts", "anims": [{"name": "all", "keys": [[k, 2] for k in range(200, 455)]}], "attack_box": True}
        packed, blob, files = ownedit.make_art(own, frames)
        self.assertLessEqual(packed.parts_unique, 129)
        got = opdfile.read(blob)
        self.assertEqual(len(got.frames), 1200, "each once more for the attack box")
        self.assertEqual(got.write(), blob)
        self.assertEqual([[k.frame, k.dur] for k in got.anims[0].keys], own["anims"][0]["keys"])
        for k in (0, 299, 599):
            img, at = artpack.render(packed, k)
            want = frames[k]
            ys, xs = np.nonzero(want["image"][..., 3])
            w = want["image"][ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            self.assertTrue((img[:w.shape[0], :w.shape[1]] == w).all(), k)
            self.assertEqual(len(got.frames[k].parts), 2)

    def test_an_enemy_with_many_frames(self):
        own = ownedit.new_own("eabcd")
        own.update(images=["a.png"], frames=[{"src": 0, "pivot": [1, 1], "boxes": [[0, 0, 2, 2]]}] * 256,
                   anims=[{"name": "idle", "keys": [[0, 5]], "loop": True}])
        few = ownedit.validate(own)
        self.assertEqual(few["v"], ownedit.V)
        own["frames"] = own["frames"] * 2
        many = ownedit.validate(own)
        self.assertEqual((many["v"], len(many["frames"])), (ownedit.V_FALL, 512), "older tools refuse it")
        self.assertEqual(ownedit.validate(json.loads(json.dumps(many))), many)


class Checked(unittest.TestCase):
    def test_too_far_apart(self):
        with self.assertRaises(ownrom.RomError):
            ownrom.draw(SRCS, {"parts": [part(0, (-1024, 0)), part(1, (1024, 0))]}, 0)

    def test_too_many_pixels(self):
        """Many large frames from a stranger's level stop the build before they fill the memory."""
        own = ownedit.new_own("eabcd")
        own["frames"] = [{"rom": {"parts": [part(0, (-200, -200)), part(1, (200, 200))]}, "palette": 0}] * 9
        with mock.patch.object(ownedit, "uses_rom_art", lambda o: True), mock.patch.object(ownrom, "open_sources", lambda o: SRCS), \
                mock.patch.object(ownedit, "check_pixels", lambda *a: None):
            self.assertEqual(len(ownedit.frame_inputs(own)), 9)
            with mock.patch.object(ownedit, "MAX_FRAME_PIXELS", 1_000_000), self.assertRaisesRegex(ownedit.OwnEditError, "too large"):
                ownedit.frame_inputs(own)

    def test_too_many_pixels_left_out(self):
        """A file that has large pictures drawn and keeps one column or one dot of each is stopped like one that keeps them whole; the same one again costs nothing."""

        class Large(Source):
            drawn = 0

            def image(self, n, flips=True):
                self.drawn += 1
                return 0, 0, 128, 128, [1] * (128 * 128)
        own = ownedit.new_own("eabcd")
        frame = lambda **how: {"rom": {"parts": [dict(part(0), **how)]}, "palette": 0}
        column = lambda k: frame(m=[0x8000, 0, 0, 0x4000], cut=[k, k + 1])        # (1024 x 512 drawn, 1 x 512 kept)
        dot = lambda k: frame(m=[32 - k, 0, 0, 32])                               # (128 x 128 drawn, one dot kept)
        for one, size, kinds, most, stops in ((column, (512, 1), 9, 5_000_000, False), (column, (512, 1), 9, 2_500_000, True), (column, (512, 1), 1, 2_500_000, False),
                                              (dot, (1, 1), 9, 160_000, False), (dot, (1, 1), 9, 80_000, True), (dot, (1, 1), 1, 80_000, False)):
            own["frames"], large = [one(k % kinds) for k in range(9)], Large()
            with self.subTest(size=size, kinds=kinds, most=most), mock.patch.object(ownedit, "uses_rom_art", lambda o: True), mock.patch.object(ownrom, "open_sources", lambda o: {"body": large}), \
                    mock.patch.object(ownedit, "check_pixels", lambda *a: None), mock.patch.object(ownedit, "MAX_FRAME_PIXELS", most):
                if stops:
                    with self.assertRaisesRegex(ownedit.OwnEditError, "too large"):
                        ownedit.frame_inputs(own)
                else:
                    self.assertEqual([f["image"].shape[:2] for f in ownedit.frame_inputs(own)], [size] * 9)
                self.assertEqual(large.drawn, 5 if stops else kinds)          # (it stops as soon as it is too much)

    def test_parts(self):
        good = [part(0, (3, -4), 512, (True, False), 2), part(1)]
        self.assertEqual(ownedit._parts(good, {"body": {}}, "it"), good)
        for bad in ([], [dict(good[0], src="legs")], [dict(good[0], turn=65536)], [dict(good[0], flip=[1, 0])], [dict(good[0], at=[1])],
                    [{k: v for k, v in good[0].items() if k != "turn"}], good * 40):
            with self.assertRaises(ownedit.OwnEditError):
                ownedit._parts(bad, {"body": {}}, "it")


if __name__ == "__main__":
    unittest.main()
