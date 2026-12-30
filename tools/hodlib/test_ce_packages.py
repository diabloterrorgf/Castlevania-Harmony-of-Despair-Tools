"""Custom enemies in packages 9, 10 and 17-99 (2026-12-03): which packages, their names, Compendium numbers.

Run: python -m tools.hodlib.test_ce_packages (or python tools/hodlib/test_ce_packages.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from hodlib import customenemies as ce  # noqa: E402
from hodlib import gamefiles  # noqa: E402
OLD = gamefiles.use_test_game()   # (OpenHoD's rules; the stock build's with run_all_tests.py --old-build)


class Packages(unittest.TestCase):
    def test_which(self):
        self.assertEqual(sorted(ce.SAFE_PACKAGES), [9, 10] + list(range(17, 100)))
        self.assertEqual(ce.SAFE_PACKAGES[:6], (20, 19, 18, 17, 10, 9))   # (places fix names: never reordered)
        self.assertEqual(ce.packages_text(), "9, 10 and 17-99")
        for n in list(range(1, 9)) + list(range(11, 17)):   # (official DLC records and the character packs)
            self.assertNotIn(n, ce.SAFE_PACKAGES)
            with self.assertRaises(ce.CustomEnemyError):
                ce.variant_name("DLL_FCzombi", n, 0)
        # no official record index is reachable from an allowed package
        official = set(range(56, 70)) | set(range(76, 80)) | set(range(86, 109)) | set(range(116, 127))
        for p in ce.SAFE_PACKAGES:
            for k in range(ce.MAX_ENEMIES):
                self.assertNotIn(ce.global_index(p, k), official)
        self.assertEqual(ce.global_index(99, 9), 1045)

    def test_old_names_kept(self):
        # the first six packages keep the numbers they had before 2026-12-03 (installed levels keep their records)
        for p, pkg in enumerate((20, 19, 18, 17, 10, 9)):
            for j in range(ce.MAX_PER_BASE):
                self.assertEqual(ce._variant_number(pkg, j), p * ce.MAX_PER_BASE + j + 1)
        self.assertEqual([ce.compendium_number(p, 0) for p in (9, 10, 17, 18, 19, 20)], [93, 103, 113, 123, 133, 143])
        self.assertEqual(ce.clone_game_name("DLL_Abcde", 20), "DLL_abcde")

    def test_unique(self):
        seen = {}
        for pkg in ce.SAFE_PACKAGES:
            for j in range(ce.MAX_PER_BASE):
                n = ce._variant_number(pkg, j)
                self.assertNotIn(n, seen)
                seen[n] = (pkg, j)
        self.assertLess(max(seen), 1 << 9)
        nums = [ce.compendium_number(p, k) for p in ce.SAFE_PACKAGES for k in range(ce.MAX_ENEMIES)]
        self.assertEqual(len(set(nums)), len(nums))
        self.assertLess(max(nums), 1 << 16)   # (+0x4E is a u16)
        names = {ce.clone_game_name("DLL_Abcde", p) for p in ce.packages_for([{"own": {"name": "DLL_Abcde"}}], flips=True)}
        self.assertEqual(len(names), 31)
        self.assertEqual(ce.basegame_name("zombi", 99, 9), "zombi.999")

    def test_any_name(self):   # (OpenHoD runs an enemy under any name: a short one fits every package too)
        for e in ({"base": "DLL_FCbat"}, {"own": {"name": "DLL_Abc12"}}):
            self.assertEqual(ce.packages_for([e]), ce.packages_for([e], flips=True) if OLD else list(ce.SAFE_PACKAGES))
        self.assertIs(ce.any_names(), not OLD)

    def test_fit(self):   # (by case flips: the stock build, and what a chapter says of itself for any game)
        self.assertEqual(ce.packages_for([{"base": "DLL_FCbat"}], flips=True), [20, 19, 18, 17, 10, 9, 21])   # (5 letters: 31 flips)
        self.assertEqual(len(ce.packages_for([{"base": "DLL_FCzombi"}], flips=True)), 85)   # (7 letters)
        self.assertEqual(ce.packages_for([{"own": {"name": "DLL_Abc12"}}], flips=True), [20, 19, 18, 17, 10, 9, 21])   # (3 letters)
        self.assertEqual(len(ce.packages_for([{"base": "zombi"}], flips=True)), 85)   # (base-game copies: any package)
        self.assertEqual(len(ce.packages_for([])), 85)
        for pkg in ce.packages_for([{"base": "DLL_FCzombi"}] * 5, flips=True):
            [ce.variant_name("DLL_FCzombi", pkg, j) for j in range(5)]


if __name__ == "__main__":
    unittest.main()
