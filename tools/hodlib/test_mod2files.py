"""Offline tests of format 2's options and replaced game files (hodlib/mod2files.py): what the reader takes and refuses, what
the Mod Loader's scan makes of them on a made-up game, and our own Charlotte and Yoko moves and Dana's fonts and shield
sprites written in format 2, on the real game where it is here (skipped, and said so, where it isn't).

  py -3 tools/hodlib/test_mod2files.py
"""
import copy
import hashlib
import json
import os
import struct
import sys
import tempfile
import zipfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod, hodmod, hodmod2, itemslots, mod2check, modcheck, recipes, testmods2  # noqa: E402
from hodlib import test_mod2check as base  # noqa: E402

FAILS = base.FAILS
check, uid = base.check, testmods2.uid
ZERO = "0" * 64
SCRIPT = {"files/a.lua": b'local o = hod.data("options")\n'}
SHAPES = [{"id": "size", "choices": [{"value": "big"}, {"value": "small", "label": "Small"}], "default": "big"}]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def mod(mid="files-mod", scripts=True, **keys):
    m = {"format": "hodmod", "format_version": 2, "uuid": uid(mid), "id": mid, "title": mid.title()}
    if scripts:
        m["scripts"] = [{"id": "a", "lua": "files/a.lua"}]
    return dict(m, **keys)


def error(m, files=()):
    try:
        hodmod2.parse(m, tuple(SCRIPT) + tuple(files))
    except hodmod2.Mod2Error as e:
        return str(e)
    return None


def over(oid="x", target="data/menu/x.dds", **k):
    return dict({"id": oid, "target": target, "file": "files/x.dds", "expect_sha256": ZERO, "sha256": ZERO}, **k)


def recipe(kind, params=None, target="data/arc/font.arc", **k):
    o = over(target=target, build=dict({"kind": kind}, **({} if params is None else {"params": params})), **k)
    del o["file"]
    return o


def test_reader():
    print("-- reader")
    e = hodmod2.parse(mod(options=SHAPES, overlays=[over(enabled_if="size=small"), recipe("font-glyphs", {"set": "arrows"}, oid="f")]),
                      list(SCRIPT) + ["files/x.dds"]).extra
    check(e.options[0]["choices"] == [{"value": "big", "label": "big"}, {"value": "small", "label": "Small"}], "options, as format 1")
    check([o["id"] for o in e.overlays] == ["x", "f"] and e.overlays[0]["if"] == [("size", "small")], "overlays and their conditions")
    check("file-overlay" in e.needs and "table-edit" in e.needs, "what its recipes need is worked out: %s" % (e.needs,))
    check(hodmod2.parse(mod()).extra is None, "nothing here: no extra")
    check(hodmod2.parse(mod(overlays=[over()])).extra is not None, "files not given: not looked for")
    for what, m, words in (
            ("a chest recipe", mod(overlays=[recipe("chest-items", {})]), "loot.chests"),
            ("a table row", mod(overlays=[recipe("table-row", {"first": 5})]), '"items"'),
            ("an icon sheet", mod(overlays=[recipe("item-icon-art", {})]), '"icon"'),
            ("a weapon sprite", mod(overlays=[recipe("sotn-rod-sprite", {"sprite_id": 27, "package": 2})]), '"art"'),
            ("a glyph set that is a list", mod(overlays=[recipe("font-glyphs", {"set": []})]), "font-glyphs: {set"),
            ("no such recipe", mod(overlays=[recipe("nope", {})]), "a recipe: opd-append"),
            ("a missing file", mod(overlays=[over(file="files/y.dds")]), "must be in the patch"),
            ("a bad hash", mod(overlays=[over(sha256="12")]), "64 hex digits"),
            ("an unknown option", mod(overlays=[over(enabled_if="color=red")]), "the option color"),
            ("an unknown choice", mod(options=SHAPES, overlays=[over(enabled_if="size=tiny")]), "no choice 'tiny'"),
            ("the Debug switch's id", mod(options=[dict(SHAPES[0], id="behaviour-debug")]), "adds this option itself"),
            ("a default that isn't a choice", mod(options=[dict(SHAPES[0], default="x")]), "a default among them"),
            ("data named options", mod(data={"options": "files/o.json"}), "writes this one itself"),
            ("no resources", mod(overlays=[recipe("sotn-shield-spells", {}, "data/opd/weapon/ar/p_arsh00.opd")]), "{kind, params, output}"),
            ("made data without resources", mod(data={"art": {"build": {"kind": "sotn-familiar-art", "params": {"behaviour": True},
                                                                       "output": "art.json"}, "sha256": ZERO}}), "resources"),
            ("bins that aren't a .bin", mod(bins={"a": "files/x.dds"}), "a .bin file"),
            ("bins without a script", mod(scripts=False, bins={"a": "files/x.bin"}), "only scripts use it"),
            ("a kind that is a list", mod(bins={"a": {"build": {"kind": ["a"], "params": {}}, "sha256": ZERO}}), "a resource recipe"),
            ("a kind that is an object", mod(data={"a": {"build": {"kind": {"a": 1}}, "sha256": ZERO}}), "a resource recipe"),
            ("overlays that aren't a list", mod(overlays={}), "a list of objects")):
        why = error(m, ("files/x.dds", "files/x.bin", "files/o.json"))
        check(why and words in why, "%s: %s" % (what, why))


def charlotte(motions):
    return [{"id": "game:character/charlotte", "motions": motions}]


def test_motions():
    print("-- motions")
    app = recipe("opd-append", None, "data/opd/player/tpf/p_tpf.opd", oid="frames", enabled_if="size=big")
    app["build"].update(frames=[{"copy": 1, "boxes": []}], anims=[{"like": 0, "keys": [["new:0", 4]]}])
    anim = {"size=big": {"overlay": "frames", "new_anim": 0}, "size=small": 16}
    m = mod(options=SHAPES, overlays=[app], characters=charlotte([{"action": 45, "anim": anim}]))
    e = hodmod2.parse(m, tuple(SCRIPT)).extra
    check(e.motions == ({"base": "charlotte", "action": 45, "anim": anim},), "a game character's motion")
    p = hodmod.Patch(testmods2.pack(m, SCRIPT))
    check(p.m["mod2_problem"] is None and p.m["behaviour"]["motions"], "the script engine's block has it (%s)" % p.m["mod2_problem"])
    for what, motion, words in (("an overlay it doesn't have", {"action": 45, "anim": {"overlay": "no", "new_anim": 0}}, "no is not one"),
                                ("an animation it doesn't add", {"action": 45, "anim": {"overlay": "frames", "new_anim": 1}}, "adds 1"),
                                ("an unknown choice", {"action": 45, "anim": {"size=no": 3}}, "no choice"),
                                ("a base", {"base": "yoko", "action": 45, "anim": 3}, "a list of")):
        why = error(dict(m, characters=charlotte([motion])))
        check(why and words in why, "%s: %s" % (what, why))
    why = error(dict(m, scripts=[], characters=charlotte([{"action": 45, "anim": 3}])))
    check(why and "need a script" in why, "without a script: %s" % why)


@base.in_tmp
def test_scan(tmp):
    ld = base.Loader(tmp)
    stock, new = b"the game's", b"the mod's"
    path = os.path.join(ld.gd, "data", "menu", "x.dds")
    os.makedirs(os.path.dirname(path))
    with open(path, "wb") as f:
        f.write(stock)
    table = os.path.join(ld.gd, "data", "player", itemslots.KINDS["weapon"].set + ".dat")
    with open(table, "rb") as f:
        rows = f.read()
    files = dict(SCRIPT, **{"files/x.dds": new, "files/b.bin": b"\1\2"})
    m = mod(options=SHAPES, bins={"shapes": "files/b.bin"},
            overlays=[over(enabled_if="size=small", expect_sha256=sha(stock), sha256=sha(new))])
    ld.put((m, files))
    mods, st = ld.scan()
    got = mods["files-mod"]
    check(got["status"] == "compatible" and not st.data, "the first choice: no file (%s)" % got["reason"])
    check([o["id"] for o in got["options"]] == ["size", "behaviour-debug"], "its options are on the page")
    ld.store["hodmods.json"]["files-mod"]["options"] = {"size": "small"}
    mods, st = ld.scan()
    got = mods["files-mod"]
    check(st.data == {"data/menu/x.dds": new} and got["status"] == "compatible", "the other choice: the mod's file is served")
    _id, b, carried, _debug = ld.m.behaviour_mods([got])[0]
    out = behaviourmod._mod_out("files-mod", b, carried, False, None, True)
    check(json.loads(out["options.json"]) == {"size": "small", hodmod.OPTIONS_SYSTEM: hodmod.system_name()}, "the script reads the choice and the system's name")
    check(out["shapes.bin"] == b"\1\2", "its .bin file")
    with open(path, "rb") as f:
        check(f.read() == stock, "the game's own file stays")
    other = copy.deepcopy(m)
    other.update(uuid=uid("second"), id="second", options=[], bins={})
    del other["overlays"][0]["enabled_if"]
    ld.put((other, files))
    check("replaces the whole file" in ld.scan()[0]["second"]["reason"], "two mods with one file: the lower one is refused")
    grown = rows + bytes(itemslots.KINDS["weapon"].size)
    for mid, data, ok in (("same-rows", rows[:-1] + b"\1", True), ("more-rows", grown, False)):
        t = mod(mid, overlays=[over(target="data/player/" + os.path.basename(table), expect_sha256=sha(rows), sha256=sha(data))])
        r = ld.put((t, dict(files, **{"files/x.dds": data}))).scan()[0][mid]
        check((r["status"] == "compatible") == ok and (ok or "other rows" in r["reason"]), "%s: %s" % (mid, r["reason"]))
    ld.m._game_data = lambda cfg: None
    r = ld.scan()[0]["same-rows"]
    check(r["status"] == "incompatible" and "data folder was not found" in r["reason"], "the game's folder is gone: said, no crash (%s)" % r["reason"])


def dana(name):
    with zipfile.ZipFile(os.path.join(TOOLS, "dana_mods", name + ".hodmod")) as z:
        return json.loads(z.read("hodmod.json"))


@base.in_tmp
def test_dana(tmp):
    """The overlays and made files of Dana's Familiars and Shield Rod that have no other form read as they stand."""
    ld = base.Loader(tmp)
    m = dana("shield-rod")
    ov = [o for o in m["overlays"] if o["build"]["kind"] == "sotn-shield-spells"]
    two = mod("shield", overlays=ov, resources=m["resources"], bins=m["behaviour"]["bins"])
    why = error(two)
    check(why is None and len(ov) > 40, "Shield Rod's %d sprite files and its .bin: %s" % (len(ov), why))
    r = ld.put((two, SCRIPT)).scan()[0]["shield"]
    check(r["status"] == "needs-files", "it asks for the player's disc: %s" % r["reason"])
    check(hodmod.behaviour_builds(hodmod.Patch(testmods2.pack(two, SCRIPT)).m), "its .bin is made in the same job")
    src = copy.deepcopy(m["resources"])
    src["sources"][0]["required"] = False
    why = error(mod("opt", overlays=[over(enabled_if="res.%s=ready" % src["sources"][0]["id"])], resources=src), ("files/x.dds",))
    check(why is None, "a carried file that asks for an optional source: %s" % why)
    m = dana("familiars")
    ov = [o for o in m["overlays"] if o["build"]["kind"] in ("font-glyphs", "sotn-familiar-art")]
    fam = mod("fam", overlays=ov, resources=m["resources"], data={"art": m["behaviour"]["data"]["art"]})
    why = error(fam)
    check(why is None and len(ov) > 3, "Familiars' arrows, sprites and its data: %s" % why)
    data, n = modcheck.with_hashes(testmods2.pack(fam, SCRIPT), {("behaviour", "data", "art"): {"sha256": "1" * 64}})
    check(n == 1 and hodmod.Patch(data).m["mod2"].extra.data["art"]["sha256"] == "1" * 64, "build-hashes writes its data's hash")


def test_real():
    print("-- the real game")
    import make_hodmods as mk
    exe, gd, pk = modcheck._game(os.path.join(TOOLS, "modloader", "loader_data"))
    if not gd:
        print("skip  no game here")
        return
    stack = hodmod.Stack(gd, None, pk)
    env = mod2check.Env("game.exe", True, base.FORK.__contains__, True, stack.dlc_folder)
    font = stack.original("data/arc/font.arc")
    tpf, new = mk.kick_opd(gd)
    yoko = stack.original(mk.YOKO_OPD)
    cases = [("font", mod(overlays=[recipe("font-glyphs", {"set": "arrows"}, expect_sha256=sha(font), sha256=sha(
                  recipes.run("font-glyphs", {"set": "arrows"}, stack.get, font)))]), None),
             ("charlotte", mod(options=SHAPES, overlays=[dict(recipe("opd-append", None, mk.TPF, oid="frames", expect_sha256=sha(tpf),
                                                                     sha256=sha(new)), build=mk.KICK_RECIPE)],
                               characters=charlotte([{"action": 45, "anim": {"overlay": "frames", "new_anim": 0}},
                                                     {"action": 46, "anim": {"size=small": 16, "size=big": {"overlay": "frames", "new_anim": 1}}}])),
              [("charlotte", 45, 53), ("charlotte", 46, 54)])]
    if yoko:
        cases.append(("yoko", mod(overlays=[dict(recipe("opd-append", None, mk.YOKO_OPD, oid="frames", expect_sha256=sha(yoko)),
                                                 build=mk.YOKO_KICK_RECIPE)],
                                  characters=[{"id": "game:character/yoko", "motions": [
                                      {"action": 45, "anim": {"overlay": "frames", "new_anim": 0}}]}]), [("yoko", 45, 40)]))
    for name, m, motions in cases:
        p, rec = hodmod.Patch(testmods2.pack(m, SCRIPT)), {}
        start = mod2check.Start(env, [(p, True)])
        r = mod2check.check(p, start, itemslots.Slots(), None, stack=stack, packages=pk, record=rec)
        plan = r["plan"] or {}
        check(r["status"] in ("compatible", "potential") and len(plan["files"]) == 1, "%s: %s" % (name, r["reason"]))
        if motions:
            check(plan["behaviour"]["motions"] == motions, "its motions: %s" % plan["behaviour"]["motions"])
        if name != "yoko":
            check(r["status"] == "compatible", "the file is the one it was made with")
        if name == "charlotte":
            check(plan["files"][mk.TPF] == new, "her sprite is the shipped mod's, byte for byte")


if __name__ == "__main__":
    mod2check.TOOLS_READY = True
    base.fake_images()
    for test in (test_reader, test_motions, test_scan, test_dana, test_real):
        test()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
