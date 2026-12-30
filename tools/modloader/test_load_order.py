"""Load order and ranges in a hodmod manifest (T-loader-mod-order-decl): load_after / load_before, max_version,
optional depends, needs_features. Run: py -3.12 tools/modloader/test_load_order.py (or pytest)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import hodmod, identity  # noqa: E402
from modloader import hodmods  # noqa: E402
from modloader import test_hodmod_uuid as t  # noqa: E402

U = {n: identity.mint() for n in "abcd"}


def mk(n, **kw):
    return t.patch(t.man(n, uuid=U[n], **kw))


def ids(ps):
    return [p.id for p in ps]


def test_parse():
    f = len(t.FAILS)
    p = mk("a", depends=[{"uuid": U["b"], "min_version": 2, "max_version": 4, "optional": True}],
           load_after=[{"uuid": U["c"], "name": "C"}], load_before=[{"uuid": U["d"]}], needs_features=["water-hazard", "behaviour"])
    d = p.m["depends"][0]
    t.check(d["max_version"] == 4 and d["optional"] is True and p.m["load_after"][0]["uuid"] == U["c"] and
            p.m["needs_features"] == ["behaviour", "water-hazard"], "parsed")
    q = t.patch(t.man())
    t.check(q.m["load_after"] == [] and q.m["load_before"] == [] and q.m["needs_features"] == [], "defaults empty")
    t.raises(lambda: mk("a", depends=[{"uuid": U["b"], "min_version": 3, "max_version": 2}]), "max below min", "below min_version")
    t.raises(lambda: mk("a", depends=[{"uuid": U["b"], "optional": "yes"}]), "optional not bool", "optional")
    t.raises(lambda: mk("a", load_after=[{"uuid": U["a"]}]), "after itself", "own uuid")
    t.raises(lambda: mk("a", load_after=[{"uuid": U["b"], "min_version": 1}]), "load_after has no version", "load_after[0]")
    t.raises(lambda: mk("a", load_after=[{"uuid": U["b"]}], load_before=[{"uuid": U["b"]}]), "after and before", "both name")
    t.raises(lambda: mk("a", load_after=[{"uuid": U["b"]}], conflicts_with=[{"uuid": U["b"]}]), "after and conflict", "both name")
    t.raises(lambda: mk("a", needs_features=["Bad Name"]), "feature name", "needs_features")
    t.raises(lambda: mk("a", needs_features="x"), "feature not a list", "needs_features")
    assert len(t.FAILS) == f, t.FAILS[f:]


def test_ranges():
    f = len(t.FAILS)
    a = mk("a", depends=[{"uuid": U["b"], "name": "Beta", "min_version": 2, "max_version": 3}])
    ok = [mk("b", version=3)]
    t.check(hodmod.conflicts([a] + ok) == [], "in range")
    r = hodmod.conflicts([a, mk("b", version=4)])
    t.check(len(r) == 1 and "only up to version 3 (version 4 is here)" in r[0][1], "too new: %s" % r)
    t.check(len(hodmod.conflicts([a, mk("b", version=1)])) == 1, "too old")
    o = mk("a", depends=[{"uuid": U["b"], "min_version": 2, "max_version": 3, "optional": True}])
    t.check(hodmod.conflicts([o]) == [], "optional and absent: fine")
    t.check(len(hodmod.conflicts([o, mk("b", version=4)])) == 1, "optional and present: range still checked")
    t.check(hodmods.Mods.links_for_page(o, "depends", "requires", {}) == [], "optional isn't a page requirement")
    assert len(t.FAILS) == f, t.FAILS[f:]


def test_order():
    f = len(t.FAILS)
    a, b, c, d = (mk(n) for n in "abcd")
    t.check(ids(hodmod.load_order([a, b, c])) == ["a", "b", "c"], "no declarations: the player's order")
    a2 = mk("a", load_after=[{"uuid": U["c"]}])
    t.check(ids(hodmod.load_order([a2, b, c])) == ["c", "a", "b"], "load_after pulls the other up, rest stays")
    c2 = mk("c", load_before=[{"uuid": U["a"]}])
    t.check(ids(hodmod.load_order([a, b, c2])) == ["c", "a", "b"], "load_before")
    t.check(ids(hodmod.load_order([a, b, mk("c", load_after=[{"uuid": U["a"]}])])) == ["a", "b", "c"], "already satisfied: unchanged")
    t.check(ids(hodmod.load_order([mk("a", load_after=[{"uuid": U["d"]}]), b, c])) == ["a", "b", "c"],
            "a mod that isn't there is ignored")
    chain = [mk("a", load_after=[{"uuid": U["b"]}]), mk("b", load_after=[{"uuid": U["c"]}]), c]
    t.check(ids(hodmod.load_order(chain)) == ["c", "b", "a"], "chain")
    assert len(t.FAILS) == f, t.FAILS[f:]


def test_cycle():
    f = len(t.FAILS)
    a = mk("a", load_after=[{"uuid": U["b"]}])
    b = mk("b", load_after=[{"uuid": U["c"]}])
    c = mk("c", load_after=[{"uuid": U["a"]}])
    d = mk("d")
    cyc = hodmod.load_cycles([d, a, b, c])
    t.check(len(cyc) == 1 and ids(cyc[0]) == ["a", "b", "c"], "one circle, three mods")
    t.check(ids(hodmod.load_order([d, a, b, c])) in (["d", "c", "b", "a"], ["d", "a", "b", "c"]) or
            sorted(ids(hodmod.load_order([d, a, b, c]))) == ["a", "b", "c", "d"], "order still returns every mod")
    r = hodmod.conflicts([d, a, b, c])
    t.check(len(r) == 1 and "circle" in r[0][1] and all(x.title() in r[0][1] for x in "ABC"), "refusal names them: %s" % r)
    t.check(hodmod.load_cycles([a, mk("b", load_before=[{"uuid": U["c"]}])]) == [], "no circle")
    assert len(t.FAILS) == f, t.FAILS[f:]


def test_scan_sorts():
    import shutil
    import tempfile
    f = len(t.FAILS)
    tmp = tempfile.mkdtemp(prefix="lo_")
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        os.makedirs(builtin)
        store = {}
        m = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                         lambda c: None, None, lambda c: [])
        for n, kw in (("a", {"load_after": [{"uuid": U["c"]}]}), ("b", {}), ("c", {}), ("d", {"load_before": [{"uuid": U["a"]}]})):
            m.add(hodmod.build_patch(t.man(n, uuid=U[n], **kw), {}))
        saved = {n: {"enabled": True, "order": i} for i, n in enumerate("abcd")}
        got = [x["id"] for x in m.scan({"exe": ""}, saved)[0] if x["id"] in "abcd"]
        t.check(got == ["c", "d", "a", "b"], "scan: a after c, d before a: %s" % got)
        saved["c"]["enabled"] = False   # (a mod that is off takes no part)
        got = [x["id"] for x in m.scan({"exe": ""}, saved)[0] if x["id"] in "abcd"]
        t.check(got == ["d", "a", "c", "b"], "off mod keeps its place: %s" % got)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert len(t.FAILS) == f, t.FAILS[f:]


if __name__ == "__main__":
    for fn in (test_parse, test_ranges, test_order, test_cycle, test_scan_sorts):
        fn()
    print("%d failed" % len(t.FAILS) if t.FAILS else "all passed")
    sys.exit(1 if t.FAILS else 0)
