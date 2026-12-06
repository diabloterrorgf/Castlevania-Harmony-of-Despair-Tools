"""The Familiars mod's new paths in the Mod Loader, outside the game: its two resource recipe kinds (hodlib/resrecipes.py:
the familiars' art with familiars.dat from one run, the SE_FAMILIAR bank), the enemy-drops table recipe, the familiars
hub feature (settings ranges as familiars.h's, its data file familiars.dat written for the start, hub detection), the
Glyphs mod's text in package 01 built the same in either order, and the review fixes of 2026-11-23 (resrecipes' cache
on a transient read error and .tmp- folders, the extraction job's error note, a resource build without params, a mod
that is off naming no "mod version" of a game file). Synthetic files first (converters replaced by a stand-in); then,
when they are here, the player's own SotN USA CHD in the checkout's root, the dev Wrexxial game (recomps/wrexxial/game;
read only: never copied, changed or committed) and the built familiars.hodmod. Nothing is installed and the game is
never started.
  .venv/Scripts/python.exe -I tools/hodlib/test_familiars_mod.py"""
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import enemyproxy, gamepaths, hodmod, known_outputs, recipes, resources, resrecipes, sotn_familiars, txrc  # noqa: E402
from hodlib import hubfixture  # noqa: E402  (the retired compiled hub features, for the generic hub checks)
hubfixture.install()
from modloader import hodmods  # noqa: E402
import test_resources  # noqa: E402  (its tiny ISO 9660 writer)

FAILS = []
CHD = os.path.join(REPO, "Castlevania - Symphony of the Night (USA).chd")
GAME = os.path.join(REPO, "recomps", "wrexxial", "game")
EXE = os.path.join(GAME, "harmonyrecomp.exe")
BUILT = os.path.join(TOOLS, "dana_mods", "familiars.hodmod")
GLYPHS_BUILT = os.path.join(TOOLS, "dana_mods", "glyphs.hodmod")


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


def wait_job(jobs, mod_id):
    t0 = time.time()
    while (jobs.view(mod_id) or {}).get("state") == "running" and time.time() - t0 < 30:
        time.sleep(0.05)
    return jobs.view(mod_id)


# ---------------------------------------------------------------- a synthetic disc, game and converters
DISC = {"SLUS_000.67": b"PS-X EXE" + bytes(range(256)) * 4, "DRA.BIN": os.urandom(3000),
        "BIN/F_GAME.BIN": os.urandom(4000)}
DISC.update({"SERVANT/%s_%03d.BIN" % (k, n): os.urandom(500 + n) for n in range(5) for k in ("TT", "FT")})
DISC.update({"SERVANT/SD_%s.%s" % (b, x): os.urandom(300) for b in ("FAIRY", "DEVIL", "SWORD") for x in ("VH", "VB")})
ARU = b"P_ARU_00-of-the-game" * 10
CALLS = []


def fake_run(kind, p, disc, read):
    """Stand-in converters: outputs from the disc and one game file (as the real ones read them, rel under data/)."""
    CALLS.append(kind)
    if kind == "sotn-familiar-art":
        g = read("opd/player/aru/P_ARU_00.OPD")
        tt = disc.read_file("SERVANT/TT_001.BIN")
        return {"P_ARU_00.OPD": g + tt[:16], "C_ARFM.COL": tt[16:48], "T_ARFM01.CSR": tt[48:96],
                "T_ARFM02.CSR": disc.read_file("BIN/F_GAME.BIN")[:64],
                "familiars.dat": b"HODFMD1\0" + g[:8] + disc.read_file("SERVANT/TT_002.BIN")[:32]}
    if kind == "sotn-familiar-bank":
        return {"SE_FAMILIAR.xsb": disc.read_file("SERVANT/SD_FAIRY.VH")[:40], "SE_FAMILIAR.xwb": disc.read_file("DRA.BIN")}
    raise AssertionError(kind)


def resources_block():
    return {"sources": [{"id": "sotn", "label": "SotN (USA)", "kind": "ps1-disc",
                         "accept": [{"id": "usa", "label": "USA", "volume_id": "SLUS_00067",
                                     "files": {"SLUS_000.67": sha(DISC["SLUS_000.67"])}}]}],
            "files": [{"name": "raw/sotn/" + n, "from": "sotn", "get": {"path": n}, "sha256": sha(b)}
                      for n, b in DISC.items()]}


def art(name):
    return {"kind": "sotn-familiar-art", "params": {}, "output": name}


def bank(name):
    return {"kind": "sotn-familiar-bank", "params": {}, "output": name}


def outputs_expected(game_aru=ARU):
    tt = DISC["SERVANT/TT_001.BIN"]
    return {"P_ARU_00.OPD": game_aru + tt[:16], "C_ARFM.COL": tt[16:48], "T_ARFM01.CSR": tt[48:96],
            "T_ARFM02.CSR": DISC["BIN/F_GAME.BIN"][:64],
            "familiars.dat": b"HODFMD1\0" + game_aru[:8] + DISC["SERVANT/TT_002.BIN"][:32],
            "SE_FAMILIAR.xsb": DISC["SERVANT/SD_FAIRY.VH"][:40], "SE_FAMILIAR.xwb": DISC["DRA.BIN"]}


def overlays(exp=None):
    exp = exp or outputs_expected()
    aru = "data/opd/player/aru/"
    return [{"id": "aru", "target": aru + "p_aru_00.opd", "build": art("P_ARU_00.OPD"), "expect_sha256": sha(ARU),
             "sha256": sha(exp["P_ARU_00.OPD"])},
            {"id": "col", "target": aru + "c_arfm.col", "build": art("C_ARFM.COL"), "new": True,
             "sha256": sha(exp["C_ARFM.COL"])},
            {"id": "p1", "target": aru + "t_arfm01.csr", "build": art("T_ARFM01.CSR"), "new": True,
             "sha256": sha(exp["T_ARFM01.CSR"])},
            {"id": "p2", "target": aru + "t_arfm02.csr", "build": art("T_ARFM02.CSR"), "new": True,
             "sha256": sha(exp["T_ARFM02.CSR"])},
            {"id": "xsb", "target": "data/sound/se_familiar.xsb", "new": True, "sha256": sha(exp["SE_FAMILIAR.xsb"]),
             "build": bank("SE_FAMILIAR.xsb")},
            {"id": "xwb", "target": "data/sound/se_familiar.xwb", "new": True, "sha256": sha(exp["SE_FAMILIAR.xwb"]),
             "build": bank("SE_FAMILIAR.xwb")}]


ITEMS = {"ghost_item": 0x6E3, "bat_item": 0x6E2, "faerie_item": 0x6E4, "demon_item": 0x6E5, "sword_item": 0x6E6}


def feature(exp=None, **kw):
    exp = exp or outputs_expected()
    return dict({"id": "familiars", "families": ["wrexxial"], "settings": dict(ITEMS),
                 "data": [{"file": "familiars.dat", "build": art("familiars.dat"), "sha256": sha(exp["familiars.dat"])}]},
                **kw)


def manifest(ovs=None, feats=None, **kw):
    return dict({"format": "hodmod", "format_version": 1, "id": "familiars-test", "uuid": "11111111-1111-4111-8111-111111111111", "version": 1, "title": "t",
                 "needs": ["file-overlay", "resources", "sotn-convert", "familiars"], "resources": resources_block(),
                 "overlays": overlays() if ovs is None else ovs, "features": [feature()] if feats is None else feats},
                **kw)


def patch(**kw):
    return hodmod.Patch(hodmod.build_patch(manifest(**kw), {}))


def game(tmp):
    gd = os.path.join(tmp, "assets")
    for d in ("opd/player/aru", "sound"):
        os.makedirs(os.path.join(gd, "data", *d.split("/")))
    open(os.path.join(gd, "data", "opd", "player", "aru", "P_ARU_00.OPD"), "wb").write(ARU)
    return gd


def taken(tmp, block):
    iso = os.path.join(tmp, "sotn.iso")
    open(iso, "wb").write(b"".join(test_resources.iso_volume(DISC)))
    r = resources.Resources(os.path.join(tmp, "loader", "hodmods"), "familiars-test", block)
    return r, r.extract("sotn", iso), iso


def run(p, gd, rd, stack=None, feature_ids=("familiars",)):
    notes, names, fdata = [], {}, {}
    out, _ = hodmod._overlays(p, p.option_values(None), gd, stack or hodmod.Stack(gd), None, notes, rd, {}, names,
                              fdata, feature_ids)
    return out, notes, names, fdata


def enemy_table(rows):
    """An ENEM table: rows [(name, item A, item B, rate A, rate B)]."""
    out = bytearray(b"ENEM" + struct.pack(">II", 1, len(rows)))
    for name, ia, ib, ra, rb in rows:
        r = bytearray(96)
        struct.pack_into(">II", r, 0x1C, ia, ib)
        struct.pack_into(">HH", r, 0x46, ra, rb)
        r[0x50:0x50 + len(name)] = name.encode()
        out += r
    return bytes(out)


def synthetic(tmp):
    # 1. the two kinds' rules
    for kind in ("sotn-familiar-art", "sotn-familiar-bank"):
        check(resrecipes.parse(kind, {}) == {}, "%s takes no params" % kind)
    raises(lambda: resrecipes.parse("sotn-familiar-bank", {"x": 1}), "sotn-familiar-bank refuses params", "no params",
           resrecipes.RecipeError)
    for bad in ({"x": 1}, {"behaviour": 1}, {"behaviour": False}, {"behaviour": True, "x": 1}):
        raises(lambda: resrecipes.parse("sotn-familiar-art", bad), "sotn-familiar-art refuses %s" % bad,
               "params are {}", resrecipes.RecipeError)
    bp = resrecipes.parse("sotn-familiar-art", {"behaviour": True})
    check(bp == {"behaviour": True} and resrecipes.output("sotn-familiar-art", bp, "art.json") == ("data", "art.json")
          and resrecipes.output("sotn-familiar-art", bp, "P_ARU_00.OPD")[0] == "file",
          "sotn-familiar-art {behaviour: true}: art.json is a behaviour data file, the sprites are game files as before")
    raises(lambda: resrecipes.output("sotn-familiar-art", bp, "familiars.dat"), "the behaviour run makes no familiars.dat",
           "does not make", resrecipes.RecipeError)
    raises(lambda: resrecipes.output("sotn-familiar-art", {}, "art.json"), "the feature run makes no art.json",
           "does not make", resrecipes.RecipeError)
    import make_hodmods   # (the Lua build's block: its art is the recipe output, nothing made from a disc is carried)
    art_bytes = b'{"ghost_first":1}\n'
    block, bfiles = make_hodmods.familiars_behaviour(art_bytes)
    check(block["data"]["art"] == {"build": {"kind": "sotn-familiar-art", "params": {"behaviour": True},
                                             "output": "art.json"}, "sha256": sha(art_bytes)} and
          sorted(bfiles) == ["files/behaviour/familiars/main.lua", "files/behaviour/familiars/settings.json"],
          "the Lua Familiars' block names art.json by recipe and carries only main.lua and settings.json")
    check(resrecipes.output("sotn-familiar-art", {}, "P_ARU_00.OPD") == ("file", "data/opd/player/aru/P_ARU_00.OPD", False)
          and resrecipes.output("sotn-familiar-art", {}, "C_ARFM.COL") == ("file", "data/opd/player/aru/C_ARFM.COL", True)
          and resrecipes.output("sotn-familiar-art", {}, "T_ARFM06.CSR")[2] is True
          and resrecipes.output("sotn-familiar-art", {}, "familiars.dat") == ("feature", "familiars")
          and resrecipes.output("sotn-familiar-bank", {}, "SE_FAMILIAR.xwb") == ("file", "data/sound/SE_FAMILIAR.xwb", True),
          "each output's place is the kind's (game file or feature data, new or changed)")
    for kind, name in (("sotn-familiar-art", "T_ARFM07.CSR"), ("sotn-familiar-art", "P_ARU_01.OPD"),
                       ("sotn-familiar-art", "C_X2BASE.COL"), ("sotn-familiar-art", "shield-rod.dat"),
                       ("sotn-familiar-bank", "SE_SHIELDROD.xsb"), ("sotn-shield-spells", "familiars.dat")):
        raises(lambda: resrecipes.output(kind, {}, name), "%s never makes %s" % (kind, name), "does not make",
               resrecipes.RecipeError)
    check(set(resrecipes.KINDS["sotn-familiar-art"]["disc"]) == {"BIN/F_GAME.BIN"} | {
        "SERVANT/%s_%03d.BIN" % (k, n) for n in range(5) for k in ("TT", "FT")} and
          set(resrecipes.KINDS["sotn-familiar-bank"]["disc"]) == {"SLUS_000.67", "DRA.BIN"} | {
              "SERVANT/SD_%s.%s" % (b, x) for b in ("FAIRY", "DEVIL", "SWORD") for x in ("VH", "VB")},
          "each kind names the disc files its converter reads")
    check("sotn_familiars.py" in resrecipes.CODE_FILES, "the familiars converter's code is part of the cache key")

    # 2. the manifest's rules
    p = patch()
    o = {x["id"]: x for x in p.m["overlays"]}
    f = p.m["features"][0]
    check(not o["aru"]["new"] and o["col"]["new"] and f["data"][0]["file"] == "familiars.dat" and f["settings"] == ITEMS,
          "a familiars mod reads")
    raises(lambda: patch(feats=[{"id": "familiars", "families": ["wrexxial"], "settings": ITEMS}]),
           "familiars without its data is refused", "data names the files it reads")
    for k in ITEMS:
        raises(lambda: patch(feats=[feature(settings={x: v for x, v in ITEMS.items() if x != k})]),
               "%s is required" % k, k)
    raises(lambda: patch(feats=[feature(settings=dict(ITEMS, max_copies=100))]), "max_copies to 99", "max_copies")
    raises(lambda: patch(feats=[feature(settings=dict(ITEMS, ghost_min_delay=4.5))]), "ghost_min_delay whole",
           "whole number")
    raises(lambda: patch(feats=[feature(settings=dict(ITEMS, colour=1))]), "an unknown setting", "unknown setting")
    check(hodmod.HUB_SETTINGS["familiars"] == {k: (lo, hi, whole, req) for k, _d, lo, hi, whole, req, _w in
                                                sotn_familiars.SETTINGS},
          "the familiars settings' ranges are familiars.h's (as sotn_familiars.SETTINGS lists them)")
    check(hodmod.FEATURES["familiars"] == hodmod.HUB_VAR and hodmod.FEATURE_DATA["familiars"] == ("familiars.dat",) and
          "familiars" in hodmods.Mods.CODE, "familiars is a hub feature with its data file, for built-in mods only")
    raises(lambda: patch(feats=[feature(data=[{"file": "familiars.dat", "build": art("C_ARFM.COL"), "sha256": "0" * 64}])]),
           "feature data comes from its own output", "not this feature's")
    raises(lambda: patch(ovs=[dict(overlays()[0], target="data/opd/player/aru/p_aru_01.opd")]),
           "an output goes only where its kind puts it", "made for data/opd/player/aru/p_aru_00.opd only")
    raises(lambda: patch(ovs=[dict(overlays()[1], new=False, expect_sha256="0" * 64)]), "a new output needs new: true",
           "new: true")
    blk = resources_block()
    blk["files"] = [x for x in blk["files"] if x["get"]["path"] != "SERVANT/SD_SWORD.VB"]
    raises(lambda: patch(resources=blk), "the resources block takes every disc file the bank reads", "SERVANT/SD_SWORD.VB")
    # (review fix: a resource build without params, as the table-edit kinds, is refused)
    nop = dict(overlays()[0], build={"kind": "sotn-familiar-art", "output": "P_ARU_00.OPD"})
    raises(lambda: patch(ovs=[nop]), "a resource build without params is refused", "{kind, params, output}")
    raises(lambda: patch(feats=[feature(data=[{"file": "familiars.dat", "build": {"kind": "sotn-familiar-art",
                                                                                   "output": "familiars.dat"},
                                               "sha256": "0" * 64}])]),
           "feature data built without params is refused", "{kind, params, output}")

    # 3. enemy-drops
    t = enemy_table([("armc02", 0, 0, 50, 20), ("sf_bor", 0xFFFFFFFF, 0, 50, 20), ("imp", 0x30005, 0, 50, 20),
                     ("full", 0x30001, 0x30002, 5, 5), ("armc02", 0, 0, 1, 1)])
    ep = recipes.parse("enemy-drops", {"drops": [["armc02", 0x6006F, 10], ["sf_bor", "0x60070", 10], ["imp", 0x60072, 25]]})
    out = recipes.run("enemy-drops", ep, None, t)
    rows = [struct.unpack_from(">IIHH", out, 12 + 96 * k + 0x1C)[:2] + struct.unpack_from(">HH", out, 12 + 96 * k + 0x46)
            for k in range(5)]
    check(rows[0] == (0x6006F, 0, 10, 20) and rows[4] == (0x6006F, 0, 10, 1) and rows[1] == (0x60070, 0, 10, 20) and
          rows[2] == (0x30005, 0x60072, 50, 25) and len(out) == len(t) and out[:12] == t[:12],
          "enemy-drops: first free slot (0 or 0xFFFFFFFF), every row of that enemy, the rest as it was")
    check(recipes.run("enemy-drops", ep, None, out) == out, "enemy-drops on its own result: the same file (rates only)")
    raises(lambda: recipes.run("enemy-drops", recipes.parse("enemy-drops", {"drops": [["full", 0x6006F, 10]]}), None, t),
           "an enemy with two other drops is refused", "already drops two", recipes.RecipeError)
    raises(lambda: recipes.run("enemy-drops", recipes.parse("enemy-drops", {"drops": [["nobody", 0x6006F, 10]]}), None, t),
           "an enemy not in the table is refused", "no nobody", recipes.RecipeError)
    raises(lambda: recipes.run("enemy-drops", ep, None, t + b"\0"), "a table of another size is refused", "96-byte",
           recipes.RecipeError)
    raises(lambda: recipes.run("enemy-drops", ep, None, b"WEPN" + t[4:]), "not an ENEM table", "ENEM", recipes.RecipeError)
    for bad, part in (({"drops": []}, "1 to 16"), ({"drops": [["a b", 1, 1]]}, "resource name"),
                      ({"drops": [["imp", 1, 1001]]}, "rate"), ({"drops": [["imp", 0, 5]]}, "item"),
                      ({"drops": [["imp", 1, 5], ["imp", 1, 6]]}, "once"), ({"drops": [["imp", 1, 5]], "x": 1}, "1 to 16")):
        raises(lambda: recipes.parse("enemy-drops", bad), "enemy-drops params %s refused" % json.dumps(bad), part,
               recipes.RecipeError)
    em = {"format": "hodmod", "format_version": 1, "id": "e", "uuid": "22222222-2222-4222-8222-222222222222", "needs": ["file-overlay", "table-edit"],
          "overlays": [{"id": "e", "target": "data/enemy/EnemyParam.dat", "expect_sha256": "0" * 64, "sha256": "1" * 64,
                        "build": {"kind": "enemy-drops", "params": {"drops": [["imp", 1, 5]]}}}]}
    check(hodmod.Patch(hodmod.build_patch(em)).m["overlays"][0]["target"] == "data/enemy/enemyparam.dat",
          "an enemy-drops overlay reads (base table)")
    em["overlays"][0]["target"] = "dlc:04/data/enemy/EnemyParam04.dat"
    check(bool(hodmod.Patch(hodmod.build_patch(em))), "an enemy-drops overlay on an official DLC's table reads")
    em["overlays"][0]["target"] = "dlc:04/data/enemy/EnemyParam07.dat"
    raises(lambda: hodmod.build_patch(em), "another package's table name is refused", "enemyparam")
    em["overlays"][0]["target"] = "data/player/soulset.dat"
    raises(lambda: hodmod.build_patch(em), "enemy-drops makes enemy tables only", "enemyparam")

    # 4. making the files: one run per kind, cached; the outputs and the feature data
    resrecipes.run = fake_run
    gd = game(tmp)
    r, st, iso = taken(tmp, resources_block())
    check(st["ready"], "the synthetic disc's 19 files are taken")
    rd = r.reader()
    del CALLS[:]
    out, notes, names, fdata = run(p, gd, rd)
    exp = outputs_expected()
    check(CALLS == ["sotn-familiar-art", "sotn-familiar-bank"], "one run per kind for 4 + 1 + 2 outputs (%s)" % CALLS)
    check(not notes and out["data/opd/player/aru/p_aru_00.opd"] == exp["P_ARU_00.OPD"] and len(out) == 6 and
          out["data/sound/se_familiar.xwb"] == DISC["DRA.BIN"], "every overlay's file as tested")
    check(names == {"data/opd/player/aru/c_arfm.col": "data/opd/player/aru/C_ARFM.COL",
                    "data/opd/player/aru/t_arfm01.csr": "data/opd/player/aru/T_ARFM01.CSR",
                    "data/opd/player/aru/t_arfm02.csr": "data/opd/player/aru/T_ARFM02.CSR",
                    "data/sound/se_familiar.xsb": "data/sound/SE_FAMILIAR.xsb",
                    "data/sound/se_familiar.xwb": "data/sound/SE_FAMILIAR.xwb"}, "new files keep the game's spelling")
    check(fdata == {"familiars": {"familiars.dat": exp["familiars.dat"]}},
          "familiars.dat comes from the same run as the sprite")
    del CALLS[:]
    resrecipes._MEM.clear()
    run(p, gd, rd)
    check(CALLS == [] and len(os.listdir(rd.out_dir)) == 2, "after a restart the runs come from out/")
    p2 = patch(ovs=[x for x in overlays() if x["id"] != "p2"])
    raises(lambda: run(p2, gd, rd), "an output the mod doesn't serve stops it", "T_ARFM02.CSR")

    # 5. review fixes in resrecipes' cache: a transient read error keeps the entry, real damage drops it; forget()
    # leaves another check's .tmp- folder alone
    disc = rd.dump("sotn")
    base = resrecipes._base_key("sotn-familiar-art", {}, disc)
    entries = lambda: sorted(d for d in os.listdir(rd.out_dir) if d.startswith(base[:16] + "-"))   # noqa: E731
    before = entries()
    real_open = open

    def held(match):
        def fake_open(path, *a, **k):
            if os.path.basename(path) == match:
                raise PermissionError("held by another program")
            return real_open(path, *a, **k)
        return fake_open
    for match in ("index.json", "P_ARU_00.OPD"):
        resrecipes.open = held(match)
        try:
            hit = resrecipes._from_disk(rd.out_dir, base, hodmod.Stack(gd).get)
        finally:
            del resrecipes.open
        check(before and hit is None and entries() == before,
              "a transient OSError reading %s does not delete the cached run" % match)
    check(resrecipes._from_disk(rd.out_dir, base, hodmod.Stack(gd).get) is not None, "and the entry is used after")
    os.remove(os.path.join(rd.out_dir, before[0], "files", "C_ARFM.COL"))
    check(resrecipes._from_disk(rd.out_dir, base, hodmod.Stack(gd).get) is None and entries() == [],
          "an output file gone is real damage: the entry goes")
    cd = os.path.join(tmp, "cache_forget")
    os.makedirs(os.path.join(cd, "abcdef0123456789-0011223344556677.tmp-a1b2c3", "files"))
    os.makedirs(os.path.join(cd, "abcdef0123456789-8899aabbccddeeff", "files"))
    json.dump({"source": "sotn"}, open(os.path.join(cd, "abcdef0123456789-8899aabbccddeeff", "index.json"), "w"))
    n = resrecipes.forget(cd, "sotn")
    check(n == 1 and os.listdir(cd) == ["abcdef0123456789-0011223344556677.tmp-a1b2c3"],
          "forget() drops the source's entries and leaves another check's .tmp- folder (%d, %s)" % (n, os.listdir(cd)))

    # 6. review fix: an error while the extraction job makes the files is kept in the job's note
    jobs = resources.Jobs()
    jobs.start(r, "sotn", iso, then=lambda: 1 / 0, then_what="Making the mod's files")
    j = wait_job(jobs, r.mod_id)
    check(j["state"] == "done" and j["note"] and "ZeroDivisionError" in j["note"] and "Making the mod's files" in j["note"],
          "an error in then leaves the extraction done and is noted (%s)" % j["note"])
    jobs.start(r, "sotn", iso, then=lambda: run(p, gd, r.reader()))
    j = wait_job(jobs, r.mod_id)
    check(j["state"] == "done" and j["note"] is None, "a then that works leaves no note")

    # 7. the start: the feature's folder; the hub knows familiars from a proxy that has it
    mods = hodmods.Mods(os.path.join(tmp, "mods"), os.path.join(tmp, "loader"), lambda n, d: d, lambda n, v: None,
                        lambda cfg: gd)
    settings = {k: v for k, v, *_ in sotn_familiars.SETTINGS}
    act = [{"title": "Familiars", "patch": hodmod.Patch(hodmod.build_patch(manifest(feats=[feature(settings=settings)]))),
            "check": {"plan": {"features": ["familiars"], "feature_data": fdata}}}]
    folder = mods.write_feature_data(mods.hub_settings(act, {"familiars"}), mods.hub_data(act, {"familiars"}))
    fr = os.path.join(folder, "familiars")
    txt = open(os.path.join(fr, "familiars.txt"), encoding="utf-8").read()
    got, log = sotn_familiars.parse_settings(txt)
    check(sorted(os.listdir(fr)) == ["familiars.dat", "familiars.txt"] and
          open(os.path.join(fr, "familiars.dat"), "rb").read() == exp["familiars.dat"] and not log and
          all(abs(got[k] - v) < 1e-9 for k, v in settings.items()),
          "the feature folder: familiars.txt reads back through the proxy's reader as Dana's values, and familiars.dat")
    fake = os.path.join(tmp, "dxgi.dll")
    open(fake, "wb").write(b"MZ..HOD_FEATURES\0..familiars\0..")
    was = enemyproxy.PROXY
    enemyproxy.PROXY = fake
    try:
        hodmods.Mods._hub_key = None
        check(hodmods.Mods.hub_ready("familiars"), "a proxy with \"familiars\\0\" runs the feature")
        open(fake, "wb").write(b"MZ..HOD_FEATURES\0..shield-rod\0..familiarss")
        os.utime(fake, (time.time() + 9, time.time() + 9))
        check(not hodmods.Mods.hub_ready("familiars"), "one without it does not")
    finally:
        enemyproxy.PROXY = was
        hodmods.Mods._hub_key = None
    check(any(c.startswith("familiars (run by the HoD proxy next to the game") for c in hodmods.Mods.describe(p)),
          "the change list names the feature (the retired fixture feature has no text of its own any more)")


# ---------------------------------------------------------------- every mod's version is known, on or off
def known_versions(tmp):
    """hodmods.py: every installed mod's changed outputs, on or off, (and every version the tools' own mods ever made,
    hodlib/known_outputs.py) count as known versions of a game file: the loader never writes one into the game, so a
    game file that is one is a mod's version an older loader left. It is named (the banner), never taken for the game's
    own, and the mod refuses to build on it."""
    gd = os.path.join(tmp, "assets")
    os.makedirs(os.path.join(gd, "data", "player"))
    stock = b"\0" * 0x30
    changed = b"\0" * 0x2C + b"\x6f\xff" + b"\0\0"
    open(os.path.join(gd, "data", "player", "x.def"), "wb").write(changed)   # (the mod's file, left in the game)
    builtin = os.path.join(tmp, "mods")
    os.makedirs(builtin)
    m = {"format": "hodmod", "format_version": 1, "id": "defmod", "uuid": "33333333-3333-4333-8333-333333333333", "title": "Def mod", "needs": ["file-overlay", "table-edit"],
         "overlays": [{"id": "d", "target": "data/player/x.def", "expect_sha256": sha(stock), "sha256": sha(changed),
                       "build": {"kind": "def-field", "params": {"record": 0, "size": 0x30, "offset": 0x2C, "type": "u16",
                                                                 "expect": 0, "value": 0x6FFF}}}]}
    open(os.path.join(builtin, "defmod.hodmod"), "wb").write(hodmod.build_patch(m))
    store = {}
    mods = hodmods.Mods(builtin, os.path.join(tmp, "loader"), lambda n, d: store.get(n, d),
                        lambda n, v: store.__setitem__(n, v), lambda cfg: gd)
    cfg = {"exe": None}
    files = mods.game_files(cfg)
    check(sha(changed) in files.known.get("data/player/x.def", ()) and files.state("data/player/x.def") == "lost",
          "a mod that is off still names its version, so the file is not taken for the game's own")
    check(all(set(v) <= files.known.get(t, set()) for t, v in known_outputs.KNOWN.items()),
          "every version the tools' own mods ever made is known too")
    notes = mods.restore_files(cfg)
    check(len(notes) == 1 and "still a game mod's version" in notes[0] and sha(stock) in notes[0] and
          mods.file_notes == notes, "restore names it, with the game's own SHA-256, for the banner (%s)" % notes)
    check(open(os.path.join(gd, "data", "player", "x.def"), "rb").read() == changed, "and changes nothing")
    raises(lambda: hodmod.Stack(gd, files).get("data/player/x.def"), "turned on, the mod refuses to build on it",
           "restore that file")


# ---------------------------------------------------------------- the cards' text: the loader's (item slots)
def glyph_text_order():
    """make_hodmods: since version 6 the cards are items (hodlib/itemslots.py): their rows and text are the Mod
    Loader's step (shared with the Glyphs mod's in one host, in one run: test_itemslots.py), so the mod appends no
    text and reserves none of the Glyphs mod's strings."""
    sys.path.insert(0, TOOLS)
    import make_hodmods as mk
    check(not hasattr(mk, "familiar_glyph_strings"), "no strings of the Glyphs mod reserved any more")
    if os.path.isfile(BUILT):
        g = hodmod.Patch(BUILT)
        check(not [o for o in g.m["overlays"] if o["build"]["kind"] in ("text-add", "table-row")] and
              [it["id"] for it in g.m["item_slots"]] == [k for k, _r, _t in mk.FAMILIARS] and
              all(it["text"][lang] == list(t[lang]) for it, (_k, _r, t) in zip(g.m["item_slots"], mk.FAMILIARS)
                  for lang in mk.FAM_LANGS),
              "familiars.hodmod: no table or text of its own; the five cards and their text in item_slots")
    from hodlib import font_glyphs
    arrows = {chr(c) for c in font_glyphs.SETS["arrows"]}
    latin = [t[lang][1] for _k, _r, t in mk.FAMILIARS for lang in ("de", "en", "es", "fr", "it")]
    check(all(ch < "\u2000" or ch in arrows for s in latin for ch in s) and all("↓↘→↗↑↓+X/Y" in s for s in latin[-5:]),
          "the Latin card texts use only the arrows the font-glyphs overlay adds (the Sword Card: Dana's command)")


# ---------------------------------------------------------------- the player's own disc and the dev game
def disc_tests(tmp):
    if not (os.path.isfile(CHD) and os.path.isfile(EXE) and os.path.isfile(BUILT)):
        print("(no SotN USA CHD, dev Wrexxial game or built familiars.hodmod here: the disc checks were skipped)")
        return
    import importlib
    importlib.reload(resrecipes)   # (the real converters again)
    hodmod.resrecipes = resrecipes
    g = hodmod.Patch(BUILT)
    beh_block = g.m["behaviour"]
    tested = {x["id"]: x["tested_index"] for x in g.m["item_slots"]}
    check(g.id == "familiars" and set(g.m["needs"]) == {"file-overlay", "table-edit", "resources", "sotn-convert",
                                                        "sprite-edit", "item-slots", "behaviour"} and
          [f["id"] for f in g.m["features"]] == ["behaviour", "kinds"] and
          tested == {"bat": 111, "ghost": 112, "faerie": 113, "demon": 114, "sword": 115} and
          [s["id"] for s in beh_block["scripts"]] == ["familiars"] and g.m["backup"] == ["saves"] and g.m["warning"] and
          len(g.m["overlays"]) == 16, "familiars.hodmod (version 8, behaviour form): needs, the cards' tested souls "
                                      "(0x6E2-0x6E6), the script, save backup, 16 overlays")
    icons = beh_block["kinds"]["menu_icons"]
    check(len(icons) == 1 and icons[0]["characters"] == [2] and icons[0]["frame"] == "card-icon/card_frame" and
          sorted(o["target"] for o in g.m["overlays"] if o["build"]["kind"] == "card-icon-art") ==
          ["data/opd/menu/f_ui_equip1a.csr", "data/opd/menu/p_ui_equip0.opd"],
          "a menu icon for character 2 (Alucard) naming the card-icon-art frames, and Dana's card icon on the equipment "
          "sprite (FAMILIARS_PORT #28-29)")
    check(set(zipfile.ZipFile(BUILT).namelist()) == {"hodmod.json", "files/card/card_slot_icon_source.png",
                                                     "files/behaviour/familiars/main.lua",
                                                     "files/behaviour/familiars/settings.json"} and
          os.path.getsize(BUILT) < 32768, "the .hodmod carries only Dana's card icon drawing, the script and its "
                                         "settings besides its manifest")
    content = os.path.join(GAME, "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
    gd = hodmod._wrexxial_game_data(EXE)
    watch = [os.path.join(gd, "data", d) for d in ("opd/player/aru", "sound", "enemy", "player")]
    before = {w: sorted((n, os.path.getsize(os.path.join(w, n))) for n in os.listdir(w)) for w in watch}
    r = resources.Resources(os.path.join(tmp, "disc_loader", "hodmods"), g.id, g.m["resources"])
    t0 = time.time()
    st = r.extract("sotn", CHD)
    check(st["ready"] and sorted(os.listdir(os.path.join(r.folder, "raw", "sotn"))) == ["BIN", "DRA.BIN", "SERVANT",
                                                                                      "SLUS_000.67"] and
          len(os.listdir(os.path.join(r.folder, "raw", "sotn", "SERVANT"))) == 16,
          "the disc's 19 files are taken from the CHD (%.1f s)" % (time.time() - t0))
    stack = hodmod.Stack(gd, None, content)
    t0 = time.time()
    res = hodmod.check(g, EXE, gd, None, None, None, stack, r.reader())
    first = time.time() - t0
    check(res["status"] == "compatible" and len(res["plan"]["files"]) == 16 and
          res["plan"]["feature_values"].get("card-icon") == {"card_frame": 180, "card_dim_frame": 181},
          "familiars.hodmod on the dev game: %s (%s), %.1f s" % (res["status"], res["reason"], first))
    if not res["plan"]:
        return
    files = res["plan"]["files"]
    art_sha = next(d["sha256"] for d in beh_block["data"] if d["name"] == "art")
    check(all(sha(files[o["target"]]) == o["sha256"] for o in g.m["overlays"]) and
          sha(res["plan"]["behaviour_data"]["data"]["art"]) == art_sha,
          "every file and art.json come out as the mod's sha256s say")
    dat = resrecipes.made("sotn-familiar-art", {}, r.reader().dump("sotn"), stack.get)[0]["familiars.dat"]   # (the old
    # compiled feature's data, made by the same kind without {"behaviour": true}: the golden the checks below keep)
    a = sotn_familiars.parse_data(dat)
    check(a["frames"] == sotn_familiars.TU2_FRAMES and sha(dat) == sotn_familiars.DANA_DAT_SHA256,
          "familiars.dat reads as the proxy reads it, and is Dana's alucard_familiar_art.h (frames %s)" % a["frames"])
    # the cross-check of the run: a familiars.dat that names another frame is refused
    outs = {o["build"]["output"]: files[o["target"]] for o in g.m["overlays"] if o["build"]["kind"] == "sotn-familiar-art"}
    bad = bytearray(dat)
    struct.pack_into("<I", bad, 12, a["frames"]["ghost_first"] + 1)
    raises(lambda: resrecipes._agree_familiars(outs, bytes(bad)), "a familiars.dat naming another frame is refused",
           "disagree about ghost_first", resrecipes.RecipeError)
    try:
        resrecipes._agree_familiars(outs, dat)
        check(True, "the run's own familiars.dat agrees with its P_ARU_00.OPD")
    except resrecipes.RecipeError as e:
        check(False, "the run's own familiars.dat agrees with its P_ARU_00.OPD (%s)" % e)
    # the Lua Familiars' art.json (A7, audit C3): {"behaviour": true} makes the same sprites and, in familiars.dat's place,
    # the frame map as make_hodmods.familiars_behaviour wrote it from that .dat (golden)
    beh, _inputs = resrecipes.made("sotn-familiar-art", {"behaviour": True}, r.reader().dump("sotn"), stack.get)
    old = dict(a["frames"], part_frame=list(a["part_frame"]), anim_start=list(a["anim_start"]),
               steps=[[t, q] for t, q in a["steps"]])   # (make_hodmods.familiars_behaviour's own layout until A7)
    check(sorted(beh) == sorted(list(outs) + ["art.json"]) and all(beh[k] == outs[k] for k in outs) and
          beh["art.json"] == (json.dumps(old, separators=(",", ":")) + "\n").encode(),
          "sotn-familiar-art {behaviour: true}: the same sprites, art.json byte for byte as the carried one was made")
    # the soul records as the loader makes them (their text indexes are its step's), the drops, the chests, the def
    from hodlib import itemslots
    recs = [itemslots.item_row(stack.get, it) for it in g.m["item_slots"]]
    souls = [struct.unpack_from(">IIIHH", r, 0) + struct.unpack_from(">8H", r, 0x2C) for r in recs]
    check([s[:5] for s in souls] == [(0, 0, 2, 3, 0)] * 5 and
          [s[5:] for s in souls] == [(1, 0, 81, 0, 9, 0, 0, rr) for rr in (1, 1, 0, 0, 0)],
          "five soul records as the game reads them: Alucard only, Enchanted type, icon 81, 9 tiers, Dana's rarity")
    ep = files["data/enemy/enemyparam.dat"]
    drops = {ep[12 + 96 * k + 0x50:12 + 96 * k + 0x60].split(b"\0")[0].decode(): struct.unpack_from(">I", ep, 12 + 96 * k + 0x1C)[0]
             for k in range(struct.unpack_from(">I", ep, 8)[0])}
    check((drops["armc02"], drops["sf_bor"], drops["imp"]) == (0x6006F, 0x60070, 0x60072),
          "the Bat, Ghost and Imp drop the Bat, Ghost and Demon Cards")
    d = files["data/player/player_default.def"]
    check(struct.unpack_from(">H", d, d.find(b"Alucard\0") - 0x6C + 0x2C)[0] == 0x6FFF,
          "Alucard's row mask turns on the Enchanted row (0x6FFF)")
    from hodlib import font_glyphs, item_icons
    check(font_glyphs.has(files["data/arc/font.arc"], "arrows"), "font.arc: the Latin fonts have the arrows")
    sub = files["data/gimmick/icon/icon00_sub.dds"]
    check(item_icons.cell_pixels(sub, 81) == item_icons.icon_pixels(item_icons.sotn_card_icon(open(os.path.join(r.folder, "raw", "sotn", "DRA.BIN"), "rb").read())),
          "the item sub sheet: SotN's card icon in cell 81 (the cards' icon)")
    from hodlib import stage
    for target, n, soul in (("dlc:01/data/stage/stage00_04_set_hard.dat", 5, 113),
                            ("dlc:02/data/stage/stage00_03_set_hard.dat", 4, 115)):
        hit = 0
        for gm in stage.SetFile.parse(files[target]).gimmicks:
            if gm.name == "treasureBox" and struct.unpack_from(">I", gm.params, 0)[0] == 5:
                items = [struct.unpack_from(">HHI", gm.params, 16 + k) for k in range(0, len(gm.params) - 16, 8)]
                hit += (6, soul, 30) in items
        check(hit == n, "%s: the card in all %d purple chests" % (target, n))
    # the script's settings are the proof's own (what its game tests ran with), byte for byte
    with open(os.path.join(TOOLS, "hodproxy", "behaviour", "proof", "proof-familiars", "settings.json"), "rb") as sf:
        check(zipfile.ZipFile(BUILT).read("files/behaviour/familiars/settings.json") == sf.read(),
              "the carried settings.json is proof-familiars' own")
    t0 = time.time()
    res2 = hodmod.check(g, EXE, gd, None, None, None, hodmod.Stack(gd, None, content), r.reader())
    check(res2["status"] == "compatible" and time.time() - t0 < first, "a second check reuses the runs (%.2f s)" % (
        time.time() - t0))
    resrecipes._MEM.clear()
    t0 = time.time()
    hodmod.check(g, EXE, gd, None, None, None, hodmod.Stack(gd, None, content), r.reader())
    check(time.time() - t0 < first + 1 and len(os.listdir(r.reader().out_dir)) == 4,
          "after a restart: from out/ (%.2f s, 4 runs kept: art, bank, card icon art, item icon)" % (time.time() - t0))
    res3 = hodmod.check(g, EXE, gd, None, None, None, hodmod.Stack(gd, None, content), None)
    check(res3["status"] == "needs-files" and res3["plan"] is None, "without the disc's files: needs-files")
    check({w: sorted((n, os.path.getsize(os.path.join(w, n))) for n in os.listdir(w)) for w in watch} == before,
          "the game's folders are unchanged")


def main():
    tmp = tempfile.mkdtemp(prefix="familiars_mod_")
    real_run = resrecipes.run
    try:
        synthetic(os.path.join(tmp, "s"))
        resrecipes.run = real_run
        known_versions(os.path.join(tmp, "k"))
        glyph_text_order()
        disc_tests(os.path.join(tmp, "d"))
    finally:
        resrecipes.run = real_run
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
