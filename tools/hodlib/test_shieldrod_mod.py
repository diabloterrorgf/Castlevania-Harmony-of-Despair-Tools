"""The Shield Rod mod's new paths in the Mod Loader, outside the game: resource recipes (hodlib/resrecipes.py: their
rules, one run per kind shared by every overlay and the feature's data file, the cache in memory and in the resources
folder's out/), the manifest rules around them, text-add with the game's own strings, a hub feature's data file
(shield-rod.dat) written for the start, the new files' spelling in the redirect table, the shield-rod feature's
settings and hub detection, and launch_game refusing a start that drops a mod whose files are in the redirect table.
Synthetic files first (converters replaced by a stand-in); then, when they are here, the player's own SotN USA CHD in
the checkout's root and the dev Wrexxial game (recomps/wrexxial/game; read only: never copied, changed or committed).
Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/hodlib/test_shieldrod_mod.py"""
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import enemyproxy, gamepaths, hodmod, recipes, resources, resrecipes, sotn_shieldrod, txrc  # noqa: E402
from hodlib import hubfixture  # noqa: E402  (the retired compiled hub features, for the generic hub checks)
hubfixture.install()
from modloader import hodmods  # noqa: E402
import test_resources  # noqa: E402  (its tiny ISO 9660 writer)

FAILS = []
CHD = os.path.join(REPO, "Castlevania - Symphony of the Night (USA).chd")
GAME = os.path.join(REPO, "recomps", "wrexxial", "game")
EXE = os.path.join(GAME, "harmonyrecomp.exe")
BUILT = os.path.join(TOOLS, "dana_mods", "shield-rod.hodmod")


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", exc=hodmod.PatchError):
    try:
        fn()
    except exc as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- a synthetic disc, game and converters
DISC = {"SLUS_000.67": b"PS-X EXE" + bytes(range(256)) * 4, "DRA.BIN": os.urandom(3000),
        "BIN/WEAPON0.BIN": os.urandom(9000), "BIN/F_GAME.BIN": os.urandom(4000)}
ARSH = b"OPD-of-the-game" * 10
CALLS = []


def fake_run(kind, p, disc, read):
    """Stand-in converters: outputs from the disc and one game file (as the real ones read them, rel under data/)."""
    CALLS.append(kind)
    w0 = disc.read_file("BIN/WEAPON0.BIN")
    if kind == "sotn-shield-spells":
        g = read("opd/weapon/ar/P_ARSH00.OPD")
        return {"P_ARSH00.OPD": g + w0[:16], "T_SF080.CSR": w0[16:64], "T_SFNOTICE.CSR": w0[64:80],
                "shield-rod.dat": b"HODSRD1\0" + g[:8] + disc.read_file("DRA.BIN")[:32]}
    if kind == "sotn-shield-rod-bank":
        return {"SE_SHIELDROD.xsb": disc.read_file("SLUS_000.67")[:40], "SE_SHIELDROD.xwb": disc.read_file("DRA.BIN")}
    return {"P_ARSW1B.OPD": w0[:100], "T_ARSW1B.CSR": w0[100:200]}


def resources_block():
    return {"sources": [{"id": "sotn", "label": "SotN (USA)", "kind": "ps1-disc",
                         "accept": [{"id": "usa", "label": "USA", "volume_id": "SLUS_00067",
                                     "files": {"SLUS_000.67": sha(DISC["SLUS_000.67"])}}]}],
            "files": [{"name": "raw/sotn/" + n, "from": "sotn", "get": {"path": n}, "sha256": sha(b)}
                      for n, b in DISC.items()]}


def spells(name):
    return {"kind": "sotn-shield-spells", "params": {}, "output": name}


def outputs_expected(game_arsh=ARSH):
    w0, dra = DISC["BIN/WEAPON0.BIN"], DISC["DRA.BIN"]
    return {"P_ARSH00.OPD": game_arsh + w0[:16], "T_SF080.CSR": w0[16:64], "T_SFNOTICE.CSR": w0[64:80],
            "shield-rod.dat": b"HODSRD1\0" + game_arsh[:8] + dra[:32],
            "SE_SHIELDROD.xsb": DISC["SLUS_000.67"][:40], "SE_SHIELDROD.xwb": dra}


def overlays(exp=None):
    exp = exp or outputs_expected()
    return [{"id": "arsh00", "target": "data/opd/weapon/ar/p_arsh00.opd", "build": spells("P_ARSH00.OPD"),
             "expect_sha256": sha(ARSH), "sha256": sha(exp["P_ARSH00.OPD"])},
            {"id": "sf080", "target": "data/opd/weapon/ar/t_sf080.csr", "build": spells("T_SF080.CSR"), "new": True,
             "sha256": sha(exp["T_SF080.CSR"])},
            {"id": "notice", "target": "data/opd/weapon/ar/t_sfnotice.csr", "build": spells("T_SFNOTICE.CSR"),
             "new": True, "sha256": sha(exp["T_SFNOTICE.CSR"])},
            {"id": "xsb", "target": "data/sound/se_shieldrod.xsb", "new": True, "sha256": sha(exp["SE_SHIELDROD.xsb"]),
             "build": {"kind": "sotn-shield-rod-bank", "params": {}, "output": "SE_SHIELDROD.xsb"}},
            {"id": "xwb", "target": "data/sound/se_shieldrod.xwb", "new": True, "sha256": sha(exp["SE_SHIELDROD.xwb"]),
             "build": {"kind": "sotn-shield-rod-bank", "params": {}, "output": "SE_SHIELDROD.xwb"}}]


SETTINGS = {"rod_item": 0xD3, "rod_weapon": 0xA0}


def feature(exp=None, **kw):
    exp = exp or outputs_expected()
    return dict({"id": "shield-rod", "families": ["wrexxial"], "settings": SETTINGS,
                 "data": [{"file": "shield-rod.dat", "build": spells("shield-rod.dat"),
                           "sha256": sha(exp["shield-rod.dat"])}]}, **kw)


def manifest(ovs=None, feats=None, **kw):
    return dict({"format": "hodmod", "format_version": 1, "id": "shield-rod-test", "uuid": "00000012-0000-4000-8000-000000000012", "version": 1, "title": "t",
                 "needs": ["file-overlay", "resources", "sotn-convert", "shield-rod"], "resources": resources_block(),
                 "overlays": overlays() if ovs is None else ovs, "features": [feature()] if feats is None else feats},
                **kw)


def patch(**kw):
    return hodmod.Patch(hodmod.build_patch(manifest(**kw), {}))


def game(tmp):
    gd = os.path.join(tmp, "assets")
    for d in ("opd/weapon/ar", "sound"):
        os.makedirs(os.path.join(gd, "data", *d.split("/")))
    open(os.path.join(gd, "data", "opd", "weapon", "ar", "P_ARSH00.OPD"), "wb").write(ARSH)
    return gd


def taken(tmp, block):
    """The block's files taken out of a synthetic ISO into a loader data folder -> resources.Resources (ready)."""
    iso = os.path.join(tmp, "sotn.iso")
    open(iso, "wb").write(b"".join(test_resources.iso_volume(DISC)))
    r = resources.Resources(os.path.join(tmp, "loader", "hodmods"), "shield-rod-test", block)
    st = r.extract("sotn", iso)
    return r, st


def run(p, gd, rd, stack=None, feature_ids=("shield-rod",)):
    notes, names, fdata = [], {}, {}
    out, _ = hodmod._overlays(p, p.option_values(None), gd, stack or hodmod.Stack(gd), None, notes, rd, {}, names,
                              fdata, feature_ids)
    return out, notes, names, fdata


def synthetic(tmp):
    # 1. resrecipes' own rules
    check(resrecipes.parse("sotn-rod-sprite", {"sprite_id": 27, "package": 2}) == {"sprite_id": 27, "package": 2},
          "sotn-rod-sprite params read")
    raises(lambda: resrecipes.parse("sotn-rod-sprite", {}), "the rod sprite needs its sprite id", "sprite_id",
           resrecipes.RecipeError)
    raises(lambda: resrecipes.parse("sotn-rod-sprite", {"sprite_id": 27}), "the rod sprite needs the package of its row",
           "package", resrecipes.RecipeError)
    raises(lambda: resrecipes.parse("sotn-rod-sprite", {"sprite_id": 27, "package": 5}),
           "the rod sprite's package is an official one", "package", resrecipes.RecipeError)
    raises(lambda: resrecipes.parse("sotn-shield-spells", {"x": 1}), "the spells take no params", "no params",
           resrecipes.RecipeError)
    raises(lambda: resrecipes.parse("sotn-anything", {}), "an unknown kind is refused", "one of", resrecipes.RecipeError)
    check(resrecipes.output("sotn-shield-spells", {}, "P_ARSH0B.OPD") == ("file", "data/opd/weapon/ar/P_ARSH0B.OPD", False)
          and resrecipes.output("sotn-shield-spells", {}, "T_SF1C2.CSR")[2] is True
          and resrecipes.output("sotn-shield-spells", {}, "shield-rod.dat") == ("feature", "shield-rod")
          and resrecipes.output("sotn-shield-rod-bank", {}, "SE_SHIELDROD.xwb") == ("file", "data/sound/SE_SHIELDROD.xwb", True)
          and resrecipes.output("sotn-rod-sprite", {"sprite_id": 0x1B, "package": 2}, "T_ARSW1BB.CSR") ==
          ("file", "dlc:02/data/opd/weapon/ar/T_ARSW1BB.CSR", True),
          "each output's place is the kind's (game file or feature data, new or changed)")
    for kind, p, name in (("sotn-shield-spells", {}, "P_ARSW04.OPD"), ("sotn-shield-spells", {}, "../x.dat"),
                          ("sotn-rod-sprite", {"sprite_id": 0x1B, "package": 2}, "P_ARSW1C.OPD"),
                          ("sotn-shield-rod-bank", {}, "SE_Presets.xsb")):
        raises(lambda: resrecipes.output(kind, p, name), "%s never makes %s" % (kind, name), "does not make",
               resrecipes.RecipeError)

    # 2. the manifest's rules
    p = patch()
    o = {x["id"]: x for x in p.m["overlays"]}
    f = p.m["features"][0]
    check(o["arsh00"]["build"] == spells("P_ARSH00.OPD") and not o["arsh00"]["new"] and o["sf080"]["new"] and
          f["data"][0]["file"] == "shield-rod.dat" and f["settings"] == SETTINGS, "a resource-recipe mod reads")
    bad = overlays()
    raises(lambda: patch(ovs=[dict(bad[0], target="data/opd/weapon/ar/p_arsh01.opd")]),
           "an output goes only where its kind puts it", "made for data/opd/weapon/ar/p_arsh00.opd only")
    raises(lambda: patch(ovs=[dict(bad[1], target="data/sound/t_sf080.csr")]), "a new page goes only into ar/", "only")
    raises(lambda: patch(ovs=[dict(bad[1], new=False, expect_sha256="0" * 64)]), "a new output needs new: true", "new: true")
    raises(lambda: patch(ovs=[dict(bad[0], new=True)]), "a changed game file is not new", "no new")
    raises(lambda: patch(ovs=[dict(bad[0], build=dict(bad[0]["build"], extra=1))]), "a resource build is {kind, params, output}",
           "{kind, params, output}")
    raises(lambda: patch(ovs=[dict(bad[0], build=spells("shield-rod.dat"), target="data/shield-rod.dat")]),
           "the feature's data is not a game file", "not a game file")
    raises(lambda: patch(needs=["file-overlay", "resources", "shield-rod"]), "sotn-convert must be named in needs",
           "sotn-convert")
    blk = resources_block()
    blk["files"] = [x for x in blk["files"] if x["get"]["path"] != "BIN/F_GAME.BIN"]
    raises(lambda: patch(resources=blk), "the resources block must take every disc file a kind reads", "BIN/F_GAME.BIN")
    raises(lambda: patch(feats=[feature(data=[{"file": "trace.bin", "build": spells("shield-rod.dat"), "sha256": "0" * 64}])]),
           "a feature reads only its own data files", "shield-rod.dat")
    raises(lambda: patch(feats=[feature(data=[{"file": "shield-rod.dat", "build": spells("T_SF080.CSR"), "sha256": "0" * 64}])]),
           "feature data comes from its own output", "not this feature's")
    raises(lambda: patch(feats=[dict(feature(), id="refectio", settings={"glyph_index": 8, "ticks": 20, "tick_seconds": 1})],
                         needs=["file-overlay", "resources", "sotn-convert", "refectio"]),
           "a feature without data files takes none", "reads no data files")
    raises(lambda: patch(feats=[feature(settings={"rod_item": 0xD3})]), "rod_weapon is required", "rod_weapon")
    raises(lambda: patch(feats=[feature(settings=dict(SETTINGS, buff_frames=59))]), "buff_frames from 60", "buff_frames")
    raises(lambda: patch(feats=[feature(settings=dict(SETTINGS, leech_drain_every=1.5))]), "leech_drain_every whole",
           "whole number")
    check(hodmod.HUB_SETTINGS["shield-rod"] == {k: (lo, hi, whole, req) for k, _d, lo, hi, whole, req, _w in
                                                 sotn_shieldrod.SETTINGS},
          "the shield-rod settings' ranges are shieldrod.h's (as sotn_shieldrod.SETTINGS lists them)")
    many = [dict(bad[1], id="p%02d" % k) for k in range(65)]
    raises(lambda: patch(ovs=many), "at most 64 overlays", "up to 64")

    # 3. text-add with the game's own strings
    base = txrc.write([[["Sword", "Shield Rod"], ["A sword.", "Extra effective."]] + [[] for _ in range(15)]])
    pkg = txrc.write([[[] for _ in range(17)]])
    tp = recipes.parse("text-add", {"lang": "en", "strings": [[0, 0, {"game": [0, 1]}], [1, 0, {"game": [1, 1]}]]})
    made = recipes.run("text-add", tp, lambda rel: base if rel == "data/text/textres_en.txrc" else None, pkg)
    g = txrc.read(made)[1][0]
    check(g[0] == ["Shield Rod"] and g[1] == ["Extra effective."] and
          recipes.sources("text-add", tp) == [("data/text/textres_en.txrc", None)],
          "text-add copies the game's own strings (and names the text bank it reads)")
    raises(lambda: recipes.parse("text-add", {"strings": [[0, 0, {"game": [0, 1]}]]}), "a game string needs lang", "lang",
           recipes.RecipeError)
    raises(lambda: recipes.run("text-add", recipes.parse("text-add", {"lang": "en", "strings": [[0, 0, {"game": [0, 9]}]]}),
                               lambda rel: base, pkg), "a missing game string is refused", "no string 9", recipes.RecipeError)
    check(recipes.parse("text-add", {"strings": [[0, 0, "x"]]}) == {"strings": [[0, 0, "x"]]},
          "text-add without game strings reads as before")
    tm = {"format": "hodmod", "format_version": 1, "id": "t", "uuid": "00000013-0000-4000-8000-000000000013", "needs": ["file-overlay", "table-edit"],
          "overlays": [{"id": "t", "target": "dlc:02/data/text/textres02_de.txrc", "expect_sha256": "0" * 64,
                        "sha256": "1" * 64, "build": {"kind": "text-add", "params": {"lang": "en", "strings": [
                            [0, 0, {"game": [0, 68]}]]}}}]}
    raises(lambda: hodmod.build_patch(tm), "a text-add's lang is its bank's", "language")

    # 4. making the files: one run per kind, cached; the outputs and the feature data
    resrecipes.run = fake_run
    gd = game(tmp)
    r, st = taken(tmp, resources_block())
    check(st["ready"], "the synthetic disc's files are taken")
    rd = r.reader()
    p = patch()
    del CALLS[:]
    out, notes, names, fdata = run(p, gd, rd)
    exp = outputs_expected()
    check(CALLS == ["sotn-shield-spells", "sotn-shield-rod-bank"], "one run per kind for 4 + 1 outputs (%s)" % CALLS)
    check(not notes and sha(out["data/opd/weapon/ar/p_arsh00.opd"]) == sha(exp["P_ARSH00.OPD"]) and
          out["data/sound/se_shieldrod.xwb"] == DISC["DRA.BIN"] and len(out) == 5, "every overlay's file as tested")
    check(names == {"data/opd/weapon/ar/t_sf080.csr": "data/opd/weapon/ar/T_SF080.CSR",
                    "data/opd/weapon/ar/t_sfnotice.csr": "data/opd/weapon/ar/T_SFNOTICE.CSR",
                    "data/sound/se_shieldrod.xsb": "data/sound/SE_SHIELDROD.xsb",
                    "data/sound/se_shieldrod.xwb": "data/sound/SE_SHIELDROD.xwb"}, "new files keep the game's spelling")
    check(fdata == {"shield-rod": {"shield-rod.dat": exp["shield-rod.dat"]}},
          "the feature's data file comes from the same run as the sprites")
    _o, _n, _nm, fd2 = run(p, gd, rd, feature_ids=())
    check(fd2 == {}, "no data for a feature this start doesn't run")
    del CALLS[:]
    run(p, gd, rd)
    check(CALLS == [], "a second check reuses the runs (memory)")
    resrecipes._MEM.clear()
    run(p, gd, rd)
    cached = os.listdir(rd.out_dir)
    check(CALLS == [] and len(cached) == 2, "after a restart the runs come from the resources folder's out/ (%s)" % cached)
    idx = json.load(open(os.path.join(rd.out_dir, [c for c in cached if os.path.isfile(
        os.path.join(rd.out_dir, c, "files", "P_ARSH00.OPD"))][0], "index.json")))
    check(idx["inputs"] == {"data/opd/weapon/ar/p_arsh00.opd": sha(ARSH)}, "the cache records the game files a run read")
    resrecipes._MEM.clear()
    damaged = [c for c in cached if os.path.isfile(os.path.join(rd.out_dir, c, "files", "P_ARSH00.OPD"))][0]
    open(os.path.join(rd.out_dir, damaged, "files", "T_SF080.CSR"), "wb").write(b"damaged")
    run(p, gd, rd)
    check(CALLS == ["sotn-shield-spells"], "a damaged cached file is made again")
    # another version of the game's sprite: made again, and the mod is potential
    del CALLS[:]
    open(os.path.join(gd, "data", "opd", "weapon", "ar", "P_ARSH00.OPD"), "wb").write(ARSH + b"v2")
    out, notes, _nm, fdata = run(p, gd, rd)
    check(CALLS == ["sotn-shield-spells"] and out["data/opd/weapon/ar/p_arsh00.opd"] == ARSH + b"v2" + DISC["BIN/WEAPON0.BIN"][:16]
          and any("another version" in n for n in notes),
          "another game version: made again, noted (%s)" % "; ".join(notes))
    open(os.path.join(gd, "data", "opd", "weapon", "ar", "P_ARSH00.OPD"), "wb").write(b"V2" + ARSH)
    _o, notes, _nm, _fd = run(p, gd, rd)
    check(any("shield-rod's shield-rod.dat comes out different" in n for n in notes),
          "a data file that differs from the one tested is noted")
    open(os.path.join(gd, "data", "opd", "weapon", "ar", "P_ARSH00.OPD"), "wb").write(ARSH)
    # the needs: files not taken, an output not served, an output missing, a game file in the way, an input changed
    raises(lambda: run(p, gd, None), "without the disc's files: NeedsResources", "", hodmod.NeedsResources)
    p2 = patch(ovs=[x for x in overlays() if x["id"] != "notice"])
    raises(lambda: run(p2, gd, rd), "an output the mod doesn't serve stops it", "T_SFNOTICE.CSR")
    open(os.path.join(gd, "data", "sound", "SE_SHIELDROD.xsb"), "wb").write(b"the game's own")
    raises(lambda: run(p, gd, rd), "a new file the game already has stops it", "already has its own")
    os.remove(os.path.join(gd, "data", "sound", "SE_SHIELDROD.xsb"))
    clash = overlays() + [{"id": "c", "target": "data/opd/weapon/ar/p_arsh00.opd", "expect_sha256": sha(ARSH),
                           "sha256": "0" * 64, "build": {"kind": "chest-items", "params": {"style": 4, "add": [[3, 1, 1]]}}}]
    raises(lambda: hodmod.Patch(hodmod.build_patch(manifest(ovs=clash, needs=manifest()["needs"] + ["table-edit"]))),
           "a chest recipe can't make an OPD", "makes")
    st2 = hodmod.Stack(gd)
    st2.data["data/opd/weapon/ar/p_arsh00.opd"] = ARSH + b"from a mod above"
    st2.by["data/opd/weapon/ar/p_arsh00.opd"] = ["above"]
    out, notes, _nm, _fd = run(p, gd, rd, stack=st2)
    check(out["data/opd/weapon/ar/p_arsh00.opd"].startswith(ARSH + b"from a mod above") and
          any("above's version" in n for n in notes), "made on what a mod above left (and said so)")
    # 5. the Reader: raw files checked, a dump by its paths
    raw = os.path.join(r.folder, "raw", "sotn", "DRA.BIN")
    keep = open(raw, "rb").read()
    open(raw, "wb").write(b"x" * len(keep))
    os.utime(raw, (time.time() + 5, time.time() + 5))
    raises(lambda: r.reader().read("raw/sotn/DRA.BIN"), "a damaged raw file is refused", "damaged", resources.ResourceError)
    open(raw, "wb").write(keep)
    check(r.reader().dump("sotn").read_file("BIN/F_GAME.BIN") == DISC["BIN/F_GAME.BIN"] and
          r.reader().dump("sotn").sha256("DRA.BIN") == sha(DISC["DRA.BIN"]), "a dump's files by their path in it")
    raises(lambda: r.reader().dump("sotn").read_file("SERVANT/TT_000.BIN"), "a file the mod doesn't take is refused",
           "takes no", resources.ResourceError)

    # 6. the start: the feature's folder, the redirect table's spelling
    mods = hodmods.Mods(os.path.join(tmp, "mods"), os.path.join(tmp, "loader"), lambda n, d: d, lambda n, v: None,
                        lambda cfg: gd)
    act = [{"title": "Shield Rod", "patch": p, "check": {"plan": {"features": ["shield-rod"], "feature_data": fdata}}}]
    folder = mods.write_feature_data(mods.hub_settings(act, {"shield-rod"}), mods.hub_data(act, {"shield-rod"}))
    fr = os.path.join(folder, "shield-rod")
    open(os.path.join(fr, "stale.bin"), "wb").write(b"old")
    folder = mods.write_feature_data(mods.hub_settings(act, {"shield-rod"}), mods.hub_data(act, {"shield-rod"}))
    txt = open(os.path.join(fr, "shield-rod.txt"), encoding="utf-8").read()
    check(sorted(os.listdir(fr)) == ["shield-rod.dat", "shield-rod.txt"] and
          open(os.path.join(fr, "shield-rod.dat"), "rb").read() == exp["shield-rod.dat"] and
          "rod_item 211\n" in txt and "rod_weapon 160\n" in txt, "the feature folder holds its settings and data only")
    other = [dict(act[0], title="Other", check={"plan": {"features": ["shield-rod"],
                                                         "feature_data": {"shield-rod": {"shield-rod.dat": b"x"}}}})]
    raises(lambda: mods.hub_data(act + other, {"shield-rod"}), "two mods with other data for one feature", "other data")
    folder = mods.write_feature_data({})
    check(not os.path.exists(fr), "a start without the feature has no folder for it")
    raises(lambda: mods.write_feature_data({}, {"shield-rod": {"trace.bin": b"x"}}), "only the feature's data files",
           "no data file")
    stack = hodmod.Stack(gd)
    res = {"plan": {"files": out, "names": names}}
    stack.commit("shield-rod-test", res)
    table = mods.write_redirects(stack)
    rows = [l.split("\t")[0] for l in open(table, encoding="utf-8").read().splitlines() if "\t" in l]
    check("data/opd/weapon/ar/T_SF080.CSR" in rows and "data/sound/SE_SHIELDROD.xwb" in rows and
          "data/opd/weapon/ar/p_arsh00.opd" in rows, "the redirect table names new files as the game spells them")
    check(not any("t_sf" in t for t in mods.game_files({"exe": EXE}).known) if mods.game_files({"exe": EXE}) else True,
          "new files are not taken for a game file's mod version")

    # 6b. the rod's sprite: new files inside official package 02, the package that holds the rod's weapon row (the game
    # looks a DLC weapon's sprite up there); the package has no data/opd folder, so only a proxy that adds folders
    rod = {"kind": "sotn-rod-sprite", "params": {"sprite_id": 0x1B, "package": 2}}
    w0 = DISC["BIN/WEAPON0.BIN"]
    rod_files = (("P_ARSW1B.OPD", w0[:100]), ("T_ARSW1B.CSR", w0[100:200]))
    rod_ovs = overlays() + [{"id": "arsw-" + n.lower(), "target": "dlc:02/data/opd/weapon/ar/" + n.lower(), "new": True,
                             "build": dict(rod, output=n), "sha256": sha(b)} for n, b in rod_files]
    raises(lambda: patch(ovs=rod_ovs[:-1] + [dict(rod_ovs[-1], target="data/opd/weapon/ar/t_arsw1b.csr")]),
           "the rod's page goes only into its package", "made for dlc:02/data/opd/weapon/ar/t_arsw1b.csr only")
    raises(lambda: patch(ovs=rod_ovs[:-1] + [dict(rod_ovs[-1], target="dlc:03/data/opd/weapon/ar/t_arsw1b.csr")]),
           "nor into another package", "only")
    pr = patch(ovs=rod_ovs)
    content = os.path.join(tmp, "content")
    pk = os.path.join(content, "1A2B3C4DCH8")
    os.makedirs(os.path.join(pk, "000info"))
    open(os.path.join(pk, "000info", "package02.dat"), "wb").write(b"PackageInfo\r\n")
    rstack = hodmod.Stack(gd, None, content)
    out_r, notes_r, names_r, _f = run(pr, gd, rd, rstack)
    check(not notes_r and {k: sha(v) for k, v in out_r.items() if "arsw" in k} ==
          {"dlc:02/data/opd/weapon/ar/" + n.lower(): sha(b) for n, b in rod_files} and
          names_r.get("dlc:02/data/opd/weapon/ar/p_arsw1b.opd") == "dlc:02/data/opd/weapon/ar/P_ARSW1B.OPD",
          "the rod's sprite and page are made as new files in package 02, in the game's spelling")
    check(not rstack.has_folder("dlc:02/data/opd/weapon/ar/p_arsw1b.opd"),
          "package 02 has no data/opd folder (the loader's new-folder gate applies)")
    rstack.commit("shield-rod-test", {"plan": {"files": out_r, "names": names_r}})
    rtable = mods.write_redirects(rstack)
    rrows = [l.split("\t")[0] for l in open(rtable, encoding="utf-8").read().splitlines() if "\t" in l]
    check("content:1A2B3C4DCH8/data/opd/weapon/ar/P_ARSW1B.OPD" in rrows and
          "content:1A2B3C4DCH8/data/opd/weapon/ar/T_ARSW1B.CSR" in rrows and
          not any(x.lower().startswith("data/opd/weapon/ar/p_arsw") for x in rrows),
          "the redirect table serves them inside package 02's folder, as the game spells them")
    with_copy = os.path.join(pk, "data", "opd", "weapon", "ar")
    os.makedirs(with_copy)
    open(os.path.join(with_copy, "P_ARSW1B.OPD"), "wb").write(b"theirs")
    raises(lambda: run(pr, gd, rd, hodmod.Stack(gd, None, content)), "a package that has the file already is refused",
           "already has its own")
    shutil.rmtree(os.path.join(pk, "data"))
    os.remove(os.path.join(pk, "000info", "package02.dat"))
    raises(lambda: run(pr, gd, rd, hodmod.Stack(gd, None, content)), "package 02 not installed: refused",
           "is not installed")

    # 7. the hub knows shield-rod from a proxy that has it
    fake = os.path.join(tmp, "dxgi.dll")
    open(fake, "wb").write(b"MZ..HOD_FEATURES\0..shield-rod\0..")
    was = enemyproxy.PROXY
    enemyproxy.PROXY = fake
    try:
        hodmods.Mods._hub_key = None
        check(hodmods.Mods.hub_ready("shield-rod"), "a proxy with \"shield-rod\\0\" runs the feature")
        open(fake, "wb").write(b"MZ..HOD_FEATURES\0..refectio\0..shield-rods")
        os.utime(fake, (time.time() + 9, time.time() + 9))
        check(not hodmods.Mods.hub_ready("shield-rod"), "one without it does not")
    finally:
        enemyproxy.PROXY = was
        hodmods.Mods._hub_key = None


# ---------------------------------------------------------------- review fixes (2026-11-23)
def review_fixes(tmp):
    """Shadowing packages, a feature's required data, claimed outputs and options, forget_source and out/, the
    converters' code in the cache key, a read error not deleting a valid entry, _to_disk's name check, the extraction
    job making the mod's files (Jobs.start's then), the disc source a kind reads."""
    resrecipes.run = fake_run
    resrecipes._MEM.clear()
    gd = game(tmp)
    r, st = taken(tmp, resources_block())
    rd = r.reader()
    p = patch()
    # 1. an installed content package with the same data/ path: refused, for a changed file and for a new one
    pk = os.path.join(tmp, "packages")
    os.makedirs(os.path.join(pk, "SomePack", "data", "opd", "weapon", "ar"))
    open(os.path.join(pk, "SomePack", "data", "opd", "weapon", "ar", "P_ARSH00.OPD"), "wb").write(b"pkg")

    def run_pk():
        hodmod._overlays(p, p.option_values(None), gd, hodmod.Stack(gd), pk, [], rd, {}, {}, {}, ("shield-rod",))
    raises(run_pk, "a package's own P_ARSH00.OPD shadows the changed file", "SomePack has its own data/opd/weapon/ar/p_arsh00.opd")
    os.remove(os.path.join(pk, "SomePack", "data", "opd", "weapon", "ar", "P_ARSH00.OPD"))
    os.makedirs(os.path.join(pk, "SomePack", "data", "sound"))
    open(os.path.join(pk, "SomePack", "data", "sound", "SE_SHIELDROD.xwb"), "wb").write(b"pkg")
    raises(run_pk, "a package's own copy of a new file shadows it too", "instead of the one this mod adds")
    shutil.rmtree(os.path.join(pk, "SomePack"))
    try:
        run_pk()
        check(True, "with no package in the way the files are made")
    except hodmod.PatchError as e:
        check(False, "with no package in the way the files are made (%s)" % e)
    # 2. a FEATURE_DATA feature must carry its data
    raises(lambda: patch(feats=[{"id": "shield-rod", "families": ["wrexxial"], "settings": SETTINGS}]),
           "shield-rod without its data is refused", "data names the files it reads")
    # 3. an output claimed only by an overlay that is off for the options does not count
    ovs = overlays()
    for o in ovs:
        if o["id"] == "notice":
            o["enabled_if"] = "notice=on"
    po = patch(ovs=ovs, options=[{"id": "notice", "label": "Notice", "default": "on",
                                  "choices": [{"value": "on", "label": "On"}, {"value": "off", "label": "Off"}]}])
    try:
        hodmod._overlays(po, po.option_values({"notice": "on"}), gd, hodmod.Stack(gd), None, [], rd, {}, {}, {}, ())
        check(True, "with the overlay on, its output is claimed")
    except hodmod.PatchError as e:
        check(False, "with the overlay on, its output is claimed (%s)" % e)
    raises(lambda: hodmod._overlays(po, po.option_values({"notice": "off"}), gd, hodmod.Stack(gd), None, [], rd, {}, {},
                                    {}, ()), "an output only an overlay that is off names is not served", "T_SFNOTICE.CSR")
    # 5. the converters' code is part of the cache key
    del CALLS[:]
    resrecipes._MEM.clear()
    run(p, gd, rd)
    check(CALLS == [], "the runs come from out/ (same code)")
    was = resrecipes._CODE_HASH
    try:
        resrecipes._CODE_HASH = "0" * 64   # (as if a converter's source changed)
        resrecipes._MEM.clear()
        run(p, gd, rd)
        check(sorted(CALLS) == ["sotn-shield-rod-bank", "sotn-shield-spells"],
              "another version of the converters' code makes the files again (%s)" % CALLS)
    finally:
        resrecipes._CODE_HASH = was
    h1 = resrecipes.code_hash()
    check(len(h1) == 64 and all(n in resrecipes.CODE_FILES for n in ("sotn_trace.py", "r3000.py", "ps1audio.py")),
          "code_hash covers the converters' files")
    # the compiled program has no .py files: its key is the hash it was built with (code_hash.txt beside the exe)
    import tempfile
    exe_dir = tempfile.mkdtemp()
    stamped = "ab" * 32
    with open(os.path.join(exe_dir, resrecipes.CODE_HASH_FILE), "w") as f:
        f.write(stamped + "\n")
    was_h, was_exe, was_argv = resrecipes._CODE_HASH, sys.executable, sys.argv
    try:
        resrecipes._CODE_HASH = None
        sys.executable, sys.argv = os.path.join(exe_dir, "hodtools.exe"), ["x"]
        h_src, complete = resrecipes.source_code_hash()
        check(complete and resrecipes.code_hash() == h_src, "with the sources there, the key is their content hash")
        resrecipes._CODE_HASH = None
        orig = resrecipes.source_code_hash
        resrecipes.source_code_hash = lambda here=None: (h_src, False)   # (the .py files compiled away)
        check(resrecipes.code_hash() == stamped, "without the sources, the key is the build's stamped hash")
        os.remove(os.path.join(exe_dir, resrecipes.CODE_HASH_FILE))
        resrecipes._CODE_HASH = None
        check(resrecipes.code_hash() == h_src, "and with no stamp either, the old file-name key")
    finally:
        resrecipes.source_code_hash = orig
        resrecipes._CODE_HASH, sys.executable, sys.argv = was_h, was_exe, was_argv
    # 6. a read error while checking an entry's inputs leaves the entry alone
    disc = rd.dump("sotn")
    base = resrecipes._base_key("sotn-shield-spells", {}, disc)
    entries = lambda: sorted(d for d in os.listdir(rd.out_dir) if d.startswith(base[:16] + "-"))   # noqa: E731
    before = entries()

    def bad_read(path):
        raise PermissionError("held by another program")
    check(before and resrecipes._from_disk(rd.out_dir, base, bad_read) is None and entries() == before,
          "an OSError reading a game file does not delete a valid cached run")
    check(resrecipes._from_disk(rd.out_dir, base, hodmod.Stack(gd).get) is not None, "and the entry is used after")
    # 7. _to_disk refuses a name that is not a plain file name
    cd = os.path.join(tmp, "cache7")
    resrecipes._to_disk(cd, "f" * 64, "sotn-shield-spells", {}, {}, {"../escape.bin": b"x", "ok.bin": b"y"})
    check(not os.path.exists(os.path.join(tmp, "escape.bin")) and not (os.path.isdir(cd) and os.listdir(cd)),
          "_to_disk writes nothing for an output name that isn't a plain file name")
    resrecipes._to_disk(cd, "f" * 64, "sotn-shield-spells", {}, {}, {"ok.bin": b"y"})
    check(os.path.isdir(cd) and len(os.listdir(cd)) == 1, "a plain name is written")
    # 7b. entries of one kind left by an older converter or other params (other base keys) are pruned to the newest
    # MAX_KEPT_KIND; other kinds, entries being written and the one just written stay
    cp = os.path.join(tmp, "cache7b")
    resrecipes._to_disk(cp, "a" * 64, "sotn-familiar-art", {}, {}, {"x.bin": b"f"})
    os.makedirs(os.path.join(cp, "zz.tmp-123456"))
    stamps = []
    for i in range(resrecipes.MAX_KEPT_KIND + 2):
        kb = "%x" % (i + 1) * 64
        resrecipes._to_disk(cp, kb, "sotn-shield-spells", {}, {"data/x": "%064x" % i}, {"ok.bin": b"%d" % i})
        d = next(x for x in os.listdir(cp) if x.startswith(kb[:16] + "-"))
        os.utime(os.path.join(cp, d), (1000 + i, 1000 + i))   # (each older than the next)
        stamps.append(d)
    os.utime(os.path.join(cp, stamps[-1]), (1, 1))   # (the one just written stays even with the oldest time)
    resrecipes._prune_kind(cp, "sotn-shield-spells", os.path.join(cp, stamps[-1]))
    left = sorted(os.listdir(cp))
    kept = [d for d in stamps if d in left]
    check(len(kept) == resrecipes.MAX_KEPT_KIND and stamps[-1] in kept and stamps[-2] in kept and stamps[0] not in kept
          and "zz.tmp-123456" in left and any(d.startswith("a" * 16) for d in left),
          "stale entries of one kind pruned to the newest %d (%s)" % (resrecipes.MAX_KEPT_KIND, left))
    # 4. forget_source drops out/ made from that source; status counts out/
    st_size = r.status()["size"]
    out_size = resources._tree_size(rd.out_dir)
    raw_size = sum(len(b) for b in DISC.values())
    check(out_size > 0 and st_size == raw_size + out_size, "status size counts raw/ and out/ (%d = %d + %d)" % (
        st_size, raw_size, out_size))
    idx = json.load(open(os.path.join(rd.out_dir, entries()[0], "index.json")))
    check(idx.get("source") == "sotn", "a cached run records the source it was made from")
    r.forget_source("sotn")
    check(not os.path.isdir(rd.out_dir) or not os.listdir(rd.out_dir), "forget_source drops the files made from it")
    # 11. the extraction job makes the mod's files (then), still running while it does
    seen = []
    jobs = resources.Jobs()
    iso = os.path.join(tmp, "sotn.iso")

    def then():
        seen.append(jobs.view(r.mod_id))
        run(p, gd, r.reader())
    jobs.start(r, "sotn", iso, then=then, then_what="Making")
    t0 = time.time()
    while (jobs.view(r.mod_id) or {}).get("state") == "running" and time.time() - t0 < 30:
        time.sleep(0.05)
    check(seen and seen[0]["state"] == "running" and seen[0]["what"] == "Making" and
          jobs.view(r.mod_id)["state"] == "done", "the job runs then while still running, then ends done")
    check(os.path.isdir(rd.out_dir) and len(os.listdir(rd.out_dir)) == 2, "then made the runs into out/")
    jobs2 = resources.Jobs()
    jobs2.start(r, "sotn", iso, then=lambda: 1 / 0)
    t0 = time.time()
    while (jobs2.view(r.mod_id) or {}).get("state") == "running" and time.time() - t0 < 30:
        time.sleep(0.05)
    check(jobs2.view(r.mod_id)["state"] == "done", "an error in then leaves the extraction done")
    # 10. the disc source a kind reads: a second ps1-disc source listed first
    blk = resources_block()
    blk["sources"].insert(0, {"id": "other", "label": "Other", "kind": "ps1-disc",
                              "accept": [{"id": "x", "label": "X", "volume_id": "SLUS_00001",
                                          "files": {"SLUS_000.67": "1" * 64}}]})
    blk["files"].append({"name": "raw/other/SLUS_000.67", "from": "other", "get": {"path": "SLUS_000.67"},
                         "sha256": "1" * 64})
    check(hodmod._disc_source(blk, "sotn-shield-spells") == "sotn" and
          hodmod._disc_source(blk, "sotn-shield-rod-bank") == "sotn", "a kind reads from the source that has its files")
    blk2 = resources_block()
    blk2["sources"].append(dict(blk["sources"][0], id="half"))
    blk2["files"] = [dict(f, **{"from": "half"}) if f["get"]["path"] == "DRA.BIN" else f for f in blk2["files"]]
    raises(lambda: patch(resources=blk2), "a kind's files split over two sources are refused", "all from one")
    resrecipes._MEM.clear()


# ---------------------------------------------------------------- launch_game: a dropped mod with files
def launch_refusal(tmp):
    from modloader import modloader as ml
    from hodlib import chapterpack
    plan_files = {"features": ["shield-rod"], "files": {"data/sound/se_shieldrod.xsb": b"x"}, "early": [], "modules": {}}
    plan_none = {"features": ["collision-shapes"], "files": {}, "early": [], "modules": {}}
    act = [{"id": "shield-rod", "title": "Shield Rod", "enabled": True, "check": {"plan": plan_files}},
           {"id": "cs", "title": "Extended collision", "enabled": True, "check": {"plan": plan_none}}]

    class FakeMods:
        start_redirects = None
        jobs = resources.Jobs()

        def list(self, cfg):
            return act

        def before_start(self, cfg, running, saved=None):
            return list(act)

        @staticmethod
        def hub_ready(fid):   # (start_setup asks it about engine kinds since spec v0.28)
            return False

        features = staticmethod(hodmods.Mods.features)
    saved = {k: getattr(ml, k) for k in ("config", "game_running", "check_installed", "HODMODS", "_proxy_features",
                                         "packages", "_pkg_in_use")}
    started = []
    try:
        ml.config = lambda: {"exe": EXE, "content_root": tmp}
        ml.game_running = lambda: False
        ml._pkg_in_use = lambda cfg: False
        ml.check_installed = lambda cfg: ([], {})
        ml.HODMODS = FakeMods()
        ml.packages = lambda cfg: []
        def proxy_features(cfg, feats, wanted=(), why=None):
            if why is not None:
                why["shield-rod"] = "the proxy could not be placed (dxgi.dll is in use)"
            return {k: v for k, v in feats.items() if k != "shield-rod"}
        ml._proxy_features = proxy_features
        was_start = ml.procs.start_detached
        ml.procs.start_detached = lambda *a, **k: started.append(a)
        try:
            raises(lambda: ml.launch_game(), "a start that drops a mod whose files are in the redirect table is refused",
                   "Shield Rod can't run this start", chapterpack.PackError)
            raises(lambda: ml.launch_game(), "the refusal keeps the reason the feature is off",
                   "shield-rod (the proxy could not be placed (dxgi.dll is in use))", chapterpack.PackError)
        finally:
            ml.procs.start_detached = was_start
        check(not started, "nothing was started")
    finally:
        for k, v in saved.items():
            setattr(ml, k, v)


# ---------------------------------------------------------------- the player's own disc and the dev game
def disc_tests(tmp):
    if not (os.path.isfile(CHD) and os.path.isfile(EXE) and os.path.isfile(BUILT)):
        print("(no SotN USA CHD, dev Wrexxial game or built shield-rod.hodmod here: the disc checks were skipped)")
        return
    import importlib
    importlib.reload(resrecipes)   # (the real converters again)
    hodmod.resrecipes = resrecipes
    g = hodmod.Patch(BUILT)
    zf = __import__("zipfile").ZipFile(BUILT)
    bins = {x["name"]: x for x in g.m["behaviour"]["bins"]}
    check(g.id == "shield-rod" and set(g.m["needs"]) == {"file-overlay", "table-edit", "resources", "sotn-convert",
                                                         "item-slots", "behaviour"} and
          [f["id"] for f in g.m["features"]] == ["behaviour"] and g.m["item_slots"][0]["tested_index"] == 0xA0 and
          [s["id"] for s in g.m["behaviour"]["scripts"]] == ["shield-rod"] and set(bins) == {"spells"} and
          "rod_item" not in json.loads(zf.read("files/behaviour/settings.json").decode("ascii")) and
          g.m["backup"] == ["saves"] and len(g.m["overlays"]) == 48,
          "shield-rod.hodmod (version 7, behaviour form): needs, the rod's tested index, the script and spells bin, "
          "save backup, 48 overlays")
    proof = os.path.join(TOOLS, "hodproxy", "behaviour", "proof", "proof-shield-rod", "main.lua")
    script = next(s["file"] for s in g.m["behaviour"]["scripts"] if s["id"] == "shield-rod")
    with open(proof, "rb") as f:
        check(g.m["version"] == 7 and zf.read(script) == f.read(),
              "the built mod's script is the proof's main.lua (rebuild shield-rod.hodmod after changing it)")
    check(sorted(o["target"] for o in g.m["overlays"] if o["build"]["kind"] == "sotn-rod-sprite") ==
          ["dlc:02/data/opd/weapon/ar/p_arsw1b.opd", "dlc:02/data/opd/weapon/ar/t_arsw1b.csr"] and
          all(o["new"] for o in g.m["overlays"] if o["build"]["kind"] == "sotn-rod-sprite"),
          "the rod's sprite and page are new files inside package 02 (the package of its weapon row)")
    blob = open(BUILT, "rb").read()
    check(len(blob) < 32768 and set(zf.namelist()) == {"hodmod.json", "files/behaviour/shield-rod.lua",
                                                       "files/behaviour/settings.json"},
          "the .hodmod carries only its manifest and the script and its settings (no game file)")
    content = os.path.join(GAME, "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
    gd = hodmod._wrexxial_game_data(EXE)
    watch = [os.path.join(gd, "data", "opd", "weapon", "ar"), os.path.join(gd, "data", "sound")]
    before = {w: sorted(os.listdir(w)) for w in watch}
    r = resources.Resources(os.path.join(tmp, "disc_loader", "hodmods"), g.id, g.m["resources"])
    t0 = time.time()
    st = r.extract("sotn", CHD)
    check(st["ready"] and sorted(os.listdir(os.path.join(r.folder, "raw", "sotn"))) == ["BIN", "DRA.BIN", "SLUS_000.67"],
          "the disc's four files are taken from the CHD (%.1f s)" % (time.time() - t0))
    stack = hodmod.Stack(gd, None, content)
    t0 = time.time()
    res = hodmod.check(g, EXE, gd, None, None, None, stack, r.reader())
    first = time.time() - t0
    check(res["status"] == "compatible" and len(res["plan"]["files"]) == 48,
          "shield-rod.hodmod on the dev game: %s (%s), %.1f s" % (res["status"], res["reason"], first))
    if res["plan"]:
        spells = res["plan"]["behaviour_data"]["bins"]["spells"]
        check(all(sha(res["plan"]["files"][o["target"]]) == o["sha256"] for o in g.m["overlays"]) and
              sha(spells) == bins["spells"]["sha256"],
              "every file and the spells bin (shield-rod.dat's bytes) come out as the mod's sha256s say")
        d = sotn_shieldrod.parse_data(spells)
        check(len(d["shields"]) == 13 and len(d["clips"]) == 26 and d["quads"],
              "shield-rod.dat reads as the proxy reads it (13 shields, 26 clips, %d quads)" % len(d["quads"]))
        from hodlib import sotn_sprites
        bad = [x["name"] for x in sotn_sprites.report({o["build"]["output"]: res["plan"]["files"][o["target"]]
                                                       for o in g.m["overlays"] if o["build"]["kind"] == "sotn-shield-spells"})
               if x["match"] is False]
        check(not bad, "the spell sprites, palettes and pages are Dana's, byte for byte (%s)" % (bad or "all 43"))
    t0 = time.time()
    res2 = hodmod.check(g, EXE, gd, None, None, None, hodmod.Stack(gd, None, content), r.reader())
    check(res2["status"] == "compatible" and time.time() - t0 < first, "a second check reuses the runs (%.2f s)" % (
        time.time() - t0))
    resrecipes._MEM.clear()
    t0 = time.time()
    hodmod.check(g, EXE, gd, None, None, None, hodmod.Stack(gd, None, content), r.reader())
    check(time.time() - t0 < first and len(os.listdir(r.reader().out_dir)) == 3,
          "after a restart: from out/ (%.2f s, 3 runs kept)" % (time.time() - t0))
    # the rod's row and text: the Mod Loader's item step, in package 02 (the item's package: its sprite's)
    from hodlib import itemslots
    items = g.m["item_slots"]
    s = itemslots.assign({}, [(g.uuid, g.id, items)], {"weapon": set(range(145))})
    itemslots.plan_hosts(s, stack, ())
    files = itemslots.build(s, stack.get) if not s.errors else {}
    t = files.get(itemslots.table_target("weapon", 2), b"")
    en = txrc.read(files[itemslots.bank_target(2, "en")])[1][0] if t else None
    ti = struct.unpack_from(">I", t, 20 + 0x3C - 4)[0] if t else None
    check([x["host"] for x in s.segments] == [2] and t[:20] == b"WEPN" + struct.pack(">IIII", 3, 1, 0xA0, 0) and
          len(t) == 170 and t[20 + 0x5B - 4] == 0x1B and struct.unpack_from(">I", t, 20 + 0x38 - 4)[0] == 2 and
          en[0][ti] == "Shield Rod" and itemslots.table_target("weapon", 1) not in files,
          "the item step makes the rod's row (weapon 0xA0, sprite 0x1B, Alucard only) and text in package 02")
    res3 = hodmod.check(g, EXE, gd, None, None, None, hodmod.Stack(gd, None, content), None)
    check(res3["status"] == "needs-files" and res3["plan"] is None, "without the disc's files: needs-files")
    check({w: sorted(os.listdir(w)) for w in watch} == before, "the game's folders are unchanged")


def main():
    tmp = tempfile.mkdtemp(prefix="shieldrod_mod_")
    real_run = resrecipes.run
    try:
        synthetic(os.path.join(tmp, "s"))
        review_fixes(os.path.join(tmp, "r"))
        resrecipes.run = real_run
        launch_refusal(os.path.join(tmp, "l"))
        disc_tests(os.path.join(tmp, "d"))
    finally:
        resrecipes.run = real_run
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
