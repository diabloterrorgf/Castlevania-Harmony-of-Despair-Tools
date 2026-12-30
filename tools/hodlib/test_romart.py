"""Checks for the generic ROM art kind rom-sprite (hodlib/romart.py, docs/research/ROM_ART_RECIPES.md).

  python tools/hodlib/test_romart.py

Synthetic: the params' checks (what a mod can't name), normalised params parse again, resrecipes' param-aware
helpers (rom_of, inputs, capability, output, carried, package_folders, source_of).
Golden (the player's own files, read only; skipped when absent): the canned recipes hodlib/rom_art/*.json give,
byte for byte, what today's converters give:
  Refectio and Arma Custos   ooe_glyphs.refectio_files / arma_custos_files from the Order of Ecclesia (USA) zip in
                             the checkout's root, in the dev game's rbc08 container
  Refectio's generated art   the fallback (carried PNG pages + raw frames) against ooe_glyphs.refectio_files(None)
  the Poison Worm            cotm_enemy_art (body, shot, soul, Compendium picture as cotm-worm-art names them) from the
                             Circle of the Moon (USA) zip and the dev game's official DLC 04
and the old kinds (now thin wrappers) give the same files as before. Nothing is written but nothing at all: every
file is compared in memory.
"""
import copy
import hashlib
import io
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import cotm_enemy_art as ea, dumps, gamepaths, hodmod, ooe_glyphs as og, resrecipes, romart  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []
GAME = gamefiles.GAME
EXE = os.path.join(GAME, "harmonyrecomp.exe")
CONTENT = os.path.join(GAME, "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
OOE_ZIP = os.path.join(REPO, "Castlevania - Order of Ecclesia (USA) (En,Fr).zip")
COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
CANNED = os.path.join(HERE, "rom_art")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what):
    try:
        fn()
    except (romart.RomArtError, resrecipes.RecipeError) as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


def sha(b):
    return hashlib.sha256(b).hexdigest()[:16]


def load(name):
    with open(os.path.join(CANNED, name), encoding="utf-8") as f:
        return json.load(f)


def same(a, b, what):
    diff = sorted(n for n in set(a) | set(b) if a.get(n) != b.get(n))
    check(sorted(a) == sorted(b) and not diff, "%s: byte for byte (%d files%s)" % (
        what, len(b), "; differ: " + ", ".join(diff[:6]) if diff else ""))


# ------------------------------------------------------------------------------------------------ synthetic

def minimal():
    return {"rom": "AAME", "sources": {"e": {"format": "cotm-enemy", "enemy": 7}},
            "template": {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd",
                         "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
                         "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"},
            "sprites": [{"opd": "p_Mine.opd", "pages": "f_Mine", "col": "c_Mine.col", "to": "package:data/enemy/Mine/",
                         "frames": [{"src": "e", "frame": 0}, {"src": "e", "frame": 1, "ops": [["flip", "x"]]}],
                         "palettes": [{"src": "e"}]}]}


def synthetic():
    print("-- params")
    for n in ("refectio.json", "arma_custos.json", "cotm_worm.json"):
        p = romart.parse(load(n))
        check(romart.parse(json.loads(json.dumps(p))) == p, "%s: parses, and its normalised params parse the same" % n)
    p = romart.parse(minimal())
    check(romart.rom_spec(p) == {"kind": "gba-rom", "game_code": "AAME", "inputs": ("@0x0:8388608",),
                                 "fallback": False, "capability": "cotm-convert", "game_codes": ("AAME", "AAMP")},
          "a CotM recipe reads the whole ROM (of the USA release or the European one, which keeps its offsets)")
    q = romart.parse(load("refectio.json"))
    check(romart.rom_spec(q)["inputs"] == og.REFECTIO_INPUTS and romart.rom_spec(q)["fallback"] and
          romart.rom_spec(q)["capability"] == "ooe-convert", "Refectio's inputs are today's (files, palette range)")
    check(romart.carried(q) == {"files/refectio_gen_%d.png" % k: "files/refectio_gen_%d.png" % k for k in range(4)},
          "Refectio's fallback reads its four carried pages")
    outs = romart.outputs(p)
    check(outs["p_Mine.opd"] == ("package", "data/enemy/Mine/p_Mine.opd") and "f_Mine_1.csr" in outs,
          "outputs: package paths, a stem's pages")

    def bad(change, part, what):
        m = minimal()
        change(m)
        refused(lambda: romart.parse(m), part, what)
    bad(lambda m: m.update(rom="ACVZ"), "rom is", "an unknown game code")
    bad(lambda m: m["sources"]["e"].update(format="ooe-sprite"), "format is", "a format of another ROM")
    bad(lambda m: m["sources"].update(x={"format": "cotm-sheet", "parts": "0x7FFFFF", "script": "0x900000",
                                          "tiles": 0, "tiles_size": 64, "palette": 0}), "offset in the ROM",
        "an offset past the 8 MB ROM")
    bad(lambda m: m["template"].update(opd="opd/../../x.opd"), "a path", "a template path with ..")
    bad(lambda m: m["sprites"][0].update(to="file:data/sound/"), "to is", "a game folder outside opd/ and enemy/")
    bad(lambda m: m["sprites"][0].update(to="package:../x/"), "to is", "a package folder outside data/")
    bad(lambda m: m["sprites"][0]["frames"][1].update(ops=[["tilt", 30]]), "an op is", "an op with a missing argument")
    bad(lambda m: m["sprites"][0]["frames"][1].update(ops=[["scale", 100]]), "scale", "a scale past 8")
    bad(lambda m: m["sprites"][0].update(frame_count=3), "frame_count", "frame_count that doesn't match")
    bad(lambda m: m["sprites"][0].update(col="p_Mine.opd"), "col", "a col that isn't a .col")
    bad(lambda m: m["sprites"][0].update(col="c_rusty_bird.col"), "11-character slot",
        "a col name longer than the sprite's 11-character palette slot (it failed only at the run before)")
    check(romart.parse(dict(minimal(), sprites=[dict(minimal()["sprites"][0], col="c_Mine1.col")]))["sprites"][0]["col"]
          == "c_Mine1.col", "a col name of 11 characters parses")
    bad(lambda m: m["sprites"].append(dict(m["sprites"][0])), "twice", "the same output twice")
    bad(lambda m: m["sprites"][0]["frames"].append({"src": "e", "anim": 0, "step": 0}), "anim/step only",
        "anim/step on a CotM source")
    bad(lambda m: m["sprites"][0]["frames"].append({"band_of": 0, "band": 0, "bands": 2}), "pack pages",
        "band_of in a rows sprite")
    bad(lambda m: m.update(fallback={}), "required source", "a fallback with package outputs")
    bad(lambda m: m.update(extra=1), "unknown keys", "an unknown key")
    bad(lambda m: m["sprites"][0].update(anims={"count": 2, "tail": 1, "set": {"0": [[0, 4]]}}), "default",
        "anims without a default for every animation")
    bad(lambda m: m["sprites"][0].update(anims={"count": 1, "tail": 1, "default": [[5, 4]]}), "a step is",
        "an animation step past the frames")
    bad(lambda m: m["sprites"][0].update(pages="f_" + "x" * 40), "pages", "a page stem too long for the page slot")
    big = minimal()
    big["sprites"][0]["frames"] = [{"src": "e", "frame": 0, "ops": [["scale", 8], ["scale", 8]]}]
    pb = romart.parse(big)
    refused(lambda: romart.apply_ops((0, 0, 32, 32, [1] * 1024), pb["sprites"][0]["frames"][0]["ops"]), "pixels a side",
            "an image scaled past 512 px a side")
    refused(lambda: romart.apply_ops((0, 0, 400, 400, [1] * 160000), [["tilt", 45, 0.125]]), "too large",
            "a turn of an image too large")

    refused(lambda: romart.compose([(0, 0, 8, 8, [1] * 64), (60000, 60000, 8, 8, [1] * 64)]), "over 512",
            "a frame whose parts lie far apart is refused before it is drawn")
    refused(lambda: romart.compose([(0, 0, 8, 8, [1] * 64)] * 300), "parts", "a frame of too many parts")
    m = minimal()
    m["sprites"].append(dict(m["sprites"][0], opd="p_Two.opd", col="c_Two.col", pages=["f_Mine_1.csr"]))
    refused(lambda: romart.parse(m), "twice", "a page name another sprite's stem gives")

    print("-- a sprite's own animations (hodlib/moveart.py)")
    OWN = {"move_art.json": "files/me/move_art.json", "slash.png": "files/me/slash.png"}

    def with_own(own):
        m = minimal()
        m["sprites"][0].update(anims={"count": 1, "tail": 0, "default": [[0, 4]]}, own=own)
        return m
    po = romart.parse(with_own(OWN))
    outs = romart.outputs(po)
    check(po["sprites"][0]["own"] == OWN and romart.parse(json.loads(json.dumps(po))) == po and
          set(romart.carried(po)) == set(OWN.values()) and
          outs["f_Minem00.csr"] == ("package", "data/enemy/Mine/f_Minem00.csr"), "parsed, carried, its pages named")
    for own, what in (({"slash.png": "files/me/slash.png"}, "no spec"), ({"move_art.json": "files/a"}, "no picture"),
                      (dict(OWN, **{"a b.png": "files/x"}), "a bad animation name"),
                      (dict(OWN, **{"slash.png": "files/../x.png"}), "a path with .."),
                      (dict(OWN, **{"slash.png": 5}), "a path that is a number"), (["x"], "a list")):
        refused(lambda: romart.parse(with_own(own)), "own is", "own: " + what)
    bad(lambda m: m["sprites"][0].update(own=OWN), "own needs", "own animations on a sprite without anims")

    print("-- resrecipes (rom-sprite)")
    for bad_value in ({"rom": []}, dict(minimal(), sources={"e": {"format": []}}),
                      dict(minimal(), sprites=[dict(minimal()["sprites"][0], frames=[{"src": ["e"], "frame": 0}])])):
        refused(lambda: resrecipes.parse("rom-sprite", bad_value), "rom-sprite:", "a list where a name goes: a "
                                                                                  "RecipeError, not a traceback")
    rp = resrecipes.parse("rom-sprite", minimal())
    check(resrecipes.capability("rom-sprite", rp) == "cotm-convert" and
          resrecipes.inputs("rom-sprite", rp) == (resrecipes.COTM_ROM,) and
          resrecipes.source_kind("rom-sprite", rp) == "gba-rom" and not resrecipes.fallback("rom-sprite", rp) and
          resrecipes.package_folders("rom-sprite", rp) == ("data/enemy/Mine/",) and
          resrecipes.carried("rom-sprite", rp) == {} and "rom-sprite" in resrecipes.PACKAGE_KINDS,
          "capability, inputs, source kind, fallback, package folders, carried from the params")
    check(resrecipes.output("rom-sprite", rp, "c_Mine.col") == ("package", "data/enemy/Mine/c_Mine.col"),
          "output: a package file")
    refused(lambda: resrecipes.output("rom-sprite", rp, "p_Other.opd"), "does not make", "output: a name it doesn't make")
    refused(lambda: resrecipes.parse("rom-sprite", {"rom": "AAME"}), "rom-sprite:", "parse: params checked by romart")
    refused(lambda: resrecipes.inputs("rom-sprite"), "params", "inputs without params")
    spec = {"sources": [{"id": "cotm", "kind": "gba-rom", "required": True, "accept": [{"game_code": "AAME"}]}],
            "files": [{"from": "cotm", "get": {"offset": 0, "size": 8 << 20}}]}
    check(resrecipes.source_of(spec, "rom-sprite", rp) == "cotm", "source_of: the ROM source with the whole ROM")
    spec["sources"][0]["accept"][0]["game_code"] = "AAMJ"
    check(resrecipes.source_of(spec, "rom-sprite", rp) is None, "source_of: not a source of another game code")
    check(hodmod.RECIPES["rom-sprite"] == "rom-convert" and hodmod.recipe_capability("rom-sprite", rp) == "cotm-convert"
          and hodmod.recipe_capability("ooe-refectio-art", {}) == "ooe-convert", "hodmod: the kind's capability is "
                                                                               "its ROM's")


# ------------------------------------------------------------------------------------------------ golden

def game_reader():
    if not os.path.isfile(EXE) or not os.path.isdir(CONTENT):
        return None
    gd = hodmod.exe_game_data(EXE)
    stack = hodmod.Stack(gd, None, CONTENT)

    def read(rel):   # (as resrecipes.made's: a path under data/, or an official DLC's dlc:NN/data/...)
        rel = rel.replace("\\", "/").lower()
        return stack.original(rel if rel.startswith("dlc:") else "data/" + rel)
    return read


def golden_ooe(read):
    print("-- Order of Ecclesia: Refectio, Arma Custos")
    gen_old = og.refectio_files(None, read)
    p = romart.parse(load("refectio.json"))
    files = {n: open(os.path.join(CANNED, n.rpartition("/")[2]), "rb").read() for n in romart.carried(p)}
    same(gen_old, romart.run(p, None, read, files), "Refectio's generated art: the carried fallback")
    if not os.path.isfile(OOE_ZIP):
        print("skip: the Order of Ecclesia (USA) zip is not here (%s)" % OOE_ZIP)
        return
    d = dumps.open_dump(OOE_ZIP, "nds-rom")
    try:
        rom = resrecipes.RomFiles(d)
        rfx_old = og.refectio_files(rom, read)
        acx_old = og.arma_custos_files(rom, read)
        rfx = romart.run(p, rom, read, files)
        acx = romart.run(romart.parse(load("arma_custos.json")), rom, read)
        same(rfx_old, rfx, "Refectio from the ROM: refectio.json")
        same(acx_old, acx, "Arma Custos from the ROM: arma_custos.json")
        check(romart.run(romart.parse(load("arma_custos.json")), None, read) == {}, "Arma Custos without the ROM: nothing")
        for n, b in sorted(list(rfx.items()) + list(acx.items())):
            print("     %-14s %7d bytes  sha256 %s" % (n, len(b), sha(b)))
        same(rfx_old, resrecipes.run("ooe-refectio-art", dict(og.REFECTIO_LAYOUT), rom, read),
             "ooe-refectio-art (the thin wrapper) from the ROM")
        same(acx_old, resrecipes.run("ooe-arma-custos-art", dict(og.ARMA_LAYOUT), rom, read),
             "ooe-arma-custos-art (the thin wrapper) from the ROM")
        same(gen_old, resrecipes.run("ooe-refectio-art", dict(og.REFECTIO_LAYOUT), None, read),
             "ooe-refectio-art without the ROM: Dana's generated art")
        rp = resrecipes.parse("rom-sprite", load("refectio.json"))
        same(rfx_old, resrecipes.run("rom-sprite", rp, rom, read, files), "resrecipes.run rom-sprite (refectio.json)")
        outs, _inputs = resrecipes.made("rom-sprite", rp, rom, lambda path: read(path[5:] if path.startswith("data/")
                                                                                   else path), files=files)
        same(rfx_old, outs, "resrecipes.made rom-sprite (refectio.json)")
    finally:
        d.close()


def golden_cotm(read):
    print("-- Circle of the Moon: the Poison Worm")
    if not os.path.isfile(COTM_ZIP):
        print("skip: the Circle of the Moon (USA) zip is not here (%s)" % COTM_ZIP)
        return
    with zipfile.ZipFile(COTM_ZIP) as z:
        rom_bytes = z.read(next(n for n in z.namelist() if n.lower().endswith(".gba")))

    class Rom:
        def read_file(self, key):
            if key != resrecipes.COTM_ROM:
                raise KeyError(key)
            return rom_bytes

        def sha256(self, key):
            return hashlib.sha256(self.read_file(key)).hexdigest()
    rom = Rom()
    dlc4 = lambda rel: read("dlc:04/data/" + rel)  # noqa: E731
    stem, shot, soul = resrecipes.COTM_STEMS["DLL_PWorm"]
    b = ea.build(rom_bytes, dlc4, stem=stem, shot_stem=shot)   # (today's cotm-worm-art, as it ran before this step)
    old = dict(b["sprites"])
    own = ea.soul_sprite(rom_bytes, dlc4, stem=soul)
    old["p_%ss.opd" % stem] = own.pop("p_%ss.opd" % soul)
    old["f_%s.csr" % soul], old["c_%s.col" % soul] = old["f_%s.csr" % stem], old["c_%s.col" % stem]
    old["DLL_PWorm.png"] = resrecipes._png(ea.compendium_canvas(rom_bytes))
    new = romart.run(romart.parse(load("cotm_worm.json")), rom, read)
    same(old, new, "the Poison Worm: cotm_worm.json")
    for n, x in sorted(new.items()):
        print("     %-14s %7d bytes  sha256 %s" % (n, len(x), sha(x)))
    same(old, resrecipes.run("cotm-worm-art", {}, rom, read), "cotm-worm-art (the thin wrapper)")


def notes():
    print("-- the fallback's note (audit A8: the loader's words for the no-ROM art come from the mod)")
    p = resrecipes.parse("rom-sprite", load("refectio.json"))
    check(resrecipes.fallback_note("rom-sprite", p) == "Dana's generated art for the Refectio glyph",
          "refectio.json: its note")
    check(resrecipes.fallback_note("rom-sprite", resrecipes.parse("rom-sprite", load("arma_custos.json"))) is None and
          resrecipes.fallback_note("cotm-nathan-bank", {}) is None, "no note: None (and None for other kinds)")
    for bad in ("", "x" * 121, "<b>bold</b>", "line" + chr(10) + "break", 5):
        raw = load("refectio.json")
        raw["fallback"]["note"] = bad
        refused(lambda: resrecipes.parse("rom-sprite", raw), "note", "a note that isn't 1-120 plain characters (%r)"
                % (bad if not isinstance(bad, str) else bad[:12]))


def main():
    synthetic()
    notes()
    read = game_reader()
    if read is None:
        print("skip: the older PC build is not here (%s): the golden checks need its rbc08 files and DLC 04" % EXE)
    else:
        golden_ooe(read)
        golden_cotm(read)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
