"""Checks for hodlib/romweapon.py (the generic rom-weapon kind, docs/research/ROM_ART_RECIPES.md 11).

  py -3 tools/hodlib/test_romweapon.py     params and plumbing; then, with the SotN USA CHD in the checkout's root and the
                                           older PC build (read only), the Shield Rod's sprite byte for byte as
                                           sotn_sprites.rod_sprite makes it, through rom-weapon and the old kind
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import resrecipes, romweapon  # noqa: E402
from hodlib import gamefiles  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
CHD = os.path.join(ROOT, "Castlevania - Symphony of the Night (USA).chd")
EXE = gamefiles.EXE
FAILS = []


def check(cond, what):
    print("  %s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def refused(fn, part, what):
    try:
        fn()
    except (romweapon.RomWeaponError, resrecipes.RecipeError) as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (not refused)")


def rod_params(**kw):
    with open(os.path.join(HERE, "rom_art", "shield_rod_sprite.json"), encoding="utf-8") as f:
        return dict(json.load(f), sprite_id=0x1B, package=2, **kw)


def synthetic():
    print("-- params and plumbing")
    p = resrecipes.parse("rom-weapon", rod_params())
    check(p["animations"] == 0x8017AC28 and p["slot"] == 7 and p["palette"] == "C_ARSW03.COL",
          "the Shield Rod's params: a hex address read as a number")
    check(resrecipes.rom_of("rom-weapon", p) == {"kind": "ps1-disc", "game_code": "SLUS_00067",
                                                 "inputs": ("BIN/WEAPON0.BIN",), "fallback": False,
                                                 "capability": "sotn-convert"} and
          resrecipes.capability("rom-weapon", p) == "sotn-convert" and resrecipes.carried("rom-weapon", p) == {} and
          resrecipes.package_folders("rom-weapon", p) == () and "rom-weapon" not in resrecipes.PACKAGE_KINDS,
          "rom-weapon: the disc's WEAPON0.BIN, sotn-convert, nothing carried, no package folders")
    base = resrecipes.parse("rom-weapon", {k: v for k, v in rod_params().items() if k != "package"})
    check(resrecipes.output("rom-weapon", p, "T_ARSW1BB.CSR") == ("file", "dlc:02/data/opd/weapon/ar/T_ARSW1BB.CSR", True)
          and resrecipes.output("rom-weapon", base, "P_ARSW1B.OPD") == ("file", "data/opd/weapon/ar/P_ARSW1B.OPD", True),
          "outputs: new files in the package's weapon folder, or the base game's without a package")
    refused(lambda: resrecipes.output("rom-weapon", p, "P_ARSW1C.OPD"), "does not make", "another sprite id's file")
    good = rod_params()

    def bad(change, part, what):
        q = dict(good)
        change(q)
        refused(lambda: resrecipes.parse("rom-weapon", q), part, what)
    bad(lambda q: q.update(rom="YR9E"), "game code", "a ROM without a weapon reader")
    bad(lambda q: q.update(slot=64), "slot", "a slot past WEAPON0.BIN")
    bad(lambda q: q.update(slot=True), "slot", "a boolean slot")
    bad(lambda q: q.update(animations="0x80000000"), "animations", "an address outside the slot's code")
    bad(lambda q: q.update(animations="0x8017CFF8"), "animations", "records running past the code")
    bad(lambda q: q.update(count=0), "count", "no records")
    bad(lambda q: q.update(template="../x.opd"), "template", "a path with ..")
    bad(lambda q: q.update(template="opd/weapon/ar/P_ARSW04.CSR"), "template", "a template that isn't an .opd")
    bad(lambda q: q.update(page_header="dlc:77/data/opd/x.csr"), "official DLC", "a DLC that isn't official")
    bad(lambda q: q.update(sprite_id=256), "sprite_id", "a sprite id past 255")
    bad(lambda q: q.update(package=5), "package", "a package that isn't official")
    bad(lambda q: q.update(palette=["x"]), "palette", "a palette that isn't a name")
    bad(lambda q: q.pop("slot"), "needs slot", "a missing key")
    bad(lambda q: q.update(extra=1), "unknown key", "an unknown key")


def golden():
    print("-- the Shield Rod's sprite from the disc")
    if not (os.path.isfile(CHD) and os.path.isfile(EXE)):
        print("skip: no SotN USA CHD or older PC build here")
        return
    from hodlib import dumps, hodmod
    from hodlib import sotn_sprites as ss
    read = ss.folder_reader(os.path.join(hodmod.exe_game_data(EXE), "data"))
    d = dumps.open_dump(CHD, "ps1-disc")
    try:
        disc = resrecipes.DiscFiles(d)
        old = ss.rod_sprite(disc, read, 0x1B)
        new = resrecipes.run("rom-weapon", resrecipes.parse("rom-weapon", rod_params()), disc, read)
        check(sorted(new) == sorted(old) and all(new[k] == old[k] for k in old),
              "rom-weapon (shield_rod_sprite.json): rod_sprite's bytes (%s)" % ", ".join(sorted(new)))
        wrapped = resrecipes.run("sotn-rod-sprite", {"sprite_id": 0x1B, "package": 2}, disc, read)
        check(wrapped == new, "sotn-rod-sprite (the thin wrapper): the same files")
        refused(lambda: resrecipes.run("rom-weapon", resrecipes.parse("rom-weapon", rod_params(palette="C_X.COL")),
                                       disc, read), "names C_ARSW03.COL", "a template naming another palette")
    finally:
        d.close()


def main():
    synthetic()
    golden()
    print("\n%s" % ("FAILED: %d" % len(FAILS) if FAILS else "all ok"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
