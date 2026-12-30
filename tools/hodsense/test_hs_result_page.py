"""hs_scene's kind of the screens after a stage (B-sense-online-result-not-seen). The rows are state lines recorded in
kit runs of 2026-12-07 to 2026-12-25: online the results pages 37 and 38 come up while the presence word stays 4, which
used to read as "loading". The title, menus, the lobby, a loading screen, a paused stage and a stage whose result is
set but still runs are no results page."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hs_scene   # noqa: E402

# (run the line was seen in, presence, book, page, manager state, result, players, kind)
ROWS = (
    # online, after a clear and after Survival's end: "loading" before the fix
    ("oh_online_20261220-045342", 4, "open", 37, 0, 1, 0, "result"),
    # (the `read ui` line has no result; it is the guest's page 37 line's, seconds before)
    ("oh_online_20261220-045342 (read ui, a guest)", 4, "open", 38, 0, 1, 0, "result"),
    ("fork_survival_arena_20261214-014057", 4, "open", 38, 0, 4, 0, "result"),
    # online, the results book not open yet
    ("oh_online_20261220-045342", 4, "closed", None, 0, 1, 0, "loading"),
    ("looks_online_20261224-014825", 4, "opening", None, 0, 1, 0, "loading"),
    ("oh_online_20261219-234552", 5, "opening", None, 0, 1, 0, "loading"),   # ("menu" before the fix)
    # offline, as before (kits wait for `menu` on page 38)
    ("boss_checks_20261207-113440", 3, "open", 37, 0, 1, 0, "result"),
    ("api_partials_20261212-120429", 3, "open", 37, 0, -1, 0, "result"),
    ("chapters_many_20261225-114524", 3, "open", 38, 0, 1, 0, "menu"),
    ("chapters_many_20261225-114524", 3, "open", 40, 0, 1, 0, "menu"),
    # title, boot, main menu and its pages
    ("api_0100_fill_stone_online_20261213-185315", 0, "closed", None, 0, 0, 0, "title"),
    ("fork_char_select_20261214-192655", 0, "closed", None, 0, -3, 0, "title"),
    ("fork_smallm_20261222-031039", 2, "open", 39, 0, -1, 0, "menu"),
    ("fork_controls_page_20261220-102949", 2, "open", 52, 0, 0, 0, "menu"),
    # the lobby, before and after a stage
    ("chapter300_online_20261225-040539", 7, "open", 12, 0, 0, 0, "menu"),
    ("custom_palette_late_20261224-041129", 7, "open", 12, 0, -1, 0, "menu"),
    ("fork_f7b_p9_20261214-194555", 7, "open", 13, 0, -2, 0, "menu"),
    # loading
    ("attack_speed_re_20261223-114449", 4, "open", 34, 1, 0, 1, "loading"),
    ("chapter300_online_20261225-040539", 4, "open", 44, 0, 0, 0, "loading"),
    # a stage: running, paused with the system menu or an options page, with its result set but still running
    ("shots_online_20261225-142518", 4, "closed", None, 3, 0, 2, "stage"),
    ("fork_f3_padbox_20261212-141223", 4, "closed", "system", 3, 0, 1, "stage"),
    ("fork_aspect_shapes_20261214-104734", 4, "open", 64, 3, 0, 1, "stage"),
    ("chapters_many_20261225-114524", 4, "closed", None, 3, 1, 1, "stage"),
    ("boss_survival_20261207-185227", 4, "closed", None, 3, 4, 2, "stage"),
)


def st(presence, book, page, mgr, result, players):
    return dict(presence=presence, book=book, page=page, mgr_state=mgr, result=result, players=players, elapsed=19.55,
                limit=1800.0, msgbox=False)


class ResultPage(unittest.TestCase):
    def test_recorded_screens(self):
        for run, *row, want in ROWS:
            s = hs_scene._kind(st(*row), False)
            self.assertEqual(s["kind"], want, (run, row))

    def test_made_up(self):
        for row, want in (
                ((4, "closed", 37, 0, 1, 0), "loading"),   # (a closed book's slot keeps the last page)
                ((4, "open", 37, 0, 0, 0), "loading"),     # (no result: no stage has ended)
                ((4, "open", 37, 0, -1, 0), "loading"),    # (time-up, a quit: no clear)
                ((4, "open", 37, 0, None, 0), "loading"),  # (the manager can't be read)
                ((5, "open", 37, 0, 1, 0), "result"),      # (presence 5: its results pages were not recorded)
                ((5, "open", 38, 0, 1, 0), "result"),
                ((5, "open", 40, 0, 1, 0), "menu"),
                ((5, "opening", None, 0, 0, 0), "menu"),   # (no result: as before)
                ((4, "open", 37, 3, 1, 1), "stage"),       # (players in a running stage)
                ((7, "open", 37, 0, 1, 0), "result")):     # (page 37 anywhere else: as before)
            self.assertEqual(hs_scene._kind(st(*row), False)["kind"], want, row)
        self.assertEqual(hs_scene._kind(st(4, "open", 37, 0, 1, 0), True)["kind"], "unreadable")

    def test_waits(self):
        s = hs_scene._kind(st(4, "open", 37, 0, 1, 0), False)
        self.assertTrue(hs_scene.check("result", s) and hs_scene.check("result-or-lobby", s))
        self.assertFalse(any(hs_scene.check(c, s) for c in ("loading", "menu", "title", "stage")))


if __name__ == "__main__":
    unittest.main()
