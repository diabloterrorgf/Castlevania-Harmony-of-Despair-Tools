"""Tests of a scaled enemy (T-em-variant-scale, docs/research/ENEMY_AI.md 4.10.1): hodlib/spritescale (the opd rewrite and
the resample), art.scale in customenemies.clean_art / finalize / make_variant, the scaled body boxes of enemyclone and
enemymodule's defines. The core check: at 2x every frame draws exactly as the nearest-neighbour 2x of the original.
Cases that need the player's DLC (library.CONTENT) skip without it.

  python -I tools/hodlib/test_spritescale.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce, enemyclone, enemylib, enemymodule, library, spritescale as ss  # noqa: E402
from hodlib.scratch import csrcol, opdfile  # noqa: E402
from hodlib.sprites import Sprite  # noqa: E402

R = ss.R


def _folders():
    try:
        return ce.package_folders(library.CONTENT)
    except (OSError, ce.CustomEnemyError):
        return []


def _dlc_set(base, folders):
    """(folder of the base's own sprites in the DLC, its main .opd name), or None."""
    try:
        _, dlc = ce.base_record(base, folders)
        folder = ce.BASES[base][1][0]
        main = ce.clone_main_opd(enemyclone.unpack(os.path.join(dlc, "dll", "enemy", base + ".dll")), folder)
    except (ce.CustomEnemyError, enemyclone.CloneError, OSError):
        return None
    src = os.path.join(dlc, "data", "enemy", folder)
    return (src, main) if main and os.path.isdir(src) else None


FOLDERS = _folders()
HAVE_DLC = bool(FOLDERS) and _dlc_set("DLL_FCzombi", FOLDERS) is not None


# ---------------------------------------------------------------------- a synthetic set
def _synthetic(folder):
    """A sprite set of our own in `folder`: two pages, a palette bank, and p_tscale.opd with two touching parts (one
    mirrored), a part mirrored both ways that is wider than 128 px at 2x, 2 hitboxes, a frame with its pivot off 0
    and odd offsets, and a key with dx 3. -> main .opd name."""
    rng = np.random.default_rng(7)
    pages = []
    for _ in range(2):
        a = rng.integers(0, 16, (128, 128)).astype(np.uint8)
        a[rng.random((128, 128)) < 0.2] = 0
        pages.append(a)
    for i, a in enumerate(pages):
        open(os.path.join(folder, "f_tscale%d.csr" % i), "wb").write(csrcol.write_csr(a))
    rows = {r: [(0, 0, 0)] + [((r * 40 + i * 13) % 256, (i * 17) % 256, (r * 90 + i * 7) % 256) for i in range(1, 16)]
            for r in range(2)}
    open(os.path.join(folder, "c_tscale.col"), "wb").write(csrcol.write_col(rows))
    P = opdfile.Part
    f0 = opdfile.Frame("stand", 0, 0, [(-6, -18, 12, 18), (-40, -40, 80, 20)],
                       [P(-8, -20, 0, 0, 0, 8, 20, 0, 0), P(0, -20, 0, 8, 0, 8, 20, 1, 2),
                        P(-40, -40, 1, 0, 0, 80, 20, 0, 3)])
    f1 = opdfile.Frame("odd", 5, 3, [(2, -4, 6, 7)], [P(1, -5, 1, 30, 40, 6, 10, 1, 1), P(7, -5, 0, 50, 60, 4, 10, 0, 0)])
    anim = opdfile.Anim("walk", [(0, 5, 3, 0), (1, 7, 0, -2)])
    opd = opdfile.OpdFile("c_tscale.col", ["f_tscale0.csr", "f_tscale1"], [f0, f1], [anim])
    open(os.path.join(folder, "p_tscale.opd"), "wb").write(opd.write())
    return "p_tscale.opd"


def _read(folder, name):
    return opdfile.read(open(os.path.join(folder, name), "rb").read())


def _scaled_copy(src, main, s, tmp):
    t = os.path.join(tempfile.mkdtemp(dir=tmp), "set")
    shutil.copytree(src, t)
    info = ss.scale_sprite_set(t, main, s)
    return t, info


def _expected_cover(opd, pages, fi, s, box):
    """The covered pixels of frame fi at size s, worked out here part by part (each part's edges rounded once, nearest
    neighbour from its own rectangle), on the canvas box (x0, y0, x1, y1) from the pivot."""
    x0, y0, x1, y1 = box
    out = np.zeros((y1 - y0, x1 - x0), bool)
    f = opd.frames[fi]
    names = [n for n, _ in opd.pages]
    for p in f.parts:
        l, t = p.x - f.ox, p.y - f.oy
        L, T, Rr, B = R(s * l), R(s * t), R(s * (l + p.w)), R(s * (t + p.h))
        if Rr <= L or B <= T:
            continue
        m = np.zeros((p.h, p.w), bool)
        cut = pages[names[p.page]][p.v:p.v + p.h, p.u:p.u + p.w] > 0
        m[:cut.shape[0], :cut.shape[1]] = cut
        if p.flip & 2:
            m = m[:, ::-1]
        if p.flip & 1:
            m = m[::-1, :]
        for Y in range(T, B):
            sy = ((2 * (Y - T) + 1) * p.h) // (2 * (B - T))
            for X in range(L, Rr):
                sx = ((2 * (X - L) + 1) * p.w) // (2 * (Rr - L))
                if m[sy, sx]:
                    out[Y - y0, X - x0] = True
    return out


def _pages_of(folder, main):
    """{page name as the opd holds it: indices} of the set whose main .opd is `main` (found as the game would)."""
    sp = Sprite(os.path.join(folder, main))
    return {n: px for (n, _), px in zip(_read(folder, main).pages, sp.pages)}


class Rounding(unittest.TestCase):
    def test_r(self):
        for v in (0.5, 1.5, 2.5, 0.25, 3.75, 7, 0):
            self.assertEqual(R(-v), -R(v), v)
        self.assertEqual((R(0.5), R(1.5), R(2.5), R(-0.5), R(0.49), R(0)), (1, 2, 3, -1, 0, 0))

    def test_scale_box(self):
        self.assertEqual(ss.scale_box(-7, -26, 7, 1, 2.0), (-14, -53, 14, 1))   # (the feet stay at the feet: b - 1 = 0)
        self.assertEqual(ss.scale_box(-7, -26, 7, 1, 1.0), (-7, -26, 7, 1))
        l, t, r, b = ss.scale_box(-8, -6, 8, 9, 1.5)
        self.assertEqual(l, -r)   # (symmetric stays symmetric)
        for base in list(enemyclone.FLY_BOX) + ["DLL_Nothing"]:
            self.assertEqual(enemyclone.fly_box(base, 1.0), enemyclone.fly_box(base))
            self.assertIs(enemyclone.fly_box(base), enemyclone.FLY_BOX.get(base, enemyclone.FLY_BOX_DEFAULT))
        for base in enemyclone.WALK_BOX:
            self.assertIs(enemyclone.walk_box(base, 1.0), enemyclone.WALK_BOX[base])
            self.assertEqual(enemyclone.walk_box(base, 2.0), ss.scale_box(*enemyclone.WALK_BOX[base], s=2.0))
        self.assertIsNone(enemyclone.walk_box("DLL_FCbat", 2.0))
        self.assertEqual(enemyclone.fly_box("DLL_FCbat", 2.0), (-16, -13, 16, 17))   # (t - 1 = -7 -> -14, + 1)

    def test_page_names(self):
        self.assertEqual(ss.page_name("pABCDEombi", 0), "pabcdeombis00")
        self.assertEqual(len(ss.page_name("p_averyverylongstem", 255)), 13)
        with self.assertRaises(ss.ScaleError):
            ss.page_name("p_x", 256)
        with self.assertRaises(ss.ScaleError):
            ss.page_name("p_zz_arc", 1)


class Synthetic(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "src")
        os.makedirs(self.src)
        self.main = _synthetic(self.src)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_2x_draws_as_nearest_neighbour(self):
        """The core check: at 2x each frame's drawing is the original's, every pixel doubled (the mirrored parts too)."""
        t, info = _scaled_copy(self.src, self.main, 2.0, self.tmp)
        a, b = Sprite(os.path.join(self.src, self.main)), Sprite(os.path.join(t, self.main))
        self.assertEqual(len(a.opd.frames), len(b.opd.frames))
        for fi, fr in enumerate(a.opd.frames):
            x0, y0, x1, y1 = fr.bbox()
            img, _ = a.render(fi, (x0, y0, x1, y1))
            big, _ = b.render(fi, (2 * x0, 2 * y0, 2 * x1, 2 * y1))
            self.assertTrue(img[..., 3].any())
            np.testing.assert_array_equal(big, img.repeat(2, 0).repeat(2, 1), err_msg="frame %d" % fi)

    def test_2x_fields(self):
        t, info = _scaled_copy(self.src, self.main, 2.0, self.tmp)
        o, n = _read(self.src, self.main), _read(t, self.main)
        for fo, fn in zip(o.frames, n.frames):
            self.assertEqual((fn.ox, fn.oy, fn.name), (fo.ox, fo.oy, fo.name))
            self.assertEqual(len(fn.hitboxes), len(fo.hitboxes))
            for i in range(len(fo.hitboxes)):
                self.assertEqual(fn.box(i), tuple(2 * v for v in fo.box(i)))
            self.assertTrue(all(p.flip == 0 for p in fn.parts))
        self.assertEqual([(k.frame, k.dur, k.dx, k.dy) for k in n.anims[0].keys], [(0, 5, 6, 0), (1, 7, 0, -4)])
        self.assertEqual(n.col, "c_tscale.col")
        # the part 80 px wide is 160 at 2x: cut into tiles of at most 128
        self.assertTrue(all(p.w <= 128 and p.h <= 128 for f in n.frames for p in f.parts))
        self.assertGreater(len(n.frames[0].parts), len(o.frames[0].parts))
        # the old pages went, the col stayed as it was
        files = set(os.listdir(t))
        self.assertNotIn("f_tscale0.csr", files)
        self.assertNotIn("f_tscale1.csr", files)
        self.assertEqual(open(os.path.join(t, "c_tscale.col"), "rb").read(), open(os.path.join(self.src, "c_tscale.col"), "rb").read())
        self.assertEqual(sorted(f for f in files if f.endswith(".csr")), info["pages"])
        self.assertEqual(info["pages_before"], 2)

    def test_touching_parts_still_touch(self):
        for s in ss.SCALES:
            new, _ = ss.scale_opd(_read(self.src, self.main), _pages_of(self.src, self.main), s, "p_tscale")
            f = new.frames[0]
            # A was [-8, 0), B [0, 8) at y [-20, 0): after scaling both meet at x 0 (no seam, no overlap)
            xs = sorted({(p.x - f.ox, p.x - f.ox + p.w) for p in f.parts if p.y - f.oy >= R(-20 * s)})
            self.assertEqual(xs[0][0], R(-8 * s), s)
            self.assertIn(0, [b for _, b in xs] + [a for a, _ in xs], s)

    def test_structure_and_coverage(self):
        for s in (0.5, 0.75, 1.5, 2.0, 3.0):
            with self.subTest(s=s):
                _structure(self, self.src, self.main, s, self.tmp)

    def test_other_opd_keeps_its_pages(self):
        """A shot .opd in the folder that names a page of the main set: that page stays."""
        o = _read(self.src, self.main)
        shot = opdfile.OpdFile("c_tscale.col", ["f_tscale1.csr"], [opdfile.Frame("s", 0, 0, [], [opdfile.Part(0, 0, 0, 0, 0, 4, 4)])],
                               [opdfile.Anim("a", [(0, 1)])])
        open(os.path.join(self.src, "p_tshot.opd"), "wb").write(shot.write())
        t, _ = _scaled_copy(self.src, self.main, 2.0, self.tmp)
        files = set(os.listdir(t))
        self.assertIn("f_tscale1.csr", files)
        self.assertNotIn("f_tscale0.csr", files)
        self.assertEqual(open(os.path.join(t, "p_tshot.opd"), "rb").read(), shot.write())
        self.assertEqual(len(o.frames), len(_read(t, self.main).frames))

    def test_one_is_byte_identical(self):
        t = os.path.join(self.tmp, "one")
        shutil.copytree(self.src, t)
        self.assertIsNone(ss.scale_sprite_set(t, self.main, 1.0))
        self.assertEqual(sorted(os.listdir(t)), sorted(os.listdir(self.src)))
        for f in os.listdir(t):
            self.assertEqual(open(os.path.join(t, f), "rb").read(), open(os.path.join(self.src, f), "rb").read(), f)

    def test_dry_writes_nothing(self):
        before = {f: open(os.path.join(self.src, f), "rb").read() for f in os.listdir(self.src)}
        info = ss.scale_sprite_set(self.src, self.main, 3.0, dry=True)
        self.assertEqual(info["pages_before"], 2)
        self.assertGreaterEqual(info["pages_after"], 2)
        self.assertEqual({f: open(os.path.join(self.src, f), "rb").read() for f in os.listdir(self.src)}, before)

    def test_idx_pair_refused(self):
        for ext in ("_idx.dds", "_uv.uvb"):
            open(os.path.join(self.src, "p_tscale" + ext), "wb").write(b"x")
        with self.assertRaises(ss.ScaleError) as cm:
            ss.scale_sprite_set(self.src, self.main, 2.0)
        self.assertIn("_idx.dds", str(cm.exception))

    def test_missing_page_refused(self):
        os.remove(os.path.join(self.src, "f_tscale1.csr"))
        with self.assertRaises(ss.ScaleError):
            ss.scale_sprite_set(self.src, self.main, 2.0)


def _structure(tc, src, main, s, tmp):
    """Plan check 3: the scaled set loads, its parts are even and on their pages, its pages exist with names of 15
    characters at most and no _arc, the counts and durations are kept, and its covered pixels are the scaled ones."""
    o = _read(src, main)
    try:
        t, info = _scaled_copy(src, main, s, tmp)
    except ss.ScaleError as ex:
        if "more than 256 pages" in str(ex):   # (a huge boss at 3x: refused, ENEMY_AI.md 4.10.1 R5)
            return False
        raise
    data = open(os.path.join(t, main), "rb").read()
    n = opdfile.read(data)
    n.check()
    view = opdfile.loader_view(data)
    names = [p for p, _ in n.pages]
    tc.assertEqual(len(set(names)), len(names))
    files = {f.lower() for f in os.listdir(t)}
    for nm in names:
        tc.assertLessEqual(len(nm), 15)
        tc.assertNotIn("_arc", nm)
        tc.assertIn(nm.lower() + ".csr", files)
    tc.assertEqual(view[2], [nm + ".csr" for nm in names])
    for f in n.frames:
        for p in f.parts:
            tc.assertTrue(p.w % 2 == 0 and p.h % 2 == 0 and p.u + p.w <= 128 and p.v + p.h <= 128)
    tc.assertEqual(len(n.frames), len(o.frames))
    tc.assertEqual([[(k.frame, k.dur) for k in a.keys] for a in n.anims], [[(k.frame, k.dur) for k in a.keys] for a in o.anims])
    tc.assertEqual([len(f.hitboxes) for f in n.frames], [len(f.hitboxes) for f in o.frames])
    tc.assertEqual(n.col, o.col)
    pages = _pages_of(src, main)
    sp = Sprite(os.path.join(t, main))
    for fi, f in enumerate(o.frames):
        if not f.parts:
            continue
        xs = [p.x - f.ox for p in f.parts] + [p.x - f.ox + p.w for p in f.parts]
        ys = [p.y - f.oy for p in f.parts] + [p.y - f.oy + p.h for p in f.parts]
        box = (R(s * min(xs)), R(s * min(ys)), R(s * max(xs)) + 1, R(s * max(ys)) + 1)
        got = sp.render(fi, box)[0][..., 3] > 0
        np.testing.assert_array_equal(got, _expected_cover(o, pages, fi, s, box), err_msg="%s frame %d at %s" % (main, fi, s))
    return True


@unittest.skipUnless(HAVE_DLC, "no DLC enemies here")
class ShippedSets(unittest.TestCase):
    def test_every_clone_base(self):
        """Plan check 3 over every DLC base's main sprite set at 0.5, 1.5, 2 and 3."""
        tmp = tempfile.mkdtemp()
        try:
            done, refused = 0, []
            for base in sorted(ce.BASES):
                got = _dlc_set(base, FOLDERS)
                if not got:
                    continue
                src, main = got
                for s in (0.5, 1.5, 2.0, 3.0):
                    with self.subTest(base=base, s=s):
                        if _structure(self, src, main, s, tmp):
                            done += 1
                        else:
                            refused.append((base, s))
                        for d in os.listdir(tmp):
                            shutil.rmtree(os.path.join(tmp, d), ignore_errors=True)
            self.assertGreater(done, 100)
            self.assertTrue(all(s == 3.0 for _, s in refused), refused)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class CleanArt(unittest.TestCase):
    def test_values(self):
        self.assertEqual(ce.clean_art("t", {"scale": 2}, base="DLL_FCzombi"), {"scale": 2.0})
        self.assertEqual(ce.clean_art("t", {"scale": 1.0, "hue": 20}, base="DLL_FCzombi"), {"hue": 20.0})
        for bad in (1.7, 4, 0, -2, True, "2", float("nan")):
            with self.assertRaises(ce.CustomEnemyError, msg=bad):
                ce.clean_art("t", {"scale": bad}, base="DLL_FCzombi")
        self.assertEqual(tuple(ce.SCALES), tuple(ss.SCALES))

    def test_refusals(self):
        for base, part in (("DLL_PSberrigan", "Slogra"), ("DLL_FcDracula", "Dracula"), ("DLL_FCskl", "not read yet"),
                           ("cyupa", "fixed path"), ("axe_am", "base-game"), ("zombi", "base-game")):
            with self.assertRaises(ce.CustomEnemyError, msg=base) as cm:
                ce.clean_art("t", {"scale": 2}, base=base)
            self.assertIn(part, str(cm.exception), base)
        for base in ("DLL_FCzombi", "DLL_FCpanther", "DLL_FuHiguruma", "DLL_FuKyokotsu", "DLL_FCbat", "DLL_FCredskl"):
            self.assertIsNone(ce.scale_refused(base), base)

    def test_check_project(self):
        clone = {"name": "DLL_Tscla", "image_base": 0x86000000}
        ok, _ = ce.check_project({"custom_enemies": [{"id": "e0", "base": "DLL_FCzombi", "name": "Big", "desc": "",
                                                      "bestiary": False, "clone": clone, "art": {"scale": 2}}]})
        self.assertEqual(ok[0]["art"], {"scale": 2.0})
        for e, part in (({"base": "DLL_PSberrigan", "clone": dict(clone)}, "Slogra"),
                        ({"base": "zombi"}, "base-game"),
                        ({"base": "axe_am"}, "base-game")):
            entry = dict({"id": "e0", "name": "Big", "desc": "", "bestiary": False, "art": {"scale": 2}}, **e)
            with self.assertRaises(ce.CustomEnemyError, msg=e) as cm:
                ce.check_project({"custom_enemies": [entry]})
            self.assertIn(part, str(cm.exception))
        with self.assertRaises(ce.CustomEnemyError) as cm:   # (a DLC variant's shared art)
            ce.check_project({"custom_enemies": [], "enemy_art": {"DLL_FCzombi": {"scale": 2}}})
        self.assertIn("own module", str(cm.exception))


class Defines(unittest.TestCase):
    def test_box_defines(self):
        self.assertEqual(enemymodule.box_defines("DLL_FCzombi"),
                         " -DHODAI_BOX_L=-8 -DHODAI_BOX_T=-8 -DHODAI_BOX_R=8 -DHODAI_BOX_B=8"
                         " -DHODAI_WALK_L=-7 -DHODAI_WALK_T=-26 -DHODAI_WALK_R=7 -DHODAI_WALK_B=1")
        d = enemymodule.box_defines("DLL_FCzombi", 2.0)
        self.assertIn("-DHODAI_WALK_L=-14 -DHODAI_WALK_T=-53 -DHODAI_WALK_R=14 -DHODAI_WALK_B=1", d)
        self.assertIn("-DHODAI_BOX_L=-16 -DHODAI_BOX_T=-17 -DHODAI_BOX_R=16 -DHODAI_BOX_B=15", d)
        self.assertIn("-DHODAI_BOX_L=-16 -DHODAI_BOX_T=-13 -DHODAI_BOX_R=16 -DHODAI_BOX_B=17", enemymodule.box_defines("DLL_FCbat", 2.0))
        self.assertNotIn("WALK", enemymodule.box_defines("DLL_FCbat", 2.0))


class MakeVariant(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = (enemylib.LIB, enemylib.ASSETS)
        enemylib.LIB = os.path.join(self.tmp, "enemies")
        enemylib.ASSETS = os.path.join(self.tmp, "assets")
        os.makedirs(enemylib.LIB)
        os.makedirs(enemylib.ASSETS)

    def tearDown(self):
        enemylib.LIB, enemylib.ASSETS = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def saved(self, **kw):
        e = {"id": "tsrc1", "base": "zombi", "name": "Source", "version": 1, "modified": 1, "hp": 100, "attack": 20,
             "defense": 5, "points": 50, "resist": [0] * 11}
        e.update(kw)
        return enemylib.save(e)

    def test_dlc_variant_gets_the_clone_message(self):
        src = self.saved(base="DLL_FCzombi", kind="variant")
        with self.assertRaises(enemylib.EnemyLibError) as cm:
            enemylib.make_variant({"id": src["id"]}, {"name": "x", "art": {"scale": 2}}, None, save_it=False)
        self.assertIn("own module", str(cm.exception))

    def test_clone_scale_and_colours(self):
        cid = "tcln3"
        self.saved(id=cid, base="DLL_FCzombi", kind="clone", clone={"name": enemylib.clone_name(cid), "image_base": "0x86000000"})
        v = enemylib.make_variant({"id": cid}, {"name": "Big Red", "art": {"scale": 2, "tint": "#ff0000", "tint_amount": 50}}, None)
        self.assertEqual((v["kind"], v["art"]["scale"], v["art"]["tint"]), ("clone", 2.0, "#ff0000"))
        self.assertEqual(enemylib.art_scale(v), 2.0)
        v2 = enemylib.make_variant({"id": v["id"]}, {"name": "Back", "art": {"scale": None}}, None, save_it=False)
        self.assertNotIn("scale", v2.get("art") or {})
        for bad in (1.7, 10, "big"):
            with self.assertRaises(enemylib.EnemyLibError, msg=bad) as cm:
                enemylib.make_variant({"id": cid}, {"name": "x", "art": {"scale": bad}}, None, save_it=False)
            self.assertIn("size", str(cm.exception))

    def test_refused_base(self):
        cid = "tcln4"
        self.saved(id=cid, base="DLL_PSberrigan", kind="clone", clone={"name": enemylib.clone_name(cid), "image_base": "0x86000000"})
        with self.assertRaises(enemylib.EnemyLibError) as cm:
            enemylib.make_variant({"id": cid}, {"name": "x", "art": {"scale": 2}}, None, save_it=False)
        self.assertIn("Slogra", str(cm.exception))
        with self.assertRaises(enemylib.EnemyLibError):   # (a base-game copy)
            enemylib.make_variant({"id": self.saved()["id"]}, {"name": "x", "art": {"scale": 2}}, None, save_it=False)


@unittest.skipUnless(HAVE_DLC, "no DLC enemies here")
class Finalize(unittest.TestCase):
    """Plan check 5: a zombie clone at 2x in a package of our own (library.CONTENT for the DLC)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dst = os.path.join(self.tmp, "market", "lvl")
        os.makedirs(os.path.join(self.dst, "data", "enemy"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, art):
        e = {"id": "e0", "base": "DLL_FCzombi", "name": "Big Zombie", "desc": "", "bestiary": False,
             "clone": {"name": "DLL_Tscla", "image_base": "0x86000000"}}
        if art is not None:
            e["art"] = art
        with open(os.path.join(self.dst, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
            json.dump({"enemies": [e], "art": {}}, f)
        return ce.finalize(self.dst, 20, library.CONTENT)

    def _tree(self):
        root = os.path.join(self.dst, "data", "enemy")
        return {os.path.relpath(os.path.join(d, f), root): open(os.path.join(d, f), "rb").read()
                for d, _, fs in os.walk(root) for f in fs if f != os.path.basename(ce.RECIPE)}   # (the recipe: as written)

    def test_scaled_clone(self):
        self._run(None)
        plain = self._tree()
        self._run({"scale": 2})
        big = self._tree()
        own = [k for k in big if k.startswith("DLL_Tscla" + os.sep)]
        main = [k for k in own if k.endswith(".opd")]
        self.assertEqual(len(main), 1)
        name = os.path.basename(main[0])
        self.assertEqual(name, ce.clone_sprite_name("p_FCzombi.opd", "DLL_Tscla"))
        o, n = opdfile.read(plain[main[0]]), opdfile.read(big[main[0]])
        stem = name[:-4]
        self.assertEqual([p for p, _ in n.pages], [ss.page_name(stem, 0)])
        for fo, fn in zip(o.frames, n.frames):
            self.assertEqual(fn.box(0), tuple(2 * v for v in fo.box(0)))
        self.assertNotIn(os.path.join("DLL_Tscla", ce.clone_sprite_name("f_FCzombi.csr", "DLL_Tscla")), big)   # (old page gone)
        self.assertIn(os.path.join("DLL_Tscla", ss.page_name(stem, 0) + ".csr"), big)
        others = {k: v for k, v in big.items() if not k.startswith("DLL_Tscla" + os.sep)}
        self.assertTrue(others)
        self.assertEqual(others, {k: v for k, v in plain.items() if not k.startswith("DLL_Tscla" + os.sep)})   # (stock)

    def test_one_is_unchanged(self):
        self._run(None)
        plain = self._tree()
        self._run({"scale": 1.0})
        self.assertEqual(self._tree(), plain)

    def test_stock_names_refused(self):
        with mock.patch.object(ce, "rename_clone_sprites", return_value=None):
            with self.assertRaises(ce.CustomEnemyError) as cm:
                self._run({"scale": 2})
        self.assertIn("stock names", str(cm.exception))
        self.assertFalse(os.path.exists(os.path.join(self.dst, "data", "enemy", "DLL_Tscla")))

    def test_module_of_another_size_refused(self):
        d = os.path.join(self.dst, ce.MODULES_DIR, "harmonyrecomp")
        os.makedirs(d)
        with open(os.path.join(d, "DLL_Tscla.harmonyrecomp.json"), "w") as f:
            json.dump({"image_base": "0x86000000"}, f)
        with self.assertRaises(ce.CustomEnemyError) as cm:
            self._run({"scale": 2})
        self.assertIn("another size", str(cm.exception))
        with open(os.path.join(d, "DLL_Tscla.harmonyrecomp.json"), "w") as f:
            json.dump({"image_base": "0x86000000", "scale": 2.0}, f)
        self._run({"scale": 2})


if __name__ == "__main__":
    unittest.main()
