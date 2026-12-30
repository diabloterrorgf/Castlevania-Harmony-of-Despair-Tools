"""Host characters in mods (spec v0.23 B, docs/research/CHARACTER_HOST_DESIGN.md §6.2, piece H4), outside the game:
the behaviour block's "characters" entries with "host" (their keys checked against the template and the block), the
`character <name> <seat> <template>` lines in behaviour.txt and the keys in the characters data file, the def-clone
`from: {"host": ...}` form, the manifest rules (a host character is the mod's own, its def comes from the same
template, a host def has a host entry), hodmod.host_characters, and the user-mod rule in the Mod Loader's scan (an
added mod's characters run on a host). Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_charhost_mods.py"""
import hashlib
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod, charseats, hodmod, nathan_dss_data, recipes  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from modloader import hodmods  # noqa: E402
from modloader import test_charslots as T  # noqa: E402

FAILS = []
U = T.U


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", errors=(behaviourmod.BehaviourError, hodmod.PatchError, recipes.RecipeError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def block(chars, **kw):
    b = {"api": 1, "scripts": [{"id": "ninja", "lua": "files/behaviour/ninja.lua"},
                               {"id": "other", "lua": "files/behaviour/other.lua"}],
         "data": {"motions": "files/behaviour/motions.json"},
         "assets": {"sounds": [{"id": "voice", "bank": "data/sound/VX_CH13.xsb"}]},
         "families": ["harmonyrecomp"], "characters": chars}
    b.update(kw)
    return b


NAMES = {"files/behaviour/ninja.lua", "files/behaviour/other.lua", "files/behaviour/motions.json"}


def parse(chars, **kw):
    return behaviourmod.parse_block(block(chars, **kw), NAMES, ["harmonyrecomp"])


def host(**kw):
    return dict({"character": U(1), "host": "simon", "scripts": ["ninja"]}, **kw)


def test_block():
    print("-- the behaviour block's host characters")
    b = parse({"ninja": host(motions="motions", voice_bank="voice", native_off=["subweapon"],
                             move={"walk_speed": 1.1, "air_jumps_max": 1}, states=["dash", "combo-1"]),
               "friend": {"character": U(9), "tested": 14}})
    n = b["characters"]["ninja"]
    check(n["host"] == "simon" and n["scripts"] == ["ninja"] and n["motions"] == "motions" and
          n["voice_bank"] == "voice" and n["native_off"] == ["subweapon"] and n["move"]["air_jumps_max"] == 1 and
          n["states"] == ["dash", "combo-1"], "a full host entry parses (%s)" % n)
    check(b["characters"]["friend"] == {"character": U(9), "tested": 14}, "a plain reference beside it stays as it is")
    check(behaviourmod.host_names(b) == ["ninja"], "host_names: the host entries only")
    d = parse({"ninja": host()})["characters"]["ninja"]
    check(d["motions"] is None and d["voice_bank"] is None and d["states"] == [] and d["native_off"] == [] and
          d["move"] == {}, "defaults filled (%s)" % d)
    raises(lambda: parse({"ninja": host(host="nohost")}), "a template the tools don't have", "no character host")
    raises(lambda: parse({"ninja": host(host="Simon")}), "a bad template name", "not a character host template")
    raises(lambda: parse({"ninja": host(scripts=["nope"])}), "a script that isn't the block's", "script ids")
    raises(lambda: parse({"ninja": host(scripts=[])}), "no scripts", "script ids")
    raises(lambda: parse({"ninja": host(scripts=["ninja", "ninja"])}), "a script twice", "each once")
    raises(lambda: parse({"ninja": host(motions="nope")}), "motions not a data name", "data files")
    raises(lambda: parse({"ninja": host(voice_bank="nope")}), "voice_bank not a sound id", "sound banks")
    sv = parse({"ninja": host(select_voice={"bank": "voice", "cue": "NINJA_SEL", "cue_ja": "NINJA_SEL_J"})})
    check(sv["characters"]["ninja"]["select_voice"] == {"bank": "voice", "cue": "NINJA_SEL", "cue_ja": "NINJA_SEL_J"},
          "select_voice parses")
    check(d["select_voice"] is None, "select_voice defaults to None")
    for bad, what in (({"bank": "nope", "cue": "A"}, "select_voice: a bank that isn't a sound id"),
                      ({"bank": "voice"}, "select_voice: no cue"),
                      ({"bank": "voice", "cue": "a b"}, "select_voice: a bad cue name"),
                      ({"bank": "voice", "cue": "A", "cue_ja": 3}, "select_voice: cue_ja not a string"),
                      ({"bank": "voice", "cue": "A", "loud": 1}, "select_voice: an unknown key"),
                      ("voice", "select_voice: not an object")):
        raises(lambda: parse({"ninja": host(select_voice=bad)}), what, "select_voice")
    mp = parse({"ninja": host(menu_palettes={"0": 40, "7": 255})})["characters"]["ninja"]
    check(mp["menu_palettes"] == {"0": 40, "7": 255} and d["menu_palettes"] is None,
          "menu_palettes parses; defaults to None")
    check(dict(behaviourmod.host_keys(mp))["menu_palettes"] == {"0": 40, "7": 255} and
          "menu_palettes" not in dict(behaviourmod.host_keys(d)), "host_keys: menu_palettes only when the entry has it")
    check(parse({"ninja": host(menu_palettes={})})["characters"]["ninja"]["menu_palettes"] is None,
          "menu_palettes {}: none")
    for bad, what in (({"8": 1}, "menu_palettes: a costume past 7"), ({"0": 256}, "menu_palettes: a row past 255"),
                      ({"0": -1}, "menu_palettes: a negative row"), ({"0": 1.5}, "menu_palettes: a fractional row"),
                      ({"0": True}, "menu_palettes: a bool row"), ({"00": 1}, "menu_palettes: a key that isn't 0-7"),
                      ([1], "menu_palettes: not an object")):
        raises(lambda: parse({"ninja": host(menu_palettes=bad)}), what, "menu_palettes")
    mc = parse({"ninja": host(menu_column={"as_character": 1})})["characters"]["ninja"]
    check(mc["menu_column"] == {"as_character": 1} and d["menu_column"] is None, "menu_column parses; defaults to None")
    check(dict(behaviourmod.host_keys(mc))["menu_column"] == {"as_character": 1} and
          "menu_column" not in dict(behaviourmod.host_keys(d)), "host_keys: menu_column only when the entry has it")
    check(parse({"ninja": host(menu_column={"as_character": 11})})["characters"]["ninja"]["menu_column"] ==
          {"as_character": 11}, "menu_column: base 11")
    for bad, what in (({"as_character": 0}, "menu_column: 0"), ({"as_character": 12}, "menu_column: a host seat"),
                      ({"as_character": 1.5}, "menu_column: a fraction"),
                      ({"as_character": True}, "menu_column: a bool"),
                      ({"as_character": "soma"}, "menu_column: a name"), ({}, "menu_column: no as_character"),
                      ({"as_character": 1, "x": 1}, "menu_column: an unknown key"), (1, "menu_column: not an object")):
        raises(lambda: parse({"ninja": host(menu_column=bad)}), what, "menu_column")
    raises(lambda: parse({"ninja": host(states=["s%d" % i for i in range(17)])}), "more states than the slots",
           "up to 16")
    raises(lambda: parse({"ninja": host(states=["Dash"])}), "a bad state id", "states")
    raises(lambda: parse({"ninja": host(native_off=["soul"])}), "an unknown native_off group", "groups")
    raises(lambda: parse({"ninja": host(move={"run_speed": 1.0})}), "an unknown movement field", "no movement field")
    raises(lambda: parse({"ninja": host(move={"walk_speed": 5.0})}), "a scale past its range", "0.25")
    raises(lambda: parse({"ninja": host(move={"walk_speed": True})}), "a bool as a scale", "a number")
    raises(lambda: parse({"ninja": host(move={"air_jumps_max": 1.5})}), "air_jumps_max not whole", "whole number")
    raises(lambda: parse({"ninja": host(move={"air_jumps_max": 4})}), "air_jumps_max past 3", "whole number")
    raises(lambda: parse({"ninja": host(tested=13)}), "tested on a host entry", "no tested")
    raises(lambda: parse({"ninja": host(power=3)}), "an unknown key on a host entry", "no key")
    raises(lambda: parse({"ninja": {"character": U(1), "scripts": ["ninja"]}}), "a host key without host",
           "goes with host")
    five = parse({"a%d" % i: host(character=U(i + 1)) for i in range(5)})
    check(len(behaviourmod.host_names(five)) == 5 and behaviourmod.list_needs(five) ==
          ["5 characters with scripts (4)"], "five host characters: read, and an engine without mod-lists-grow said")
    raises(lambda: parse({"a": host(), "b": host()}), "two host entries, one character", "one character")


def test_lines():
    print("-- behaviour.txt's character lines and the characters data file")
    b = parse({"ninja": host(motions="motions", native_off=["whip"]), "friend": {"character": U(9), "tested": 14}})
    raises(lambda: behaviourmod.host_lines(b), "no seats: refused", "seats of this start are missing")
    data = {"ninja": dict({"uuid": U(1), "name": None, "id": 14, "bit": 1 << 13, "index": 13, "base": 0},
                          **{k: b["characters"]["ninja"][k] for k in behaviourmod.HOST_KEYS}),
            "friend": {"uuid": U(9), "name": None, "id": 14, "bit": 1 << 13, "index": 13, "base": 0}}
    blk = dict(b, characters_data=data, items_data=None)
    check(behaviourmod.host_lines(blk) == [("ninja", 14, "simon")], "host_lines: name, this start's seat, template")
    tmp = tempfile.mkdtemp(prefix="chost_")
    try:
        files = {f: b"-- x\n" for f in NAMES if f.endswith(".lua")}
        files["files/behaviour/motions.json"] = b'{"dash": {"anim": 3}}'
        behaviourmod.write_mods(tmp, [("ninja-mod", blk, files, False)])
        txt = open(os.path.join(tmp, "behaviour", "ninja-mod", "behaviour.txt")).read().splitlines()
        check("character ninja 14 simon" in txt and sum(x.startswith("character ") for x in txt) == 1,
              "one character line, for the host entry only (%s)" % txt)
        check(txt.index("character ninja 14 simon") > max(i for i, x in enumerate(txt) if x.startswith("data ")),
              "after the data lines")
        cj = json.load(open(os.path.join(tmp, "behaviour", "ninja-mod", "characters.json")))
        check(cj["ninja"]["host"] == "simon" and cj["ninja"]["native_off"] == ["whip"] and
              cj["ninja"]["motions"] == "motions" and "host" not in cj["friend"],
              "characters.json: the host keys on the host entry (%s)" % cj["ninja"])
        check("select_voice" not in cj["ninja"] and "commands" not in cj["ninja"],
              "characters.json: no null select_voice (the proxy would read it as a bad entry)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    raises(lambda: behaviourmod.manifest_text(1, [("a", "lua")], characters=[("x", 13, "simon"), ("y", 13, "simon")]),
           "two host characters in one seat", "seat 13")
    raises(lambda: behaviourmod.manifest_text(1, [("a", "lua")], characters=[("x", 11, "simon")]),
           "a seat outside 12-15", "12-15")
    check("character x 15 simon\n" in behaviourmod.manifest_text(1, [("a", "lua")], characters=[("x", 15, "simon")]),
          "manifest_text writes the line")


def _simon_def():
    sha = behaviourmod.host_template("simon")["def"]["sha256"]
    for root in (gamefiles.PACKAGES,
                 gamefiles.USER):
        for d, _s, fs in os.walk(root):
            if "player_simon.def" in fs:
                b = open(os.path.join(d, "player_simon.def"), "rb").read()
                if hashlib.sha256(b).hexdigest() == sha:
                    return b
    return None


def test_def_clone():
    print("-- def-clone from a host")
    p = recipes.parse("def-clone", {"from": {"host": "simon"}, "seat": 13, "fields": {"hp": 400, "weapon": 0xC4},
                                    "text_ids": [8]})
    t = behaviourmod.host_template("simon")
    check(p["from"] == t["def"]["path"] and p["from_sha256"] == t["def"]["sha256"] and p["size"] == 164 and
          p["host"] == "simon" and p["seat"] == 13, "the template's def, sha and size (%s)" % {
              k: v for k, v in p.items() if k != "check"})
    check([0x20, "u16", 400] in p["set"] and [0x30, "u32", 0xC4] in p["set"] and
          [0x7C, "ascii:16", "chost13/p_ch13"] in p["set"], "fields by name and the seat's model folder")
    check(len(p["check"]) == len(t["def"]["fields"]), "every stock field checked")
    check(recipes.sources("def-clone", p) == [(t["def"]["path"], t["def"]["sha256"])], "the source pinned")
    raises(lambda: recipes.parse("def-clone", {"from": {"host": "simon"}}), "no seat", "seat")
    raises(lambda: recipes.parse("def-clone", {"from": {"host": "simon"}, "seat": 13, "size": 164}),
           "a size with a host", "no size")
    raises(lambda: recipes.parse("def-clone", {"from": {"host": "simon"}, "seat": 13, "cut": 100}),
           "a cut with a host", "no cut")
    raises(lambda: recipes.parse("def-clone", {"from": {"host": "simon"}, "seat": 13, "fields": {"id": 3}}),
           "a field the template keeps", "no field")
    raises(lambda: recipes.parse("def-clone", {"from": {"host": "simon"}, "seat": 13, "fields": {"hp": 70000}}),
           "a value past the field's type", "0 to 65535")
    raises(lambda: recipes.parse("def-clone", {"from": {"host": "simon"}, "seat": 13,
                                               "set": [[0x7C, "ascii:4", "x"]]}), "a set over the model folder",
           "overlaps")
    raises(lambda: recipes.parse("def-clone", {"from": {"host": "nope"}, "seat": 13}), "an unknown host",
           "no character host")
    raises(lambda: recipes.parse("def-clone", {"from": {"hst": "simon"}, "seat": 13}), "a bad from object",
           "a game path")
    raises(lambda: recipes.run("def-clone", p, lambda path: None), "the DLC not there: the template's reason",
           "needs Simon's DLC (package 15)")
    src = _simon_def()
    if src is None:
        print("skip the made record (no player_simon.def in the checkout)")
        return
    out = recipes.run("def-clone", p, lambda path: src if path == t["def"]["path"] else None, pkg=17)
    check(len(out) == 164 and out[4:8] == (13).to_bytes(4, "big") and out[0x6C:0x7C].rstrip(b"\0") == b"Test13" and
          out[0x7C:0x8C].rstrip(b"\0") == b"chost13/p_ch13" and out[0x20:0x22] == (400).to_bytes(2, "big") and
          out[8] == 17 * 4, "the made record: seat id, Test13, chost13/p_ch13, hp, its text id's package")


HOST_DEF = "data/player/player_test13.def"


def mod(chars=None, bh_chars=None, make=None, needs=("packages", "behaviour")):
    m = {"format": "hodmod", "format_version": 1, "id": "ninja", "version": 1, "title": "Ninja", "uuid": U(0x900),
         "needs": list(needs),
         "packages": [{"id": "ninja", "title": "Ninja", "built_package": 17, "uuid": U(0x901),
                       "make": make or {HOST_DEF: {"kind": "def-clone",
                                                   "params": {"from": {"host": "simon"}, "seat": 13}}}}],
         "characters": chars if chars is not None else [{"uuid": U(1), "name": "Ninja", "seat": 13,
                                                        "package": "ninja", "def": HOST_DEF}]}
    if "behaviour" in needs:
        m["behaviour"] = {"api": 1, "scripts": [{"id": "ninja", "lua": "files/behaviour/ninja.lua"}],
                          "families": ["harmonyrecomp"],
                          "characters": bh_chars if bh_chars is not None else
                          {"ninja": {"character": U(1), "host": "simon", "scripts": ["ninja"]}}}
    return m


def build(m):
    return hodmod.Patch(hodmod.build_patch(m, {"files/behaviour/ninja.lua": b"-- ninja\n"}))


def test_manifest():
    print("-- the manifest's rules (hodmod)")
    p = build(mod())
    check(hodmod.host_characters(p.m) == [{"name": "ninja", "uuid": U(1), "character": "Ninja", "host": "simon",
                                           "package": "ninja", "def": HOST_DEF}],
          "host_characters (%s)" % hodmod.host_characters(p.m))
    raises(lambda: build(mod(bh_chars={"ninja": {"character": U(2), "host": "simon", "scripts": ["ninja"]}})),
           "a host entry for a character the mod doesn't have", "one of the mod's own characters")
    from hodlib import playerhost
    braced = build(mod(bh_chars={"ninja": {"character": "{%s}" % U(1).upper(), "host": "simon",
                                           "scripts": ["ninja"]}}))
    check(braced.m["behaviour"]["characters"]["ninja"]["character"] == U(1) and
          [hb["character"] for _sp, hb in playerhost.hosts_of_mod(braced.m)] == [U(1)],
          "a braced upper-case uuid is stored canonical: playerhost.hosts_of_mod finds the host")
    raises(lambda: build(mod(bh_chars={"ninja": {"character": U(1), "host": "simon", "scripts": ["ninja"]},
                                       "friend": {"character": U(9), "tested": 14, "foo": 1}})),
           "a stray key on a plain reference is still refused", "foo")
    plain = {HOST_DEF: T.def_clone()}
    raises(lambda: build(mod(make=plain)), "a host character whose def isn't from the host",
           "def-clone from {\"host\": \"simon\"}")
    raises(lambda: build(mod(bh_chars={"friend": {"character": U(1)}})), "a host def without a host entry",
           "behaviour.characters entry with \"host\"")
    raises(lambda: build(mod(needs=("packages",))), "a host def with no behaviour block at all",
           "behaviour.characters entry with \"host\"")
    check(hodmod.host_characters(build(mod(make=plain, bh_chars={"friend": {"character": U(1)}})).m) == [],
          "a plain def and a plain reference: no host characters")


def test_seat_names():
    print("-- seat_names: a host character's files at its seat's names")
    from hodlib import modpackage
    make = {HOST_DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": 14}}}
    pre = "files/packages/ninja/"
    files = {pre + "data/opd/player/chost/p_body.opd": b"OPD", pre + "data/sound/VX_CH.xsb": b"XSB",
             pre + "data/sound/VX_CH.xwb": b"XWB", pre + "data/sound/VXJ_CH.xsb": b"JSB", pre + "data/misc.bin": b"M"}

    def spec(**kw):
        return modpackage.parse([dict({"id": "ninja", "built_package": 17, "make": make, "seat_names": True}, **kw)],
                                set(files))[0]
    sp = spec()
    check(sp["seat_files"] == {"data/opd/player/chost/p_body.opd": "data/opd/player/chost14/p_ch14.opd",
                               "data/sound/VX_CH.xsb": "data/sound/VX_CH14.xsb",
                               "data/sound/VX_CH.xwb": "data/sound/VX_CH14.xwb",
                               "data/sound/VXJ_CH.xsb": "data/sound/VXJ_CH14.xsb"},
          "the placeholders map to the seat's names (%s)" % sp["seat_files"])
    out = modpackage.assemble(dict(sp, make={}), files, None, 21)
    check(out.get("data/opd/player/chost14/p_ch14.opd") == b"OPD" and out.get("data/sound/VX_CH14.xwb") == b"XWB" and
          out.get("data/misc.bin") == b"M" and "data/opd/player/chost/p_body.opd" not in out,
          "assemble writes them at the seat's names (%s)" % sorted(out))
    check(modpackage.parse([{"id": "ninja", "built_package": 17, "make": make}], set(files))[0]["seat_files"] == {},
          "no seat_names: the files keep their names")
    raises(lambda: modpackage.parse([{"id": "ninja", "built_package": 17, "make": {HOST_DEF: T.def_clone()},
                                      "seat_names": True}], set(files)), "seat_names without a host def",
           "one def-clone from a character host", (modpackage.ModPackageError,))
    raises(lambda: modpackage.parse([{"id": "ninja", "built_package": 17, "make": make, "seat_names": True}],
                                    {pre + "data/misc.bin"}), "seat_names, no per-seat file", "none of host simon",
           (modpackage.ModPackageError,))
    raises(lambda: spec(seat_names="yes"), "seat_names not a bool", "true", (modpackage.ModPackageError,))
    raises(lambda: modpackage.parse([{"id": "ninja", "built_package": 17, "make": make}],
                                    set(files) | {pre + "data/player/dllTest13.dll"}),
           "a host character's package carrying a module", "carries no player module", (modpackage.ModPackageError,))


def test_take():
    print("-- take: one output of a package kind's run at a host placeholder (Nathan's host package, H6)")
    from hodlib import modpackage
    bank = {"VX_NATHN.xsb": b"S", "VX_NATHN.xwb": b"W", "VXJ_NATHN.xsb": b"JS", "VXJ_NATHN.xwb": b"JW"}
    real_run, runs = modpackage._resource_run, []

    def fake_run(spec, r, patch_files, res, read):
        runs.append(r["kind"])
        return dict(bank)
    modpackage._resource_run = fake_run
    try:
        make = {HOST_DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": 14}},
                "data/sound/VX_CH.xsb": {"kind": "cotm-nathan-bank", "params": {}, "take": "VX_NATHN.xsb"},
                "data/sound/VX_CH.xwb": {"kind": "cotm-nathan-bank", "params": {}, "take": "VX_NATHN.xwb"}}

        def spec(mk, **kw):
            return modpackage.parse([dict({"id": "ninja", "built_package": 17, "make": mk, "seat_names": True}, **kw)],
                                    set())[0]
        sp = spec(make)
        check(sp["seat_files"] == {"data/sound/VX_CH.xsb": "data/sound/VX_CH14.xsb",
                                   "data/sound/VX_CH.xwb": "data/sound/VX_CH14.xwb"} and
              sp["make"]["data/sound/VX_CH.xsb"]["take"] == "data/sound/VX_NATHN.xsb",
              "taken files map to the seat's names (%s)" % sp["seat_files"])
        made = dict(sp, make={k: v for k, v in sp["make"].items() if v["kind"] != "def-clone"})
        out = modpackage.assemble(made, {}, None, 21)
        check(out.get("data/sound/VX_CH14.xsb") == b"S" and out.get("data/sound/VX_CH14.xwb") == b"W" and
              not any("NATHN" in k for k in out) and runs == ["cotm-nathan-bank"],
              "assemble: the taken outputs at the seat's names, one run, the rest left to the other package (%s)" %
              sorted(out))
        both = dict(make, **{"data/sound/": {"kind": "cotm-nathan-bank", "params": {}}})
        sb = spec(both)
        out = modpackage.assemble(dict(sb, make={k: v for k, v in sb["make"].items() if v["kind"] != "def-clone"}),
                                  {}, None, 21)
        check(out.get("data/sound/VX_CH14.xsb") == b"S" and out.get("data/sound/VXJ_NATHN.xwb") == b"JW",
              "a run also taken whole by a folder: every output in, the taken one at the seat's name too")
        moved = modpackage.reseat(sp, 15)
        check(moved["seat_files"]["data/sound/VX_CH.xwb"] == "data/sound/VX_CH15.xwb", "reseat: the taken files move")
        raises(lambda: spec(dict(make, **{"data/sound/VX_CH.xsb": {"kind": "cotm-nathan-bank", "params": {},
                                                                   "take": "nope.xsb"}})),
               "take naming no output", "does not make", (modpackage.ModPackageError,))
        raises(lambda: spec(dict(make, **{"data/sound/": {"kind": "cotm-nathan-bank", "params": {},
                                                          "take": "VX_NATHN.xsb"}})),
               "take on a folder entry", "kind", (modpackage.ModPackageError,))
        raises(lambda: spec(dict(make, **{"data/x.bin": {"kind": "def-clone", "params": {}, "take": "a"}})),
               "take on a table recipe", "kind", (modpackage.ModPackageError,))
    finally:
        modpackage._resource_run = real_run
    # two packages' folder entries clash only as the same run
    art = "files/nathan/nathan_menu_art.png"

    def pk(pid, seat, built):
        return {"id": pid, "built_package": built, "make": {
            "data/menu/": {"kind": "nathan-menu-art", "params": {"files": {"nathan_menu_art.png": art}, "seat": seat}}}}
    try:
        modpackage.parse([pk("a", 12, 17), pk("b", 13, 18)], {art})
        check(True, "menu art for seats 12 and 13 in two packages: no clash")
    except modpackage.ModPackageError as e:
        check(False, "two packages' menu art for different seats refused (%s)" % e)
    raises(lambda: modpackage.parse([pk("a", 12, 17), pk("b", 12, 18)], {art}), "the same run in two packages",
           "both carry", (modpackage.ModPackageError,))


def test_nathan_hodmod():
    print("-- nathan.hodmod: the host-only Nathan (H6; NATHAN_HOST_IN_MOD, the release after 0.5.5)")
    import make_hodmods
    shipped = hodmod.Patch(open(os.path.join(TOOLS, "dana_mods", "nathan.hodmod"), "rb").read())
    check(not make_hodmods.NATHAN_HOST_IN_MOD or (
        shipped.m["version"] == 10 and len(shipped.m["characters"]) == 1 and "behaviour" in shipped.m["needs"] and
        not any(s.get("player_module") for s in shipped.m["packages"])),
          "the shipped nathan.hodmod: the host Nathan only (v10: his equips), no player module (NATHAN_HOST_IN_MOD)")
    exe = gamefiles.EXE
    if not (os.path.isfile(exe) and os.path.isfile(make_hodmods.COTM_ZIP)):
        print("skip the host build (no dev game or CotM ROM here)")
        return
    m, files = make_hodmods.nathan(exe, None, make_hodmods.COTM_ZIP, host=True)
    p = hodmod.Patch(hodmod.build_patch(make_hodmods.stamp_uuids(m), files))
    check(p.m["version"] == 10 and "behaviour" in p.m["needs"] and not {"nathan-dss", "card-icon"} & set(p.m["needs"]),
          "the host-only build: version 10, needs behaviour, no nathan-dss or card-icon")
    hu = make_hodmods.nathan_host_uuid()
    chars = {c["uuid"]: c for c in p.m["characters"]}
    check(list(chars) == [hu], "one character: the host one (%s)" % sorted(chars))
    check(hodmod.host_characters(p.m) == [{"name": "nathan", "uuid": hu, "character": "Nathan Graves",
                                           "host": "simon", "package": "nathan-host",
                                           "def": make_hodmods.NATHAN_HOST_DEF}],
          "host_characters: nathan on host simon (%s)" % hodmod.host_characters(p.m))
    pk = {s["id"]: s for s in p.m["packages"]}
    host = pk.get("nathan-host") or {}
    check(list(pk) == ["nathan-host"] and host.get("seat_files") and not host.get("player_module"),
          "one package, the host's: seat_names, no player module")
    takes = {k: v.get("take") for k, v in (host.get("make") or {}).items() if v.get("take")}
    check(set(takes) == set(make_hodmods.NATHAN_HOST_TAKES) | set(make_hodmods.NATHAN_HOST_PAGES) and
          any(v.endswith("p_nathan.opd") for v in takes.values()) and
          takes.get("data/opd/player/chost/") == "data/opd/player/nathan/",
          "the host package takes the body sprite, its pages and palette (the art run's nathan/ folder) and the four "
          "voice banks (%s)" % takes)
    check(host.get("seat_folders") == {"data/opd/player/chost/": "data/opd/player/chost13/"} and
          (host.get("make") or {}).get("data/opd/weapon/wp/", {}).get("kind") == "host-weapon-art",
          "the pages move with the body to chost13/; the Hunter Whip's art from the player's DLC 15 (%s)" % (
              host.get("seat_folders"),))
    bh = p.m.get("behaviour") or {}
    ent = (bh.get("characters") or {}).get("nathan") or {}
    check(ent.get("host") == "simon" and ent.get("motions") == "motions" and ent.get("commands") == "commands" and
          ent.get("states") == ["tackle"], "the behaviour host entry (%s)" % ent)
    check(any(o["id"].startswith("host-equip-bits-") for o in p.m["overlays"]) and
          not any(o["id"].startswith("bits-") for o in p.m["overlays"]),
          "the host's equipment bits overlays; none of the compiled Nathan's (seat 12)")


def test_scan():
    print("-- the scan: an added mod's characters need a host")
    tmp = tempfile.mkdtemp(prefix="chost_scan_")
    real, real_ph = hodmods.hodmod.check, hodmods.playerhost.status
    hodmods.hodmod.check = T.fake_check
    ASKED = []

    def host_status(m, exe, packages, mod_id, version, **kw):   # (H3's: stood in for, its reason passed on)
        ASKED.append((mod_id, kw.get("seats")))
        return ("incompatible", "needs Simon's DLC (package 15) for its character host") if mod_id == "later" else None
    hodmods.playerhost.status = host_status
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        user = os.path.join(data, "hodmods")
        os.makedirs(builtin)
        os.makedirs(user)

        def put(folder, m, files=None):
            open(os.path.join(folder, m["id"] + ".hodmod"), "wb").write(hodmod.build_patch(m, files or {}))
        put(user, mod(), {"files/behaviour/ninja.lua": b"-- ninja\n"})
        put(user, T.manifest("bare", [T.char(U(2), "Bare")]))
        put(builtin, T.manifest("tool", [T.char(U(3), "Tool")]))
        later = mod()
        later.update(id="later", uuid=U(0x950))
        later["packages"][0]["uuid"] = U(0x951)
        later["characters"][0]["uuid"] = later["behaviour"]["characters"]["ninja"]["character"] = U(4)
        put(user, later, {"files/behaviour/ninja.lua": b"-- ninja\n"})
        on = {k: {"enabled": True, "order": i} for i, k in enumerate(("ninja", "bare", "tool", "later"))}
        store = {"hodmods.json": on}
        m = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                         lambda c: tmp, lambda c: None, lambda c: [])
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        mods, stack = m.scan({"exe": os.path.join(tmp, "no.exe")})
        by = {x["id"]: x for x in mods}
        check(by["ninja"]["status"] == "compatible" and stack.seats.at.get(U(1)) == 13,
              "an added mod with a host character: on, seated (%s)" % by["ninja"]["reason"])
        check(by["bare"]["status"] == "incompatible" and "no character host" in by["bare"]["reason"] and
              U(2) not in stack.seats.at, "an added mod with a bare character: refused, no seat (%s)" %
              by["bare"]["reason"])
        check(by["later"]["status"] == "incompatible" and "Simon's DLC" in by["later"]["reason"],
              "the host build's reason (playerhost.status) is the mod's (%s)" % by["later"]["reason"])
        check(("ninja", stack.seats.at) in [(a, b) for a, b in ASKED] or any(a == "ninja" and b and b.get(U(1)) == 13
                                                                        for a, b in ASKED),
              "playerhost.status is asked with this start's seats (%s)" % ASKED[:2])
        check(by["tool"]["status"] == "compatible" and U(3) in stack.seats.at,
              "a mod that comes with the tools may have a bare character (%s)" % by["tool"]["reason"])
    finally:
        hodmods.hodmod.check, hodmods.playerhost.status = real, real_ph
        shutil.rmtree(tmp, ignore_errors=True)


def test_commands():
    print("-- a host character's commands (spec v0.23 \"the proxy half, H5\" Q2: the command query's table)")
    data = {"motions": "files/behaviour/motions.json", "commands": "files/behaviour/commands.json"}
    names = NAMES | {"files/behaviour/commands.json"}

    def p(**kw):
        return behaviourmod.parse_block(block({"ninja": host(**kw)}, data=data), names, ["harmonyrecomp"])
    b = p(commands="commands", motions="motions")
    n = b["characters"]["ninja"]
    check(n["commands"] == "commands" and "commands" in behaviourmod.HOST_KEYS, "commands kept as a data name")
    check(p()["characters"]["ninja"]["commands"] is None, "no commands: None")
    raises(lambda: p(commands="nope"), "commands not a data name", "data files")
    raises(lambda: p(commands=3), "commands not a string", "data files")
    raises(lambda: parse({"friend": {"character": U(9), "tested": 14, "commands": "motions"}}),
           "commands without host", "goes with host")

    def files(cmds):
        f = {x: b"-- x\n" for x in names if x.endswith(".lua")}
        f["files/behaviour/motions.json"] = b'{"dash": {"anim": 3}}'
        f["files/behaviour/commands.json"] = json.dumps(cmds).encode()
        return f
    good = {"martial_query": [{"command": 0, "art": 11, "type": 10}, {"command": 5, "art": -1, "type": 9}]}
    try:
        behaviourmod.check_files(b, files(good))
        check(True, "check_files: Nathan's table and a type-9 entry pass")
    except behaviourmod.BehaviourError as e:
        check(False, "check_files: a good table refused (%s)" % e)
    try:
        behaviourmod.check_files(b, files({}))
        check(True, "check_files: no martial_query passes (no answers)")
    except behaviourmod.BehaviourError as e:
        check(False, "check_files: an empty table refused (%s)" % e)
    for bad, what in ((["x"], "not an object"), ({"martial_query": {}}, "martial_query not a list"),
                      ({"martial_query": None}, "martial_query null (the proxy reads a null as there)"),
                      ({"martial_query": [{"command": 64, "art": 1, "type": 10}]}, "command 64"),
                      ({"martial_query": [{"command": 0, "art": 1, "type": 10}] * 2}, "a command twice"),
                      ({"martial_query": [{"command": 0, "art": -2, "type": 10}]}, "art -2"),
                      ({"martial_query": [{"command": 0, "art": 4096, "type": 10}]}, "art 4096"),
                      ({"martial_query": [{"command": 0, "art": 1.5, "type": 10}]}, "art not whole"),
                      ({"martial_query": [{"command": 0, "art": 1, "type": 8}]}, "type 8"),
                      ({"martial_query": [{"command": 0, "art": True, "type": 10}]}, "art a bool"),
                      ({"martial_query": [{"command": 0, "type": 10}]}, "no art")):
        raises(lambda: behaviourmod.check_files(b, files(bad)), "check_files refuses: " + what, "commands")
    raises(lambda: behaviourmod.check_files(p(), files({"martial_query": [{"command": 99, "art": 1, "type": 10}]})),
           "check_files: the proxy's fallback file named commands (one host, no key) is checked too", "commands")
    blk = dict(b, characters_data={"ninja": dict({"uuid": U(1), "name": None, "id": 13, "bit": 1 << 12, "index": 12,
                                                  "base": 0}, **{k: n[k] for k in behaviourmod.HOST_KEYS})},
               items_data=None)
    tmp = tempfile.mkdtemp(prefix="chost_")
    try:
        behaviourmod.write_mods(tmp, [("ninja-mod", blk, files(good), False)])
        cj = json.load(open(os.path.join(tmp, "behaviour", "ninja-mod", "characters.json")))
        got = json.load(open(os.path.join(tmp, "behaviour", "ninja-mod", "commands.json")))
        check(cj["ninja"]["commands"] == "commands" and got == good,
              "characters.json carries commands; the table is written as its data file")
        plain = p(motions="motions")
        n0 = plain["characters"]["ninja"]
        blk0 = dict(plain, characters_data={"ninja": dict(blk["characters_data"]["ninja"],
                                                          **{k: n0[k] for k in behaviourmod.HOST_KEYS})},
                    items_data=None)
        behaviourmod.write_mods(tmp, [("ninja-mod", blk0, files(good), False)])
        cj0 = json.load(open(os.path.join(tmp, "behaviour", "ninja-mod", "characters.json")))
        check("commands" not in cj0["ninja"] and cj0["ninja"]["host"] == "simon",
              "no commands: characters.json has no commands key (the proxy refuses a null name)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_motions():
    print("-- a host character's named motions (spec v0.23 \"the proxy half\" H5-12..16: check_motions, characters.json)")

    def files(mo):
        f = {x: b"-- x\n" for x in NAMES if x.endswith(".lua")}
        f["files/behaviour/motions.json"] = mo if isinstance(mo, bytes) else json.dumps(mo).encode()
        return f
    b = parse({"ninja": host(motions="motions")})
    nathan = {"tackle": {"anim": 26, "speed": 1.0, "loop": False}, "whip_spin": {"action": 191, "anim": 28},
              "whip_spin_crouch": {"action": 192, "anim": 29}}
    full = {"m%d" % i: {"anim": 1} for i in range(43)}
    for good, what in ((nathan, "Nathan's file (a new name, two remaps)"), (full, "43 new names: simon's free ids"),
                       ({}, "an empty file"), (dict(full, **{"o%d" % i: {"action": i, "anim": 1} for i in range(268)}), "every motion of the frame")):
        try:
            behaviourmod.check_files(b, files(good))
            check(True, "check_files: " + what)
        except behaviourmod.BehaviourError as e:
            check(False, "check_files: %s refused (%s)" % (what, e))
    for bad, what, part in ((["x"], "not an object", "<motion name>"),
                            (dict(full, extra={"anim": 1}), "44 new names", "43 free motion ids"),
                            ({"a": {"anim": 255}}, "anim 255", "motion 1"),
                            ({"a": {"anim": -1}}, "anim -1", "motion 1"),
                            ({"a": {"anim": 1.5}}, "anim not whole", "motion 1"),
                            ({"a": {}}, "no anim", "motion 1"),
                            ({"a": {"anim": True}}, "anim a bool", "motion 1"),
                            ({"A": {"anim": 1}}, "an upper-case name", "motion 1"),
                            ({"x" * 41: {"anim": 1}}, "a 41-character name", "motion 1"),
                            ({"a": {"anim": 1}, "b": {"action": 268, "anim": 1}}, "action 268 (simon has 268)",
                             "motion 2"),
                            ({"a": {"anim": 1, "speed": 0}}, "speed 0", "motion 1"),
                            ({"a": {"anim": 1, "speed": 9}}, "speed 9", "motion 1"),
                            ({"a": {"anim": 1, "loop": 1}}, "loop not a bool", "motion 1"),
                            ({"a": {"action": 191, "anim": 1}, "b": {"action": 191, "anim": 2}}, "a remap twice",
                             "remaps motion 191 twice")):
        raises(lambda: behaviourmod.check_files(b, files(bad)), "check_files refuses: " + what, part)
    plain = parse({"ninja": host()})   # (no key: the proxy's one-host fallback reads a data file named motions)
    raises(lambda: behaviourmod.check_files(plain, files({"a": {"anim": 300}})),
           "check_files: the fallback file named motions (one host, no key) is checked too", "motion 1")
    sf, _n = behaviourmod.host_motions("soma")   # (soma's free ids: none until its template lists them)
    s = block({"ninja": host(host="soma", motions="motions")})
    sb = behaviourmod.parse_block(s, NAMES, ["harmonyrecomp"])
    raises(lambda: behaviourmod.check_files(sb, files({"m%d" % i: {"anim": 1} for i in range(sf + 1)})),
           "soma: one new name past its %d free ids" % sf, "%d free motion" % sf)
    try:
        behaviourmod.check_files(sb, files({"r": {"action": 5, "anim": 2}}))
        check(True, "soma: remaps pass")
    except behaviourmod.BehaviourError as e:
        check(False, "soma: a remap refused (%s)" % e)
    sys.path.insert(0, os.path.join(TOOLS, "hodproxy"))
    import gen_charhost   # (the proxy's generator: its own free-id table, for templates that list no "free" yet)
    for h in ("simon", "soma"):
        mo = next(x for x in behaviourmod.host_template(h)["hooks"] if x.get("name") == "motions")
        want = mo["free"] if isinstance(mo.get("free"), list) else getattr(gen_charhost, "FREE_MOTIONS", {}).get(h, [])
        check(behaviourmod.host_motions(h) == (len(want), mo["count"]),
              "host_motions(%s): %d free ids (the template's list, else the generator's), %d motions" % (
                  h, len(want), mo["count"]))
    check(all(behaviourmod.HOST_FREE_MOTIONS.get(h) == len(v) for h, v in getattr(gen_charhost, "FREE_MOTIONS",
                                                                                  {}).items()),
          "HOST_FREE_MOTIONS (the fallback) = the generator's table")
    # characters.json: a host entry without motions has no "motions" key (the proxy refuses a null name)
    data = {"uuid": U(1), "name": None, "id": 13, "bit": 1 << 12, "index": 12, "base": 0}
    n0 = plain["characters"]["ninja"]
    tmp = tempfile.mkdtemp(prefix="chost_")
    try:
        blk = dict(plain, items_data=None, characters_data={"ninja": dict(data, **{k: n0[k] for k in
                                                                                   behaviourmod.HOST_KEYS})})
        behaviourmod.write_mods(tmp, [("ninja-mod", blk, files({}), False)])
        cj = json.load(open(os.path.join(tmp, "behaviour", "ninja-mod", "characters.json")))
        check("motions" not in cj["ninja"] and "commands" not in cj["ninja"] and cj["ninja"]["host"] == "simon",
              "no motions: characters.json has no motions key (%s)" % sorted(cj["ninja"]))
        n1 = b["characters"]["ninja"]
        blk = dict(b, items_data=None, characters_data={"ninja": dict(data, **{k: n1[k] for k in
                                                                               behaviourmod.HOST_KEYS})})
        behaviourmod.write_mods(tmp, [("ninja-mod", blk, files(nathan), False)])
        cj = json.load(open(os.path.join(tmp, "behaviour", "ninja-mod", "characters.json")))
        got = json.load(open(os.path.join(tmp, "behaviour", "ninja-mod", "motions.json")))
        check(cj["ninja"]["motions"] == "motions" and got == nathan,
              "characters.json names the motions file; the file is written as its data file")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_nathan_host():
    print("-- Nathan's host entry (make_hodmods.nathan_host_behaviour, H6's proof files)")
    import make_hodmods
    try:
        b, files = make_hodmods.nathan_host_behaviour(U(1))
    except Exception as e:  # noqa: BLE001
        check(False, "nathan_host_behaviour: the block passes the Mod Loader's checks (%s)" % e)
        return
    n = b["characters"]["nathan"]
    check(n["host"] == "simon" and n["commands"] == "commands" and n["states"][0] == "tackle" and
          n["native_off"] == ["weapon_y"] and n["scripts"] == [s["id"] for s in b["scripts"]],
          "host simon, its commands table, the Tackle first (state 37), Y off, its scripts (nathan, dss)")
    cmds = json.loads(files[b["data"]["commands"]])
    check(cmds == {"martial_query": [{"command": 0, "art": 11, "type": 10}]},
          "the command table: command 0 -> Martial Art 11 (his pinned Tackle row), type 10")
    p = behaviourmod.parse_block({k: v for k, v in b.items() if k != "items"}, set(files), ["harmonyrecomp"])
    check(p["characters"]["nathan"]["voice_bank"] is None and p["characters"]["nathan"]["motions"] == "motions",
          "parsed: motions named, no voice bank (the seat's own bank)")


def test_nathan_dss_text():
    print("-- the host Nathan's dss-text: package-text, from his package's number at each start")
    import make_hodmods
    b, files = make_hodmods.nathan_host_behaviour(U(1))
    check(b["data"].get("dss-text") == {"computed": "package-text"}, "the block names dss-text as package-text")
    parsed = behaviourmod.parse_block({k: v for k, v in b.items() if k != "items"}, set(files), ["harmonyrecomp"])
    check({"name": "dss-text", "computed": "package-text"} in parsed["data"], "parsed: {name, computed}")
    hodmod._behaviour_computed(parsed, {"behaviour"}, [{"id": "nathan-host"}])
    raises(lambda: hodmod._behaviour_computed(parsed, {"behaviour"}, []), "package-text refused without a package",
           "one package")
    raises(lambda: hodmod._behaviour_computed(parsed, {"behaviour"}, [{"id": "a"}, {"id": "b"}]),
           "package-text refused with two packages", "one package")
    nd_block = {"data": [{"name": "x", "computed": "nathan-dss"}]}
    hodmod._behaviour_computed(nd_block, {"nathan-dss", "behaviour"})
    raises(lambda: hodmod._behaviour_computed(nd_block, {"behaviour"}), "refused: a feature the mod doesn't name",
           "not in the mod's features")
    raises(lambda: hodmod._behaviour_computed({"data": [{"name": "x", "computed": "behaviour"}]}, {"behaviour"}),
           "refused: a feature without computed settings", "computed is a feature")
    raises(lambda: hodmod.package_text_computed(256), "package-text refuses a package above 255", "0..255")
    check(hodmod.package_text_computed(77) == {"package": 77, "text_bank": 0x35000000} and
          hodmod.package_text_computed(17) == {"package": 17, "text_bank": 0x44000000}, "package-text: the bank of packages above 63 too")
    for what, v in (("in bins", {"bins": {"x": {"computed": "package-text"}}}),
                    ("with another key", {"data": {"x": {"computed": "package-text", "sha256": "0" * 64}}}),
                    ("not an id", {"data": {"x": {"computed": "Package Text"}}})):
        raises(lambda: behaviourmod.parse_block(dict({"api": 1, "families": ["harmonyrecomp"],
                                                      "scripts": [{"id": "a", "lua": "files/behaviour/a.lua"}]}, **v),
                                                {"files/behaviour/a.lua"}, ["harmonyrecomp"]),
               "parse_block refuses computed %s" % what, "computed")

    class P:
        m = {"behaviour": parsed, "packages": [{"id": "nathan-host"}]}
        uuid = U(9)
    P.files = files
    seat = dict(parsed["characters"]["nathan"], id=13)
    act = [{"id": "nathan", "title": "Nathan", "patch": P(), "chosen": {},
            "check": {"plan": {"features": ["behaviour"],
                               "behaviour": {"rows": [], "items": None, "characters": {"nathan": seat}}}}}]
    tmp = tempfile.mkdtemp()
    try:
        for pkg in (17, 42):
            mods = hodmods.Mods.behaviour_mods(act, {("nathan", "nathan-host"): {"package": pkg}})
            behaviourmod.write_mods(tmp, mods)
            with open(os.path.join(tmp, "behaviour", "nathan", "dss-text.json"), "rb") as f:
                got = json.loads(f.read())
            check(got == {"package": pkg, "text_bank": (pkg * 4) << 24} and
                  got["text_bank"] | 0x0E << 16 | 20 == nathan_dss_data.pair_text_first(pkg),
                  "package %d: dss-text.json {package, text_bank}; dss.lua's pair text is the compiled port's (%s)" % (
                      pkg, got))
            txt = open(os.path.join(tmp, "behaviour", "nathan", "behaviour.txt")).read()
            check("dss-text" in txt, "behaviour.txt lists dss-text among the data files")
        raises(lambda: hodmods.Mods.behaviour_mods(act, {}), "no installed package: the start is refused",
               "not installed")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_held_needs():
    print("-- held rules past 16, or several for one state: which builds take them (hodmods grown_problem)")

    class Game(hodmods.Mods):
        has = ()

        @classmethod
        def fork_has(cls, cfg, feature):
            return feature in cls.has

        @classmethod
        def fork_serves_files(cls, cfg):
            return True
    m = {"behaviour": {"rows": {}, "characters": {"a": {"host": "simon", "held": [{"state": 2 + i // 60} for i in range(300)]}}}}
    for has, want in (((), "it has 300 held rules of one character (4) and 60 held rules for one state (1): "),
                      ((behaviourmod.CHAR_FEATURE,), "it has 300 held rules of one character (16) and 60 held rules for one state (1): "),
                      ((behaviourmod.CHAR_FEATURE, behaviourmod.HELD_FEATURE), "")):
        Game.has = has
        got = Game.grown_problem(m, None, {})
        check(got.startswith(want) and bool(got) == bool(want), "%s: %r" % (", ".join(has) or "no feature", got))


def main():
    test_block()
    test_held_needs()
    test_commands()
    test_motions()
    test_nathan_host()
    test_nathan_dss_text()
    test_lines()
    test_def_clone()
    test_manifest()
    test_seat_names()
    test_take()
    test_nathan_hodmod()
    test_scan()
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
