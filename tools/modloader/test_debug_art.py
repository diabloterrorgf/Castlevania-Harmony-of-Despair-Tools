"""Offline tests of the Mod Loader's debug-art step (hodmods.Mods.add_debug_art: the debug-font art among a start's
files while a script mod that is on has its Debug switch on): python -I tools/modloader/test_debug_art.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import behaviourmod, debug_font_art, hodmod  # noqa: E402
from modloader import hodmods  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


class P:
    def __init__(self, scripts):
        self.m = {"behaviour": {"scripts": [{"id": "main"}]}} if scripts else {}


def mod(mid, scripts=True, debug=None):
    return {"id": mid, "patch": P(scripts), "chosen": {behaviourmod.DEBUG_OPTION: debug} if debug else {}}


def main():
    real_files, real_ready, real_new = debug_font_art.files, hodmods.Mods.redirects_ready, hodmods.Mods.redirects_new_folders
    made = []

    def fake_files(read):
        made.append(read("opd/skill/rbc/p_rbc08.opd"))
        return {"p_dbg00.opd": b"P", "f_dbg00.csr": b"F", "c_dbg00.col": b"C"}
    debug_font_art.files = fake_files
    hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
    hodmods.Mods.redirects_new_folders = classmethod(lambda cls: True)
    try:
        M = hodmods.Mods.__new__(hodmods.Mods)

        def stack():
            s = hodmod.Stack.__new__(hodmod.Stack)
            s.data, s.by, s.names, s._orig, s.files = {}, {}, {}, {"data/opd/skill/rbc/p_rbc08.opd": b"T"}, None
            s.game_data, s.dlc_root, s._dlc = "", None, {}
            return s
        st = stack()
        check(M.add_debug_art([mod("a", debug="off"), mod("b")], st) is False and not st.data, "no Debug on: nothing added")
        st = stack()
        check(M.add_debug_art([mod("a", scripts=False, debug="on")], st) is False and not st.data,
              "Debug on a mod without scripts: nothing")
        st = stack()
        ok = M.add_debug_art([mod("a"), mod("b", debug="on")], st)
        check(ok and st.data.get("data/opd/skill/dbg/p_dbg00.opd") == b"P" and len(st.data) == 3, "Debug on: the three files")
        check(st.by["data/opd/skill/dbg/p_dbg00.opd"] == ["b"] and made == [b"T"], "made from the game's file, by the mod")
        st = stack()
        check(M.add_debug_art([mod("a", debug=behaviourmod.DEBUG_STORE)], st), "the test-store choice is debug too")
        st = stack()
        for t in hodmods.Mods.DEBUG_ART_FILES:
            st.data[t] = b"mine"
        n = len(made)
        check(M.add_debug_art([mod("a", debug="on")], st) and len(made) == n and st.data[t] == b"mine",
              "a mod makes the art already: kept as it is")
        hodmods.Mods.redirects_new_folders = classmethod(lambda cls: False)
        st = stack()
        check(M.add_debug_art([mod("a", debug="on")], st) is False and not st.data, "an older proxy: nothing (no new folders)")
        hodmods.Mods.redirects_new_folders = classmethod(lambda cls: True)

        def broken(read):
            raise debug_font_art.DebugFontError("x")
        debug_font_art.files = broken
        st = stack()
        check(M.add_debug_art([mod("a", debug="on")], st) is False and not st.data, "art that can't be made: no files, no error")
    finally:
        debug_font_art.files = real_files
        hodmods.Mods.redirects_ready, hodmods.Mods.redirects_new_folders = real_ready, real_new
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
