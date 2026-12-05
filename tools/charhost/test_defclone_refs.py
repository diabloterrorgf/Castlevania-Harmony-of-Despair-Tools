"""Item references in a package's def-clone params (tools after 0.7.3): a host character's starting items named
{"item": "<uuid>", "as": "id"} instead of fixed numbers. The parse keeps the params as written (raw_params) and
checks them with the numbers the mod was made with; check(slots=) resolves them for each start (plan "make_params");
hodmod.start_package puts them in before modpackage.reseat, so the record follows the items when another mod takes
their indexes first, and the package's bytes change with them (the Mod Loader's content hash then makes it again).

  .venv/Scripts/python.exe -I tools/charhost/test_defclone_refs.py
Always: the parse, its refusals, start_package. With the development checkout's game (recomps/wrexxial/game; skipped
cleanly without it): check(slots=) with the item at its tested index and moved, and the record made both times.
"""
import copy
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import charseats, gamepaths, hodmod, itemslots, modpackage, recipes  # noqa: E402
import make_test_character as MTC  # noqa: E402

FAILS = []
EXE = os.path.join(REPO, "recomps", "wrexxial", "game", "harmonyrecomp.exe")
DEF = "data/player/player_test13.def"
SUB = "7f1c2a9e-3b4d-4e5f-8a6b-1c2d3e4f5a60"   # (the test's own sub-weapon)
OTHER = "0d9e8f7a-6b5c-4d3e-9f2a-1b0c9d8e7f60"   # (another mod, whose sub-weapon wants the same index)


def check(cond, what):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except (hodmod.PatchError, recipes.RecipeError, modpackage.ModPackageError) as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


def item(uuid, iid, tested):
    return {"uuid": uuid, "id": iid, "kind": "subweapon", "tested_index": tested, "blank": True,
            "text": {"en": ["Sub", "A sub-weapon."]}}


def manifest(fields):
    m, files = MTC.manifest(True, "simon")
    m["packages"][0].pop("seat_names", None)
    m["needs"] = sorted(set(m["needs"]) | {"item-slots"})
    m["item_slots"] = [item(SUB, "sub", 20)]
    m["packages"][0]["make"][DEF]["params"]["fields"].update(fields)
    return m, files



ID = itemslots.KINDS["subweapon"].base + 20
REF = {"item": SUB, "as": "id"}


def test_parse():
    print("-- the parse: references kept as written, checked with the numbers the mod was made with")
    m, files = manifest({"item_0": REF, "collection_count": 1, "collection_0": REF})
    p = hodmod.Patch(hodmod.build_patch(m, files))
    r = p.m["packages"][0]["make"][DEF]
    check(r["raw_params"]["fields"]["item_0"] == REF, "raw_params keeps the reference")
    plain = hodmod.Patch(hodmod.build_patch(*manifest({"item_0": ID, "collection_count": 1, "collection_0": ID}))).m
    check(r["params"] == plain["packages"][0]["make"][DEF]["params"],
          "the parsed params are the plain recipe's with the tested number (%d)" % ID)
    check("raw_params" not in plain["packages"][0]["make"][DEF], "a def-clone without references keeps none")
    bad, files = manifest({})
    bad["packages"][0]["make"]["data/text/textres17_en.txrc"] = {"kind": "text-bank", "params": {
        "lang": "en", "groups": 17, "strings": [[0, {"text": "x"}]], "x": REF}}
    raises(lambda: hodmod.build_patch(bad, files), "a reference in another make kind refused",
           "def-clone and table-row params only")
    m2, files = manifest({"item_0": {"item": "11111111-2222-4333-8444-555555555555", "as": "id"}})
    raises(lambda: hodmod.build_patch(m2, files), "an unknown item (not the mod's, no kind and tested) refused",
           "is not one of this mod's items")
    tr, files = manifest({})
    wrow = next(rel for rel, r in tr["packages"][0]["make"].items() if r["kind"] == "table-row")
    tr["packages"][0]["make"][wrow]["params"]["first"] = {"item": SUB, "as": "index"}
    raises(lambda: hodmod.build_patch(tr, files), "a table-row's first as a reference refused", "never a reference")
    tr, files = manifest({})
    tr["packages"][0]["make"][wrow]["params"]["utility"] = {"item": SUB, "as": "index"}
    raises(lambda: hodmod.build_patch(tr, files), "a table-row's utility (its row count) as a reference refused",
           "utility is a number")
    m3, files = manifest({"item_0": {"item": OTHER, "name": "Other's", "kind": "subweapon", "tested": 30,
                                     "as": "id"}})
    p3 = hodmod.Patch(hodmod.build_patch(m3, files))
    check(itemslots.KINDS["subweapon"].base + 30 in [v for _o, _t, v in p3.m["packages"][0]["make"][DEF]["params"]["set"]],
          "another mod's item, with kind and tested: accepted, at its tested id")
    sp = p.m["packages"][0]
    check(hodmod.start_package(sp, None) is sp and hodmod.start_package(sp, {"make_params": {}}) is sp,
          "start_package without this start's numbers: the spec as parsed")
    return p


def test_starts(p):
    print("-- two starts: the item at its tested index, then moved by another mod's item")
    if not os.path.exists(EXE):
        print("  (no game: skipped)")
        return
    import make_hodmods
    read, stack = make_hodmods.glyph_reader(EXE)
    gd = hodmod._wrexxial_game_data(EXE)
    pk = os.path.join(os.path.dirname(EXE), "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
    cu = p.m["characters"][0]["uuid"]
    seats = charseats.assign([(p.uuid, p.id, [dict(c, seat=13) for c in p.m["characters"]])])
    sp = p.m["packages"][0]
    tested = recipes.run("def-clone", sp["make"][DEF]["params"], read, pkg=20)
    out = {}
    for name, wanted in (("alone", [(p.uuid, p.id, p.m["item_slots"])]),
                         ("moved", [("9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d", "other", [item(OTHER, "o", 20)]),
                                    (p.uuid, p.id, p.m["item_slots"])])):
        slots = itemslots.assign({}, wanted, {})
        idx = slots.at[SUB][1]
        res = hodmod.check(p, EXE, gd, None, None, pk, stack, slots=slots, seats=seats)
        plan = res.get("plan") or {}
        mp = (plan.get("make_params") or {}).get(sp["id"], {}).get(DEF)
        check(res["status"] != "incompatible" and mp is not None,
              "%s: the check resolves the def (%s; sub-weapon index %d)" % (name, res.get("reason"), idx))
        if mp is None:
            continue
        spec = modpackage.reseat(hodmod.start_package(sp, plan), seats.at[cu])
        d = recipes.run("def-clone", spec["make"][DEF]["params"], read, pkg=20)
        want = itemslots.KINDS["subweapon"].base + idx
        offs = [o for o, _t, v in sp["make"][DEF]["params"]["set"] if v == ID]
        check(len(offs) == 2 and all(struct.unpack_from(">I", d, o)[0] == want for o in offs),
              "%s: item_0 and collection_0 in the record are %d (base + this start's %d)" % (name, want, idx))
        out[name] = (idx, d)
    m3, files = manifest({"item_0": {"item": OTHER, "name": "Other's", "kind": "subweapon", "tested": 30,
                                     "as": "id"}})
    p3 = hodmod.Patch(hodmod.build_patch(m3, files))
    res = hodmod.check(p3, EXE, gd, None, None, pk, stack, slots=itemslots.assign(
        {}, [(p3.uuid, p3.id, p3.m["item_slots"])], {}), seats=charseats.assign(
        [(p3.uuid, p3.id, [dict(c, seat=13) for c in p3.m["characters"]])]))
    check(res["status"] == "incompatible" and "not on this start" in (res.get("reason") or ""),
          "another mod's item that is off this start keeps the mod off (%s)" % res.get("reason"))
    if len(out) == 2:
        check(out["alone"][0] == 20 and out["alone"][1] == tested, "alone: index 20, the same record as the "
                                                                   "mod made with")
        check(out["moved"][0] != 20 and out["moved"][1] != out["alone"][1],
              "moved: another index, so the record (and the package's content hash) differs: made again")
        diff = [i for i in range(len(tested)) if out["moved"][1][i] != tested[i]]
        check(diff and all(any(o <= i < o + 4 for o in [o for o, _t, v in sp["make"][DEF]["params"]["set"]
                                                         if v == ID]) for i in diff),
              "moved: only those two fields differ")


def main():
    p = test_parse()
    test_starts(p)
    print("\n%s" % ("all passed" if not FAILS else "%d failed" % len(FAILS)))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
