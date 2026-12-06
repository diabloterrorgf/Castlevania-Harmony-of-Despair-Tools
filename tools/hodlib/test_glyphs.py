"""The Glyphs mod's new file paths in the Mod Loader, outside the game: an overlay that makes a NEW file inside an
official DLC package ("new": true, a table-row recipe at dlc:NN/data/item/<set>_dlcNN.dat), text appended to a DLC text
bank (text-add), the manifest rules around them, how the loader makes them on what the mods above left, the redirect
table's content: rows, and the built glyphs.hodmod against the dev Wrexxial game when it is here (read only). Nothing is
installed and the game is never started.
  .venv/Scripts/python.exe -I tools/hodlib/test_glyphs.py"""
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, ooe_glyphs, recipes, resources, resrecipes, stage, txrc  # noqa: E402
from hodlib import hubfixture  # noqa: E402  (the retired compiled hub features, for the generic hub checks)
hubfixture.install()
from modloader import hodmods  # noqa: E402
sys.path.insert(0, HERE)
import test_resources  # noqa: E402  (its tiny NDS ROM writer)

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except hodmod.PatchError as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# a synthetic Luminatio table (package 07), Chapter 7 text and a set file (package 01)
LUM = b"GLYP" + struct.pack(">III", 1, 1, 7) + struct.pack(">IIIIH", 0, 0, 0, 0, 0x40) + bytes(62 - 18) + b"\0\0\0\0"
TEXT01 = txrc.write([[[] for _ in range(9)] + [["Ashtarte"], ["A woman."]] + [[] for _ in range(6)]])


def set_file():
    sf = stage.SetFile()
    sf.players = [(10, 20)]
    sf.gimmicks = [stage.Gimmick(1, 2, "treasureBox", struct.pack(">IIII", 4, 0, 7, 0x6B) + struct.pack(">HHI", 6, 0, 100))]
    return sf.serialize()


TABLE = {"from": "dlc:07/data/item/glyphset_dlc07.dat", "from_sha256": sha(LUM), "magic": "GLYP", "version": 1, "size": 62,
         "first": 8, "rows": [{"row": 0, "check": [[0x10, "u16", 0x40]], "set": [[0x28, "u16", 40]]},
                              {"row": 0, "set": [[0x04, "u32", 1], [0x08, "u32", 1], [0x28, "u16", 80]]}]}
TEXT = {"strings": [[13, 0, "Refectio"], [14, 0, "Heals."], [13, 1, "Arma Custos"], [14, 1, "STR up."]]}
CHEST = {"style": 4, "expect_chests": 1, "add": [[9, 8, 1000], [9, 9, 500]]}


def overlays(table_sha="0" * 64, text_sha=("0" * 64, "1" * 64), chest_sha=("0" * 64, "1" * 64)):
    return [{"id": "glyph-table", "target": "dlc:01/data/item/glyphset_dlc01.dat", "new": True, "sha256": table_sha,
             "build": {"kind": "table-row", "params": TABLE}},
            {"id": "text-en", "target": "dlc:01/data/text/textres01_en.txrc", "expect_sha256": text_sha[0],
             "sha256": text_sha[1], "build": {"kind": "text-add", "params": TEXT}},
            {"id": "chests", "target": "dlc:01/data/stage/stage00_04_set.dat", "expect_sha256": chest_sha[0],
             "sha256": chest_sha[1], "build": {"kind": "chest-items", "params": CHEST}}]


def manifest(ovs, **kw):
    return dict({"format": "hodmod", "format_version": 1, "id": "glyph-files", "uuid": "11111111-1111-4111-8111-111111111111", "version": 1, "title": "t",
                 "needs": ["file-overlay", "table-edit"], "overlays": ovs}, **kw)


def patch(ovs, **kw):
    return hodmod.Patch(hodmod.build_patch(manifest(ovs, **kw), {}))


def tree(tmp, item_folder=True, table01=False):
    """A game data folder and a content folder with official packages 01 and 07 (folder names as on a player's PC)."""
    gd = os.path.join(tmp, "assets")
    os.makedirs(os.path.join(gd, "data", "stage"))
    root = os.path.join(tmp, "content")
    for n, folder, files in ((1, "36DA9EF2CH7", {"data/text/textres01_en.txrc": TEXT01, "data/stage/stage00_04_set.dat": set_file()}),
                             (7, "E939382FFUMA", {"data/item/glyphset_dlc07.dat": LUM})):
        os.makedirs(os.path.join(root, folder, "000info"))
        open(os.path.join(root, folder, "000info", "package%02d.dat" % n), "wb").write(b"PackageInfo\r\n")
        for rel, b in files.items():
            p = os.path.join(root, folder, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(b)
    if item_folder:
        os.makedirs(os.path.join(root, "36DA9EF2CH7", "data", "item"))
    if table01:
        open(os.path.join(root, "36DA9EF2CH7", "data", "item", "glyphset_dlc01.dat"), "wb").write(LUM)
    return gd, root


def run(p, gd, root, stack=None):
    notes = []
    out, _ = hodmod._overlays(p, p.option_values(None), gd, stack or hodmod.Stack(gd, None, root), None, notes)
    return out, notes


# ---------------------------------------------------------------- the glyph art: an OPTIONAL Order of Ecclesia source
OOE_FILES = {"so/p_rbc05.dat": b"sprite05" * 20, "sc2/f_rbc05.dat": b"tex05" * 40, "so/p_rbc09.dat": b"sprite09" * 20,
             "sc2/f_rbc09.dat": b"tex09" * 40}
PAL = {"refectio": b"P" * 68, "arma-custos": b"Q" * 68}


def ooe_rom_bytes(game_code="YR9E"):
    rom = bytearray(test_resources.nds_rom(OOE_FILES, game_code))
    end = max(o + n for o, n in ooe_glyphs.PALETTE_BLOCKS.values())
    rom += bytes(end - len(rom))
    for g, (o, n) in ooe_glyphs.PALETTE_BLOCKS.items():
        rom[o:o + n] = PAL[g]
    return bytes(rom)


def ooe_block(required=False, ranges=True):
    files = [{"name": "raw/ooe/" + p, "from": "ooe", "get": {"path": p}, "sha256": sha(b)} for p, b in OOE_FILES.items()]
    if ranges:
        files += [{"name": "raw/ooe/palette_%X.bin" % o, "from": "ooe", "get": {"offset": "0x%X" % o, "size": n},
                   "sha256": sha(PAL[g])} for g, (o, n) in ooe_glyphs.PALETTE_BLOCKS.items()]
    return {"sources": [{"id": "ooe", "label": "OoE (USA)", "kind": "nds-rom", "required": required,
                         "accept": [{"id": "usa", "label": "USA", "game_code": "YR9E",
                                     "files": {"so/p_rbc05.dat": sha(OOE_FILES["so/p_rbc05.dat"])}}]}],
            "files": files}


def fake_art(kind, p, rom, read):
    """Stand-in converters: generated Refectio art without the ROM, the ROM's bytes with it; Arma Custos only with it."""
    tpl = read("opd/skill/rbc/p_rbc08.opd")
    if kind == "ooe-refectio-art":
        if rom is None:
            return {"p_rfx00.opd": tpl + b"gen", "f_rfx00.csr": b"gen0", "f_rfx00_1.csr": b"gen1", "c_rfx00.col": b"genc"}
        return {"p_rfx00.opd": tpl + rom.read_file("so/p_rbc05.dat"), "f_rfx00.csr": rom.read_file("sc2/f_rbc05.dat"),
                "c_rfx00.col": rom.read_file("@0xDA01C:68")}
    if rom is None:
        return {}
    return {"p_acx00.opd": tpl + rom.read_file("so/p_rbc09.dat"), "f_acx00.csr": rom.read_file("sc2/f_rbc09.dat"),
            "c_acx00.col": rom.read_file("@0xDA14C:68")}


TPL = b"RBC08-OPD" * 4
FEATS = [{"id": "refectio", "families": ["wrexxial"],
          "settings": dict({"glyph_index": 8, "ticks": 20, "tick_seconds": 1}, **ooe_glyphs.REFECTIO_LAYOUT)},
         {"id": "arma-custos", "families": ["wrexxial"],
          "settings": {"glyph_index": 9, "seconds": 60, "str_level1": 10, "str_max": 25}}]


def art_overlays():
    class Rom:
        def read_file(self, k):
            r = resrecipes._range(k)
            if r:
                return PAL[next(g for g, v in ooe_glyphs.PALETTE_BLOCKS.items() if v == r)]
            return OOE_FILES[k]
    out = []
    for kind, lay in (("ooe-refectio-art", ooe_glyphs.REFECTIO_LAYOUT), ("ooe-arma-custos-art", ooe_glyphs.ARMA_LAYOUT)):
        for state, rom in (("absent", None), ("ready", Rom())):
            for name, b in sorted(fake_art(kind, lay, rom, lambda rel: TPL).items()):
                out.append({"id": "art-%s-%s" % (state, name), "target": resrecipes.output(kind, lay, name)[1].lower(),
                            "new": True, "build": {"kind": kind, "params": lay, "output": name}, "sha256": sha(b),
                            "enabled_if": "res.ooe=%s" % state})
    return out


def art_patch(ovs=None, feats=None, block=None, **kw):
    m = dict({"format": "hodmod", "format_version": 1, "id": "glyph-art", "uuid": "22222222-2222-4222-8222-222222222222", "version": 1, "title": "t",
              "needs": ["file-overlay", "resources", "ooe-convert", "refectio", "arma-custos"],
              "resources": block or ooe_block(), "overlays": art_overlays() if ovs is None else ovs,
              "features": FEATS if feats is None else feats}, **kw)
    return hodmod.Patch(hodmod.build_patch(m, {}))


def art_rules(tmp):
    ovs = art_overlays()
    p = art_patch()
    check(len(p.m["overlays"]) == 10 and p.m["overlays"][0]["if"] == [("res.ooe", "absent")] and
          hodmod.RECIPES["ooe-arma-custos-art"] == "ooe-convert", "an art mod with an optional OoE source reads")
    raises(lambda: art_patch([dict(ovs[0], enabled_if=None)]), "an art overlay must say which source state it is for",
           "names res.ooe=ready or res.ooe=absent")
    raises(lambda: art_patch([dict(ovs[0], enabled_if="res.cotm=ready")]), "a condition on a source the mod doesn't have",
           "not one of the mod's optional resource sources")
    raises(lambda: art_patch([dict(ovs[0], enabled_if="res.ooe=yes")]), "a source state is ready or absent", "res.<source>")
    raises(lambda: art_patch(needs=["file-overlay", "resources", "sotn-convert", "refectio", "arma-custos"]),
           "ooe-convert must be named in needs", "ooe-convert")
    raises(lambda: art_patch(block=ooe_block(ranges=False)), "the block must take the palette ranges", "@0xDA01C:68")
    req = art_patch(block=ooe_block(required=True), ovs=[dict(o, enabled_if=None) for o in ovs if "ready" in o["id"]])
    check(len(req.m["overlays"]) == 6, "with a REQUIRED source no condition is needed")
    raises(lambda: art_patch(block=ooe_block(required=True)), "a res. condition names an optional source only",
           "not one of the mod's optional")
    raises(lambda: art_patch(feats=[FEATS[0], dict(FEATS[1], settings=dict(FEATS[1]["settings"], head0=13))]),
           "an art layout other than the feature's settings is refused", "head0 12 vs 13")
    raises(lambda: art_patch(feats=[FEATS[0]], needs=["file-overlay", "resources", "ooe-convert", "refectio"]),
           "art without the feature that draws it is refused", "name that feature too")
    raises(lambda: art_patch(ovs=[dict(ovs[0], build=dict(ovs[0]["build"], params=dict(ooe_glyphs.REFECTIO_LAYOUT,
                                                                                      smoke_bands=9)))]),
           "a recipe layout other than the settings' is refused", "smoke_bands 9 vs 10")
    raises(lambda: art_patch(feats=[dict(FEATS[0], settings=dict(FEATS[0]["settings"], wisp_rise_min=3,
                                                                  wisp_rise_max=2)), FEATS[1]]),
           "wisp_rise_max below wisp_rise_min is refused", "at least wisp_rise_min")
    raises(lambda: art_patch(feats=[dict(FEATS[0], settings=dict(FEATS[0]["settings"], smoke_bands=17)), FEATS[1]]),
           "a setting outside its range is refused", "smoke_bands must be")
    raises(lambda: art_patch(ovs=[dict(ovs[0], target="data/opd/skill/rbc/p_rfx00.opd")]),
           "art goes only where its kind puts it", "made for data/opd/skill/rfx/")
    grp = {"id": "g", "when": "early", "enabled_if": "res.ooe=ready", "writes": [{"id": "w", "target": {"kind": "host-rva",
           "rva": {"x": "0x1000"}}, "expect": "00", "write": "01"}]}
    raises(lambda: art_patch(groups=[grp], needs=["file-overlay", "resources", "ooe-convert", "refectio", "arma-custos",
                                                    "code-patch"]), "a group can't wait for a source", "only overlays")
    code_needs = ["file-overlay", "resources", "ooe-convert", "refectio", "arma-custos", "code-patch"]
    for key, part in (("res.ooe=ready", "only overlays"), ("res.cotm=ready", "not one of the mod's optional")):
        wmap = dict(grp, enabled_if=None, writes=[dict(grp["writes"][0], write={key: "01", "res.ooe=absent": "02"})])
        raises(lambda: art_patch(groups=[wmap], needs=code_needs), "a write value map can't wait for a source (%s)" % key,
               part)
    rfx = {k: v for k, v in FEATS[0]["settings"].items()}
    for st, part in ((dict(rfx, wisp_rise_max=1), "own wisp_rise_min is 2"),
                     (dict(rfx, wisp_rise_min=5), "own wisp_rise_max is 3")):
        raises(lambda: art_patch(feats=[dict(FEATS[0], settings=st), FEATS[1]]),
               "one of the wisp_rise pair alone is checked against the proxy's other (%s)" % part, part)
    for st in (dict(rfx, wisp_rise_max=2), dict(rfx, wisp_rise_min=3), dict(rfx, wisp_rise_min=0.5, wisp_rise_max=1)):
        check(art_patch(feats=[dict(FEATS[0], settings=st), FEATS[1]]).m["features"][0]["settings"]["glyph_index"] == 8,
              "a wisp_rise value that fits the proxy's other is fine (%s)" % {k: v for k, v in st.items() if "rise" in k})
    # describe(): no plan: shared targets told once, the ROM's art and the fallback named; a plan without the ROM:
    # the fallback, not "made from your OoE ROM" (these old ooe-*-art overlays carry no fallback note, audit A8: "the
    # mod's own art"; the built mod's rom-sprite notes are checked in test_romart.py)
    desc = [d for d in hodmods.Mods.describe(p) if "game files made from" in d]
    targets = {o["target"] for o in ovs}
    check(len(desc) == 1 and desc[0].startswith("%d game files made from your own Order of Ecclesia ROM (when you give "
                                                "it; without it, the mod's own art)" % len(targets))
          and len(targets) == 7, "describe without a plan: %s" % desc)
    plan = {"modules": {}, "early": [], "overlays": [o for o in p.m["overlays"] if o["if"] == [("res.ooe", "absent")]],
            "features": ["refectio", "arma-custos"]}
    desc = [d for d in hodmods.Mods.describe(p, plan) if "game files made from" in d]
    check(len(desc) == 1 and desc[0].startswith("4 game files made from the mod's own art")
          and "Ecclesia ROM given" in desc[0] and "from your own Order" not in desc[0], "describe, no ROM: %s" % desc)
    plan["overlays"] = [o for o in p.m["overlays"] if o["if"] == [("res.ooe", "ready")]]
    desc = [d for d in hodmods.Mods.describe(p, plan) if "game files made from" in d]
    check(len(desc) == 1 and desc[0].startswith("6 game files made from your own Order of Ecclesia ROM and game files"),
          "describe, the ROM given: %s" % desc)

    # the runs: which overlays are on, and what they get, with the source absent and ready
    real = resrecipes.run
    resrecipes.run = fake_art
    try:
        gd = os.path.join(tmp, "art", "assets")
        os.makedirs(os.path.join(gd, "data", "opd", "skill", "rbc"))
        open(os.path.join(gd, "data", "opd", "skill", "rbc", "p_rbc08.opd"), "wb").write(TPL)
        r = resources.Resources(os.path.join(tmp, "art", "loader"), p.id, p.m["resources"])
        check(hodmod.source_values(p, None) == {"res.ooe": "absent"} and
              hodmod.source_values(p, r.reader()) == {"res.ooe": "absent"}, "no ROM given: res.ooe=absent")

        def made(res):
            vals = dict(p.option_values(None), **hodmod.source_values(p, res))
            notes, names = [], {}
            out, _ = hodmod._overlays(p, vals, gd, hodmod.Stack(gd), None, notes, res, {}, names)
            return out, notes, names
        out, notes, names = made(None)
        own = {o["target"]: o["sha256"] for o in ovs if o["enabled_if"].endswith("absent")}
        check(not notes and {t: sha(b) for t, b in out.items()} == own and len(out) == 4 and
              names["data/opd/skill/rfx/f_rfx00_1.csr"] == "data/opd/skill/rfx/f_rfx00_1.csr",
              "without the ROM (no files taken at all): Refectio's own art, no Arma Custos art, as tested")
        out2, _n, _nm = made(r.reader())
        check(out2 == out, "the same with an empty resources folder")
        rom = os.path.join(tmp, "art", "ooe.nds")
        open(rom, "wb").write(ooe_rom_bytes())
        st = r.extract("ooe", rom)
        check(st["ready"] and st["sources"][0]["state"] == "ready" and
              hodmod.source_values(p, r.reader()) == {"res.ooe": "ready"}, "the ROM taken: res.ooe=ready")
        out3, notes3, _nm = made(r.reader())
        ooe = {o["target"]: o["sha256"] for o in ovs if o["enabled_if"].endswith("ready")}
        check(not notes3 and {t: sha(b) for t, b in out3.items()} == ooe and len(out3) == 6 and
              out3["data/opd/skill/acx/c_acx00.col"] == PAL["arma-custos"],
              "with the ROM: OoE art for both (the palette range read from the taken file), as tested")
        check(len(os.listdir(r.reader().out_dir)) == 2, "the ROM runs are kept in out/ (one per kind)")
        bad = art_patch(ovs=[o for o in ovs if not o["id"].startswith("art-ready-c_acx")])
        raises(lambda: hodmod._overlays(bad, dict(bad.option_values(None), **hodmod.source_values(bad, r.reader())), gd,
                                        hodmod.Stack(gd), None, [], r.reader(), {}, {}),
               "an output no overlay takes is refused (never half on)", "doesn't serve")
        raw = r.path("raw/ooe/palette_DA14C.bin")
        open(raw, "wb").write(b"x" * 67)
        check(r.status()["sources"][0]["state"] == "damaged", "a taken file of another size: damaged")
        raises(lambda: hodmod.source_values(p, r.reader()), "damaged OoE files are refused, never a quiet fallback",
               "damaged")
        res = hodmod.check(p, os.path.join(tmp, "no.exe"), gd, None, None, None, None, r.reader())
        check(res["status"] == "incompatible", "check() says incompatible for damaged optional files (%s)" % res["reason"])
        r.forget_source("ooe")
        check(hodmod.source_values(p, r.reader()) == {"res.ooe": "absent"} and not os.listdir(r.reader().out_dir),
              "deleting the ROM's files: absent again, its runs gone")
    finally:
        resrecipes.run = real


def main():
    tmp0 = tempfile.mkdtemp(prefix="glyph_art_")
    try:
        art_rules(tmp0)
    finally:
        shutil.rmtree(tmp0, ignore_errors=True)
    # 1. the manifest's rules
    p = patch(overlays())
    o = p.m["overlays"][0]
    check(o["new"] and o["expect_sha256"] == "" and o["build"]["params"]["from_sha256"] == sha(LUM) and
          not p.m["overlays"][1]["new"], "a new table (new: true, table-row) and a text-add edit read")
    raises(lambda: patch([dict(overlays()[0], new=False)]), "a table-row without new: true is refused", "new: true")
    raises(lambda: patch([dict(overlays()[1], new=True)]), "a text-add can't make a new file", "made by a table-row")
    raises(lambda: patch([dict(overlays()[0], expect_sha256="0" * 64)]), "a new file has no expect_sha256", "no expect_sha256")
    raises(lambda: patch([dict(overlays()[0], new="yes")]), "new is true or false", "true or false")
    nosha = dict(overlays()[0], build={"kind": "table-row", "params": {k: v for k, v in TABLE.items() if k != "from_sha256"}})
    raises(lambda: patch([nosha]), "a new table must pin its source table (from_sha256)", "from_sha256")
    raises(lambda: patch([dict(overlays()[0], target="data/item/glyphset_dlc01.dat")]),
           "a new table outside an official package is refused", "makes")
    raises(lambda: patch([dict(overlays()[0], target="dlc:01/data/item/glyphset_dlc02.dat")]),
           "a table named for another package than its folder's is refused", "makes")
    raises(lambda: patch([dict(overlays()[1], target="dlc:01/data/text/textres02_en.txrc")]),
           "text for another package than its folder's is refused", "makes")
    raises(lambda: patch([dict(overlays()[0], target="dlc:05/data/item/glyphset_dlc05.dat")]),
           "a package number that is no official DLC is refused", "path")
    check(patch([dict(overlays()[1], target="data/text/textres_en.txrc")]).m["overlays"][0]["target"] ==
          "data/text/textres_en.txrc", "text-add also appends to the base text (Nathan's Tackle, NATHAN_PORT.md D14)")
    raises(lambda: patch([dict(overlays()[1], target="data/text/textres01_en.txrc")]),
           "text-add refuses a package's text bank outside its package's folder", "makes")
    raises(lambda: patch(overlays(), needs=["file-overlay"]), "table-edit must be named in needs", "table-edit")
    many = [dict(overlays()[2], id="c%d" % k) for k in range(hodmod.MAX_OVERLAYS)]
    check(len(patch(many).m["overlays"]) == hodmod.MAX_OVERLAYS, "a mod may have %d overlays" % hodmod.MAX_OVERLAYS)
    raises(lambda: patch(many + [dict(overlays()[2], id="one-more")]), "one more is refused", "up to")

    tmp = tempfile.mkdtemp(prefix="hod_glyphs_test_")
    try:
        # 2. made on the player's files: the new table, the text, the chests
        gd, root = tree(os.path.join(tmp, "a"))
        out, notes = run(p, gd, root)
        tbl, txt, chests = (out["dlc:01/data/item/glyphset_dlc01.dat"], out["dlc:01/data/text/textres01_en.txrc"],
                            out["dlc:01/data/stage/stage00_04_set.dat"])
        check(struct.unpack_from(">III", tbl, 4) == (1, 2, 8) and txrc.read(txt)[1][0][13] == ["Refectio", "Arma Custos"]
              and stage.SetFile.parse(chests).gimmicks[0].params.endswith(struct.pack(">HHIHHI", 9, 8, 1000, 9, 9, 500)),
              "the loader makes the new table, the text and the chests")
        check(any("comes out different" in n for n in notes) and not any("another version of dlc:07" in n for n in notes),
              "the source matches its pin; only the made files' wrong sha256s are noted (%s)" % notes)
        exact = patch(overlays(sha(tbl), (sha(TEXT01), sha(txt)), (sha(set_file()), sha(chests))))
        out2, notes2 = run(exact, gd, root)
        check(out2 == out and notes2 == [], "with the right sha256s nothing is noted (the mod is compatible)")
        lum2 = LUM[:-4] + b"\0\0\0\1"
        open(os.path.join(root, "E939382FFUMA", "data", "item", "glyphset_dlc07.dat"), "wb").write(lum2)
        _o, notes3 = run(exact, gd, root)
        check(any("another version of dlc:07/data/item/glyphset_dlc07.dat" in n for n in notes3),
              "another Luminatio table still makes it, noted as untested (potential)")
        open(os.path.join(root, "E939382FFUMA", "data", "item", "glyphset_dlc07.dat"), "wb").write(LUM)

        # where the new file can't go
        gd_b, root_b = tree(os.path.join(tmp, "b"), table01=True)
        raises(lambda: run(exact, gd_b, root_b), "a package that has its own table already is refused", "already has its own")
        shutil.rmtree(os.path.join(root_b, "36DA9EF2CH7"))
        raises(lambda: run(exact, gd_b, root_b), "a host package that is not installed is refused", "is not installed")
        os.makedirs(os.path.join(root_b, "COPY", "000info"))
        open(os.path.join(root_b, "COPY", "000info", "package01.dat"), "wb").write(b"x")
        os.makedirs(os.path.join(root_b, "COPY2", "000info"))
        open(os.path.join(root_b, "COPY2", "000info", "package01.dat"), "wb").write(b"x")
        raises(lambda: run(patch([overlays()[0]]), gd_b, root_b), "two folders claiming the host package are refused",
               "2 installed folders")
        st = hodmod.Stack(gd, None, root)
        st.data["dlc:01/data/item/glyphset_dlc01.dat"] = b"other"
        st.by["dlc:01/data/item/glyphset_dlc01.dat"] = ["other-mod"]
        raises(lambda: run(exact, gd, root, st), "a new file another mod adds already is refused", "only one mod")
        twice = patch([overlays()[0], dict(overlays()[0], id="again")])
        raises(lambda: run(twice, gd, root), "one mod adding the same new file twice is refused", "only one mod")
        nolum = os.path.join(root, "E939382FFUMA", "data", "item", "glyphset_dlc07.dat")
        os.rename(nolum, nolum + ".x")
        raises(lambda: run(exact, gd, root), "without Luminatio's table nothing is made", "can't be made")
        os.rename(nolum + ".x", nolum)

        # a mod below builds on the new file (text-add and chests on what the glyphs mod left)
        st = hodmod.Stack(gd, None, root)
        st.commit("glyphs", {"plan": {"files": out}}, "Glyphs")
        more = patch([dict(overlays()[1], build={"kind": "text-add", "params": {"strings": [[13, 2, "Third"]]}})])
        out4, notes4 = run(more, gd, root, st)
        check(txrc.read(out4["dlc:01/data/text/textres01_en.txrc"])[1][0][13] == ["Refectio", "Arma Custos", "Third"] and
              any("Glyphs's version" in n for n in notes4), "a mod below appends after the glyphs' strings (noted)")
        clash = patch([dict(overlays()[1], build={"kind": "text-add", "params": {"strings": [[13, 0, "Other"]]}})])
        raises(lambda: run(clash, gd, root, st), "a mod below that wants the glyphs' text index is refused", "holds 2")

        # 3. the folder a new file goes in (the HoD proxy adds new files only to folders the game has)
        gd_c, root_c = tree(os.path.join(tmp, "c"), item_folder=False)
        sc = hodmod.Stack(gd_c, None, root_c)
        check(not sc.has_folder("dlc:01/data/item/glyphset_dlc01.dat") and sc.has_folder("dlc:01/data/text/x.txrc") and
              sc.has_folder("data/stage/x.dat") and not sc.has_folder("data/nothing/x.dat") and
              not sc.has_folder("dlc:02/data/item/glyphset_dlc02.dat"), "has_folder: in the package, the game data, neither")
        check(hodmods.Mods.NEW_FOLDERS_MARK.startswith(hodmods.Mods.REDIRECT_MARK.split(b" ")[0]) and
              isinstance(hodmods.Mods.redirects_new_folders(), bool), "the loader reads the proxy's new-folders mark")

        # 4. the redirect table: content: rows for the new table, the text and the chests
        mods = hodmods.Mods.__new__(hodmods.Mods)
        mods.built = os.path.join(tmp, "built")
        os.makedirs(mods.built)
        st = hodmod.Stack(gd, None, root)
        st.commit("glyphs", {"plan": {"files": out}}, "Glyphs")
        table = mods.write_redirects(st)
        lines = open(table, encoding="utf-8").read().splitlines()
        rows = dict(x.split("\t") for x in lines if "\t" in x)
        check(sorted(rows) == ["content:36DA9EF2CH7/data/item/glyphset_dlc01.dat", "content:36DA9EF2CH7/data/stage/stage00_04_set.dat",
                               "content:36DA9EF2CH7/data/text/textres01_en.txrc"] and ("root content " + os.path.abspath(root)) in lines,
              "the table serves the new table and the two edits from Chapter 7's folder")
        check(open(rows["content:36DA9EF2CH7/data/item/glyphset_dlc01.dat"], "rb").read() == tbl and
              not os.path.exists(os.path.join(root, "36DA9EF2CH7", "data", "item", "glyphset_dlc01.dat")),
              "the new table is the loader's file; nothing is written into the package")
        desc = hodmods.Mods.describe(p)
        check(any(d.startswith("a new game file dlc:01/data/item/glyphset_dlc01.dat") for d in desc), "describe names the new file")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 5. the built glyphs.hodmod against the dev Wrexxial game, when it is here (read only)
    built = os.path.join(TOOLS, "dana_mods", "glyphs.hodmod")
    exe = os.path.join(REPO, "recomps", "wrexxial", "game", "harmonyrecomp.exe")
    dlc_root = os.path.join(REPO, "recomps", "wrexxial", "game", "user", "0000000000000000", "58410A7A", "00000002")
    if os.path.isfile(built) and os.path.isfile(exe) and os.path.isdir(dlc_root):
        g = hodmod.Patch(built)
        zf = __import__("zipfile").ZipFile(built)
        fs = json.loads(zf.read("files/behaviour/settings.json").decode("ascii"))   # (the scripts' data file, K7 C1)
        check(g.id == "glyphs" and set(g.m["needs"]) == {"file-overlay", "table-edit", "resources", "ooe-convert",
                                                         "item-slots", "behaviour", "code-patch"} and
              g.m["item_slots"] and [x["id"] for x in g.m["item_slots"]] == ["refectio", "arma-custos"] and
              [s["id"] for s in g.m["behaviour"]["scripts"]] == ["refectio", "arma-custos"] and
              "glyph_index" not in fs and
              all(fs[k] == v for k, v in dict({"ticks": 20, "tick_seconds": 1.0}, **ooe_glyphs.REFECTIO_LAYOUT,
                                              ring_step_frames=2.0, wisp_step_frames=3.0, ring_b_delay_frames=2.0,
                                              wisp_every_frames=4.0, ring_offset_y=-6.0, wisp_offset_y=4.0,
                                              wisp_spread_x=8.0, wisp_spread_y=4.0, wisp_rise_min=2.0,
                                              wisp_rise_max=3.0, wisp_drift=0.5).items()) and
              fs["custos_item_a"] == 188 and
              fs["mastery_every_seconds"] == 1.5 and fs["head0"] == 12 and
              fs["head_opacity"] == 0.75 and fs["head_offset_y"] == -42 and
              [fs["head_loop_%d" % i] for i in range(12)] == [0, 1, 0, 1, 0, 1, 2, 1, 0, 1, 0, 1],
              "glyphs.hodmod (version 9, behaviour form, the weapon gate's code-patch): its needs, scripts and Dana's settings as the scripts' data "
              "(with the art's layout and drawing keys)")
        blk = g.m["resources"]
        check(len(blk["sources"]) == 1 and blk["sources"][0]["required"] is False and blk["sources"][0]["kind"] == "nds-rom"
              and len(blk["files"]) == 6 and sorted(zf.namelist()) == sorted(["hodmod.json"] +
              ["files/refectio_gen_%d.png" % k for k in range(4)] +
              ["files/behaviour/arma-custos.lua", "files/behaviour/refectio.lua", "files/behaviour/settings.json"]),
              "an optional OoE ROM source (4 files, 2 palette blocks, sha256-pinned); the .hodmod carries only the "
              "pages of Refectio's own art (rom-sprite's fallback, version 6), no game or ROM file")
        check({o["build"]["kind"] for o in g.m["overlays"] if o["id"].startswith("art-")} == {"rom-sprite"},
              "the art overlays are the generic rom-sprite kind (version 6)")
        gd = hodmod._wrexxial_game_data(exe)
        watch = os.path.join(gd, "data", "opd", "skill")
        before = sorted(os.listdir(watch))

        def on_dev(reader, n_art):
            stack = hodmod.Stack(gd, None, dlc_root)
            res = hodmod.check(g, exe, gd, None, None, None, stack, reader)
            check(res["status"] == "compatible" and len(res["plan"]["files"]) == 2 + n_art and
                  res["plan"]["features"] == ["behaviour"],
                  "glyphs.hodmod on the dev game (OoE ROM %s): %s (%s), %d files (its chests and art: the table and "
                  "text are the loader's step, test_itemslots.py)" % (
                      "given" if n_art == 9 else "not given", res["status"], res["reason"],
                      len((res["plan"] or {}).get("files") or {})))
            if res["plan"]:
                last = {o["target"]: o["sha256"] for o in res["plan"]["overlays"]}   # (the last chest step counts)
                check(all(sha(res["plan"]["files"][t]) == h for t, h in last.items()) and
                      set(last) == set(res["plan"]["files"]), "every file comes out as the mod's sha256 says")
            return res
        stack = hodmod.Stack(gd, None, dlc_root)
        on_dev(None, 6)   # (no ROM: Refectio's own art, 6 files; no Arma Custos art)
        ooe_zip = os.path.join(REPO, "Castlevania - Order of Ecclesia (USA) (En,Fr).zip")
        if os.path.isfile(ooe_zip):
            tmp2 = tempfile.mkdtemp(prefix="glyphs_ooe_")
            try:
                r = resources.Resources(os.path.join(tmp2, "hodmods"), g.id, blk)
                st = r.extract("ooe", ooe_zip)
                check(st["ready"] and st["sources"][0]["state"] == "ready", "the OoE files are taken from the zip")
                res = on_dev(r.reader(), 9)
                if res["plan"]:
                    files = res["plan"]["files"]
                    check(not any("rfx00_2" in t for t in files) and "data/opd/skill/acx/p_acx00.opd" in files,
                          "with the ROM: OoE's Refectio (2 pages) and Arma Custos art")
            finally:
                shutil.rmtree(tmp2, ignore_errors=True)
        else:
            print("(no Order of Ecclesia (USA) zip here: the ROM check was skipped)")
        check(sorted(os.listdir(watch)) == before, "nothing is written into the game's data/opd/skill")
        sys.path.insert(0, TOOLS)
        import make_hodmods
        read, _st = make_hodmods.glyph_reader(exe)
        items, ovs, made, info = make_hodmods.glyph_overlays(read)
        from hodlib import itemslots
        rows = [itemslots.item_row(read, it) for it in itemslots.parse_block(items)]
        check([it["id"] for it in items] == ["refectio", "arma-custos"] and info["tested"] == {"refectio": 8,
                                                                                               "arma-custos": 9} and
              all(o["build"]["kind"] == "chest-items" for o in ovs) and len(ovs) == 4 and
              all(struct.unpack_from(">I", r, 0x2A)[0] == 0x20 for r in rows),
              "the mod's items (Shanoa's mask kept) and its four chest overlays, by name")
    else:
        print("(no built glyphs.hodmod or no dev Wrexxial game here: the game checks were skipped)")
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
