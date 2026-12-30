"""Custom time limit and Music zones after they were folded into Enhanced Level Editor Features (the user, 2026-12-06;
hodlib/shippedmods.py FOLDED, hodlib/levelrefs.py FOLDED_IDS / FOLDED_UUIDS): a copy of either old mod left in the
tools' folder or added by a player is left out quietly, Add says where it went, the player's saved state for them is
dropped, an installed chapter that names them needs Enhanced Level Editor Features, and a mod list from older tools
that names them matches that mod. Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_folded_mods.py"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, identity, kinds, levelrefs, musiczones, shippedmods, stagetime  # noqa: E402
from modloader import hodmods, modloader  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def raises(fn, w, part):
    try:
        fn()
    except hodmod.PatchError as e:
        check(part in str(e), "%s (%s)" % (w, e))
        return
    check(False, w + ": no error")


def old_time_limit(version=1):   # (the manifest Custom time limit shipped with up to 0.8.1)
    return hodmod.build_patch({
        "format": "hodmod", "format_version": 1, "id": stagetime.LEGACY_ID, "uuid": stagetime.LEGACY_UUID,
        "version": version, "title": "Custom time limit", "author": "HoD Map Editor", "online": "safe",
        "needs": ["stage-time"], "touches": ["stage-time-limit"],
        "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}],
        "stage_time": {"families": ["harmonyrecomp"]}}, {})


def own(mid, uuid):
    return hodmod.build_patch({"format": "hodmod", "format_version": 1, "id": mid, "uuid": uuid, "version": 1,
                               "title": mid.title(), "author": "x", "needs": ["memory-patch"],
                               "groups": [{"id": "g", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"],
                                           "writes": [{"id": "w", "target": {"kind": "guest-module",
                                                                             "module": "dllCharlotte.dll", "rva": "0x30F8"},
                                                       "expect": "00", "write": "01"}]}]}, {})


# 1. the real tools: neither old mod ships; the tables agree
mods = os.path.join(TOOLS, "modloader", "mods")
rec = shippedmods.load(mods) or {}
check(not set(rec) & set(shippedmods.FOLDED), "shipped.json records neither folded mod")
check(not [f for f in os.listdir(mods) if os.path.splitext(f)[0] in shippedmods.FOLDED],
      "tools/modloader/mods holds neither folded mod")
elef_m = hodmod.Patch(os.path.join(mods, "collision-shapes.hodmod")).m   # (format 2 since version 13: levels.time_limit,
check(rec.get("collision-shapes", {}).get("uuid") == levelrefs.ELEF_UUID and rec["collision-shapes"]["version"] >= 13
      and elef_m["mod2"].levels.time_limit and elef_m["mod2"].levels.music_zones,   # a switch any format 2 mod may have)
      "Enhanced Level Editor Features v13+ (format 2) runs the time limit and the music zones")
check(all(e["into"] == "collision-shapes" and levelrefs.FOLDED_UUIDS[e["uuid"]] == levelrefs.ELEF_UUID
          and levelrefs.FOLDED_IDS[i] == "collision-shapes" and kinds.NEED_ALIASES[i] == "collision-shapes"
          for i, e in shippedmods.FOLDED.items()), "FOLDED, FOLDED_IDS, FOLDED_UUIDS and NEED_ALIASES agree")
check(set(shippedmods.FOLDED) == {stagetime.LEGACY_ID, musiczones.LEGACY_ID}, "the two folded mods")

# 2. the Mod Loader's list, Add and saved state, on a made-up tools folder
tmp = tempfile.mkdtemp()
try:
    b, d = os.path.join(tmp, "b"), os.path.join(tmp, "d")
    os.makedirs(b)
    open(os.path.join(b, "own.hodmod"), "wb").write(own("own", identity.mint()))   # (a mod the tools ship: a record)
    shippedmods.note(b, hodmod.Patch(open(os.path.join(b, "own.hodmod"), "rb").read()).m)
    store = {}
    M = hodmods.Mods(b, d, lambda n, x: store.get(n, x), lambda n, v: store.__setitem__(n, v), lambda c: None, None,
                     lambda c: [])
    M.restore_files = lambda cfg: []

    def fresh():
        M.__dict__.pop("_patches", None)
        M.__dict__.pop("_shipped", None)

    left = os.path.join(b, "time-limit.hodmod")
    open(left, "wb").write(old_time_limit())
    fresh()
    paths, refused, _u = M.layout()
    check(all(p != left for p, _b in paths) and all(p != left for p, _q, _w in refused),
          "a copy an older tools version left in its folder: left out quietly (not listed, not refused)")
    os.remove(left)
    raises(lambda: M.add(old_time_limit(2)), "adding a copy (even a higher version): says where it went",
           "part of Enhanced Level Editor Features")
    os.makedirs(os.path.join(d, "hodmods"), exist_ok=True)
    added = os.path.join(d, "hodmods", "time-limit.hodmod")
    open(added, "wb").write(old_time_limit(2))   # (one a player added before the fold)
    fresh()
    paths, refused, _u = M.layout()
    check(all(p != added for p, _b in paths) and all(p != added for p, _q, _w in refused),
          "an added copy from before: left out quietly")
    os.remove(added)
    other = identity.mint()
    M.add(own("time-limit", other))   # (another mod that has the id: not the folded one)
    fresh()
    check((added, False) in M.paths(), "another uuid with the old id: an ordinary added mod")
    store["hodmods.json"] = {"time-limit": {"enabled": True}, "music-zones": {"enabled": True},
                             "own": {"enabled": True}}
    check(set(M.saved()) == {"own", "collision-shapes"} and M.saved()["collision-shapes"]["enabled"],
          "the player's saved state for the folded mods is dropped; one that was on turns the mod they went into on")
    store["hodmods.json"] = {"time-limit": {"enabled": False}, "music-zones": {"enabled": True},
                             "collision-shapes": {"enabled": False, "options": {"x": "1"}}}
    check(M.saved() == {"collision-shapes": {"enabled": True, "options": {"x": "1"}}},
          "... its options kept (Enhanced Level Editor Features was off, Music zones on)")
    store["hodmods.json"] = {"time-limit": {"enabled": False}, "collision-shapes": {"enabled": False}}
    check(M.saved() == {"collision-shapes": {"enabled": False}}, "... an old mod that was off changes nothing")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# 3. an installed chapter from before: its needs are Enhanced Level Editor Features
for old in ("time-limit", "music-zones"):
    pk = [{"kind": "mod", "title": "Old", "name": "HoDMod_31", "mod": {"needs_hodmods": [old]}}]
    need, wanted = modloader.chapter_needs(pk, {}, {"collision-shapes"}, {"collision-shapes": "Enhanced Level Editor Features"},
                                           kind_mods={"collision-shapes"})   # (on, it runs engine kinds)
    check(not need and wanted == {"collision-shapes"}, "an installed chapter that needs %s: met by the mod on" % old)
    need, _w = modloader.chapter_needs(pk, {}, set(), {"collision-shapes": "Enhanced Level Editor Features"})
    check(list(need) == ["collision-shapes"], "... and asked for by its id when off (%s)" % old)

# 4. a list saved with its files by 0.8.1 (it put the built-ins that were on in it): Import with add skips the folded
# ones (Add refuses them) and still adds the others; the report says Enhanced Level Editor Features (review F1)
import json  # noqa: E402
import zipfile  # noqa: E402
from modloader import modlist  # noqa: E402
tmp = tempfile.mkdtemp()
saved = {k: getattr(modloader, k) for k in ("_need_configured", "state", "packages", "HODMODS", "current_setup",
                                            "_game_id", "_load")}
try:
    b, d = os.path.join(tmp, "b"), os.path.join(tmp, "d")
    os.makedirs(b)
    M = hodmods.Mods(b, d, lambda n, x: x, lambda n, v: None, lambda c: None, None, lambda c: [])
    elef_file = os.path.join(tmp, "collision-shapes.hodmod")
    open(elef_file, "wb").write(own("collision-shapes", levelrefs.ELEF_UUID))

    class Opts:
        def option_values(self, given):
            return dict(given or {})
    elef = {"id": "collision-shapes", "title": "Enhanced Level Editor Features", "version": 11, "builtin": True,
            "enabled": False, "status": "compatible", "reason": "", "file": elef_file, "patch": Opts(), "chosen": {},
            "uuid": levelrefs.ELEF_UUID, "resources": None}

    class Stand:   # (the player's game mods: Enhanced Level Editor Features only; Add is the real one)
        tried = []

        def list(self, cfg):
            return [elef]

        def add(self, data, name=""):
            self.tried.append(name)
            return M.add(data, name)
    tl, mz, ex = old_time_limit(1), old_time_limit(2), own("extra", identity.mint())   # (mz: any bytes, by its id)
    ents = [("time-limit", tl, stagetime.LEGACY_UUID), ("music-zones", mz, None), ("extra", ex, None)]
    gl = []
    for i, data, u in ents:
        h = modlist.hodmod_hash(data)
        gl.append(dict({"id": i, "title": i.title(), "version": 1, "sha256": h, "options": {},
                        "file": "files/%s.hodmod" % h}, **({"uuid": u} if u else {})))
    path = os.path.join(tmp, "old.hodlist")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("hodlist.json", json.dumps({"format": "hodlist", "format_version": 1, "tools": "0.8.1",
                                               "game_mods": gl}))
        for g, (_i, data, _u) in zip(gl, ents):
            z.writestr(g["file"], data)
    modloader._need_configured = lambda: {"exe": "", "content_root": ""}
    modloader.state = lambda: {"mods": []}
    modloader.packages = lambda cfg: []
    modloader.HODMODS = Stand()
    modloader.current_setup = lambda cfg: ([], [], [], [])
    modloader._game_id = lambda cfg: {"family": None, "build": None}
    modloader._load = lambda n, default=None: default
    try:
        r = modloader.check_list(path, add=True)
    except hodmod.PatchError as e:
        r = None
        check(False, "an older list with its files that holds the folded mods: Import adds without an error (%s)" % e)
    if r:
        by = {g["id"]: g for g in r["game_mods"]}
        check(Stand.tried == ["extra" + hodmod.EXT] and r["added"] == ["Extra"],
              "an older list with its files that holds the folded mods: only the other mod is added (%s)" % Stand.tried)
        check(all(by[i]["status"] == "have" and by[i]["local"] == "collision-shapes" for i in ("time-limit", "music-zones"))
              and r["plan"]["hm"]["on"]["collision-shapes"], "... its folded mods: Enhanced Level Editor Features on")
        check(r["folded"] == ["Time-Limit", "Music-Zones"],
              "... and the report names them, as its set code can't be reached here (%s)" % r["folded"])
finally:
    for k, v in saved.items():
        setattr(modloader, k, v)
    shutil.rmtree(tmp, ignore_errors=True)
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
