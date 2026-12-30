"""The Mod Loader's conflict view (modloader/conflicts.py) and mod profiles (modloader/profiles.py), offline: pairs of
game mods that change the same game file, memory, declared touches, item indexes, behaviour rows / enemy slots /
motions, enemy kit modules, HoD proxy feature settings, preferred character ids and hosts, and installed music packs
with one cue; profiles saved, renamed, duplicated, deleted, exported and imported, matched by UUID then id, and the
plan a switch sends (missing mods shown, not dropped). Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_conflicts_profiles.py"""
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import identity  # noqa: E402
from modloader import conflicts, profiles  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def P(manifest, uuid=None):
    """A stand-in for hodmod.Patch: its parsed manifest and uuid."""
    m = {"groups": [], "touches": [], "features": [], "overlays": []}
    m.update(manifest)
    return types.SimpleNamespace(m=m, uuid=uuid or identity.mint(), id=manifest.get("id"))


def mod(mid, enabled=True, status="compatible", plan=None, title=None, chosen=None, **man):
    p = P(dict(man, id=mid))
    return {"id": mid, "title": title or mid.title(), "enabled": enabled, "status": status, "uuid": p.uuid,
            "version": 1, "chosen": chosen or {}, "patch": p,
            "check": {"plan": plan if plan is not None else {"files": {}, "overlays": [], "features": []}}}


def guest(rva, expect="00000000"):
    return {"id": "g", "writes": [{"id": "w", "target": {"kind": "guest-module", "module": "dllCharlotte.dll",
                                                         "rva": rva}, "expect": expect, "write": expect}]}


def pair(o, a, b):
    return next((p for p in o["pairs"] if (p["a"], p["b"]) == (a, b)), None)


def test_conflicts():
    a = mod("alpha", plan={"overlays": [{"target": "data/x.dat", "build": {}}], "features": []})
    b = mod("beta", plan={"overlays": [{"target": "data/x.dat", "build": {}}], "features": []})
    c = mod("gamma", plan={"overlays": [{"target": "data/y.dat", "build": {}}], "features": []})
    d = mod("delta", plan={"overlays": [{"target": "data/y.dat", "build": {}}], "features": []})
    off = mod("off", enabled=False)
    stack = types.SimpleNamespace(by={"data/x.dat": ["alpha", "beta"], "data/y.dat": ["gamma", "delta"],
                                      "data/z.dat": ["alpha"], "dlc:05/data/item/weaponset_dlc05.dat": ["alpha", "beta"]},
                                  layered=lambda t: t == "data/y.dat")
    o = conflicts.overlaps([a, b, c, d, off], stack)
    p = pair(o, "alpha", "beta")
    check(p and len(p["items"]) == 2 and all(i["kind"] == "files" and "the game reads the version Beta" in i["winner"]
                                             for i in p["items"]) and not o["notes"],
          "files: the lowest mod's version; an item table file named without error (%s %s)" % (p and p["items"],
                                                                                            o["notes"]))
    p = pair(o, "gamma", "delta")
    check(p and "builds on Gamma's version" in p["items"][0]["winner"], "files: layered steps build on each other")
    check(not any("off" in (x["a"], x["b"]) for x in o["pairs"]) and o["count"] == 2 and not o["refused"],
          "off mods and single-mod files make no pair (%d)" % o["count"])

    # memory: overlapping guest bytes; the upper goes in first
    w = lambda addr, n: {"modules": {"dllcharlotte.dll": [{"id": "g", "all": True, "writes": [  # noqa: E731
        ("w", addr, b"\0" * n, b"\1" * n)]}]}, "features": []}   # (the plan's shape: hodmod.check)
    a = mod("alpha", plan=w(0x820030F8, 4))
    b = mod("beta", plan=w(0x820030FA, 4))
    c = mod("gamma", plan=w(0x82003100, 4))
    o = conflicts.overlaps([a, b, c], types.SimpleNamespace(by={}))
    p = pair(o, "alpha", "beta")
    check(p and p["items"][0]["kind"] == "memory" and "0x820030FA" in p["items"][0]["what"]
          and p["items"][0]["winner"].startswith("Alpha goes in first"), "memory: overlapping bytes, upper first")
    check(not pair(o, "alpha", "gamma") and not pair(o, "beta", "gamma"), "memory: bytes apart make no pair")

    # touches and conflicts_with: refused pairs
    a = mod("alpha", touches=["stage timer"], plan={"features": [], "x": 1})
    b = mod("beta", touches=["stage timer"], plan={"features": [], "x": 1})
    c = mod("gamma", plan={"features": [], "x": 1})
    c["patch"].m["conflicts_with"] = [{"uuid": a["uuid"], "name": "Alpha"}]
    o = conflicts.overlaps([a, b, c], None)
    check(pair(o, "alpha", "beta")["refused"] and pair(o, "alpha", "gamma")["refused"] and o["refused"] == 2,
          "touches and conflicts_with pairs are marked refused")

    # behaviour rows, enemy slots, motions: the upper keeps them
    bh = lambda slot: {"scripts": [], "enemies": [{"id": "e%x" % slot, "slot": slot}]}  # noqa: E731
    a = mod("alpha", behaviour=bh(0x87600000), plan={"behaviour": {"rows": [(6, 117, "x")], "motions": [("t", 3, 1)]},
                                                     "features": ["behaviour"]})
    b = mod("beta", behaviour=bh(0x87600000), plan={"behaviour": {"rows": [(6, 117, "y")], "motions": [("t", 3, 2)]},
                                                    "features": ["behaviour"]})
    o = conflicts.overlaps([a, b], None)
    kinds = sorted(i["kind"] for i in pair(o, "alpha", "beta")["items"])
    check(kinds == ["enemies", "motions", "rows"] and all(i["refused"] and i["winner"].startswith("Alpha keeps it")
                                                         for i in pair(o, "alpha", "beta")["items"]),
          "behaviour: row, enemy slot and motion, upper keeps them (%s)" % kinds)

    # features: same settings one copy, other settings refused, shared merged
    f = lambda fid, st: {"id": fid, "families": ["harmonyrecomp"], "settings": st}  # noqa: E731
    a = mod("alpha", features=[f("nathan-dss", {"a": 1}), f("card-icon", {"x": 1})],
            plan={"features": ["nathan-dss", "card-icon"]})
    b = mod("beta", features=[f("nathan-dss", {"a": 2}), f("card-icon", {"x": 2})],
            plan={"features": ["nathan-dss", "card-icon"]})
    c = mod("gamma", features=[f("nathan-dss", {"a": 1})], plan={"features": ["nathan-dss"]})
    o = conflicts.overlaps([a, b, c], None)
    ab = {i["what"]: i for i in pair(o, "alpha", "beta")["items"]}
    check(ab["nathan-dss"]["refused"] and not ab["card-icon"]["refused"] and "merged" in ab["card-icon"]["winner"],
          "features: other settings refused, shared feature merged")
    check(not pair(o, "alpha", "gamma")["refused"] and "one copy" in pair(o, "alpha", "gamma")["items"][0]["winner"],
          "features: the same settings are one copy")

    # characters: both prefer id 13; who got it this start
    ua, ub = identity.mint(), identity.mint()
    a = mod("alpha", characters=[{"uuid": ua, "name": "Nathan", "seat": 13}])
    b = mod("beta", characters=[{"uuid": ub, "name": "Hugh", "seat": 13}])
    st = types.SimpleNamespace(by={}, seats=types.SimpleNamespace(at={ua: 13, ub: 14}, bench={}))
    o = conflicts.overlaps([a, b], st)
    it = pair(o, "alpha", "beta")["items"][0]
    check(it["kind"] == "characters" and "Nathan on id 13, Hugh on id 14" in it["winner"], "characters: seats told")

    # music packs with one cue
    packs = [{"id": "m1", "title": "Pack 1", "installed": {"package": 40}, "tracks": [{"cue": "BGM_A"}, {"cue": "x"}]},
             {"id": "m2", "title": "Pack 2", "installed": {"package": 41}, "tracks": [{"cue": "bgm_a"}]},
             {"id": "m3", "title": "Pack 3", "installed": None, "tracks": [{"cue": "BGM_A"}]}]
    o = conflicts.overlaps([], None, packs)
    check(o["count"] == 1 and o["pairs"][0]["items"][0]["what"] == "BGM_A"
          and "doesn't choose" in o["pairs"][0]["items"][0]["winner"], "music: two installed packs with one cue")

    # one kind failing is a note, never an error
    bad = mod("alpha", plan={"features": []})
    bad["patch"].m["groups"] = [{"writes": [{"target": {"kind": "guest-module", "rva": "0x10"}, "expect": 5}]}] * 1
    bad2 = mod("beta", plan={"features": []})
    bad2["patch"].m["groups"] = None
    bad2["patch"].m["touches"] = None
    bad2["patch"].m["characters"] = ["not a character"]
    o = conflicts.overlaps([bad, bad2], object())
    check(o["count"] == 0 and any(n.startswith("characters could not be compared") for n in o["notes"]),
          "a kind that can't be read is a note, never an error (%s)" % o["notes"])


def test_profiles(tmp):
    data = {}
    store = profiles.Profiles(lambda n, d: json.loads(json.dumps(data.get(n, d))),
                              lambda n, o: data.__setitem__(n, json.loads(json.dumps(o))))
    a, b, c = mod("alpha", chosen={"frames": "new"}), mod("beta"), mod("gamma", enabled=False)
    mods = [a, b, c]
    store.save("Speedrun", mods)
    d = store.read()
    check(d["current"] == "Speedrun" and [m["id"] for m in d["profiles"][0]["mods"]] == ["alpha", "beta"]
          and d["profiles"][0]["mods"][0]["options"] == {"frames": "new"}, "save: the mods on, in order, with options")
    try:
        store.save("speedrun", mods)
        check(False, "a second profile of one name is refused")
    except profiles.ProfileError:
        check(True, "a second profile of one name is refused (case ignored)")
    for bad in ("", "a/b", "x" * 61):
        try:
            store.save(bad, mods)
            check(False, "bad name %r refused" % bad)
        except profiles.ProfileError:
            pass
    store.duplicate("Speedrun")
    store.duplicate("Speedrun")
    names = [p["name"] for p in store.read()["profiles"]]
    check(names == ["Speedrun", "Speedrun copy", "Speedrun copy (2)"], "duplicate: free names (%s)" % names)
    store.rename("Speedrun", "Co-op")
    check(store.read()["current"] == "Co-op", "rename keeps it current")
    try:
        store.rename("Co-op", "speedrun copy")
        check(False, "rename onto another's name refused")
    except profiles.ProfileError:
        check(True, "rename onto another's name refused")
    store.delete("Speedrun copy (2)")
    check(len(store.read()["profiles"]) == 2, "delete")

    # export / import: a missing mod is kept and shown, matched by uuid before id
    path = store.export("Co-op", os.path.join(tmp, "coop"))["path"]
    check(path.endswith(profiles.EXT) and json.load(open(path, encoding="utf-8"))["format"] == "hodprofile",
          "export writes a .hodprofile")
    p = store.import_file(path)
    check(p["name"] == "Co-op (2)", "import under a free name (%s)" % p["name"])
    renamed = dict(a, id="alpha-2")   # (the same mod, by its uuid, under another id)
    res = profiles.resolve(p, [renamed, c])
    check([(r["now"], r["state"]) for r in res] == [("alpha-2", "here"), (None, "missing")],
          "resolve: uuid first, a missing one shown (%s)" % [(r["now"], r["state"]) for r in res])
    with open(os.path.join(tmp, "new.hodprofile"), "w") as f:
        json.dump({"format": "hodprofile", "format_version": 99, "name": "x", "mods": []}, f)
    try:
        store.import_file(os.path.join(tmp, "new.hodprofile"))
        check(False, "a newer format is refused")
    except profiles.ProfileError:
        check(True, "a newer format is refused")

    # the switch's plan: only what differs; missing left out; can't-be-on left off
    prof = {"name": "x", "mods": [{"id": "gamma", "uuid": c["uuid"], "title": "Gamma", "options": {}},
                                  {"id": "beta", "uuid": b["uuid"], "title": "Beta", "options": {}},
                                  {"id": "zeta", "uuid": identity.mint(), "title": "Zeta", "options": {}}]}
    ch, order, res = profiles.plan(prof, mods)
    check(ch == {"alpha": {"enabled": False}, "gamma": {"enabled": True}} and order == ["gamma", "beta", "alpha"],
          "plan: on/off changes and the profile's order first (%s %s)" % (ch, order))
    check([r["state"] for r in res] == ["here", "here", "missing"], "plan: the missing mod is reported")
    c2 = dict(c, status="incompatible", reason="needs the DLC")
    ch, order, res = profiles.plan(prof, [a, b, c2])
    check("gamma" not in ch and res[0]["state"] == "cant" and res[0]["why"] == "needs the DLC",
          "plan: a mod that can't be on stays off, with why")
    prof2 = {"name": "y", "mods": [{"id": "alpha", "uuid": a["uuid"], "title": "Alpha", "options": {"frames": "slide"}}]}
    ch, _o, _r = profiles.plan(prof2, mods)
    check(ch == {"alpha": {"options": {"frames": "slide"}}, "beta": {"enabled": False}},
          "plan: options of a mod already on, without turning it on again (%s)" % ch)
    check(profiles.same(store.read()["profiles"][0], mods) and not profiles.same(prof2, mods), "same(): matches now")
    s = profiles.summary(store, mods)
    check(s["current"] == "Co-op" and s["profiles"][0]["matches"] and s["profiles"][-1]["missing"] == 0,
          "summary for the page")


def test_routes():
    """modloader.profiles_api with the game mods faked: switch applies the profile's plan as Install does and says
    what was left out; the loader's own data is never touched (its PROFILES is swapped for a store in memory)."""
    from modloader import modloader as ml
    data, applied = {}, []
    a, b = mod("alpha"), mod("beta", enabled=False)
    saved = (ml.PROFILES, ml.HODMODS, ml.config, ml.game_running, ml.hodmod_packages_sync)
    try:
        ml.PROFILES = profiles.Profiles(lambda n, d: json.loads(json.dumps(data.get(n, d))),
                                        lambda n, o: data.__setitem__(n, json.loads(json.dumps(o))))
        ml.HODMODS = types.SimpleNamespace(list=lambda cfg: [a, b],
                                           apply=lambda cfg, ch, order, running=False: applied.append((ch, order)) or [])
        ml.config = lambda: {"exe": "x.exe", "content_root": "c"}
        ml.game_running = lambda: False
        ml.hodmod_packages_sync = lambda cfg, failed=None: []
        ml.profiles_api("save", {"name": "Two"})
        data["profiles.json"]["profiles"][0]["mods"].append({"id": "gone", "uuid": "", "title": "Gone", "options": {}})
        data["profiles.json"]["profiles"][0]["mods"].append({"id": "beta", "uuid": b["uuid"], "title": "Beta",
                                                              "options": {}})
        r = ml.profiles_api("switch", {"name": "two"})
        check(applied == [({"beta": {"enabled": True}}, ["alpha", "beta"])], "switch applies the plan (%s)" % applied)
        check(r["name"] == "Two" and any("Gone" in n for n in r["notes"]), "switch says the missing mod (%s)" % r["notes"])
        lst = ml.profiles_api("list", {})
        check(lst["current"] == "Two" and lst["profiles"][0]["missing"] == 1, "list: current and missing count")
        try:
            ml.profiles_api("switch", {"name": "nope"})
            check(False, "switch to an unknown profile refused")
        except profiles.ProfileError:
            check(True, "switch to an unknown profile refused")
    finally:
        ml.PROFILES, ml.HODMODS, ml.config, ml.game_running, ml.hodmod_packages_sync = saved


def main():
    tmp = tempfile.mkdtemp(prefix="hodprof-")
    try:
        test_conflicts()
        test_profiles(tmp)
        test_routes()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("failures:", len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
