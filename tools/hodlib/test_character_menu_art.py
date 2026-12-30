"""Checks for the generic resource recipe kind character-menu-art (audit A4; resrecipes.py, nathan_menu_art.build).

  py -3 tools/hodlib/test_character_menu_art.py
Params checks always; with the game (recomps/gamefiles, read only) and Dana's portrait (work/cvhdmods_dl, as
test_nathan_menu_art): nathan-menu-art is character-menu-art with Simon's reference byte for byte, and another
reference (the base game's Jonathan, slot 0) makes four textures with the shared frame rule.
"""
import hashlib
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import gamepaths, hodmod, nathan_menu_art as nm, resrecipes as rr  # noqa: E402
from hodlib import gamefiles  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
GAME = gamefiles.GAME
EXE = os.path.join(GAME, "harmonyrecomp.exe")
CONTENT = os.path.join(GAME, "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
PORTRAIT = os.path.join(REPO, "work", "cvhdmods_dl", "x", "CVHDmods-main", "mods", "nathan", "art", "menu",
                        "nathan_menu_art.png")
FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def refused(p, part, what):
    try:
        rr.parse("character-menu-art", p)
    except rr.RecipeError as e:
        check(part in str(e), "%s (%s)" % (what, str(e)[:100]))
        return
    check(False, what + " (not refused)")


HIS = {k: list(v) for k, v in nm.CROPS.items()}
GOOD = {"files": {"portrait.png": "files/me/portrait.png"}, "reference": "dlc:15", "slot": 9, "seat": 13, "crops": HIS}


def params():
    print("-- params")
    p = rr.parse("character-menu-art", dict(GOOD, crops={"select": [0, 0, 1, 1], "panel": [0.1, 0.1, 0.5, 0.4],
                                                          "face": [0.2, 0.2, 0.4, 0.4]}))
    check(p["seat"] == 13 and p["reference"] == "dlc:15" and p["crops"]["panel"] == [0.1, 0.1, 0.5, 0.4],
          "parsed: seat, reference, crops")
    check(rr.capability("character-menu-art") == "packages" and rr.is_game("character-menu-art") and
          rr.package_folders("character-menu-art") == ("data/menu/",) and
          rr.carried("character-menu-art", p) == {"portrait.png": "files/me/portrait.png"},
          "capability packages, game files only, data/menu/, the portrait carried")
    check(rr.output("character-menu-art", p, "ui_face12.dds") == ("package", "data/menu/ui_face12.dds"),
          "outputs named for the seat (NN = seat - 1)")
    try:
        rr.output("character-menu-art", p, "ui_face11.dds")
        check(False, "another seat's name is not an output")
    except rr.RecipeError:
        check(True, "another seat's name is not an output")
    refused({k: v for k, v in GOOD.items() if k != "seat"}, "seat", "no seat: no default (Nathan's 12 was one)")
    refused(dict(GOOD, seat=16), "seat", "seat 16")
    refused(dict(GOOD, reference="dlc:99"), "reference", "a package that is not an official DLC")
    refused(dict(GOOD, reference="../menu"), "reference", "a reference that is not dlc:NN or base")
    refused(dict(GOOD, files={"portrait.png": "files/../x.png"}), "files", "a portrait path with ..")
    refused(dict(GOOD, crops={"select": [0, 0, 2, 1]}), "crops", "crops out of range")
    refused({k: v for k, v in GOOD.items() if k != "crops"}, "crops is missing", "no crops: nothing is guessed")
    refused(dict(GOOD, crops={k: v for k, v in HIS.items() if k != "face"}), "select, panel and face", "no box for the HUD's face")
    refused(dict(GOOD, crops=dict(HIS, hat=[0, 0, 1, 1])), "crops", "a box nobody knows")
    two = dict(GOOD["files"], **{"hud.png": "files/me/hud.png"})
    less = {k: v for k, v in HIS.items() if k != "face"}
    check(rr.parse("character-menu-art", dict(GOOD, files=two, crops=less))["files"] == two, "the HUD's face as a picture of its own")
    refused(dict(GOOD, files=two), "select and panel", "a HUD picture and a box for it")
    refused(dict(GOOD, files={"hud.png": "files/me/hud.png"}), "files", "no portrait")
    refused(dict(GOOD, extra=1), "params are", "an unknown key")


def game():
    print("-- with the game's files")
    if not (os.path.isfile(EXE) and os.path.isdir(CONTENT) and os.path.isfile(PORTRAIT)):
        print("skip: the game or Dana's portrait is not here")
        return
    stack = hodmod.Stack(hodmod.exe_game_data(EXE), None, CONTENT)

    def read(rel):
        rel = rel.replace("\\", "/").lower()
        return stack.original(rel if rel.startswith("dlc:") else "data/" + rel)
    portrait = open(PORTRAIT, "rb").read()
    old = rr.run("nathan-menu-art", {"files": {"nathan_menu_art.png": "files/x.png"}}, None, read,
                 {"nathan_menu_art.png": portrait})
    new = rr.run("character-menu-art", rr.parse("character-menu-art", dict(GOOD, seat=12)), None, read,
                 {"portrait.png": portrait})
    check(old == new and len(new) == 4, "nathan-menu-art = character-menu-art (dlc:15, slot 9, seat 12): byte for byte")
    for n, b in sorted(new.items()):
        print("     %-16s %7d bytes  sha256 %s" % (n, len(b), hashlib.sha256(b).hexdigest()[:16]))
    jon = rr.run("character-menu-art", rr.parse("character-menu-art", dict(GOOD, reference="base", slot=0)), None,
                 read, {"portrait.png": portrait})
    check(sorted(jon) == ["chara_SEL12.dds", "g_face12.dds", "ui_chara12.dds", "ui_face12.dds"],
          "Jonathan's reference (base, slot 0), seat 13: four textures named 12")
    for n in jon:
        ref = read("menu/%s00.dds" % n[:-6])
        check(jon[n][:128] == ref[:128] and len(jon[n]) == len(ref), "%s: the reference's header and size" % n)
    check(jon["ui_face12.dds"] != new["ui_face11.dds"], "another reference, another face panel (the shared frame rule)")
    try:
        rr.run("character-menu-art", rr.parse("character-menu-art", dict(GOOD, reference="dlc:15", slot=3)), None,
               read, {"portrait.png": portrait})
        check(False, "a slot the reference package does not hold is refused")
    except rr.RecipeError as e:
        check("not in the game" in str(e), "a slot the reference package does not hold is refused (%s)" % str(e)[:80])


    print("-- without any DLC")
    def bare(rel):   # (the same game with every DLC hidden)
        return None if rel.lower().startswith("dlc:") else read(rel)
    without = rr.run("character-menu-art", rr.parse("character-menu-art", dict(GOOD, seat=12)), None, bare, {"portrait.png": portrait})
    check(sorted(without) == sorted(new), "the four pictures are made")
    pixels = lambda files, n: np.asarray(nm._read_dds(files[n], n)[1]).astype(int)   # noqa: E731
    for n, most, count in (("chara_SEL11.dds", 0, 0), ("ui_chara11.dds", 0, 0), ("ui_face11.dds", 27, 1800), ("g_face11.dds", 255, 2)):
        d = np.abs(pixels(without, n) - pixels(new, n))
        check(d.max() <= most and (d.max(-1) > 0).sum() <= count, "%s: as with the Simon DLC (%d pixels differ, by %d at most)" % (n, (d.max(-1) > 0).sum(), d.max()))
    check(np.array_equal(nm.stored_frame_mask(), nm.frame_mask(read("dlc:15/data/menu/ui_face09.dds"), {s: read("menu/ui_face%02d.dds" % s) for s in nm.BASE_SLOTS})),
          "the stored frame is the one made from Simon's panel")
    old = rr.run("nathan-menu-art", {"files": {"nathan_menu_art.png": "files/x.png"}}, None, bare, {"nathan_menu_art.png": portrait})
    check(old == without, "nathan-menu-art the same way")
    jul = rr.run("character-menu-art", rr.parse("character-menu-art", dict(GOOD, reference="dlc:11", slot=3, seat=12)), None, bare, {"portrait.png": portrait})
    check(jul == without, "a portrait laid out like Julius gets the same layout")
    # (as the Mod Loader and Build a character read: made() refuses a missing file, and notes it, so that a DLC that comes later counts)
    asked = lambda hide: lambda path: None if hide and path.startswith("dlc:") else stack.original(path)   # noqa: E731
    p = rr.parse("character-menu-art", dict(GOOD, seat=12))
    out, inputs = rr.made("character-menu-art", p, None, asked(True), files={"files/me/portrait.png": portrait})
    check(out == without and inputs.get("dlc:15/data/menu/chara_sel09.dds", 1) is None, "made() makes them too, and notes the missing file")
    check(rr.made("character-menu-art", p, None, asked(False), files={"files/me/portrait.png": portrait})[0] == new, "once the DLC is there: made anew, from it")
    from hodlib import gamenames, hodmod2, sharedchars
    own = {(a["reference"], a["slot"]) for g in gamenames.names()["character"].values() if g.name != "axe-armor" for a in [
        sharedchars.menu_layout(hodmod2.Ref("game", "character", g.name, g.uuid, g.number))] if a["reference"] != "base"}
    check(nm.DLC_LAYOUTS == own, "DLC_LAYOUTS are the DLC characters'")
    for hidden, what in (("ui_face06.dds", "face panels"), ("chara_sel02.dds", "menu textures")):
        try:
            rr.run("character-menu-art", rr.parse("character-menu-art", dict(GOOD)), None, lambda rel: None if hidden in rel.lower() else bare(rel), {"portrait.png": portrait})
            check(False, "without the base game's %s: refused" % hidden)
        except rr.RecipeError as e:
            check(what in str(e), "without the base game's %s: refused (%s)" % (hidden, str(e)[:90]))


def main():
    params()
    game()
    print("\n%s" % ("%d failed" % len(FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
