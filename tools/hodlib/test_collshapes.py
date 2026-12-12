"""Extended collision (half and quarter blocks) outside the game: packages say they need the game mod, a level with
the blocks but the setting off is refused, the built-in .hodmod parses and checks, and the Mod Loader names the HoD
proxy feature it uses. Builds into a scratch folder (nothing is installed).
  .venv/Scripts/python.exe tools/hodlib/test_collshapes.py"""
import base64
import json
import os
import shutil
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import build_package, chapterpack, hodmod, sharepack, version  # noqa: E402
from modloader import hodmods  # noqa: E402
import make_hodmods  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def level():
    p = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    p.update(package=31, chapter=31, stage="stage31_99", name="zz_collshapes_test", id="zzcollshapes")
    return p


def with_blocks(p, codes=(0x11, 0x16)):
    hit = np.frombuffer(base64.b64decode(p["hit"]), "<u2").copy()
    solid = np.flatnonzero((hit & 0xFF) == 0x03)
    for i, c in zip(solid[:len(codes)], codes):
        hit[i] = (hit[i] & 0xFF00) | c   # (the room number stays)
    p["hit"] = base64.b64encode(hit.tobytes()).decode()
    return p


scratch = tempfile.mkdtemp(prefix="collshapes_")
try:
    # packages
    p = with_blocks(level())
    try:
        build_package.build(p, install=False, out_dir=os.path.join(scratch, "a"))
        ok("blocks with the setting off: refused", False, "built")
    except ValueError as e:
        ok("blocks with the setting off: refused", "Extended collision is off" in str(e), str(e))
    p["collision_ext"] = True
    r = build_package.build(p, install=False, out_dir=os.path.join(scratch, "b"))
    ok("blocks with the setting on: the package says it needs the game mod", r.get("needs_hodmods") == ["collision-shapes"], r.get("needs_hodmods"))
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    out_pack = os.path.join(scratch, "blocks.hodchapter")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzcollshapes", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "made_with": version.made_with(version.EDITOR, level_format=8)}
    chapterpack.export_package(r["path"], hdr, out_pack, man)
    info = chapterpack.read_manifest(out_pack)
    ok("its .hodchapter is format 8 and names the game mod", info["format"] == chapterpack.FORMAT_COLLISION == 8 and info["needs_hodmods"] == ["collision-shapes"],
       (info["format"], info["needs_hodmods"]))
    ok("a share pack with blocks is version 6", sharepack.pack_version_of(with_blocks(level())) == 6 <= version.SHARE_PACK_VERSION)
    for what, val, want in (("an unknown need is kept (the loader says: update the tools)", ["collision-shapes", "zz-future-mod"], ["collision-shapes", "zz-future-mod"]),
                            ("a damaged list is ignored", {"a": 1}, []), ("a number is ignored", 5, []), ("bad ids are dropped", ["Bad Id!", 3], [])):
        out2 = os.path.join(scratch, "n.hodchapter")
        chapterpack.export_package(r["path"], hdr, out2, dict(man, needs_hodmods=val))
        got = chapterpack.read_manifest(out2)["needs_hodmods"]
        ok(what, got == want, got)
    r = build_package.build(dict(level(), collision_ext=True), install=False, out_dir=os.path.join(scratch, "c"))
    ok("the setting on without blocks: no need", r.get("needs_hodmods") == [], r.get("needs_hodmods"))
    r = build_package.build(dict(level(), collision_ext=True, oneway_stairs=True), install=False, out_dir=os.path.join(scratch, "s"))
    ok("one-way stairs (Enhanced Level Editor Features): the package needs the game mod", r.get("needs_hodmods") == ["collision-shapes"], r.get("needs_hodmods"))
    r = build_package.build(dict(level(), oneway_stairs=True), install=False, out_dir=os.path.join(scratch, "s2"))
    ok("… not with Extended collision off", r.get("needs_hodmods") == [], r.get("needs_hodmods"))
    ok("level format 8 for a level with blocks", sharepack._level_format(with_blocks(level())) == 8 and version.LEVEL_FORMAT >= 8)
    ok("… and not without", sharepack._level_format(level()) < 8)
    # hidden warp mirrors (word 3 "HIDE"): the level needs the hidden-warp feature of the same game mod
    hw = lambda *ws: "".join("%08x" % (x & 0xFFFFFFFF) for x in ws)
    mirrors = {"normal": {"gimmicks": [{"name": "warpMirror", "params": hw(10, 20, 2, build_package.HIDDEN_WARP_MAGIC)},
                                       {"name": "warpMirror", "params": hw(1, 2, 1)}]},
               "hard": {"gimmicks": [{"name": "light", "params": hw(0, 0, 0, build_package.HIDDEN_WARP_MAGIC)},
                                     {"name": "warpMirror", "params": "zz"}]}}
    ok("hidden mirrors counted (only warpMirror, only the magic word 3)", build_package.hidden_warps(mirrors) == 1,
       build_package.hidden_warps(mirrors))
    # the automatic ("AUTO") and "Enter" door ("DOOR") mirrors are hidden ones too; a near-miss word is not
    mirrors["normal"]["gimmicks"] += [{"name": "warpMirror", "params": hw(1, 2, 1, build_package.HIDDEN_WARP_AUTO)},
                                      {"name": "+warpMirror", "params": hw(1, 2, 1, build_package.HIDDEN_WARP_DOOR)},
                                      {"name": "warpMirror", "params": hw(1, 2, 1, build_package.HIDDEN_WARP_AUTO + 1)}]
    ok("automatic and door mirrors counted", build_package.hidden_warps(mirrors) == 3, build_package.hidden_warps(mirrors))
    ok("the marks are the tags HIDE, AUTO, DOOR (declared by the mod's gimmick_tags; the proxy holds none)",
       [build_package.HIDDEN_WARP_MAGIC, build_package.HIDDEN_WARP_AUTO, build_package.HIDDEN_WARP_DOOR] ==
       [int.from_bytes(t, "big") for t in (b"HIDE", b"AUTO", b"DOOR")] and not any(
           ("0x%08X" % v) in open(os.path.join(TOOLS, "hodproxy", "hiddenwarp.h")).read()
           for v in build_package.HIDDEN_WARP_MAGICS))
    lv = level()
    lv.setdefault("normal", {}).setdefault("gimmicks", []).append(
        {"x": 64, "y": 64, "name": "warpMirror", "params": hw(128, 64, 1, build_package.HIDDEN_WARP_AUTO)})
    r = build_package.build(lv, install=False, out_dir=os.path.join(scratch, "hwa"))
    ok("a level with only an automatic mirror needs collision-shapes (hidden-warp is only an alias now)", r.get("needs_hodmods") == ["collision-shapes"],
       r.get("needs_hodmods"))
    lv = level()
    lv.setdefault("normal", {}).setdefault("gimmicks", []).append(
        {"x": 64, "y": 64, "name": "warpMirror", "params": hw(128, 64, 2, build_package.HIDDEN_WARP_MAGIC)})
    r = build_package.build(lv, install=False, out_dir=os.path.join(scratch, "hw"))
    ok("a level with a hidden mirror needs collision-shapes", r.get("needs_hodmods") == ["collision-shapes"], r.get("needs_hodmods"))
    ok("… which names the game mod", chapterpack.needable("hidden-warp").startswith("Enhanced Level Editor Features"))
    ok("hidden-warp is optional for its mod (an older proxy: Extended collision still runs)",
       "hidden-warp" in hodmod.OPTIONAL_FEATURES and hodmod.proxy_checked("hidden-warp"))
    ok("chapters may need only known game mods", set(chapterpack.NEEDABLE_HODMODS) == {"collision-shapes", "hidden-warp", "time-limit", "music-zones"})
    ok("the folded game mods' ids mean Enhanced Level Editor Features",
       all(chapterpack.HIDDEN_WARP_ALIAS[h] == "collision-shapes" for h in ("hidden-warp", "time-limit", "music-zones")))

    # the built-in game mod
    mod = os.path.join(TOOLS, "modloader", "mods", "collision-shapes.hodmod")
    pm = hodmod.Patch(mod)
    # (version 8 since KINDS_IN_MOD / JUMP_BOOTS_IN_MOD: the blocks and mirror tags as engine kinds, the boots; the
    # features version 5/6 is checked below from collision_shapes_manifest(kinds_markup=False))
    from hodlib import kinds
    bh = pm.m.get("behaviour") or {}
    ok("collision-shapes.hodmod parses: version 11, engine kinds and the boots, no writes",
       pm.m["version"] == 11 and {f["id"] for f in pm.m["features"]} == {"behaviour", "kinds"}
       and not {"collision-shapes", "hidden-warp"} & set(pm.m["needs"])
       and pm.m["groups"] == [] and pm.m["title"] == "Enhanced Level Editor Features"
       and len(pm.m["item_slots"]) == 2 and "kinds" in bh
       and len(bh["kinds"].get("collision_shapes") or []) == len(kinds.ELEF_SHAPES)
       and len(bh["kinds"].get("gimmick_tags") or []) == len(kinds.ELEF_TAGS),
       (pm.m["version"], pm.m["features"], pm.m["needs"], sorted(bh)))
    gd = hodmod._wrexxial_game_data(os.path.join(ROOT, r"recomps\wrexxial\game\harmonyrecomp.exe"))
    exe = os.path.join(ROOT, r"recomps\wrexxial\game\harmonyrecomp.exe")
    if os.path.exists(exe):
        res = hodmod.check(pm, exe, gd, None, set(hodmod.CAPABILITIES))
        ok("Wrexxial v0.6.0: compatible, plan names engine kinds", res["status"] in ("compatible", "potential") and "kinds" in (res["plan"].get("features") or []),
           (res["status"], res.get("reason"), res.get("plan") and res["plan"].get("features")))
        res = hodmod.check(pm, exe, gd, None, set(hodmod.CAPABILITIES) - {"behaviour"})
        ok("not allowed (a user's mod without behaviour): incompatible", res["status"] == "incompatible")
    w51 = os.path.join(ROOT, r"recomps\wrexxial\backup_v0.5.1_bin\harmonyrecomp.exe")
    if os.path.exists(w51):
        res = hodmod.check(pm, w51, gd, None, set(hodmod.CAPABILITIES))
        ok("Wrexxial v0.5.1: incompatible (the proxy runs it on v0.6.0 only)", res["status"] == "incompatible" and "v0.6.0" in res["reason"], res.get("reason"))
    # Play's own check (the editor server): the same builds as the Mod Loader's
    sys.path.insert(0, os.path.join(TOOLS, "editor"))
    import server  # noqa: E402
    if os.path.exists(exe):
        ok("Play: v0.6.0 runs the blocks", server.collision_build_problem(exe) == "", server.collision_build_problem(exe))
    if os.path.exists(w51):
        ok("Play: v0.5.1 can't (Play refuses a level with blocks there)", "v0.6.0" in server.collision_build_problem(w51))
    ok("Play: no game, no blocks", server.collision_build_problem("") != "")
    dj = os.path.join(ROOT, r"runtime\release\HarmonyRecomp-windows-amd64\harmonyrecomp.exe")
    if os.path.exists(dj):
        res = hodmod.check(pm, dj, gd, None, set(hodmod.CAPABILITIES))
        ok("Dojutsu: incompatible (Wrexxial's builds only)", res["status"] == "incompatible", res.get("reason"))
    ok("user mods can't have the feature", "collision-shapes" not in hodmods.Mods.allowed(hodmods.Mods, {}, False))
    act = [{"check": {"plan": {"features": ["collision-shapes"]}}}, {"check": {"plan": {}}}]
    ok("the Mod Loader's start sets HOD_COLLSHAPES", hodmods.Mods.features(act) == {"collision-shapes": "HOD_COLLSHAPES"})
    ok("describe says what it does", any("collision shapes" in t and "HIDE" in t for t in hodmods.Mods.describe(pm)),
       hodmods.Mods.describe(pm))
    # a HoD proxy without hidden-warp: the kinds build doesn't need that feature (its status is the same either way;
    # the tools' installed proxy may still lack the engine until build_exe rebuilds it)
    import importlib.util
    spec = importlib.util.spec_from_file_location("ml_for_test", os.path.join(TOOLS, "modloader", "modloader.py"))
    ml = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ml)
    cfg = ml.config()
    if cfg.get("exe"):
        real = ml.HODMODS.hub_ready
        row0 = [m for m in ml.HODMODS.list(cfg) if m["id"] == "collision-shapes"]
        ml.HODMODS.hub_ready = lambda fid: False if fid == "hidden-warp" else real(fid)
        try:
            row = [m for m in ml.HODMODS.list(cfg) if m["id"] == "collision-shapes"]
        finally:
            ml.HODMODS.hub_ready = real
        ok("a proxy without hidden-warp: the mod's status doesn't change",
           row and row0 and row[0].get("status") == row0[0].get("status"),
           row and row0 and (row0[0].get("status"), row[0].get("status"), row[0].get("reason")))

    # a feature named but not in needs, or for an unknown family: refused (the manifest around a stand-in Jump Boots
    # icon overlay: build_patch reads no game file; the mod as it is must pass, so each refusal is the change's)
    icon = {"id": "jump-boots-icon", "target": "data/gimmick/icon/icon00_item.dds",
            "build": {"kind": "item-icon-art", "params": make_hodmods.JUMP_BOOTS_ICON_PARAMS,
                      "output": "icon00_item.dds"}, "expect_sha256": "0" * 64, "sha256": "1" * 64}
    jb_files = make_hodmods.jump_boots_files()
    ok("the default build is engine kinds (version 11)",
       make_hodmods.collision_shapes_manifest(icon)["version"] == 11 and make_hodmods.KINDS_IN_MOD is True
       and make_hodmods.JUMP_BOOTS_IN_MOD is True)
    base = make_hodmods.collision_shapes_manifest(icon, False)   # (the features build, version 6)
    base["uuid"] = "11111111-1111-4111-8111-111111111111"
    for _i, _s in enumerate(base.get("item_slots") or []):
        _s["uuid"] = "2222222%d-2222-4222-8222-222222222222" % _i
    for _i, _s in enumerate(base.get("packages") or []):
        _s["uuid"] = "3333333%d-3333-4333-8333-333333333333" % _i
    _byid = {s["id"]: s["uuid"] for s in base.get("item_slots") or []}

    def _toux(v):   # item references by id -> by uuid (a mod with a uuid names items by uuid)
        if isinstance(v, dict):
            if isinstance(v.get("item"), str) and v["item"] in _byid:
                v = dict(v, item=_byid[v["item"]])
            return {k: _toux(x) for k, x in v.items()}
        return [_toux(x) for x in v] if isinstance(v, list) else v
    base = _toux(base)
    try:
        hodmod.build_patch(base, jb_files)
        ok("the mod as built is accepted", True)
    except hodmod.PatchError as e:
        ok("the mod as built is accepted", False, e)
    for what, change in (("feature not in needs", {"needs": [n for n in base["needs"] if n != "hidden-warp"]}),
                         ("unknown family", {"features": [{"id": "collision-shapes", "families": ["nope"]}]}),
                         ("unknown feature", {"features": [{"id": "nope", "families": ["wrexxial"]}]})):
        m = dict(base, **change)
        try:
            hodmod.build_patch(m, jb_files)
            ok("refused: " + what, False)
        except hodmod.PatchError:
            ok("refused: " + what, True)
finally:
    shutil.rmtree(scratch, ignore_errors=True)

# A level over 409 cells on an axis needs Enhanced Level Editor Features (its wide-maps part, online past 6553.6 px)
ok("wide levels: 409x48 is not wide", not build_package.wide_level({"width": 409, "height": 48}))
ok("wide levels: 410 wide or tall is", build_package.wide_level({"width": 410, "height": 48}) and
   build_package.wide_level({"width": 120, "height": 410}))
ok("wide levels: missing or bad sizes are not", not build_package.wide_level({}) and
   not build_package.wide_level({"width": "x", "height": None}))

for what, good, detail in out:
    print(("PASS " if good else "FAIL ") + what + ("" if good or not detail else "  (%s)" % (detail,)))
failed = [o for o in out if not o[1]]
print("%d/%d passed" % (len(out) - len(failed), len(out)))
sys.exit(1 if failed else 0)
