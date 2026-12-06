"""A mod's enemy kit from its manifest (audit A1): hodmod's "enemy_kit" block and hodlib/cotmkit.py's KitSpec.

  * the block is checked (package, recipes with kit outputs, enemies, shots, items, templates, slots);
  * KitSpec from a mod that is not the built-in cotm-enemies one: its slots, its store folder, no native module code
    (extra None), enemy.json with the manifest's slot, the kit's files from a module-clone run;
  * the built-in cotm-enemies mod without a block still has its constants' kit.

  .venv/Scripts/python.exe -I tools/hodlib/test_enemy_kit.py

Reads the built tools/modloader/mods/cotm-enemies.hodmod (its manifest, as the base of a made-up mod). Writes only to a
temp folder.
"""
import copy
import json
import os
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import cotmkit, customenemies, hodmod, moduleclone as mc, resrecipes  # noqa: E402

FAILS = []
BUILT = os.path.join(TOOLS, "dana_mods", "cotm-enemies.hodmod")


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def refused(m, names, part, what):
    try:
        hodmod.parse_manifest(m, names)
    except hodmod.PatchError as e:
        check(part in str(e), "refused: %s (%s)" % (what, str(e)[:100]))
        return
    check(False, "refused: %s (it parsed)" % what)


KIT = {
    "package": "cotm-kit",
    "recipes": [{"kind": "module-clone",
                 "params": {"template": "DLL_FCbat", "name": "DLL_Abcde", "slot": "0x86000000",
                            "strings": {"sprite": "data/enemy/{name}/p_Abcde.opd"}}}],
    "enemies": {"DLL_Abcde": {"title": "Abcde", "desc": "A test enemy.", "boss": False, "template": "DLL_FCbat",
                              "slot": "0x86000000", "voice": None,
                              "stats": {"hp": 10, "attack": 2, "defense": 0, "points": 5, "soul": 0, "soul_chance": 0},
                              "kit_shots": ["dllshotAbcd"]}},
    "shots": {"dllshotAbcd": "0x86100000"},
    "items": [{"type": 6, "index": 120, "name": {"en": "Abcde", "de": "Abcde"}}],
    "templates": [4],
}


def main():
    with zipfile.ZipFile(BUILT) as z:
        base = json.loads(z.read("hodmod.json").decode("utf-8"))
        names = set(z.namelist())
    m = copy.deepcopy(base)
    m["id"] = "my-kit-mod"
    m["uuid"] = "11111111-1111-4111-8111-111111111111"   # (a mod of its own: its identity is its own)
    m["enemy_kit"] = copy.deepcopy(KIT)
    # the cotm manifest has its own kit block now or not: the made-up mod's own is what is checked
    p = hodmod.parse_manifest(m, names)
    ek = p["enemy_kit"]
    check(ek["enemies"]["DLL_Abcde"]["slot"] == 0x86000000 and ek["shots"] == {"dllshotAbcd": 0x86100000} and
          ek["templates"] == [4] and ek["recipes"][0]["kind"] == "module-clone", "a kit block parses (slots as numbers)")
    spec = cotmkit.spec_of(p, builtin=False)
    check(spec.key == ("my-kit-mod", "cotm-kit") and spec.slots["DLL_Abcde"] == 0x86000000 and
          spec.module("dllshotAbcd") == {"kind": "shot", "slot": 0x86100000} and
          spec.module("DLL_Abcde")["kind"] == "enemy", "the spec: key, slots, module kinds")
    check(cotmkit.extra("DLL_Abcde", spec) is None and not spec.native, "a mod's modules are plain clones (no native code)")
    check(cotmkit.spec_of(p, builtin=True).native is False, "a built-in mod not in NATIVE has none either")
    # the kit's files from a module-clone run (its enemy output goes in the kit)
    rec = ek["recipes"][0]
    check(resrecipes.is_kit("module-clone"), "module-clone is a kit kind")
    made = [("module-clone", rec["params"], {"DLL_Abcde.dll": b"MZ"})]
    # (the made-up enemy needs its own sprite folder and portrait to be a complete kit: only the pieces are checked)
    try:
        cotmkit.kit_files(made, 3, spec)
        check(False, "an incomplete kit is refused")
    except cotmkit.CotmKitError as e:
        check("portrait.png" in str(e) or "sprites" in str(e), "an incomplete kit is refused (%s)" % e)
    ej = cotmkit.enemy_json("DLL_Abcde", 3, spec)
    check(ej["mod"] == "my-kit-mod" and ej["image_base"] == "0x86000000" and ej["kit_shots"] == ["dllshotAbcd"],
          "enemy.json from the spec")
    with tempfile.TemporaryDirectory() as tmp:
        files = {"DLL_Abcde/enemy.json": b"{}", "items.json": b"{}"}
        cotmkit.write_kit(files, tmp, spec)
        check(os.path.isfile(os.path.join(tmp, "my-kit-mod", "DLL_Abcde", "enemy.json")),
              "the kit goes in the store folder of the mod's id")
        check(not os.path.exists(os.path.join(tmp, "cotm-enemies")), "and not in the CotM mod's")
    check(cotmkit.targets("PKG", None, spec)[-1][1] == os.path.join("PKG", "dll", "shot", "dllshotAbcd.dll"),
          "the shot modules' files are in the package folder")
    cp = hodmod.parse_manifest(base, names)   # (the built CotM mod's own block: the constants' kit, scripted since
    cs, k0 = cotmkit.spec_of(cp, builtin=True), cotmkit.cotm_spec()   # cotmkit.SCRIPTED: plain module clones)
    check(cp["enemy_kit"] is not None and cs is not k0 and not cs.native and cs.key == k0.key and cs.slots == k0.slots and
          list(cs.enemies) == list(k0.enemies) and list(cs.shots) == list(k0.shots) and cs.items == k0.items and
          cs.kinds == tuple(k for k in k0.kinds if k != "cotm-enemy-modules") + ("module-clone",) * len(k0.enemies) and
          cs.templates == k0.templates and
          all(cotmkit.enemy_json(n, 5, cs) == cotmkit.enemy_json(n, 5, k0) for n in k0.enemies),
          "the built cotm-enemies manifest's enemy_kit block gives the constants' kit")
    c = cotmkit.spec_of({"id": "cotm-enemies"}, builtin=True)
    check(c is cotmkit.cotm_spec() and c.native and len(c.enemies) == 3 and len(c.shots) == 7,
          "the built-in cotm-enemies mod keeps the constants' kit (3 enemies, 7 shot modules)")
    keep_mods = {k: sys.modules.get(k) for k in ("cotmmodule", "cotmmodule.cotmmodule")}
    keep_scripted = cotmkit.SCRIPTED
    try:   # (a release has no tools/cotmmodule, proxyrelease.DANA_PACKAGES: the old compiled kit is refused plainly)
        for k in keep_mods:
            sys.modules[k] = None
        cotmkit.SCRIPTED = False
        try:
            cotmkit.extra("DLL_PWorm", c)
            check(False, "a release without the CotM module code: the compiled kit refused (no error)")
        except cotmkit.CotmKitError as e:
            check("don't ship" in str(e), "a release without the CotM module code: the compiled kit refused (%s)" % e)
    finally:
        cotmkit.SCRIPTED = keep_scripted
        for k, v in keep_mods.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    check(cotmkit.spec_of({"id": "cotm-enemies"}, builtin=False) is None, "an added copy of that id has no kit")
    with tempfile.TemporaryDirectory() as tmp:   # (a built-in mod's kit enemies are mod enemies the editor may place)
        with zipfile.ZipFile(os.path.join(tmp, "my-kit-mod.hodmod"), "w") as z:
            z.writestr("hodmod.json", json.dumps({"id": "my-kit-mod", "enemy_kit": KIT}))
        keep = customenemies.BUILTIN_MODS_DIR
        customenemies.BUILTIN_MODS_DIR = tmp
        try:
            names_ok = customenemies.mod_module_names()
        finally:
            customenemies.BUILTIN_MODS_DIR = keep
        check("dll_abcde" in names_ok and "dll_pworm" in names_ok,
              "customenemies.mod_module_names: the built-in manifests' kit enemies and the CotM ones")
    # the art an added mod's kit carries (enemy_kit.files)
    art = {"DLL_Abcde/portrait.png": "files/kit/p.png", "DLL_Abcde/sprites/DLL_Abcde/p_Abcde.opd": "files/kit/s.opd"}
    names2 = set(names) | set(art.values())
    mf = copy.deepcopy(m)
    mf["enemy_kit"]["files"] = art
    pf = hodmod.parse_manifest(mf, names2)
    check(pf["enemy_kit"]["files"] == art, "enemy_kit.files parses (the mod's own files, art paths of a kit enemy)")
    sf = cotmkit.spec_of(pf, builtin=False)
    mod_files = {"files/kit/p.png": b"PNG", "files/kit/s.opd": b"OPD"}
    made = [("module-clone", pf["enemy_kit"]["recipes"][0]["params"], {"DLL_Abcde.dll": b"MZ"})]
    kf = cotmkit.kit_files(made, 3, sf, mod_files)
    check(kf["DLL_Abcde/module/DLL_Abcde.dll"] == b"MZ" and kf["DLL_Abcde/portrait.png"] == b"PNG" and
          kf["DLL_Abcde/sprites/DLL_Abcde/p_Abcde.opd"] == b"OPD" and "DLL_Abcde/enemy.json" in kf,
          "an added kit's files: the module-clone's module and the art the mod carries")
    try:
        cotmkit.kit_files(made, 3, sf, {})
        check(False, "a kit file the mod doesn't carry is refused (it passed)")
    except cotmkit.CotmKitError as e:
        check("does not carry" in str(e), "a kit file the mod doesn't carry is refused")
    for bad, what in (({"DLL_Zzzzz/portrait.png": "files/kit/p.png"}, "a path of an enemy the kit has not"),
                      ({"DLL_Abcde/module/DLL_Abcde.dll": "files/kit/p.png"}, "a module file"),
                      ({"DLL_Abcde/sprites/../x": "files/kit/p.png"}, "a path with .."),
                      ({"DLL_Abcde/portrait.png": "files/kit/none.png"}, "a file the mod does not carry"),
                      ({"DLL_Abcde/portrait.png": "hodmod.json"}, "a file outside files/"),
                      ({"DLL_Abcde/portrait.png": ["x"]}, "a file that is a list")):
        x = copy.deepcopy(mf)
        x["enemy_kit"]["files"] = bad
        refused(x, names2, "enemy_kit.files", what)
    # refusals
    def mk(**ch):
        x = copy.deepcopy(m)
        x["enemy_kit"] = dict(copy.deepcopy(KIT), **ch)
        return x

    def en(**ch):
        e = copy.deepcopy(KIT["enemies"])
        e["DLL_Abcde"].update(ch)
        return mk(enemies=e)
    refused(mk(package="nope"), names, "one of the mod's packages", "a package that is not the mod's")
    refused(mk(extra=1), names, "enemy_kit:", "an unknown key")
    refused(mk(recipes=[{"kind": "cotm-nope", "params": {}}]), names, "resource recipes", "an unknown recipe kind")
    nokit = next(k for k in resrecipes.KINDS if not resrecipes.is_kit(k))
    refused(mk(recipes=[{"kind": nokit, "params": {}}]), names, "makes no enemy kit files", "a recipe that makes no kit files")
    refused(en(slot="0x86100000"), names, "share the clone slot", "an enemy at a shot module's slot")
    refused(en(slot="0x8600000"), names, "1 MB", "a bad slot")
    refused(en(template="dllshotRegionHuman"), names, "template is one of", "a shot template for an enemy")
    refused(en(kit_shots=["dllshotNope"]), names, "kit_shots", "a kit shot that is not in shots")
    refused(en(stats={"hp": 1, "bogus": 2}), names, "stats", "an unknown stat")
    refused(mk(enemies={"DLL_ab": copy.deepcopy(KIT["enemies"]["DLL_Abcde"])}), names, "enemy module's name", "a bad enemy name")
    refused(mk(shots={"dllshot": "0x86100000"}), names, "shot module's name", "a bad shot name")
    refused(mk(items=[{"type": 6}]), names, "items", "an item without index and name")
    refused(mk(package=[]), names, "one of the mod's packages", "a package that is a list")
    refused(en(template=[]), names, "template is one of", "a template that is a list")
    refused(en(kit_shots=5), names, "kit_shots", "kit_shots that is a number")
    refused(en(kit_shots=[[]]), names, "kit_shots", "a kit shot that is a list")
    for t in ([None], {"x": 1}):
        bad = copy.deepcopy(KIT["recipes"])
        bad[0]["params"]["template"] = t
        refused(mk(recipes=bad), names, "params", "a recipe template that is a %s" % type(t).__name__)
    bad = copy.deepcopy(KIT["recipes"])
    bad[0]["params"]["slot"] = "0x86200000"
    refused(mk(recipes=bad), names, "not one of the kit's modules", "a module-clone at another slot than the kit's")
    x = copy.deepcopy(m)
    x["needs"] = [n for n in x["needs"] if n != "packages"]
    x["enemy_kit"] = copy.deepcopy(KIT)
    refused(x, names, "", "a kit in a mod without packages")
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
