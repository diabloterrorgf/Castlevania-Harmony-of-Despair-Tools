"""Selftest of Nathan's build kinds in the Mod Loader (hodlib/resrecipes.py cotm-nathan-art, cotm-nathan-bank,
nathan-module, nathan-menu-art, card-icon-art; their use in a package's make, hodlib/modpackage.py; the nathan-dss and
card-icon features' data and settings, hodlib/hodmod.py).

  .venv/Scripts/python.exe -I tools/hodlib/test_nathan_recipes.py [--synthetic]

Part 1 (synthetic, always): every kind's params, outputs and destinations, runs with the converters replaced by fakes
(what each reads, caching, the mod's own files), resources over a made-up 8 MB GBA ROM taken from a zip, a package's
make by file and by folder through modpackage.assemble, and the features' settings writer.
Part 2 (real files, skipped when they are not here): the player's Circle of the Moon (USA) ROM zip, the game copy
work/nathan_spike/build_install.py installed into (recomps/wrexxial/game_nathanspike, else the dev install) and Dana's
art (work/cvhdmods_dl): Nathan's package built through modpackage.assemble at the number the loader chose for the spike
(work/nathan_spike/installed.json), compared file for file with what was installed and played; nathan-dss.dat from the
same run; card-icon-art on the game's own equipment sprite, twice (Familiars, then Nathan). Reads only; writes only to
a temp folder. Never starts the game.
"""
import ast
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import time
import types
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import (card_icon_art as ci, cotm_dss_art as da, cotm_nathan as cn, cotm_nathan_audio as cna,  # noqa: E402
                    gamepaths, hodmod, modpackage, nathan_dss_data as nd, nathan_menu_art as nm, recipes, resources,
                    resrecipes as rr, sotn_sprites as ss, xexclone)

SPIKE = os.path.join(REPO, "work", "nathan_spike")
COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
DANA = os.path.join(REPO, "work", "cvhdmods_dl", "x", "CVHDmods-main")
DIVE_KICK = os.path.join(DANA, "mods", "nathan", "art", "dive_kick")
PORTRAIT = os.path.join(DANA, "mods", "nathan", "art", "menu", "nathan_menu_art.png")
CARD_PNG = os.path.join(DANA, "core", "art", "equip_slot", "card_slot_icon_source.png")
GAMES = [os.path.join(REPO, "recomps", "wrexxial", g) for g in ("game_nathanspike", "game")]
MARKET_SUB = ("user", "0000000000000000", "58410A7A", "00000002")
FILES = {"files/nathan/graves_down_spike.png": "graves_down_spike.png",
         "files/nathan/graves_diagonal_spike.png": "graves_diagonal_spike.png",
         "files/nathan/nathan_menu_art.png": "nathan_menu_art.png",
         "files/card/card_slot_icon_source.png": "card_slot_icon_source.png"}
ART_PARAMS = {"files": {"graves_down_spike.png": "files/nathan/graves_down_spike.png",
                        "graves_diagonal_spike.png": "files/nathan/graves_diagonal_spike.png"}}
MENU_PARAMS = {"files": {"nathan_menu_art.png": "files/nathan/nathan_menu_art.png"}}
CARD_PARAMS = {"files": {"card_slot_icon_source.png": "files/card/card_slot_icon_source.png"}}
FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what, contains=""):
    try:
        fn()
    except exc as e:
        check(contains.lower() in str(e).lower(), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + ": did not raise")


def sha(b):
    return hashlib.sha256(b).hexdigest()


class Patched:
    """Replace attributes for a block, put back after (the converters, by fakes)."""

    def __init__(self, *triples):
        self.triples, self.old = triples, []

    def __enter__(self):
        for obj, name, new in self.triples:
            self.old.append((obj, name, getattr(obj, name)))
            setattr(obj, name, new)
        return self

    def __exit__(self, *exc):
        for obj, name, old in reversed(self.old):
            setattr(obj, name, old)
        rr._MEM.clear()   # (no fake run is ever served to a later test)
        return False


def main():
    tmp = tempfile.mkdtemp(prefix="hodnathan_")
    try:
        synthetic(os.path.join(tmp, "s"))
        if "--synthetic" not in sys.argv:
            real(os.path.join(tmp, "r"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


# =========================================================================== part 1: synthetic
def fake_rom():
    rom = bytearray(cn.ROM_SIZE)
    rom[0xA0:0xAC] = b"CASTLEVANIA\0"
    rom[0xAC:0xB0] = b"AAME"
    rom[0xB2] = 0x96
    rom[0x1000:0x1010] = b"synthetic rom!!!"
    return bytes(rom)


def rom_block(rom_sha):
    return {"sources": [{"id": "cotm", "kind": "gba-rom", "label": "Castlevania: Circle of the Moon (USA) ROM",
                         "accept": [{"id": "usa", "label": "USA (AAME)", "game_code": "AAME", "sha256": rom_sha}]}],
            "files": [{"name": "raw/cotm/rom.gba", "from": "cotm", "get": {"offset": 0, "size": cn.ROM_SIZE},
                       "sha256": rom_sha, "size": cn.ROM_SIZE}]}


def synthetic(tmp):
    os.makedirs(tmp)
    # ---- the module's own copies of the converters' values
    check(rr.COTM_GAME_CODE == cn.GAME_CODE and rr.COTM_ROM == "@0x0:%d" % cn.ROM_SIZE and
          rr.DIVE_KICK_FILES == cn.DIVE_KICK_FILES, "the CotM values are cotm_nathan's (game code, the whole ROM, the "
          "dive kick names)")
    check(rr.NATHAN_BODY == da.BODY_FOLDER == cn.BODY_FOLDER and rr.NATHAN_WEAPON == da.WEAPON_FOLDER and
          rr.EQUIP_MENU == "data/" + ci.MENU and nm.output_name("x").startswith(rr.MENU) and
          rr.SIMON_DATA == "dlc:%02d/data/" % nm.SIMON_PACKAGE == "dlc:%02d/data/" % xexclone.SOURCE_PACKAGE,
          "the folders are the converters' (body, weapon, menu, equipment menu, Simon's package 15)")
    check(all(n in rr.CODE_FILES for n in ("cotm_nathan.py", "cotm_dss_art.py", "cotm_trace.py", "arm7.py",
                                           "nathan_dss_data.py", "cotm_nathan_audio.py", "gba_m4a.py", "xexclone.py",
                                           "nathan_menu_art.py", "card_icon_art.py")) and
          all(os.path.isfile(os.path.join(HERE, n)) for n in rr.CODE_FILES), "the new converters' code is part of "
          "the cache key, and every code file is there")
    check(rr.CAPABILITY["cotm-nathan-art"] == rr.CAPABILITY["cotm-nathan-bank"] == "cotm-convert" and
          rr.CAPABILITY["nathan-module"] == rr.CAPABILITY["nathan-menu-art"] == "packages" and
          rr.CAPABILITY["card-icon-art"] == "sprite-edit" and rr.CAPABILITY["ooe-refectio-art"] == "ooe-convert" and
          rr.CAPABILITY["sotn-shield-spells"] == "sotn-convert", "capabilities: cotm-convert, packages, sprite-edit "
          "(the older kinds' unchanged)")
    check(set(rr.PACKAGE_KINDS) == {"cotm-nathan-art", "cotm-nathan-bank", "nathan-module", "nathan-menu-art",
                                    "cotm-worm-art", "cotm-cerberus-art", "cotm-bomber-art", "cotm-kit-modules",
                                    "host-weapon-art", "rom-sprite", "rom-sound", "module-clone", "character-menu-art",
                                    "host-body-art", "host-voice-bank"} and
          all(c in hodmod.CAPABILITIES for c in rr.CAPABILITY.values()), "the package kinds; every capability is the "
          "Mod Loader's")
    check([rr.is_game(k) for k in ("cotm-nathan-art", "nathan-module", "nathan-menu-art", "card-icon-art")] ==
          [False, True, True, True] and rr.inputs("nathan-module") == () and rr.source_kind("card-icon-art") is None
          and rr.source_kind("cotm-nathan-bank") == "gba-rom" and rr.inputs("cotm-nathan-art") == (rr.COTM_ROM,),
          "game-only kinds read no dump; the ROM kinds read the whole ROM")

    # ---- params
    E = rr.RecipeError
    check(rr.parse("cotm-nathan-art", ART_PARAMS) == ART_PARAMS and rr.parse("nathan-module", {}) == {} and
          rr.carried("cotm-nathan-art", ART_PARAMS) == ART_PARAMS["files"] and rr.carried("nathan-module", {}) == {},
          "params: the mod's own files by the names the converter knows; none for the module")
    for kind, bad, what in (("cotm-nathan-art", {}, "no files"),
                            ("cotm-nathan-art", {"files": {"graves_down_spike.png": "files/a.png"}}, "a file missing"),
                            ("cotm-nathan-art", dict(ART_PARAMS, extra=1), "another key"),
                            ("nathan-menu-art", {"files": {"nathan_menu_art.png": "art/x.png"}}, "a path outside files/"),
                            ("nathan-menu-art", {"files": {"nathan_menu_art.png": "files/../x.png"}}, "a path with .."),
                            ("card-icon-art", {"files": {"card_slot_icon_source.png": 5}}, "a path that is a number"),
                            ("nathan-module", {"x": 1}, "params for a kind that takes none"),
                            ("cotm-nathan-bank", {"files": {}}, "files for a kind that reads none of the mod's")):
        raises(lambda k=kind, b=bad: rr.parse(k, b), E, "params refused: %s (%s)" % (what, kind))

    # ---- outputs
    O = rr.output
    check(O("cotm-nathan-art", ART_PARAMS, "p_nathan.opd") == ("package", "data/opd/player/nathan/p_nathan.opd") and
          O("cotm-nathan-art", ART_PARAMS, "f_ndss74.csr") == ("package", "data/opd/player/nathan/f_ndss74.csr") and
          O("cotm-nathan-art", ART_PARAMS, "f_nathan06.csr")[1].endswith("nathan/f_nathan06.csr") and
          O("cotm-nathan-art", ART_PARAMS, "p_wpf2.opd") == ("package", "data/opd/weapon/wp/p_wpf2.opd") and
          O("cotm-nathan-art", ART_PARAMS, "c_wpf0.col")[1] == "data/opd/weapon/wp/c_wpf0.col" and
          O("cotm-nathan-art", ART_PARAMS, "nathan-dss.dat") == ("feature", "nathan-dss"),
          "cotm-nathan-art: body and weapon files in the package, nathan-dss.dat the feature's")
    check(O("cotm-nathan-bank", {}, "VXJ_NATHN.xwb") == ("package", "data/sound/VXJ_NATHN.xwb") and
          O("nathan-module", {}, "dllTest12.dll") == ("package", "data/player/dllTest12.dll") and
          O("nathan-menu-art", MENU_PARAMS, "ui_face11.dds") == ("package", "data/menu/ui_face11.dds") and
          O("card-icon-art", CARD_PARAMS, "p_ui_equip0.opd") == ("file", "data/opd/menu/p_ui_equip0.opd", False) and
          O("card-icon-art", CARD_PARAMS, "card-icon.json") == ("values", "card-icon"),
          "banks, module and menu art in the package; the card icon changes the game's sprite and gives settings")
    for kind, p, name in (("cotm-nathan-art", ART_PARAMS, "p_wpf3.opd"), ("cotm-nathan-art", ART_PARAMS, "p_simon.opd"),
                          ("nathan-menu-art", MENU_PARAMS, "ui_face09.dds"), ("nathan-module", {}, "dllSimon.dll"),
                          ("cotm-nathan-bank", {}, "SE_NATHN.xsb"), ("card-icon-art", CARD_PARAMS, "c_ui_equip.col")):
        raises(lambda k=kind, pp=p, n=name: O(k, pp, n), E, "%s does not make %s" % (kind, name), "does not make")
    check(rr.package_folders("cotm-nathan-art") == ("data/opd/player/nathan/", "data/opd/weapon/wp/") and
          rr.package_folders("card-icon-art") == (), "package folders")

    # ---- runs with fake converters: what each reads, the mod's own files, caching
    game = {"dlc:15/data/player/dllsimon.dll": b"simon module",
            **{"dlc:15/data/menu/%s09.dds" % n.lower(): b"ref " + n.encode() for n in nm.NAMES},
            **{"data/menu/ui_face%02d.dds" % s: b"face %d" % s for s in nm.BASE_SLOTS},
            "dlc:15/data/opd/player/simon/p_simon.opd": b"simon opd", "data/opd/skill/uy/p_uy00.opd": b"uy",
            "data/opd/menu/p_ui_equip0.opd": b"equip opd", "data/opd/menu/f_ui_equip1a.csr": b"equip page"}
    asked = []

    def read(path):
        asked.append(path)
        return game.get(path)
    mod_files = {k: b"art of " + v.encode() for k, v in FILES.items()}
    calls = []

    def fake_xex(src):
        calls.append(("xex", src))
        return b"XEX2 nathan", {}

    def fake_menu(portrait, reference, base, seat=12, **_kw):   # (crops, reference_slot, frame: character-menu-art)
        calls.append(("menu", portrait, reference, base))
        return {nm.output_name(n, seat): b"dds " + n.encode() for n in nm.NAMES}, {}

    def fake_card(rd, png):
        calls.append(("card", png, rd("opd/menu/p_ui_equip0.opd")))
        return {"files": {ci.OPD_REL: b"opd+card", ci.PAGE_REL: b"page+card"}, "card_frame": 180,
                "card_dim_frame": 181, "already": False}
    cache = os.path.join(tmp, "out")
    with Patched((xexclone, "build", fake_xex), (nm, "build", fake_menu), (ci, "card_icon_from", fake_card)):
        out, ins = rr.made("nathan-module", {}, None, read, cache)
        check(out == {"dllTest12.dll": b"XEX2 nathan"} and calls[-1] == ("xex", b"simon module") and
              ins == {"dlc:15/data/player/dllsimon.dll": sha(b"simon module")},
              "nathan-module: Simon's dllSimon.dll read from official package 15 (dlc:15/...), recorded as an input")
        n = len(calls)
        check(rr.made("nathan-module", {}, None, read, cache)[0] == out and len(calls) == n, "a second check reuses "
              "the run")
        rr._MEM.clear()
        check(rr.made("nathan-module", {}, None, read, cache)[0] == out and len(calls) == n and
              any(os.listdir(cache)), "and so does the next start of the tools (kept in out/)")
        game["dlc:15/data/player/dllsimon.dll"] = b"another simon"
        rr.made("nathan-module", {}, None, read, cache)
        check(len(calls) == n + 1 and calls[-1][1] == b"another simon", "another dllSimon.dll is another run")
        raises(lambda: rr.made("nathan-module", {}, object(), read, cache), E, "a game-only kind is given no dump",
               "reads no dump")

        out, ins = rr.made("nathan-menu-art", MENU_PARAMS, None, read, cache, files=mod_files)
        _, portrait, reference, base = calls[-1]
        check(sorted(out) == sorted("%s11.dds" % n for n in nm.NAMES) and portrait == b"art of nathan_menu_art.png"
              and reference == {n: b"ref " + n.encode() for n in nm.NAMES} and
              base == {s: b"face %d" % s for s in nm.BASE_SLOTS},
              "nathan-menu-art: the mod's portrait, Simon's slot-09 textures (dlc:15) and the base game's five panels")
        check("dlc:15/data/menu/chara_sel09.dds" in ins and "data/menu/ui_face06.dds" in ins, "its inputs are recorded")
        n = len(calls)
        other = dict(mod_files, **{"files/nathan/nathan_menu_art.png": b"another portrait"})
        rr.made("nathan-menu-art", MENU_PARAMS, None, read, cache, files=other)
        check(len(calls) == n + 1 and calls[-1][1] == b"another portrait", "another portrait the mod carries is "
              "another run (the mod's own files are part of the key)")
        raises(lambda: rr.made("nathan-menu-art", MENU_PARAMS, None, read, cache, files={}), E,
               "a portrait the mod does not carry stops it", "carries no files/nathan/nathan_menu_art.png")
        rr.made("nathan-menu-art", MENU_PARAMS, None, read, cache, files=lambda p: other[p])
        check(len(calls) == n + 1, "files may be a reader too (same bytes, same run)")

        out, _ = rr.made("card-icon-art", CARD_PARAMS, None, read, cache, files=mod_files)
        check(calls[-1] == ("card", b"art of card_slot_icon_source.png", b"equip opd") and
              out["p_ui_equip0.opd"] == b"opd+card" and out["f_ui_equip1a.csr"] == b"page+card" and
              rr.values("card-icon-art", CARD_PARAMS, out) == {"card-icon": {"card_frame": 180, "card_dim_frame": 181}},
              "card-icon-art: the game's sprite and page changed, the frames as computed settings")
        check(rr.package_outputs("card-icon-art", CARD_PARAMS, out) == {} and
              rr.package_outputs("nathan-menu-art", MENU_PARAMS, rr.made("nathan-menu-art", MENU_PARAMS, None, read,
                                                                         cache, files=mod_files)[0])
              == {"data/menu/%s11.dds" % n: b"dds " + n.encode() for n in nm.NAMES}, "package_outputs")
        raises(lambda: rr.values("card-icon-art", CARD_PARAMS, {"card-icon.json": b"[1]"}), E,
               "values that are not {key: whole number} are refused", "not {key")

    # ---- the ROM: resources over a zip, source_of, ResourceFiles, the ROM kinds
    rom = fake_rom()
    zpath = os.path.join(tmp, "cotm.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Castlevania - Circle of the Moon (USA).gba", rom)
    block = rom_block(sha(rom))
    res = resources.Resources(os.path.join(tmp, "hodmods"), "nathan", block)
    check(rr.source_of(res.spec, "cotm-nathan-art") == "cotm" and rr.source_of(res.spec, "nathan-module") is None,
          "source_of: the ROM source holds the whole ROM")
    other = json.loads(json.dumps(block))
    other["sources"][0]["accept"][0]["game_code"] = "YR9E"
    check(rr.source_of(resources.parse(other), "cotm-nathan-art") is None, "source_of: not for another game's ROM")
    part = json.loads(json.dumps(block))
    part["files"][0]["get"]["size"] = 4096
    check(rr.source_of(resources.parse(part), "cotm-nathan-bank") is None, "source_of: not when only part of the ROM "
          "is taken")
    opt = json.loads(json.dumps(block))
    opt["sources"][0]["required"] = False
    check(rr.source_of(resources.parse(opt), "cotm-nathan-art") is None, "source_of: not an optional source (the "
          "kinds have no fallback)")
    st = res.extract("cotm", zpath)
    check(st["ready"] and res.record()["sources"]["cotm"]["archive"]["member"].endswith(".gba"),
          "the whole 8 MB ROM is taken out of the zip into raw/")
    src = rr.ResourceFiles(res.reader(), "cotm")
    check(src.read_file(rr.COTM_ROM) == rom and src.sha256(rr.COTM_ROM) == sha(rom), "ResourceFiles gives the ROM by "
          "its range key")
    seen = {}

    def fake_run(kind, p, disc, rd, carried=None):
        seen.setdefault(kind, 0)
        seen[kind] += 1
        b = disc.read_file(rr.COTM_ROM) if disc is not None else None
        if kind == "cotm-nathan-bank":
            return {"VX_NATHN.xsb": b"xsb", "VX_NATHN.xwb": b"xwb", "VXJ_NATHN.xsb": b"jxsb", "VXJ_NATHN.xwb": b"jxwb"}
        if kind == "cotm-nathan-art":
            assert rd("dlc:15/data/opd/player/simon/p_simon.opd") == b"simon opd" and b[0x1000:0x1010] == rom[0x1000:0x1010]
            assert set(carried) == set(rr.DIVE_KICK_FILES)
            return {"p_nathan.opd": b"opd", "c_nath.col": b"col", "f_nathan00.csr": b"p0", "f_ndss0.csr": b"d0",
                    "p_wpf0.opd": b"w0", "p_wpf1.opd": b"w1", "p_wpf2.opd": b"w2", "c_wpf0.col": b"wc",
                    "f_wpf0.csr": b"wp", "nathan-dss.dat": b"dat",
                    **{h: b"namespace harmony::nathan { // %s\n}\n" % h.encode() for h in rr.NATHAN_HEADERS}}
        if kind == "nathan-module":
            return {"dllTest12.dll": b"dll " + rd("dlc:15/data/player/dllsimon.dll")}
        if kind == "nathan-menu-art":
            return {"%s11.dds" % n: b"m" for n in nm.NAMES}
        raise AssertionError(kind)
    game["dlc:15/data/player/dllsimon.dll"] = b"simon module"
    with Patched((rr, "run", fake_run)):
        out, _ = rr.made("cotm-nathan-bank", {}, src, read, res.reader().out_dir)
        check(sorted(out) == ["VXJ_NATHN.xsb", "VXJ_NATHN.xwb", "VX_NATHN.xsb", "VX_NATHN.xwb"], "cotm-nathan-bank "
              "runs over the ROM the mod took")

        # ---- a package's make: by file and by folder (hodlib/modpackage.py)
        make = {"data/player/dllTest12.dll": {"kind": "nathan-module", "params": {}},
                "data/menu/": {"kind": "nathan-menu-art", "params": MENU_PARAMS},
                "data/opd/player/nathan/": {"kind": "cotm-nathan-art", "params": ART_PARAMS},
                "data/opd/weapon/wp/": {"kind": "cotm-nathan-art", "params": ART_PARAMS},
                "data/sound/": {"kind": "cotm-nathan-bank", "params": {}}}
        names = dict(mod_files, **{"files/packages/nathan/data/item/x.dat": b"own"})
        blk = [{"id": "nathan", "title": "Nathan Graves", "built_package": 17, "make": make}]
        spec = modpackage.parse(blk, names)[0]
        check(spec["make"]["data/menu/"] == {"kind": "nathan-menu-art", "params": MENU_PARAMS}, "a package's make "
              "takes the package kinds, by file and by folder")
        files = modpackage.assemble(spec, names, res, 42, read)
        want = {"000info/package42.dat", "data/item/x.dat", "data/player/dllTest12.dll", "data/sound/VX_NATHN.xsb",
                "data/sound/VX_NATHN.xwb", "data/sound/VXJ_NATHN.xsb", "data/sound/VXJ_NATHN.xwb",
                "data/opd/player/nathan/p_nathan.opd", "data/opd/player/nathan/c_nath.col",
                "data/opd/player/nathan/f_nathan00.csr", "data/opd/player/nathan/f_ndss0.csr",
                "data/opd/weapon/wp/p_wpf0.opd", "data/opd/weapon/wp/p_wpf1.opd", "data/opd/weapon/wp/p_wpf2.opd",
                "data/opd/weapon/wp/c_wpf0.col", "data/opd/weapon/wp/f_wpf0.csr"} | \
            {"data/menu/%s11.dds" % n for n in nm.NAMES}
        check(set(files) == want and files["data/player/dllTest12.dll"] == b"dll simon module",
              "assembled: every package file of each run, at the paths the kinds give; the feature's data file left "
              "out (it is the feature's)")
        check(seen.get("cotm-nathan-art") == 1, "the art's two folder entries share one run")
        n = dict(seen)
        modpackage.assemble(spec, names, res, 43, read)
        check(seen == n, "another package number reuses every run (none of these files carries the number)")
        bad = dict(make)
        del bad["data/opd/weapon/wp/"]
        raises(lambda: modpackage.assemble(modpackage.parse([dict(blk[0], make=bad)], names)[0], names, res, 42, read),
               modpackage.ModPackageError, "a run whose files the package does not all take is refused",
               "does not take")
        one = {"data/opd/player/nathan/p_nathan.opd": {"kind": "cotm-nathan-art", "params": ART_PARAMS},
               "data/opd/player/nathan/c_nath.col": {"kind": "cotm-nathan-art", "params": ART_PARAMS}}
        raises(lambda: modpackage.assemble(modpackage.parse([dict(blk[0], make=one)], names)[0], names, res, 42, read),
               modpackage.ModPackageError, "naming only some files of a run is refused too", "f_nathan00.csr")
        # ---- the package's player module (hodlib/playerhost.py) and its code's generated headers
        from hodlib import playerhost
        pm_block = {"dll": "data/player/dllTest12.dll", "guest": "data/player/dlltest12.dll", "code": "nathan"}
        check(spec["player_module"] is None, "no player_module: spec['player_module'] is None")
        pspec = modpackage.parse([dict(blk[0], player_module=pm_block)], names)[0]
        check(pspec["player_module"] == pm_block, "player_module is kept as playerhost.parse gives it")
        raises(lambda: modpackage.parse([dict(blk[0], player_module=dict(pm_block, guest="data/player/x.dll"))], names),
               modpackage.ModPackageError, "a player_module playerhost refuses", "guest must be")
        raises(lambda: modpackage.parse([dict(blk[0], make={"data/menu/": make["data/menu/"]},
                                              player_module=pm_block)], names),
               modpackage.ModPackageError, "a player_module whose dll the package neither carries nor makes",
               "no file of the package")
        hdir = os.path.join(tmp, "headers")
        with Patched((playerhost, "HEADERS", hdir)):
            modpackage.assemble(pspec, names, res, 42, read)
            check(not os.path.exists(hdir), "without the mod's id no headers are written")
            modpackage.assemble(pspec, names, res, 42, read, mod_id="nathan-test")
            folder = os.path.join(hdir, "nathan-test", "nathan")
            got = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
            check(got == sorted(rr.NATHAN_HEADERS + ("nathan_dss_balance.h",)) and
                  open(os.path.join(folder, "nathan_uranus_assets.h"), "rb").read() ==
                  b"namespace harmony::nathan { // nathan_uranus_assets.h\n}\n",
                  "with it, the art run's headers (and the code's balance header) go to playerhost.headers_dir")
            nomod = modpackage.parse([dict(blk[0], make={k: v for k, v in make.items() if "nathan/" not in k and
                                                         "wp/" not in k}, player_module=pm_block)], names)[0]
            raises(lambda: modpackage.assemble(nomod, names, res, 42, read, mod_id="nathan-test"),
                   modpackage.ModPackageError, "module code without the art run's headers is refused", "headers")
        raises(lambda: modpackage.assemble(spec, names, None, 42, read), modpackage.ModPackageError,
               "a ROM kind without the mod's resources", "from your own gba-rom")
        raises(lambda: modpackage.assemble(spec, names, res, 42, None), modpackage.ModPackageError,
               "without the game's files", "not known")
    fresh = resources.Resources(os.path.join(tmp, "hodmods2"), "nathan", block)
    bank_only = modpackage.parse([dict(blk[0], make={"data/sound/": make["data/sound/"]})], names)[0]
    raises(lambda: modpackage.assemble(bank_only, names, fresh, 42, read), modpackage.ModPackageError,
           "the ROM not taken yet stops it", "not been taken")
    for bad, what, text in (
            ({"data/menu/": {"kind": "nathan-module", "params": {}}}, "a folder that is not the kind's", "its folders"),
            ({"data/player/dllSimon.dll": {"kind": "nathan-module", "params": {}}}, "a file the kind does not make",
             "does not make"),
            ({"data/player/": {"kind": "def-clone", "params": {}}}, "a folder for a one-file recipe", "a folder is made"),
            ({"data/menu/": {"kind": "nathan-menu-art", "params": {"files": {"nathan_menu_art.png": "files/x.png"}}}},
             "a carried file the mod does not have", "does not carry"),
            ({"data/menu/": {"kind": "card-icon-art", "params": CARD_PARAMS}}, "card-icon-art (game files, no package)",
             "kind:"),
            ({"data/menu/": {"kind": "nathan-menu-art", "params": {}}}, "the kind's params checked", "params are")):
        raises(lambda b=bad: modpackage.parse([dict(blk[0], make=b)], names), modpackage.ModPackageError,
               "package make refused: " + what, text)
    raises(lambda: modpackage.parse([dict(blk[0], make={"data/menu/": make["data/menu/"]})],
                                    dict(names, **{"files/packages/nathan/data/menu/g_face11.dds": b"x"})),
           modpackage.ModPackageError, "a file the package carries in a folder a kind makes", "which nathan-menu-art makes")

    # ---- in a .hodmod (hodlib/hodmod.py): needs, carried files
    man = {"format": "hodmod", "format_version": 1, "id": "nathan-test", "uuid": "00000006-0000-4000-8000-000000000006", "version": 1, "title": "Nathan test",
           "needs": ["packages", "resources", "cotm-convert"], "resources": block,
           "packages": [{"id": "nathan", "uuid": "aaaaaaaa-0000-4000-8000-000000000003", "title": "Nathan Graves", "built_package": 17, "make": make}]}
    pt = hodmod.Patch(hodmod.build_patch(man, mod_files))
    check(pt.m["packages"][0]["make"]["data/sound/"]["kind"] == "cotm-nathan-bank", "a .hodmod whose package makes "
          "Nathan's files reads")
    raises(lambda: hodmod.build_patch(dict(man, needs=["packages", "resources"]), mod_files), hodmod.PatchError,
           "a ROM kind without cotm-convert in needs", "cotm-convert")
    raises(lambda: hodmod.build_patch({k: v for k, v in man.items() if k != "resources"} | {"needs": [
        "packages", "cotm-convert"]}, mod_files), hodmod.PatchError, "a ROM kind without a resources block",
        "resources block")
    raises(lambda: hodmod.build_patch(man, {k: v for k, v in mod_files.items() if "spike" not in k}), hodmod.PatchError,
           "the dive kick art the mod does not carry", "does not carry")
    only_game = dict(man, needs=["packages"], packages=[dict(man["packages"][0], make={
        "data/player/dllTest12.dll": make["data/player/dllTest12.dll"], "data/menu/": make["data/menu/"]})])
    del only_game["resources"]
    check(hodmod.Patch(hodmod.build_patch(only_game, mod_files)).m["packages"][0]["make"], "the game-only kinds need "
          "no resources block")

    # ---- the features: nathan-dss and card-icon settings
    check(hodmod.FEATURES["nathan-dss"] == hodmod.FEATURES["card-icon"] == hodmod.HUB_VAR and
          hodmod.FEATURE_DATA["nathan-dss"] == ("nathan-dss.dat",) and "card-icon" not in hodmod.FEATURE_DATA,
          "features nathan-dss (data nathan-dss.dat) and card-icon (settings only)")
    check(set(hodmod.HUB_SETTINGS["nathan-dss"]) == {s[0] for s in nd.SETTINGS} - {"pair_text_first"} and
          not any(v[3] for v in hodmod.HUB_SETTINGS["nathan-dss"].values()),
          "nathan-dss: the mod may give any key of nathan.h but pair_text_first (the loader's), each optional")
    comp = hodmod.nathan_dss_computed(17)
    check(comp == {"pair_text_first": 0x440E0014}, "pair_text_first for package 17 is Dana's 0x440E0014")
    text = hodmod.hub_settings_text("nathan-dss", hodmod.hub_settings("nathan-dss", {"card_depth": 50000}),
                                    hodmod.nathan_dss_computed(42))
    got, _log = nd.parse_settings(text)
    check(got["pair_text_first"] == nd.pair_text_first(42) == (42 * 4) << 24 | 0x0E0014 and
          got["card_depth"] == 50000 and got["character_id"] == 12, "nathan-dss.txt: the package's own text bank, "
          "the mod's settings, Dana's value for the rest (read back as the proxy reads it)")
    raises(lambda: hodmod.hub_settings_text("nathan-dss", {}), hodmod.PatchError, "nathan-dss.txt without the "
           "package's number is refused", "pair_text_first")
    raises(lambda: hodmod.nathan_dss_computed(64), hodmod.PatchError, "a package above 63 (another package's text)",
           "0..63")
    raises(lambda: hodmod.hub_settings("nathan-dss", {"pair_text_first": 5}), hodmod.PatchError,
           "a mod can't give pair_text_first", "unknown setting")
    raises(lambda: hodmod.hub_settings_text("nathan-dss", {"whip_item": 0x6CD}, comp), hodmod.PatchError,
           "overlapping ids are refused as the proxy would", "overlap")
    merged = hodmod.merge_settings("card-icon", [{"character": 2}, {"character": 12}, {"character": 2}])
    check(merged == {"character_1": 2, "character_2": 12}, "card-icon: Familiars' and Nathan's characters merged")
    check(hodmod.merge_settings("card-icon", [{"character": 12}]) == {"character_1": 12, "character_2": 0},
          "card-icon with Nathan alone")
    check(hodmod.merge_settings("card-icon", [{"character": c} for c in (2, 12, 13, 14, 15)]) == {
        "character_1": 2, "character_2": 12, "character_3": 13, "character_4": 14, "character_5": 15},
        "card-icon: up to five characters (the proxy's character_1 .. character_5, S5)")
    raises(lambda: hodmod.merge_settings("card-icon", [{"character": c} for c in (2, 12, 13, 14, 15, 5)]),
           hodmod.PatchError, "six card characters are refused", "5 characters at most")
    # (a mod with two card characters, HOST_CARDS_RE P4: "character" may be a list)
    check(hodmod.hub_settings("card-icon", {"character": [12, 13]}) == {"character": [12, 13]} and
          hodmod.hub_settings("card-icon", {"character": 12}) == {"character": 12},
          "card-icon: a character or a list of them")
    raises(lambda: hodmod.hub_settings("card-icon", {"character": []}), hodmod.PatchError, "an empty list",
           "a list of 1 to 5")
    raises(lambda: hodmod.hub_settings("card-icon", {"character": [12, 1]}), hodmod.PatchError, "a list with 1",
           "or a list of them")
    raises(lambda: hodmod.hub_settings("nathan-dss", {"character_id": [1]}), hodmod.PatchError,
           "a list where only a number goes", "must be")
    check(hodmod.merge_settings("card-icon", [{"character": 2}, {"character": [12, 13]}, {"character": [13, 2]}]) ==
          {"character_1": 2, "character_2": 12, "character_3": 13}, "card-icon: lists merged, each character once")
    ctext = hodmod.hub_settings_text("card-icon", merged, {"card_frame": 180, "card_dim_frame": 181})
    check(ctext.splitlines()[1:] == ["card_frame 180", "card_dim_frame 181", "character_1 2", "character_2 12"],
          "card-icon.txt: the frames card-icon-art gave, then the characters")
    raises(lambda: hodmod.hub_settings_text("card-icon", merged), hodmod.PatchError, "card-icon.txt without the "
           "frames is refused", "card_frame")
    raises(lambda: hodmod.hub_settings_text("familiars", {"ghost_item": 1}, {"x": 1}), hodmod.PatchError,
           "computed settings for a feature that has none", "none")
    check(hodmod.hub_settings_text("refectio", {"glyph_index": 8}) == "# refectio: written by the Mod Loader for this "
          "start\nglyph_index 8\n", "the other features' files as before")

    # ---- card-icon-art as an overlay, its frames in the plan (hodmod._overlays), synthetic files
    gd = os.path.join(tmp, "game")
    os.makedirs(os.path.join(gd, "data", "opd", "menu"))
    for rel in ("p_ui_equip0.opd", "f_ui_equip1a.csr"):
        open(os.path.join(gd, "data", "opd", "menu", rel), "wb").write(b"game " + rel.encode())
    calls.clear()

    def fake_card2(rd, png):
        o, p = rd(ci.OPD_REL), rd(ci.PAGE_REL)
        calls.append(o)
        done = o.endswith(b"+card")
        return {"files": {ci.OPD_REL: o if done else o + b"+card", ci.PAGE_REL: p if done else p + b"+card"},
                "card_frame": 180, "card_dim_frame": 181, "already": done}
    cman = card_manifest(sha(b"game p_ui_equip0.opd"), sha(b"game p_ui_equip0.opd+card"),
                         sha(b"game f_ui_equip1a.csr"), sha(b"game f_ui_equip1a.csr+card"), 12)
    with Patched((ci, "card_icon_from", fake_card2)):
        pt = hodmod.Patch(hodmod.build_patch(cman, mod_files))
        stack = hodmod.Stack(gd)
        notes, fdata, fvalues = [], {}, {}
        out, _ = hodmod._overlays(pt, {}, gd, stack, None, notes, None, {}, {}, fdata, ["card-icon"], fvalues)
        check(out == {"data/opd/menu/p_ui_equip0.opd": b"game p_ui_equip0.opd+card",
                      "data/opd/menu/f_ui_equip1a.csr": b"game f_ui_equip1a.csr+card"} and not notes and
              fvalues == {"card-icon": {"card_frame": 180, "card_dim_frame": 181}} and len(calls) == 1,
              "card-icon-art as two overlays (one run) needs no resources; its frames go in the plan's feature values")
        stack.commit("nathan", {"plan": {"files": out}})
        pt2 = hodmod.Patch(hodmod.build_patch(dict(cman, id="familiars-test", features=[
            {"id": "card-icon", "families": ["wrexxial"], "settings": {"character": 2}}]), mod_files))
        notes, fvalues = [], {}
        out2, _ = hodmod._overlays(pt2, {}, gd, stack, None, notes, None, {}, {}, {}, ["card-icon"], fvalues)
        check(out2 == out and fvalues["card-icon"] == {"card_frame": 180, "card_dim_frame": 181} and
              any("not on the file it was tested with" in n for n in notes),
              "a second mod's card icon on the first one's files changes nothing and finds the same frames")
        fvalues = {}
        hodmod._overlays(pt, {}, gd, hodmod.Stack(gd), None, [], None, {}, {}, {}, [], fvalues)
        check(fvalues == {}, "no feature values for a start that does not run the feature")
    raises(lambda: hodmod.build_patch(dict(cman, features=[]), mod_files), hodmod.PatchError,
           "card-icon-art's frames need the card-icon feature named (else its output is the mod's to serve)", "card-icon")


def card_manifest(opd_in, opd_out, page_in, page_out, character):
    build = {"kind": "card-icon-art", "params": CARD_PARAMS}
    return {"format": "hodmod", "format_version": 1, "id": "nathan-card", "uuid": "00000007-0000-4000-8000-000000000007", "version": 1, "title": "Card icon test",
            "needs": ["file-overlay", "sprite-edit", "card-icon"],
            "builds": [{"name": "wrexxial-v0.6.0-2d977c2", "family": "wrexxial"}],
            "overlays": [{"id": "card-opd", "target": "data/opd/menu/p_ui_equip0.opd",
                          "build": dict(build, output="p_ui_equip0.opd"), "expect_sha256": opd_in, "sha256": opd_out},
                         {"id": "card-page", "target": "data/opd/menu/f_ui_equip1a.csr",
                          "build": dict(build, output="f_ui_equip1a.csr"), "expect_sha256": page_in,
                          "sha256": page_out}],
            "features": [{"id": "card-icon", "families": ["wrexxial"], "settings": {"character": character}}]}


# =========================================================================== part 2: real files
def spike_params():
    """def_params, weapon_params and text_params of work/nathan_spike/build_install.py (the spike that was played),
    taken from its source (not imported: it imports the whole tool chain)."""
    src = open(os.path.join(SPIKE, "build_install.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("def_params", "weapon_params",
                                                                                  "text_params") or
            isinstance(n, ast.Assign) and all(isinstance(t, (ast.Name, ast.Tuple)) for t in n.targets) and
            not isinstance(n.value, ast.Call) or
            isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and getattr(n.value.func, "id", "") == "range"]
    from hodlib import chapterpack
    ns = {"chapterpack": chapterpack}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "build_install.py", "exec"), ns)  # noqa: S102
    return ns


def find_game():
    for g in GAMES:
        market = os.path.join(g, *MARKET_SUB)
        if not os.path.isdir(market) or not os.path.isdir(os.path.join(g, "assets", "data")):
            continue
        hits = [d for d in sorted(os.listdir(market)) if gamepaths.is_official(d) and
                os.path.isfile(os.path.join(market, d, "000info", "package15.dat"))]
        if len(hits) == 1:
            return os.path.join(g, "assets"), os.path.join(market, hits[0])
    return None, None


def ci_reader(game_data, simon):
    """read(game path) as the loader's (hodmod.Stack's): data/... from the game, dlc:15/data/... from Simon's
    package; names matched without case, as the game does; None for a missing file."""
    def read(rel):
        if rel.lower().startswith("dlc:"):
            if not rel.lower().startswith("dlc:15/"):
                return None
            p = os.path.join(simon, *rel[7:].split("/"))
        else:
            p = os.path.join(game_data, *rel.split("/"))
        if not os.path.isfile(p):
            folder, name = os.path.split(p)
            hit = [n for n in (os.listdir(folder) if os.path.isdir(folder) else []) if n.lower() == name.lower()]
            if not hit:
                return None
            p = os.path.join(folder, hit[0])
        with open(p, "rb") as f:
            return f.read()
    return read


def real(tmp):
    os.makedirs(tmp)
    game_data, simon = find_game()
    carried = {k: os.path.join(DIVE_KICK if "spike" in v else os.path.dirname(PORTRAIT) if "menu" in v else
                               os.path.dirname(CARD_PNG), v) for k, v in FILES.items()}
    missing = [p for p in [COTM_ZIP, os.path.join(SPIKE, "installed.json")] + list(carried.values()) if
               not os.path.isfile(p)]
    if game_data is None or missing:
        print("skip: real files are not here (%s)" % (missing[0] if missing else "a game with Simon's package 15"))
        return
    try:
        import PIL  # noqa: F401
    except ImportError:
        print("skip: Pillow is not installed (the menu art and the DSS art need it)")
        return
    print("     game %s, Simon's package %s" % (os.path.dirname(game_data), os.path.basename(simon)))
    rr._MEM.clear()
    read = ci_reader(game_data, simon)
    mod_files = {k: open(p, "rb").read() for k, p in carried.items()}
    installed = json.load(open(os.path.join(SPIKE, "installed.json"), encoding="utf-8"))
    pkg = installed["package"]
    print("     the loader's number for the spike's package: %d" % pkg)

    # the player's ROM, taken out of the zip by the loader's resources code
    with zipfile.ZipFile(COTM_ZIP) as z:
        member = [n for n in z.namelist() if n.lower().endswith(".gba")][0]
        rom_sha = sha(z.read(member))
    check(rom_sha == cn.COTM_SHA256, "the zip holds the USA ROM")
    block = rom_block(rom_sha)
    res = resources.Resources(os.path.join(tmp, "hodmods"), "nathan", block)
    res.extract("cotm", COTM_ZIP)
    check(res.status(deep=True)["ready"], "the ROM is taken into raw/ from the zip")

    sp = spike_params()
    simon_def, simon_w = read("dlc:15/data/player/player_simon.def"), read("dlc:15/data/item/weaponset_dlc15.dat")
    make = {"data/player/player_test12.def": {"kind": "def-clone", "params": sp["def_params"](sha(simon_def))},
            "data/item/weaponset_dlc%02d.dat" % pkg: {"kind": "table-row", "params": sp["weapon_params"](sha(simon_w))},
            "data/player/dllTest12.dll": {"kind": "nathan-module", "params": {}},
            "data/menu/": {"kind": "nathan-menu-art", "params": MENU_PARAMS},
            "data/opd/player/nathan/": {"kind": "cotm-nathan-art", "params": ART_PARAMS},
            "data/opd/weapon/wp/": {"kind": "cotm-nathan-art", "params": ART_PARAMS},
            "data/sound/": {"kind": "cotm-nathan-bank", "params": {}}}
    for lang in sp["NAME"]:
        make["data/text/textres%02d_%s.txrc" % (pkg, lang)] = {"kind": "text-bank", "params": sp["text_params"](lang)}
    blk = [{"id": "nathan", "title": "Nathan Graves", "built_package": pkg, "make": make,
            "player_module": {"dll": "data/player/dllTest12.dll", "guest": "data/player/dlltest12.dll", "code": "nathan"}}]
    spec = modpackage.parse(blk, mod_files)[0]
    from hodlib import playerhost
    hdir = os.path.join(tmp, "headers")
    t0 = time.perf_counter()
    old_headers, playerhost.HEADERS = playerhost.HEADERS, hdir
    try:
        files = modpackage.assemble(spec, mod_files, res, pkg, read, mod_id="nathan")
    finally:
        playerhost.HEADERS = old_headers
    t1 = time.perf_counter()
    print("     assembled %d files in %.1f s" % (len(files), t1 - t0))
    from nathanmodule import nathanmodule as nmod
    folder = os.path.join(hdir, "nathan", "nathan")
    written = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    check(written == sorted(nmod.HEADERS), "the module code's generated headers are written for the player module "
          "(%d)" % len(written))
    try:
        ex = nmod.extra(folder)
        check(bool(ex), "tools/nathanmodule's extra() takes them")
    except Exception as e:  # noqa: BLE001
        check(False, "tools/nathanmodule's extra() takes them (%s: %s)" % (type(e).__name__, e))
    prefix = "user/.../00000002/HoDGameMod_%02d/" % pkg
    spiked = {k[len(prefix):]: v for k, v in installed["installed"].items() if k.startswith(prefix) and
              not k.endswith("/mod.json")}
    same = [r for r in spiked if r in files and sha(files[r]) == spiked[r][1] and len(files[r]) == spiked[r][0]]
    differ = [r for r in spiked if r in files and r not in same]
    absent = [r for r in spiked if r not in files]
    new = sorted(r for r in files if r not in spiked)
    print("     %d of the spike's %d files are byte for byte the same; differ: %s; not made: %s; new: %s" % (
        len(same), len(spiked), differ[:3], absent[:3], new))
    body = "data/opd/player/nathan/p_nathan.opd"   # (made since with whole summon cores, 68eb579: the spike's has
    #                                                 the cut ones; test_cotm_dss_art checks it frame by frame)
    check(differ == [body] and not absent, "every file the spike installed (def, weapon table, text, module, DSS art, "
          "weapon sprites, menu art, package marker) is made byte for byte the same through modpackage.assemble, but "
          "the body sprite (summon cores whole since)")
    check(any(r.endswith("player_test12.def") for r in same) and "data/player/dllTest12.dll" in same and
          "data/menu/ui_face11.dds" in same and
          sum(r.startswith("data/opd/player/nathan/f_ndss") for r in same) >= 70,
          "among them the def, the module, the DSS art and the menu art")
    check(new == ["data/sound/VXJ_NATHN.xsb", "data/sound/VXJ_NATHN.xwb", "data/sound/VX_NATHN.xsb",
                  "data/sound/VX_NATHN.xwb"], "the sound banks are the only files the spike did not have")
    cna.verify(files["data/sound/VX_NATHN.xsb"], files["data/sound/VX_NATHN.xwb"], channels=1)
    check(True, "the banks verify (Dana's layout)")

    # nathan-dss.dat from the same run (reused from the cache), agreeing with its sprite
    t2 = time.perf_counter()
    outs, ins = rr.made("cotm-nathan-art", ART_PARAMS, rr.ResourceFiles(res.reader(), "cotm"), read,
                        res.reader().out_dir, files=mod_files)
    check(time.perf_counter() - t2 < 5 and outs["p_nathan.opd"] == files["data/opd/player/nathan/p_nathan.opd"],
          "the feature's data comes from the same run as the package's art (reused: %.2f s)" % (time.perf_counter() - t2))
    dat = outs["nathan-dss.dat"]
    got = nd.read_data(dat)
    c = dict(zip(nd.CONSTANTS, got["art"]["c"]))
    frames = len(ss.OpdDoc(outs["p_nathan.opd"]).frames)
    print("     nathan-dss.dat %d bytes sha256 %s; kAllDssEnd %d, p_nathan.opd %d frames" % (
        len(dat), sha(dat), c["kAllDssEnd"], frames))
    check(got["art"] is not None and c["kAllDssEnd"] == frames == installed["dss_art"]["frames"],
          "nathan-dss.dat reads as the proxy reads it; its frames are p_nathan.opd's (and the spike's)")
    check("dlc:15/data/opd/player/simon/p_simon.opd" in ins and "data/opd/skill/uy/p_uy00.opd" in ins,
          "the run's inputs are Simon's package files and the base game's Item Crash art")
    doc = ss.OpdDoc(outs["p_nathan.opd"])
    doc.frames = doc.frames[:-1]
    raises(lambda: rr._agree_nathan(dict(outs, **{"p_nathan.opd": doc.to_bytes()}), dat), rr.RecipeError,
           "data for a sprite of another run is refused", "disagree")
    raises(lambda: rr._agree_nathan({k: v for k, v in outs.items() if k != "f_ndss3.csr"}, dat), rr.RecipeError,
           "a gap in the DSS pages is refused", "one after another")
    raises(lambda: rr._agree_nathan(outs, dat[:-20]), (rr.RecipeError, nd.NathanDssError),
           "damaged data is refused")
    fake = types.SimpleNamespace(m={"overlays": [], "resources": block, "packages": [spec],
                                    "features": [{"id": "nathan-dss", "families": ["wrexxial"], "data": [
                                        {"file": "nathan-dss.dat", "build": dict(output="nathan-dss.dat",
                                                                                 kind="cotm-nathan-art",
                                                                                 params=ART_PARAMS), "sha256": sha(dat)}]}]},
                                 files=mod_files)
    run = hodmod._resource_run(fake, fake.m["features"][0]["data"][0]["build"],
                               types.SimpleNamespace(get=read), res.reader(), {})
    check(run["outputs"]["nathan-dss.dat"] == dat, "through the check's path (hodmod._resource_run) the package's "
          "files are claimed by its make and the data file by the feature")
    fake.m["packages"] = []
    raises(lambda: hodmod._resource_run(fake, fake.m["features"][0]["data"][0]["build"],
                                        types.SimpleNamespace(get=read), res.reader(), {}),
           hodmod.PatchError, "without the package, its art would be files the mod does not serve", "doesn't serve")
    text = hodmod.hub_settings_text("nathan-dss", {}, hodmod.nathan_dss_computed(pkg))
    check(nd.parse_settings(text)[0]["pair_text_first"] == (pkg * 4) << 24 | 0x0E0014,
          "nathan-dss.txt names package %d's text bank" % pkg)

    # another number: the def and text take it, the converted files are the same run
    t3 = time.perf_counter()
    spec2 = modpackage.parse([dict(blk[0], make={(k.replace("%02d" % pkg, "%02d" % pkg) if True else k): v
                                                 for k, v in make.items()})], mod_files)[0]
    files42 = modpackage.assemble(spec2, mod_files, res, 42, read)
    d = files42["data/player/player_test12.def"]
    check(all(d[o] == 42 * 4 for o in (8, 12, 16)) and "data/item/weaponset_dlc42.dat" in files42 and
          "data/text/textres42_en.txrc" in files42 and
          files42["data/opd/player/nathan/p_nathan.opd"] == files["data/opd/player/nathan/p_nathan.opd"],
          "at package 42: text ids and names take 42, the art is the same (%.1f s)" % (time.perf_counter() - t3))

    # card-icon-art on the game's own equipment sprite (Familiars first, then Nathan)
    rr._MEM.clear()
    opd = read("data/opd/menu/p_ui_equip0.opd")
    page = read("data/opd/menu/f_ui_equip1a.csr")
    r = ci.card_icon_from(lambda rel: read("data/" + rel), mod_files["files/card/card_slot_icon_source.png"])
    cman = card_manifest(sha(opd), sha(r["files"][ci.OPD_REL]), sha(page), sha(r["files"][ci.PAGE_REL]), 2)
    fam = hodmod.Patch(hodmod.build_patch(dict(cman, id="familiars-card"), mod_files))
    nat = hodmod.Patch(hodmod.build_patch(dict(cman, features=[{"id": "card-icon", "families": ["wrexxial"],
                                                                "settings": {"character": 12}}]), mod_files))
    stack = hodmod.Stack(game_data)
    notes, fv1 = [], {}
    out1, _ = hodmod._overlays(fam, {}, game_data, stack, None, notes, None, {}, {}, {}, ["card-icon"], fv1)
    check(not notes and fv1 == {"card-icon": {"card_frame": 180, "card_dim_frame": 181}},
          "card-icon-art on the game's p_ui_equip0.opd: the files tested, frames 180/181 (Dana's)")
    stack.commit(fam.id, {"plan": {"files": out1}})
    notes, fv2 = [], {}
    out2, _ = hodmod._overlays(nat, {}, game_data, stack, None, notes, None, {}, {}, {}, ["card-icon"], fv2)
    check(out2 == out1 and fv2 == fv1, "Nathan's card icon on Familiars' files: found, nothing changed, same frames")
    text = hodmod.hub_settings_text("card-icon", hodmod.merge_settings(
        "card-icon", [f["settings"] for p in (fam, nat) for f in p.m["features"]]), fv1["card-icon"])
    check(text.splitlines()[1:] == ["card_frame 180", "card_dim_frame 181", "character_1 2", "character_2 12"],
          "card-icon.txt for both mods")
    rr._MEM.clear()


if __name__ == "__main__":
    sys.exit(main())
