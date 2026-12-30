"""Offline test of the enemies and shots of format 2 mods (docs/research/OPENHOD_FORMAT2_ENEMIES.md): the Mod Loader's sync makes
their kits and the shared package from the player's own game files and DLC 04 (read only) in %TEMP%; a level with the
enemies is installed. A shot is data for OpenHoD: no module is made or asked for (only a copied enemy still has one). Host libraries are stand-ins; no game is started.

  py -3 -I tools/modloader/test_mods2_enemies.py              (skips when the game's files are not in this checkout)
  py -3 -I tools/modloader/test_mods2_enemies.py --game EXE [--mod X.hodmod --rom ROM.gba]
        --mod: another format 2 mod with enemies in place --rom: the file its resources take
        --build OPENHOD_EXE: also builds the first mod's real host libraries with that build's exe (read only; minutes)
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_any_address_mods as aa  # noqa: E402
import test_mods2_package as pkg  # noqa: E402
from hodlib import (cotmkit, customenemies as ce, dlccopies, enemyproxy, hodmod, levelrefs, mod2check,  # noqa: E402
                    mod2enemies, sharedpack, stagefp, toolcaps)
from hodlib.stage import StageDef  # noqa: E402
from modloader import modlist  # noqa: E402

FAILS = pkg.FAILS
check = pkg.check
uid = aa.uid
REAL_KITS = None
REAL_ENSURE = cotmkit.ensure


def made_up(n, read):
    """A mod with a copy of the bat with own art, one without, a shot of each base and a soul; mods of every n have the same ids."""
    def dlc(name):
        return read("dlc:04/data/enemy/DLL_FCbat/" + name)
    art = {"files/a/" + x: dlc(x) for x in ("p_FCbat.opd",)}
    from hodlib import hostparts
    pages, palettes = hostparts.opd_names(art["files/a/p_FCbat.opd"])
    for x in palettes + [p if p.lower().endswith(".csr") else p + ".csr" for p in pages]:
        art["files/a/" + x] = dlc(x)
    m = {"format": "hodmod", "format_version": 2, "uuid": uid(700 + n), "id": "foes%d" % n, "version": 1, "title": "Foes %d" % n,
         "items": [{"id": "bat-soul", "uuid": uid(710 + n), "kind": "soul", "copy_of": "game:soul/r-zombie", "name": "Bat %d" % n,
                    "shot": "soul-shot"}],
         "enemies": [{"id": "big-bat", "uuid": uid(720 + n), "copy_of": "game:enemy/r-vampire-bat", "name": "Big Bat %d" % n,
                      "stats": {"hp": 20 + n}, "art": "files/a/p_FCbat.opd", "portrait": "files/p.png", "shots": ["ball"]},
                     {"id": "same-bat", "uuid": uid(730 + n), "copy_of": "game:enemy/r-vampire-bat", "name": "Same Bat %d" % n,
                      "stats": {"hp": 5}, "portrait": "files/p.png"}],
         "shots": [{"id": "ball", "base": "legion-body", "art": "files/a/"},
                   {"id": "soul-shot", "base": "zombie-soul", "art": "files/a/", "attributes": 1026}],
         "loot": {"drops": [{"enemy": "big-bat", "item": "bat-soul", "chance": 4},
                            {"enemy": uid(799), "item": "bat-soul", "chance": 1}]}}
    return m, dict(art, **{"files/p.png": aa.png()})


def shas(folder):
    """{path: sha256} under a folder, its host libraries left out."""
    out = {}
    for d, _s, names in os.walk(folder):
        for n in names:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, folder).replace(os.sep, "/")] = hashlib.sha256(f.read()).hexdigest()
    return out


class Site(pkg.Site):
    DLC = (4,)   # (the copied enemies': the shots need none)

    def __init__(self, tmp, read):
        super().__init__(tmp, read)
        ld, real = self.loader, glob.glob(os.path.join(os.path.dirname(pkg.EXE), "user", "0" * 16, "*", "00000002"))[0]
        for n in self.DLC:
            folder = hodmod.Stack(self.gd, None, real).dlc_folder(n)
            shutil.copytree(os.path.join(real, folder), os.path.join(ld.root, folder))
        ld.m.__class__.stamp = set(type(ld.m).stamp) | aa.FEATURES | {mod2check.LOOT, mod2check.SCRIPTS, mod2enemies.SHOTS_FEATURE}
        self.ml._mod_enemy_kits = REAL_KITS
        self.kits = ce.MOD_ENEMY_STORE = os.path.join(tmp, "kits")
        ld.dir = ce.ADDED_MODS_DIR = ld.m.user_dir   # (mods the player added, not the tools' own)
        os.makedirs(ld.dir, exist_ok=True)
        ce.BUILTIN_MODS_DIR = os.path.join(tmp, "none")
        ce.MOD_STATE_FILE = os.path.join(tmp, "none.json")   # (not the on and off marks of the mods on this PC)
        cotmkit.ensure, cotmkit.status, ce.target_is_openhod = aa.fake_ensure, lambda *a, **k: None, lambda: True
        toolcaps.is_openhod, toolcaps.has_feature = lambda: True, lambda name, exe=None: True   # (not the game paths.json names)
        enemyproxy._game_running, enemyproxy._approved_path = lambda e: False, lambda: os.path.join(tmp, "approved.json")
        self.ld = types.SimpleNamespace(market=ld.root, gd=self.gd)
        self.library = aa.Site.library

    def level(self, n, enemies):
        return aa.Site.install(self, n, enemies)

    def order(self, *ids):
        for k, i in enumerate(ids):
            self.loader.store["hodmods.json"][i]["order"] = k


def build(s, mod_id, exe, tmp):
    """The real host libraries of one mod's enemies and shots, from the modules the sync made."""
    print("-- real libraries (%s)" % exe)
    m = next(m for m in s.loader.scan()[0].values() if m["id"] == mod_id)
    spec = cotmkit.spec_of(m["patch"].m, names=m["kit_names"])
    for f in glob.glob(os.path.join(s.folder(), "hodmods", "*", "*")) + \
            glob.glob(os.path.join(s.kits, mod_id, "**", "hodmods", "*", "*"), recursive=True):
        os.remove(f)   # (the stand-ins)
    t, done, cache = time.time(), [], os.path.join(tmp, "cache")
    r = REAL_ENSURE(s.folder(), exe, then=lambda *a: done.append(a), spec=spec, cache=cache)
    check(r["state"] == "building", "the build starts (%s)" % r)
    while r["state"] == "building" and not done and time.time() - t < 3000:
        time.sleep(1)
    check(bool(done) and done[0][0] == "done", "every library is built (%d s, %s)" % (time.time() - t, done))
    check(REAL_ENSURE(s.folder(), exe, spec=spec, cache=cache)["state"] == "ready", "the next start: in place, nothing built")
    check(not spec.shots and not any("dllshot" in f for f in os.listdir(cache)), "no library was built for a shot")


def run(tmp, read, first, rom, exe=None):
    s = Site(tmp, read)
    mods = [first or made_up(1, read), made_up(2, read)]
    ids = [m["id"] for m, _f in mods]
    s.loader.put(*mods)
    if rom:
        p = next(p for p in s.loader.m.patches() if p.id == ids[0])
        res = s.loader.m.resources_of(p)
        res.extract(mods[0][0]["resources"]["sources"][0]["id"], rom)
    bad = {i: (m["check"] or {}).get("reason") for i, m in s.loader.scan()[0].items() if not (m["check"] or {}).get("plan")}
    check(not bad, "both mods can be on %s" % bad)
    failed = s.sync()
    check(not failed, "the first sync: both mods, with the same enemy and shot ids when both are made up (%s)" % failed)
    if failed:
        return
    want = {(m["uuid"], x["id"]) for m, _f in mods for x in m["shots"]}
    data = no_modules(s, mods)
    check(len(data) == len(want), "each of the %d shots is data in the mods' package" % len(want))
    foes = {e["base"]: e for e in ce.mod_enemies(s.loader.root)}
    check({b for b in foes} == {"mod:%s/%s" % (m["id"], e["id"]) for m, _f in mods for e in m["enemies"]} and
          all(e.get("ready") for e in foes.values()), "every enemy is listed and ready (%s)" % [e.get("why") for e in foes.values()])
    problems = [n for n in s.notes if "no mod here has the enemy %s" % uid(799) in n]
    check(len(problems) == sum(any(d["enemy"] == uid(799) for d in m["loot"]["drops"]) for m, _f in mods),
          "a drop of an enemy no mod here has is told")
    doc = s.doc(sharedpack.ITEMS_FILE)
    check(not doc.get("drops"), "no installed level: no drop entries")
    def own():   # (without the host libraries: the stand-in writes them at every sync)
        return {r: t for r, t in s.tree().items() if not r.startswith("hodmods/")}
    before = own()
    check(not s.differs() and not s.sync() and own() == before and not s.differs(), "the second sync: nothing is made again")
    if exe:
        build(s, ids[0], exe, tmp)
        return

    # the items' shots and the script block
    scan, stack = s.loader.scan()
    names = {m["uuid"]: mod2enemies.shot_names(scan[m["id"]]["patch"].m["mod2"]) for m, _f in mods}
    wrong = [i["id"] for m, _f in mods for i in m["items"] if i.get("shot") and
             (stack.slots.items[i["uuid"]]["shot"].get("file") != names[m["uuid"]][i["shot"]] + ".dll" or
              data[names[m["uuid"]][i["shot"]] + ".dll"]["type"] != stack.slots.items[i["uuid"]]["shot"].get("type"))]
    check(not wrong, "each item names its shot, of its own kind %s" % wrong)
    if mods[0][0].get("scripts"):
        why = (scan[ids[0]]["check"] or {}).get("reason")
        paths = cotmkit.module_paths(scan[ids[0]]["patch"].m, False, scan[ids[0]]["kit_names"])
        names = {e["module"] for e in scan[ids[0]]["patch"].m["behaviour"]["enemies"]}
        check(scan[ids[0]]["check"]["plan"] and names == set(paths), "every line of its script block has its path here (%s)" % why)

    # a level with the first mod's enemies, named as an older level of the mod names them: by UUID
    m = mods[0][0]
    old = [{"id": "e%d" % k, "name": "Foe %d" % k, "base": "mod:%s/DLL_Old%d" % (m["id"], k), "mod": {"uuid": m["uuid"], "name": "x"},
            "enemy": {"uuid": e["uuid"], "name": "x"}} for k, e in enumerate(m["enemies"])]
    project = {"custom_enemies": old}
    levelrefs.resolve_mod_enemies(project, {m["uuid"]: {"id": m["id"], "title": m["title"]}})
    check([c["base"] for c in old] == ["mod:%s/%s" % (m["id"], e["id"]) for e in m["enemies"]],
          "a level from before the mod was moved finds its enemies by their UUIDs")
    dst, out = s.level(20, project["custom_enemies"])
    records = {o["enemy"]: o["game_name"] for o in ce._installed_enemies(dst)}
    check(set(records) == {e["uuid"] for e in m["enemies"]}, "the level's records know their enemies")
    check(s.differs(), "the installed level: the shared package is due again")
    level = shas(dst)
    failed = s.sync()
    by_id = {e["id"]: e["uuid"] for e in m["enemies"]}
    item = {i["id"]: i["uuid"] for i in m["items"]}

    def drops():
        return sorted((d["enemy"], d["record"], a["uuid"], a["chance"]) for d in s.doc(sharedpack.ITEMS_FILE)["drops"] for a in d["add"])
    wanted = sorted((by_id[d["enemy"]], records[by_id[d["enemy"]]], item[d["item"]], int(d["chance"] * 100))
                    for d in m["loot"]["drops"] if d["enemy"] in by_id)
    check(not failed and wanted and drops() == wanted, "its drops are listed under the level's record names (%s %s)" % (
        failed, drops()))
    check(shas(dst) == level and not s.differs(), "the level wasn't touched")

    # another order: other item numbers, the same modules, kits and drops
    numbers = {e["uuid"]: e["id"] for e in s.doc(mod2check.IDS_FILE)["items"]}
    kits, sprites_ = shas(s.kits), {r: v for r, v in shas(s.folder()).items() if r.startswith("data/enemy/")}
    s.order(*reversed(ids))
    failed = s.sync()
    again = {e["uuid"]: e["id"] for e in s.doc(mod2check.IDS_FILE)["items"]}
    check(not failed and set(again) == set(numbers) and again != numbers, "another order gives the items other numbers")
    check(no_modules(s, mods) == data and shas(s.kits) == kits and
          {r: v for r, v in shas(s.folder()).items() if r.startswith("data/enemy/")} == sprites_, "... and the shots, their sprites and the kits are the same")
    check(drops() == wanted and shas(dst) == level, "... the drops name the same items, and the level wasn't touched")

    # an enemy the mod's next version no longer has
    m2 = json.loads(json.dumps(m))
    gone = m2["enemies"].pop()
    m2["loot"]["drops"] = [d for d in m2["loot"]["drops"] if d["enemy"] != gone["id"]]
    m2["version"] += 1
    s.loader.put((m2, mods[0][1]))
    s.order(*ids)
    failed = s.sync()
    check(not failed and any("before its game mod's last change" in n for n in s.notes) and shas(dst) == level,
        "an enemy the mod no longer has: the level is told to be installed again, and keeps its files (%s)" % failed)

    # one mod off, then both
    s.switch(ids[0], False)
    failed = s.sync()
    check(not failed and len(no_modules(s, mods[1:])) == len(mods[1][0]["shots"]) and
          not s.doc(sharedpack.ITEMS_FILE).get("drops"), "the first mod off: its shots and drops are gone (%s)" % failed)
    s.switch(ids[1], False)
    check(not s.sync() and s.folder() is None, "both off: no package")


def no_modules(s, mods):
    """{file name: entry} of the shots in the installed package, which holds no game module and no host library."""
    tree = list(s.tree())
    bad = [r for r in tree if r.lower().startswith(("dll/", "hodmods/")) or "dllshot" in r.lower()]
    check(not bad and not [f for f, _i, _l in enemyproxy.package_modules(s.loader.root, "hodfork") if f == s.folder()],
          "the mods' package has no module and no library %s" % bad[:3])
    left = [r for r in shas(s.kits) if "shot" in r.lower()] if os.path.isdir(s.kits) else []
    check(not left, "nor has a mod's kit one for a shot %s" % left[:3])
    data = {e["file"]: e for e in s.doc(mod2enemies.SHOTS_FILE)["shots"]}
    of = {(e["uuid"], e["id"]) for e in data.values()}
    ids = [x["id"] for m, _f in mods for x in m["shots"]]
    check(sorted(i for _u, i in of) == sorted(ids) and all(e["sprite"] in tree for e in data.values()), "its data names every shot, with a sprite that is there")
    return data


def sprites(folder):
    """{sprite path a module or a shot's data under folder names: whether the file is there} (the shared effects sheet, which never
    is, left out)."""
    out = {}
    data = os.path.join(folder, mod2enemies.SHOTS_FILE)
    if os.path.isfile(data):
        with open(data, encoding="utf-8") as f:
            for e in json.load(f)["shots"]:
                out[e["sprite"]] = os.path.isfile(os.path.join(folder, *e["sprite"].split("/")))
    for p in glob.glob(os.path.join(folder, "dll", "*", "*.dll")):
        with open(p, "rb") as f:
            for x in set(re.findall(rb"data/enemy/[A-Za-z0-9_]+/[A-Za-z0-9_]+\.opd", f.read())):
                if not x.endswith(b"/" + mod2enemies.NO_SPRITE.encode()):
                    out[x.decode()] = os.path.isfile(os.path.join(folder, *x.decode().split("/")))
    return out


def updated(tmp, read):
    """Mods and a level installed by tools that named every sprite p_s.opd (B-tools-mod2-sprite-stem): the next sync puts them right."""
    s = Site(tmp, read)
    mods = [made_up(1, read), made_up(2, read)]
    enemies = [{"id": "e%d%d" % (n, k), "name": "Foe %d%d" % (n, k), "base": "mod:%s/%s" % (m["id"], e["id"]),
                "mod": {"uuid": m["uuid"], "name": "x"}, "enemy": {"uuid": e["uuid"], "name": "x"}}
               for n, (m, _f) in enumerate(mods) for k, e in enumerate(m["enemies"])]
    keep, features = (mod2enemies.sprite_file, sharedpack.code_key), toolcaps.has_feature
    mod2enemies.sprite_file, sharedpack.code_key = lambda uuid: "p_s.opd", lambda: "older tools"
    toolcaps.has_feature = lambda name, exe=None: name != dlccopies.FEATURE   # (from before copies ran on the official module)
    try:
        s.loader.put(*mods)
        failed = s.sync()
        dst, _out = s.level(20, enemies)
        failed = failed or s.sync()
    except BaseException:
        toolcaps.has_feature = features
        raise
    finally:
        mod2enemies.sprite_file, sharedpack.code_key = keep
    old = dict(sprites(dst), **sprites(s.folder()))
    check(not failed and sum(p.endswith("/p_s.opd") for p in old) == 6 and all(old.values()),
          "older tools: 2 enemies and 4 shots draw from files of one name (%s %s)" % (failed, sorted(old)))
    s.loader.m.__dict__.pop("_patches", None)   # (the mods are read again, as when the updated Mod Loader starts)
    failed = s.sync()
    new = dict(sprites(dst), **sprites(s.folder()))
    names = [p.rpartition("/")[2].lower() for p in new if not p.endswith("/p_FCbat.opd")]
    check(not failed and all(new.values()) and len(names) == len(set(names)) == 6 and len(new) == 8,
          "these tools: the installed level's modules and the package's shots each name a sprite of their own that is there (%s %s)" % (
              failed, sorted(new)))
    left = [p for d in (dst, s.folder(), s.kits) for p in glob.glob(os.path.join(d, "**", "p_s.opd"), recursive=True)]
    check(not left, "no file of the old name is left %s" % left)
    was = shas(dst)
    check(not s.sync() and not s.differs() and shas(dst) == was, "the next sync: nothing to do")
    # then a game that runs copies on the official module: the level stays as it is, and each copy draws its own picture
    toolcaps.has_feature = features
    s.loader.m.__dict__.pop("_patches", None)
    failed = s.sync()
    lines, notes, lost = dlccopies.lines(s.loader.root)
    paths = [x for ln in lines for _stock, x in dlccopies.read(ln)[1]["paths"] if not x.endswith("/" + mod2enemies.NO_SPRITE)]
    names = [x.rpartition("/")[2].lower() for x in paths if not x.endswith("/p_FCbat.opd")]
    check(not failed and shas(dst) == was and len(lines) == 4 and not notes and not lost and len(names) == len(set(names)) == 2 and
          all(os.path.isfile(os.path.join(dst, *x.split("/"))) for x in paths),
          "copies on the official module: an old level is left alone, each copy with its own picture (%s %s %s %s)" % (failed, notes, lost, paths))


def two_pcs(tmp, read):
    """The same level with enemies of two mods on two PCs (B-tools-stagefp-install-names): the mods in another order, another package
    number, and other local module names count as the same level; another version of a mod's enemy doesn't."""
    mods = [made_up(1, read), made_up(2, read)]
    enemies = [{"id": "e%d%d" % (n, k), "name": "Foe %d%d" % (n, k), "base": "mod:%s/%s" % (m["id"], e["id"]),
                "mod": {"uuid": m["uuid"], "name": "x"}, "enemy": {"uuid": e["uuid"], "name": "x"}}
               for n, (m, _f) in enumerate(mods) for k, e in enumerate(m["enemies"])] + [
        {"id": "z", "name": "Recoloured", "base": "DLL_FCbat", "hp": 77}]
    got = {}

    def pc(name, mods, pkg, taken=()):
        s = Site(os.path.join(tmp, name), read)
        for n in taken:   # (another module here has the name the kit had on the first PC)
            aa.write(os.path.join(s.loader.root, "Other", "dll", "enemy", n + ".dll"), b"XEX2")
        s.loader.put(*mods)
        failed = s.sync()
        dst, _o = s.level(pkg, json.loads(json.dumps(enemies)))
        sd = StageDef("stage%02d_00" % pkg, "map%02d_00" % pkg, pkg, 0, 0, 0, 0, 0, "BGM_1_1", "")
        aa.write(os.path.join(dst, "data", "stage", "stage%02d_def.dat" % pkg), sd.serialize())
        inst = [o for o in ce._installed_enemies(dst) if o.get("module")]
        check(not failed and len(inst) == 4, "%s: the level with four mod enemies is installed (%s)" % (name, failed))
        got[name] = ((stagefp.fingerprint(dst), modlist.level_hash(dst)), {o["module"] for o in inst})
        return dst
    pc("one", mods, 20)
    pc("two", mods[::-1], 23, sorted(got["one"][1])[:2])
    check(len(got["one"][1] & got["two"][1]) <= 2 and got["one"][0] == got["two"][0], "another mod order, package number and local names: "
          "the same level (%s)" % got)
    m = json.loads(json.dumps(mods[0][0]))
    m["version"], m["enemies"][0]["stats"]["hp"] = 2, 999
    pc("three", [(m, mods[0][1]), mods[1]], 20)
    check(got["three"][0][0] != got["one"][0][0], "a mod's enemy with other hit points: another level")


def only_shots(tmp, read):
    """A mod with skills and their shots and no enemy: no DLC, nothing to build, on or off at once; the same names on every PC."""
    m, files = made_up(3, read)
    m = {k: v for k, v in m.items() if k not in ("enemies", "loot")}
    m["items"][0]["copy_of"] = "game:soul/zombie"

    class Bare(Site):
        DLC = ()
    s = Bare(tmp, read)

    def never(*a, **k):
        raise AssertionError("a build was asked for")
    keep, cotmkit.ensure = cotmkit.ensure, never
    try:
        s.loader.put((m, files))
        row = s.loader.scan()[0][m["id"]]
        check((row["check"] or {}).get("plan") and not row["patch"].m["enemy_kit"], "a mod with only shots can be on without the DLC (%s)" % (row["check"] or {}).get("reason"))
        failed = s.sync()
        data = no_modules(s, [(m, files)])
        check(not failed and len(data) == 2 and not s.differs() and not s.sync(), "it is in place at once, with nothing built (%s)" % failed)
        uuids = [mod2enemies.shot_name(x) for x in row["patch"].m["mod2"].shots]
        check(set(data) == {n + ".dll" for n in uuids}, "its shots' names come from their UUIDs")
        # a package made by older tools, with a library for each shot
        folder, info = s.folder(), s.doc("mod.json")
        for rel in ("dll/shot/dllshotold1.dll", "hodmods/hodfork/dllshotold1.hodfork.json", "hodmods/hodfork/harmonyrecomp_dllshotold1.dll"):
            aa.write(os.path.join(folder, *rel.split("/")), b"old")
        info["want"], info["modules"] = "older", {"dllshotold1": [m["uuid"], "ball"]}
        aa.write(os.path.join(folder, "mod.json"), json.dumps(info).encode())
        check(s.differs() and not s.sync() and no_modules(s, [(m, files)]) == data and not s.differs(), "an older package's libraries are gone after the next sync")
        type(s.loader.m).stamp = set(type(s.loader.m).stamp) - {mod2enemies.SHOTS_FEATURE}
        row = s.loader.scan()[0][m["id"]]
        check(not (row["check"] or {}).get("plan") and mod2enemies.SHOTS_FEATURE in (row["check"] or {}).get("reason", ""),
              "a game without %s: said in words (%s)" % (mod2enemies.SHOTS_FEATURE, (row["check"] or {}).get("reason")))
    finally:
        cotmkit.ensure = keep


def main():
    global REAL_KITS
    ap = argparse.ArgumentParser()
    ap.add_argument("--game")
    ap.add_argument("--mod")
    ap.add_argument("--rom")
    ap.add_argument("--build")
    a = ap.parse_args()
    pkg.EXE = a.game or pkg.EXE
    if not os.path.exists(pkg.EXE):
        print("skip: the game's files are not in this checkout")
        return 0
    from modloader import modloader as ml
    REAL_KITS, mod2check.TOOLS_READY = ml._mod_enemy_kits, True
    pkg.base.fake_images()
    read = pkg.charbuild.game_reader(pkg.EXE)
    first = None
    if a.mod:
        import zipfile
        with zipfile.ZipFile(a.mod) as z:
            first = json.loads(z.read("hodmod.json")), {n: z.read(n) for n in z.namelist() if n.startswith("files/")}
    with tempfile.TemporaryDirectory(prefix="mods2_enemies_") as tmp:
        run(tmp, read, first, a.rom, a.build)
    if not a.build:
        with tempfile.TemporaryDirectory(prefix="mods2_enemies_") as tmp:
            updated(tmp, read)
        with tempfile.TemporaryDirectory(prefix="mods2_enemies_") as tmp:
            two_pcs(tmp, read)
        with tempfile.TemporaryDirectory(prefix="mods2_enemies_") as tmp:
            only_shots(tmp, read)
    print("\n%s" % ("%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
