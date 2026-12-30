"""Shot modules of mods players added (Part B): the HoD proxy's shot pool (hodshotmodules 3, hodshotpool 64; 32 before).

  .venv/Scripts/python.exe -I tools/hodlib/test_added_shots.py

  * cotmkit.added_shots_problem: only generic module-clone clones, in the package the enemy kit names, listed in
    enemy_kit.shots at the slot they clone at;
  * enemyproxy: the pool marks (pool_size), is_pool_shot_name, the modules.txt slot field, package_modules letting an
    added kit's shot module in only at the slot its manifest names, plan() refusing it without the pool.

Offline; writes only to a temp folder.
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import cotmkit, customenemies as ce, enemyclone, enemyproxy, hodmod  # noqa: E402

FAILS = []
BUILT = os.path.join(TOOLS, "dana_mods", "cotm-enemies.hodmod")
UUID = "11111111-2222-5333-8444-555555555555"
SHOT = {"kind": "module-clone", "params": {"template": "dllshotRegionHuman", "name": "dllshotAbcd", "slot": "0x86100000",
                                           "set": {"shot_id": 0x4051}}}
KIT = {
    "package": "cotm-kit",
    "recipes": [{"kind": "module-clone", "params": {"template": "DLL_FCbat", "name": "DLL_Abcde", "slot": "0x86000000"}}],
    "enemies": {"DLL_Abcde": {"title": "Abcde", "desc": "A test enemy.", "boss": False, "template": "DLL_FCbat",
                              "slot": "0x86000000", "voice": None, "stats": {"hp": 10},
                              "kit_shots": ["dllshotAbcd"]}},
    "shots": {"dllshotAbcd": "0x86100000"}, "items": [], "templates": [4]}


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix="addedshots_")
    saved = (ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE, enemyproxy.PROXY)
    try:
        run(tmp)
    finally:
        ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE, enemyproxy.PROXY = saved
        enemyproxy._POOL["key"] = None
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


def manifest(base, kit=KIT, make=None):
    m = copy.deepcopy(base)
    m["id"] = "my-mod"
    m.pop("uuid", None)
    m["uuid"] = UUID
    m["enemy_kit"] = copy.deepcopy(kit) if kit else None
    if not kit:
        m.pop("enemy_kit")
    for p in m["packages"]:
        p["make"] = {"dll/shot/dllshotAbcd.dll": copy.deepcopy(SHOT)} if make is None else make
    return m


def run(tmp):
    with zipfile.ZipFile(BUILT) as z:
        base = json.loads(z.read("hodmod.json").decode("utf-8"))
        names = set(z.namelist())
    # --- the manifest rule
    p = hodmod.parse_manifest(manifest(base), names)
    check(cotmkit.added_shots_problem(p) is None, "an enemy kit's module-clone shot at the kit's slot is fine")
    sp = cotmkit.spec_of(p, builtin=False)
    check(sp.shots == {"dllshotAbcd": 0x86100000} and sp.added and 2 in sp.templates and 4 in sp.templates,
          "its spec: the shot, and the DLC its clones are made from (2 for the shot template, 4 for the enemy's)")

    def problem(m, part, what):
        try:
            q = hodmod.parse_manifest(m, names)
        except hodmod.PatchError as e:   # (the package's own check refuses some of them before the loader's rule)
            check(True, "refused at parse: %s (%s)" % (what, str(e)[:90]))
            return
        why = cotmkit.added_shots_problem(q)
        check(bool(why) and part in why, "refused: %s (%s)" % (what, (why or "it passed")[:100]))
    shot_at = lambda **ch: {"dll/shot/dllshotAbcd.dll": {"kind": "module-clone", "params": dict(SHOT["params"], **ch)}}  # noqa: E731
    problem(manifest(base, make=shot_at(slot="0x86200000")), "not in enemy_kit.shots at that slot", "another slot than the kit's")
    problem(manifest(base, make=shot_at(name="dllshotOther")), "is not the module its recipe makes", "a file name that is not the recipe's")
    problem(manifest(base, kit=None), "only as one of its enemy kit's shots", "a shot module without an enemy kit")
    problem(manifest(base, make={"dll/shot/": {"kind": "cotm-kit-modules", "params": {}}}), "not a module-clone of a shot template",
            "the CotM's own recipe in an added mod")
    problem(manifest(base, make={"dll/shot/dllshotAbcd.dll": {"kind": "module-clone", "params": {
        "template": "DLL_FCbat", "name": "DLL_Qwert", "slot": "0x86300000"}}}), "not a module-clone of a shot template",
            "an enemy template as a shot")
    kit2 = copy.deepcopy(KIT)
    kit2["shots"]["dllshotMore"] = "0x86300000"
    problem(manifest(base, kit=kit2), "which no module-clone make entry", "a kit shot nothing makes")
    kit5 = copy.deepcopy(KIT)
    kit5["shots"] = {"dllshotAbcde": "0x86100000"}
    problem(manifest(base, kit=kit5, make=shot_at(name="dllshotAbcde")), "5 letters", "a shot named dllshot + 5 letters (own enemies')")
    kit6 = copy.deepcopy(KIT)
    kit6["shots"] = {"dllshotAbcd": "0x86100000", "dllshotabcd": "0x86300000"}
    problem(manifest(base, kit=kit6), "listed twice", "two shots whose names differ only in letter case")
    kit3 = copy.deepcopy(KIT)
    kit3["package"] = "other"
    # --- the proxy's pool
    check(enemyproxy.is_pool_shot_name("dllshotAbcd") and not enemyproxy.is_pool_shot_name("dllshotFCaxe") and
          not enemyproxy.is_pool_shot_name("dllshotAbcdefghijklmn") and not enemyproxy.is_pool_shot_name("DLL_Abcde"),
          "is_pool_shot_name: dllshot + 1-13, never an official one's")
    proxy = os.path.join(tmp, "dxgi.dll")
    with open(proxy, "wb") as f:
        f.write(b"MZ" + b"\0" * 8 + b"hodshotmodules 3\0hodshotpool 32\0")
    check(enemyproxy.pool_size(proxy) == 32, "pool_size reads both marks (32)")
    with open(proxy, "wb") as f:
        f.write(b"MZ" + b"\0" * 8 + b"hodshotmodules 3\0hodshotpool 99\0")
    check(enemyproxy.pool_size(proxy) == 64, "... never more than the 64 clone slots")
    with open(proxy, "wb") as f:
        f.write(b"MZ" + b"\0" * 8 + b"hodshotmodules 3\0hodshotpool 64\0")
    check(enemyproxy.pool_size(proxy) == 64, "pool_size reads the 64-slot proxy's mark (64)")
    check(enemyproxy.slot_field_ok(0x86000000, 32) and enemyproxy.slot_field_ok(0x87F00000, 32) and
          not enemyproxy.slot_field_ok(0x89F00000, 32) and enemyproxy.slot_field_ok(0x89F00000, 64) and
          enemyproxy.slot_field_ok(0x8BE00000, 64) and not enemyproxy.slot_field_ok(0x86000000, 0),
          "slot_field_ok: slots 32-63 only with a 64-slot proxy, none without the pool")
    with open(proxy, "wb") as f:
        f.write(b"MZ" + b"\0" * 8 + b"hodshotmodules cotm\0")
    check(enemyproxy.pool_size(proxy) == 0, "an older proxy (the CotM mark only): no pool")
    info = {"guest_path": "dll/shot/dllshotabcd.dll", "pe_name": "dllshotabcd.dll", "library": "harmonyrecomp_dllshotAbcd.dll",
            "image_base": 0x86100000}
    check(enemyproxy.modules_line(info) == "module dll/shot/dllshotabcd.dll|dllshotabcd.dll|modules\\harmonyrecomp_dllshotAbcd.dll"
          and enemyproxy.modules_line(info, True).endswith("|0x86100000"), "modules_line: the slot field only when asked")
    # --- a package of an added kit in a fake market
    added, market = os.path.join(tmp, "added"), os.path.join(tmp, "market")
    os.makedirs(added)
    ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR = added, os.path.join(tmp, "builtin")
    os.makedirs(ce.BUILTIN_MODS_DIR)
    ce.MOD_ENEMY_STORE = os.path.join(tmp, "kits")
    with zipfile.ZipFile(os.path.join(added, "my-mod.hodmod"), "w") as z:
        z.writestr("hodmod.json", json.dumps({"id": "my-mod", "uuid": UUID, "title": "My mod", "enemy_kit": {
            "package": "cotm-kit", "enemies": {"DLL_Abcde": {"slot": "0x86000000"}}, "shots": {"dllshotAbcd": "0x86100000"}}}))

    def package(folder, mod="my-mod", pid="cotm-kit", slot=0x86100000, name="dllshotAbcd", xex=True):
        d = os.path.join(market, folder)
        os.makedirs(os.path.join(d, "hodmods", "harmonyrecomp"))
        os.makedirs(os.path.join(d, "dll", "shot"))
        with open(os.path.join(d, "mod.json"), "w") as f:
            json.dump({"kind": "hodmod", "hodmod": mod, "package_id": pid}, f)
        if xex:
            with open(os.path.join(d, "dll", "shot", name + ".dll"), "wb") as f:
                f.write(b"xex")
        with open(os.path.join(d, "hodmods", "harmonyrecomp", "harmonyrecomp_%s.dll" % name), "wb") as f:
            f.write(b"MZ lib")
        with open(os.path.join(d, "hodmods", "harmonyrecomp", "%s.harmonyrecomp.json" % name), "w") as f:
            json.dump({"name": name, "profile": "harmonyrecomp", "guest_path": "dll/shot/%s.dll" % name.lower(),
                       "pe_name": name.lower() + ".dll", "library": "harmonyrecomp_%s.dll" % name,
                       "image_base": "0x%08X" % slot, "layout": enemyclone.LAYOUT,
                       "runtime_imports": {"rexruntime.dll": ["a"]}, "engine": "x"}, f)
    package("HoDGameMod_23")
    got = [(i["name"], i["image_base"]) for _d, i, _l in enemyproxy.package_modules(market, "harmonyrecomp")]
    check(got == [("dllshotAbcd", 0x86100000)], "package_modules lets an added kit's shot module in (%s)" % got)
    shutil.rmtree(market)
    package("HoDGameMod_23", slot=0x86200000)
    check(enemyproxy.package_modules(market, "harmonyrecomp") == [], "... not at another slot than its manifest's")
    shutil.rmtree(market)
    package("HoDGameMod_23", pid="other-package")
    check(enemyproxy.package_modules(market, "harmonyrecomp") == [], "... not from another package than the kit's")
    shutil.rmtree(market)
    package("HoDGameMod_23", mod="not-a-kit-mod")
    check(enemyproxy.package_modules(market, "harmonyrecomp") == [], "... not from a mod without that shot in its kit")
    shutil.rmtree(market)
    package("HoDGameMod_23", name="dllshotZzzz")
    check(enemyproxy.package_modules(market, "harmonyrecomp") == [], "... not a shot its manifest does not list")
    shutil.rmtree(market)
    package("HoDGameMod_23", xex=False)
    check(enemyproxy.package_modules(market, "harmonyrecomp") == [], "... not without its module file in the package")
    print("(plan(): needs a game folder and a runtime; its pool problems are checked in the game-check note)")


if __name__ == "__main__":
    sys.exit(main())
