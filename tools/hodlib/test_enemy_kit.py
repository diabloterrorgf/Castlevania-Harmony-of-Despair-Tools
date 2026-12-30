"""A mod's enemy kit from its manifest (audit A1): hodmod's "enemy_kit" block and hodlib/cotmkit.py's KitSpec.

  * the block is checked (package, recipes with kit outputs, enemies, shots, items, templates, slots);
  * KitSpec from a mod that is not the built-in cotm-enemies one: its slots, its store folder, no native module code
    (extra None), enemy.json with the manifest's slot, the kit's files from a module-clone run;
  * the built-in cotm-enemies mod without a block still has its constants' kit;
  * a kit without slots (OpenHoD, T-recomp-fork-enemy-slots step 6): its form, the features it needs, the switch that still
    refuses it, the files' names on this PC, its files and package, and the build from two images (no compiler: a
    stand-in for enemymodule.build's caller).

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
from hodlib import cotmkit, customenemies, hodmod, modpackage, moduleclone as mc, modulelib, playerhost, relocmodule, resrecipes  # noqa: E402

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
    any_address(m, names)
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


BALL = {"kind": "module-clone", "params": {"template": "dllshotRegionHuman", "name": "mist-ball",
                                           "strings": {"sprite": "data/enemy/mist/p_ball.opd"}}}


def any_manifest(base):
    m = copy.deepcopy(base)
    m["id"] = "mist-mod"
    m["needs_features"] = ["enemy-by-module", "shots-by-name"]
    m["packages"][0]["make"] = {"dll/shot/mist-ball.dll": copy.deepcopy(BALL)}
    m["enemy_kit"] = {
        "package": m["packages"][0]["id"],
        "recipes": [{"kind": "module-clone", "params": {"template": "DLL_FCbat", "name": "mist-bat", "strings": {
            "sprite": "data/enemy/{name}/p_Mist.opd", "common_sprite": "data/enemy/{name}/p_none.opd",
            "module_name": "{name}"}}}],
        "enemies": {"mist-bat": {"title": "Mist Bat", "template": "DLL_FCbat", "stats": {"hp": 24}, "kit_shots": ["mist-ball"]}},
        "shots": ["mist-ball"], "templates": [2, 4],
        "files": {"mist-bat/portrait.png": "files/kit/p.png", "mist-bat/sprites/{name}/p_Mist.opd": "files/kit/s.opd"}}
    b = m["behaviour"]
    m["behaviour"] = dict({k: b[k] for k in ("families", "scripts")}, api=2, enemies=[
        {"id": "mistbat", "module": "mist-bat", "think": "beside", "base": "bat", "preload_shots": [{"shot": "ball"}]}],
        shots=[{"id": "ball", "module": "mist-ball", "think": "beside", "base": "legion_body"}])
    return m


def any_address(base, names):
    print("-- a kit without slots")
    m = any_manifest(base)
    names = set(names) | {"files/kit/p.png", "files/kit/s.opd"}
    keep = hodmod.ENEMY_BY_MODULE
    try:
        hodmod.ENEMY_BY_MODULE = False
        refused(m, names, "can't install yet", "a mod in order, while the switch is off")
        bad = copy.deepcopy(m)
        bad["needs_features"] = []
        refused(bad, names, "enemy-by-module", "what is wrong with it comes first")
        hodmod.ENEMY_BY_MODULE = True
        _any_address(m, names)
    finally:
        hodmod.ENEMY_BY_MODULE = keep


def _any_address(m, names):
    p = hodmod.parse_manifest(m, names)
    ek = p["enemy_kit"]
    check(ek["any_address"] is True and ek["shots"] == {"mist-ball": None} and ek["enemies"]["mist-bat"]["slot"] is None and
          p["behaviour"]["enemies"][0]["module"] == "mist-bat" and p["behaviour"]["api"] == 2 and
          p["behaviour"]["mod_uuid"] == m["uuid"].replace("-", "") and "script-values" in p["needs_features"],
          "the block parses (no slot; api 2 brings the mod's UUID and the feature that runs it)")

    def ch(fn):
        x = copy.deepcopy(m)
        fn(x, x["enemy_kit"], x["behaviour"])
        return x
    for fn, part, what in (
            (lambda x, k, b: x.update(needs_features=["enemy-by-module"]), "shots-by-name", "shots without their feature"),
            (lambda x, k, b: x.update(needs_features=["shots-by-name"]), "enemy-by-module", "enemies without theirs"),
            (lambda x, k, b: b.update(api=1), "behaviour.api: 2", "shots with api 1"),
            (lambda x, k, b: k["enemies"]["mist-bat"].update(slot="0x86000000"),
             "enemy_kit.enemies.mist-bat has a slot and enemy_kit.recipes[0] has none", "an enemy with a slot"),
            (lambda x, k, b: k["recipes"][0]["params"].update(slot="0x86000000"),
             "enemy_kit.recipes[0] has a slot and enemy_kit.enemies.mist-bat has none", "a recipe with a slot"),
            (lambda x, k, b: k.update(shots={"mist-ball": "0x86100000"}),
             "enemy_kit.shots has a slot and enemy_kit.recipes[0] has none", "shots with slots"),
            (lambda x, k, b: b["enemies"][0].update(slot="auto"), "has a slot and behaviour.shots[0] has none",
             "a script's enemy with \"auto\""),
            (lambda x, k, b: x["packages"][0].update(make={"dll/shot/dllshotBall.dll": {"kind": "module-clone", "params": {
                "template": "dllshotRegionHuman", "name": "dllshotBall", "slot": "0x86100000"}}}),
             "dllshotBall.dll has a slot and enemy_kit has none", "a package's shot with a slot"),
            (lambda x, k, b: k.update(shots=["mist-ball", "Mist-Bat"]), "listed twice", "an enemy and a shot of one name"),
            (lambda x, k, b: k.update(shots=["mist ball"]), "the mod's own", "a name with a space"),
            (lambda x, k, b: k["files"].update({"mist-bat/sprites/DLL_Abcde/a.opd": "files/kit/s.opd"}), "enemy_kit.files",
             "a sprite folder written out"),
            (lambda x, k, b: x["packages"][0]["make"].update({"dll/shot/other.dll": copy.deepcopy(BALL)}),
             "not a shot module", "a make entry under another name")):
        refused(ch(fn), names, part, what)
    check(cotmkit.added_shots_problem(p) is None, "its shot is in order")

    def hundred(x, k, b):
        shot = x["packages"][0]["make"].pop("dll/shot/mist-ball.dll")
        for i in range(100):
            n = "e%d" % i
            k["enemies"][n] = dict(k["enemies"]["mist-bat"], kit_shots=["s%d" % i])
            k["recipes"].append({"kind": "module-clone", "params": dict(k["recipes"][0]["params"], name=n)})
            x["packages"][0]["make"]["dll/shot/s%d.dll" % i] = dict(shot, params=dict(shot["params"], name="s%d" % i))
            b["enemies"].append(dict(b["enemies"][0], id=n, module=n, preload_shots=[{"shot": "s%d" % i}]))
            b["shots"].append(dict(b["shots"][0], id="s%d" % i, module="s%d" % i))
        x["packages"][0]["make"]["dll/shot/mist-ball.dll"] = shot
        k["shots"] = ["mist-ball"] + ["s%d" % i for i in range(100)]
    big = hodmod.parse_manifest(ch(hundred), names)
    got = cotmkit.pick_names(big)
    check(cotmkit.added_shots_problem(big) is None and len({v.lower() for v in got.values()}) == 202,
          "a mod of 101 enemies and 101 shots, each with a file name of its own")
    x = hodmod.parse_manifest(ch(lambda x, k, b: k["shots"].append("extra")), names)
    check("no module-clone make entry" in (cotmkit.added_shots_problem(x) or ""), "a shot nothing makes is said")
    x = ch(lambda x, k, b: (k.update(shots=[]), k["enemies"]["mist-bat"].update(kit_shots=[]),
                            b.pop("shots"), b["enemies"][0].pop("preload_shots"), b.update(api=1)))
    check("is not in enemy_kit.shots" in (cotmkit.added_shots_problem(hodmod.parse_manifest(x, names)) or ""),
          "a shot the kit does not list is said")

    # the names on this PC
    got = cotmkit.pick_names(p)
    check(got == cotmkit.pick_names(p) and mc.module_name_ok(got["mist-bat"], "enemy") and len(got["mist-ball"]) == 17 and
          mc.module_name_ok(got["mist-ball"], "shot"), "each module gets a file name, the same each time (%s)" % got)
    other = dict(p, uuid="22222222-2222-4222-8222-222222222222")
    check(not set(got.values()) & set(cotmkit.pick_names(other).values()), "another mod with the same names: other files")
    t = cotmkit.pick_names(p, taken=[got["mist-bat"].upper()])
    check(t["mist-bat"].lower() != got["mist-bat"].lower() and t["mist-ball"] == got["mist-ball"], "a taken name: the next one")
    check(cotmkit.pick_names(p, kept=t) == t and cotmkit.pick_names(p, taken=[t["mist-bat"]], kept=t)["mist-bat"] !=
          t["mist-bat"], "a name the kit has here stays, unless another module took it")
    x = hodmod.parse_manifest(ch(lambda x, k, b: (k["enemies"].update({"DLL_ExBat": k["enemies"].pop("mist-bat")}),
                                                  k["recipes"][0]["params"].update(name="DLL_ExBat"), k.pop("files"),
                                                  b["enemies"][0].update(module="DLL_ExBat"))), names)
    check(cotmkit.pick_names(x)["DLL_ExBat"] == "DLL_ExBat" and
          cotmkit.pick_names(x, taken=["dll_exbat"])["DLL_ExBat"] != "DLL_ExBat",
          "a name a file can have is the file's, when free")
    olds = {"DLL_PWorm", "DLL_FCbat"}
    check(not {v.lower() for v in cotmkit.pick_names(x, kept={"DLL_ExBat": "DLL_PWorm"}).values()} &
          {o.lower() for o in olds}, "never one of the CotM modules' names")

    # the kit
    none = cotmkit.spec_of(p)
    check(none.any_address and none.slots == {}, "a spec without names says what the kit is")
    try:
        cotmkit.targets("PKG", None, none)
        check(False, "nothing is made without names")
    except cotmkit.CotmKitError as e:
        check("no file name on this PC yet" in str(e), "nothing is made without names (%s)" % e)
    spec = cotmkit.spec_of(p, names=got)
    bat, ball = got["mist-bat"], got["mist-ball"]
    check(spec.guest_paths() == {"mist-bat": "dll/enemy/%s.dll" % bat.lower(), "mist-ball": "dll/shot/%s.dll" % ball.lower()}
          and spec.module(ball) == {"kind": "shot", "slot": None}, "the guest paths for behaviour.txt")
    from hodlib import behaviourmod
    text = behaviourmod.manifest_text(2, [("main", "lua")], enemies=p["behaviour"]["enemies"],
                                      module_paths=spec.guest_paths())
    check("enemy mistbat module dll/enemy/%s.dll beside\n" % bat.lower() in text, "and its lines")
    mod_files = {"files/kit/p.png": b"PNG", "files/kit/s.opd": b"OPD"}
    params = spec.recipes[0][1]
    files = cotmkit.kit_files([("module-clone", params, {bat + ".dll": b"MZ"})], 3, spec, mod_files)
    ej = json.loads(files["mist-bat/enemy.json"])
    check(files["mist-bat/module/%s.dll" % bat] == b"MZ" and files["mist-bat/sprites/%s/p_Mist.opd" % bat] == b"OPD" and
          ej["name"] == "mist-bat" and ej["module"] == bat and ej["sprites"] == [bat] and "image_base" not in ej and
          ej["mod_uuid"] == m["uuid"], "the kit's folder has the mod's name, the files in it this PC's")
    with tempfile.TemporaryDirectory() as tmp:
        cotmkit.write_kit(files, tmp, spec)
        check(cotmkit.kept_names(p, tmp) == got and cotmkit.kept_names(other, tmp) == {}, "the names are kept with the kit")
        tg = cotmkit.targets("PKG", tmp, spec, prof="hodfork")
        check([t[0] for t in tg] == [bat, ball] and os.path.isfile(tg[0][1]) and
              tg[1][1] == os.path.join("PKG", "dll", "shot", ball + ".dll"), "its modules' files")
    s = cotmkit.local_package(p["packages"][0], spec)
    check(list(s["make"]) == ["dll/shot/%s.dll" % ball] and s["shot_modules"] == list(s["make"]) and
          s["make"]["dll/shot/%s.dll" % ball]["params"]["module"] == ball and
          "dll/shot/mist-ball.dll" in p["packages"][0]["make"], "the package makes the shot under this PC's name")
    keep_run = modpackage._resource_run
    modpackage._resource_run = lambda spec_, r, *a: {r["params"]["module"] + ".dll": b"SHOT"}
    try:
        out = modpackage.assemble(dict(s, own=[], add={}), {}, None, s["built_package"], lambda rel: None)
    finally:
        modpackage._resource_run = keep_run
    check(out.get("dll/shot/%s.dll" % ball) == b"SHOT", "the package holds it (%s)" % ", ".join(out))

    # no claims, no clashes
    claims = {}
    check(cotmkit.kit_claim_problem(spec, False, claims, "Mist", True) is None and claims == {}, "it claims nothing")
    with tempfile.TemporaryDirectory() as tmp:
        check(cotmkit.slot_clashes(tmp, spec) == [], "and clashes with no slot")

    # the build
    made = []
    mc_clone, mc_build, reader = mc.clone_module, mc.build_module, mc.content_reader
    stubs = {"runtime_key": lambda r: "rt", "usable_with": lambda lib, r: "", "profile_for": lambda r: "hodfork",
             "runtime_of": lambda exe: "RT"}
    old = {k: getattr(playerhost, k) for k in stubs}

    def clone(name, source, unpack=None, spec=None, base=None, **k):
        return b"%s@%X" % (name.encode(), base), {}

    def build_module(prof, name, src, out, extra=None, log=None, spec=None, reloc=None):
        made.append((prof, name, spec, reloc))
        with open(os.path.join(out, modulelib.module_file(name)), "wb") as f:
            f.write(b"LIB")
        info = {"name": name, "profile": prof, "image_base": "0x86000000", "guest_path": mc.guest_path(name, spec)}
        if reloc is not None:
            info.update(relocatable=True, layout=relocmodule.LAYOUT)
        with open(os.path.join(out, "%s.%s.json" % (name, prof)), "w") as f:
            json.dump(info, f)
        return info
    mc.clone_module, mc.build_module, mc.content_reader = clone, build_module, lambda d: lambda src: b"T"
    for k, v in stubs.items():
        setattr(playerhost, k, v)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            xex, cache = os.path.join(tmp, bat + ".dll"), os.path.join(tmp, "cache")
            with open(xex, "wb") as f:
                f.write(b"%s@86000000" % bat.encode())
            hit = cotmkit.build(bat, xex, "RT", cache=cache, profile={"source": "root"}, spec=spec, content_dir="C")
            check(made == [("hodfork", bat, {"kind": "enemy", "slot": None}, b"%s@86100000" % bat.encode())] and
                  hit[1]["relocatable"] is True, "a library for any address: built from the module at two bases")
            sha = playerhost._sha_file(xex)
            check(cotmkit.find(bat, "RT", sha, cache=cache, anywhere=True) is not None and
                  cotmkit.find(bat, "RT", sha, cache=cache) is None, "the cache keeps it apart from one at a slot")
            out = os.path.join(tmp, "out")
            cotmkit.place(hit, bat, xex, out, False)
            xs = playerhost.extra_digest(None)
            check(cotmkit.placed(bat, xex, out, "RT", xs, False, True) and
                  not cotmkit.placed(bat, xex, out, "RT", xs, False), "and so do the kit's folders")
            with open(xex, "wb") as f:
                f.write(b"another module")
            try:
                cotmkit.build(bat, xex, "RT", cache=cache, profile={"source": "root"}, spec=spec, content_dir="C")
                check(False, "a module file the recipe doesn't make is refused")
            except cotmkit.CotmKitError as e:
                check("other tools" in str(e), "a module file the recipe doesn't make is refused (%s)" % e)
            playerhost.profile_for = lambda r: "harmonyrecomp"
            check(cotmkit.ensure(tmp, "x.exe", spec=spec)["text"] == cotmkit.OPENHOD_ONLY, "another game: said, nothing built")
    finally:
        mc.clone_module, mc.build_module, mc.content_reader = mc_clone, mc_build, reader
        for k, v in old.items():
            setattr(playerhost, k, v)


if __name__ == "__main__":
    sys.exit(main())
