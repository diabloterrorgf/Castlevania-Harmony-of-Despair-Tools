"""Character slots S7 (docs/research/CHARACTER_SLOTS_DESIGN.md §8) and debug mode's test store (MOD_SAVE_DATA §4.5),
outside the game: the scan's "characters" fields for a mod's details (its id on this start, the "no seat left"
reason), the room summary's seated characters and the "a character you don't have" lines, and the Debug option's
"use a test store" choice reaching the start's store lines. Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_charslots_ui.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import behaviourmod, charseats, hodmod, modstores  # noqa: E402
from modloader import hodmods, steamtunnel  # noqa: E402
from modloader import test_charslots as T  # noqa: E402

check, U = T.check, T.U


def test_details():
    print("-- a mod's details: its characters and their ids on this start")
    tmp = tempfile.mkdtemp(prefix="cslots_ui_")
    real, real_ph = hodmods.hodmod.check, hodmods.playerhost.status
    hodmods.hodmod.check = T.fake_check
    hodmods.playerhost.status = lambda *a, **k: None   # (the host builds: test_charhost_mods, tools/charhost)
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        user = os.path.join(data, "hodmods")
        os.makedirs(builtin)
        os.makedirs(user)

        def put(folder, m):   # (an added mod's characters run on a host: spec v0.23 B)
            mm, files = T.hosted(m) if folder == user else (m, {})
            open(os.path.join(folder, m["id"] + ".hodmod"), "wb").write(hodmod.build_patch(mm, files))
        put(builtin, T.manifest("nathan", [T.char(T.HN, "Nathan Graves", seat=13)], mod_uuid=U(0x500)))
        put(user, T.manifest("alpha", [T.char(U(1), "Al")]))
        put(user, T.manifest("beta", [T.char(U(2), "Bea", seat=13)]))
        put(user, T.manifest("gamma", [T.char(U(3), "Gam"), T.char(U(4), "Gil", **{"def": "data/player/player_test14.def"})],
                             make={T.DEF: T.def_clone(), "data/player/player_test14.def": T.def_clone(14)}))
        put(user, T.manifest("delta", [T.char(U(5), "Del")]))
        put(user, T.manifest("plain"))
        on = {k: {"enabled": True, "order": i} for i, k in enumerate(("nathan", "alpha", "beta", "gamma"))}
        store = {"hodmods.json": on}
        m = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                         lambda c: tmp, lambda c: None, lambda c: [])
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        mods, _stack = m.scan({"exe": os.path.join(tmp, "no.exe")})
        by = {x["id"]: x for x in mods}
        nat, bea = by["nathan"]["characters"], by["beta"]["characters"]
        check(len(nat) == 1 and nat[0]["seat"] is None and nat[0]["pin"] is None and
              "all character seats (12-15) are in use by" in nat[0]["no_seat"] and
              nat[0]["short"] == T.HN[:8] and nat[0]["name"] == "Nathan Graves",
              "Nathan (last by uuid): no seat left, the reason, the short uuid (%s)" % nat)
        check(bea == [{"uuid": U(2), "short": U(2)[:8], "name": "Bea", "seat": 13, "preferred": 13, "pin": None,
                       "no_seat": None, "bench": None, "swap": []}], "Bea: id 13 on this start, her preferred (%s)" % bea)
        gam = by["gamma"]["characters"]
        check([c["seat"] for c in gam] == [14, 15] and all(c["no_seat"] is None for c in gam),
              "gamma: both seated, 14 and 15 (four characters fit) (%s)" % gam)
        dl = by["delta"]["characters"]
        check(dl[0]["seat"] is None and dl[0]["no_seat"] is None, "delta off: no id and no reason (%s)" % dl)
        check(by["plain"]["characters"] == [], "a mod without characters: none")
        json.dumps(hodmods.Mods.public(mods))   # (the page gets it as JSON)
        check(True, "the scan's list stays JSON for the page")
    finally:
        hodmods.hodmod.check, hodmods.playerhost.status = real, real_ph
        shutil.rmtree(tmp, ignore_errors=True)


def test_room():
    print("-- the room: seated characters in the summary, and the marks")
    mods = [{"id": "nathan", "sha256": "a" * 64, "title": "Nathan", "_chars": [[charseats.NATHAN, 12, "Nathan Graves"]]},
            {"id": "hero", "sha256": "b" * 64, "title": "Hero", "_chars": [[U(1), 13, "Hero"]]}]
    mine = steamtunnel.setup_summary([], mods)
    check(mine["ch"] == [[U(1).replace("-", ""), 13, "Hero"], [charseats.NATHAN.replace("-", ""), 12, "Nathan Graves"]],
          "the summary lists the seated characters by uuid32 (%s)" % mine["ch"])
    back = steamtunnel.read_summary(json.dumps(mine))
    check(back["ch"] == mine["ch"], "it reads back")
    old = steamtunnel.read_summary(json.dumps({"c": [], "m": []}))
    check(old is not None and old["ch"] is None, "an older Mod Loader's summary: no character data")
    bad = [steamtunnel.read_summary(json.dumps({"c": [], "m": [["x", "h", "X"]], "ch": c}))
           for c in ([["x" * 32, 13, "Bad"]], [[U(1).replace("-", ""), 16, "Axe"]], [[U(1).replace("-", ""), "13", "S"]],
                     "nope", [[1, 2]])]
    check(all(b is not None and b["ch"] is None and b["m"] == [["x", "h", "X"]] for b in bad),
          "bad character data (a bad uuid, an id outside 12-15, a text id, wrong shapes): only the marks go (%s)" % bad)
    check(steamtunnel.char_lines(mine, back) == [], "the same characters at the same ids: no mark")
    check(steamtunnel.char_lines(mine, old) == [] and steamtunnel.char_lines(old, mine) == [],
          "no mark against an older Mod Loader")
    theirs = steamtunnel.read_summary(json.dumps(steamtunnel.setup_summary([], [
        {"id": "nathan", "sha256": "a" * 64, "_chars": [[charseats.NATHAN, 12, "Nathan Graves"]]},
        {"id": "other", "sha256": "c" * 64, "_chars": [[U(7), 13, "Villa"]]},
        {"id": "hero", "sha256": "b" * 64, "_chars": [[U(1), 14, "Hero"]]},
        {"id": "far", "sha256": "d" * 64, "_chars": [[U(8), 15, ""]]}])))
    lines = steamtunnel.char_lines(mine, theirs)
    check(len(lines) == 3, "three marks (%s)" % lines)
    check(any("you don't have: Villa (id 13); your game shows Hero in its place" in x for x in lines),
          "a character you don't have, at an id yours holds")
    check(any("Hero is id 14 for them, id 13 for you; nobody holds id 14" in x for x in lines),
          "a character you have at another id")
    check(any("you don't have: %s (id 15); nobody holds id 15" % U(8).replace("-", "")[:8] in x for x in lines),
          "no name: the short uuid; nobody at that id here")


def test_debug_store():
    print("-- Debug mode's test store")
    opt = behaviourmod.debug_option()
    check([c["value"] for c in opt["choices"]] == ["off", "on", behaviourmod.DEBUG_STORE] and opt["default"] == "off",
          "the Debug option: off, on, on with a test store")
    blk = {"rows": [], "store_from": []}

    class P:
        m = {"behaviour": blk}
        files = {}
        uuid = U(9)
    act = [{"id": "m%d" % i, "title": "M%d" % i, "patch": P(), "chosen": {behaviourmod.DEBUG_OPTION: v},
            "check": {"plan": {"features": ["behaviour"], "behaviour": None}}}
           for i, v in enumerate(("off", "on", behaviourmod.DEBUG_STORE))]
    got = hodmods.Mods.behaviour_mods(act)
    check([d for _m, _b, _f, d in got] == [False, True, True], "debug mode is on for on and for the test store")
    seen = {}
    real_ss, real_wm, real_ready = modstores.start_stores, behaviourmod.write_mods, hodmods.Mods.__dict__["stores_ready"]
    modstores.start_stores = lambda root, cr, gd, mods, tools, ok, proxy_v2=False: (seen.setdefault("mods", mods) and None, "")
    behaviourmod.write_mods = lambda root, mods, lines, fields=False: ""
    try:
        m = hodmods.Mods.__new__(hodmods.Mods)
        m.feature_root = lambda: "."
        hodmods.Mods.stores_ready = classmethod(lambda cls: True)
        m.write_behaviour(act)
    finally:
        modstores.start_stores, behaviourmod.write_mods = real_ss, real_wm
        hodmods.Mods.stores_ready = real_ready
    check([x[4] for x in seen.get("mods", [])] == [False, False, True],
          "only the test-store choice asks for the test store (%s)" % seen.get("mods"))
    txt = behaviourmod.manifest_text(1, [("main", "lua")], debug=True,
                                     store={"uuid": "0" * 32, "store_from": [], "debug_store": True})
    check("debug_store 1" in txt.splitlines(), "behaviour.txt gets the debug_store line")


def main():
    test_details()
    test_room()
    test_debug_store()
    print("\n%d failed" % len(T.FAILS) if T.FAILS else "\nall passed")
    return 1 if T.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
