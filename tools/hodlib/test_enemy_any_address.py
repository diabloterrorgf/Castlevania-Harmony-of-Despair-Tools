"""Enemies without a guest address of their own (T-recomp-fork-enemy-slots step 5; docs/research/OPENHOD_ENEMY_MODULE_SLOTS.md):

  * a module description that says "runs at any address" is taken for OpenHoD only, one that says half of it never;
  * a new enemy names no address when the game is OpenHoD and one for the other games; its builds (hodlib/enemymodule.build
    gets the same image at another base), what the other games' builds say; own enemies and their shot modules too;
  * two levels whose enemies have one game name: the same enemy from the same build is shared, another enemy or another
    build gets a local name when its level is installed (its modules, sprites, records and recipe follow);
  * modules.txt: "any" for such a module and only for a game with the mark, no limit on how many (more enemies and more
    shot modules than the 64 slots in one plan), fixed modules beside them by today's rules;
  * the Mod Loader's check before an install, share packs' and levels' format numbers.

  .venv/Scripts/python.exe -I tools/hodlib/test_enemy_any_address.py

No game, DLC or compiler is needed: the DLC package, module images and libraries are stand-ins in a temp folder.
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import uuid

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce  # noqa: E402
from hodlib import enemyclone, enemylib, enemymodule, identity, relocmodule, sharepack, toolcaps, txrc, version  # noqa: E402
from hodlib import enemyproxy as ep  # noqa: E402
from hodlib import gamefiles  # noqa: E402
OLD = gamefiles.use_test_game()   # (OpenHoD's rules; the stock build's with run_all_tests.py --old-build)

FAILS = []
BASE = relocmodule.BASE
U1, U2 = "6b3f1c1e-6b1f-4c4e-9a43-1d2f3a4b5c6d", "0d9b3a52-8a3c-4c1e-8f52-4a7f5f0e9b11"
MARKS = ["hodshotmodules 3", "hodshotpool 64", relocmodule.MARK]


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, exc, part, what):
    try:
        fn()
    except exc as e:
        check(part in str(e), "%s (%s)" % (what, str(e)[:130]))
    else:
        check(False, what + ": did not raise")


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Patched:
    """Attributes set for a test, put back after it."""

    def __init__(self, *sets):
        self.sets = sets

    def __enter__(self):
        self.old = [(o, k, getattr(o, k)) for o, k, _ in self.sets]
        for o, k, v in self.sets:
            setattr(o, k, v)

    def __exit__(self, *a):
        for o, k, v in self.old:
            setattr(o, k, v)


def describe(name, ib=BASE, prof="hodfork", anywhere=True, **more):
    gp, pe, lib = ep.module_paths(name)
    info = {"name": name, "profile": prof, "guest_path": gp, "pe_name": pe, "library": lib, "image_base": "0x%08X" % ib,
            "layout": enemyclone.LAYOUT, "runtime_imports": {}, "built_here": True}
    if anywhere:
        info.update(relocatable=True, layout=relocmodule.LAYOUT)
    return dict(info, **more)


def put_module(folder, name, lib=b"library", **kw):
    """A stand-in host library and its description in `folder` (a hodmods/<profile>/ or a store's <profile>/)."""
    info = describe(name, **kw)
    write(os.path.join(folder, info["library"]), lib)
    write(os.path.join(folder, "%s.%s.json" % (name, info["profile"])), json.dumps(info))


# ------------------------------------------------------------------------------------------------ descriptions
def test_descriptions():
    clean = lambda i, prof="hodfork": ep._clean_info(i, i["name"], prof)   # noqa: E731
    a = clean(describe("DLL_AAAAA"))
    check(a and a["relocatable"] is True and a["image_base"] == BASE, "a module that runs at any address is taken")
    check(ep.modules_line(a).endswith("\\harmonyrecomp_DLL_AAAAA.dll|any") and ep.modules_line(a, True).endswith("|any"),
          "its modules.txt line says any, never an address")
    f = clean(describe("DLL_AAAAA", ib=0x86100000, anywhere=False))
    check(f and "relocatable" not in f and ep.modules_line(f, True).endswith("|0x86100000")
          and ep.modules_line(f).endswith(".dll"), "a fixed module: as before")
    check(clean(describe("DLL_AAAAA", prof="harmonyrecomp"), "harmonyrecomp") is None, "not for another game")
    check(clean(dict(describe("DLL_AAAAA"), relocatable=None)) is None and
          clean(describe("DLL_AAAAA", layout=enemyclone.LAYOUT)) is None, "a description that says half of it: refused")
    check(relocmodule.other_base(BASE) != BASE and relocmodule.other_base(0x87000000) == BASE, "other_base")


# ------------------------------------------------------------------------------------------------ the library
def clone_entry(i, name, **kw):
    return dict({"id": "e%d" % i, "base": "DLL_FCzombi", "name": "Enemy %d" % i, "clone": {"name": name}}, **kw)


def test_level():
    got, _ = ce.check_project({"custom_enemies": [clone_entry(i, "DLL_AAAA%s" % c) for i, c in enumerate("BCD")]})
    check([c["clone"] for c in got] == [{"name": "DLL_AAAA%s" % c} for c in "BCD"], "three clones that name no address: fine")
    two = [clone_entry(0, "DLL_AAAAB"), clone_entry(1, "DLL_AAAAC")]
    two[0]["clone"]["image_base"] = two[1]["clone"]["image_base"] = "0x86100000"
    raises(lambda: ce.check_project({"custom_enemies": two}), ce.CustomEnemyError, "guest address",
           "two that name the same one: refused as before")
    raises(lambda: ce.check_project({"custom_enemies": [clone_entry(0, "DLL_AAAAB"), clone_entry(1, "DLL_aaaab")]}),
           ce.CustomEnemyError, "game name", "two with one game name: refused as before")
    bad = clone_entry(0, "DLL_AAAAB")
    bad["clone"]["image_base"] = "0x12340000"
    raises(lambda: ce.check_project({"custom_enemies": [bad]}), ce.CustomEnemyError, "bad guest address", "a bad address: refused")
    got, _ = ce.check_project({"custom_enemies": [clone_entry(0, "DLL_AAAAB", library={"id": "aaaab", "version": 2, "uuid": U1})]})
    check(got[0]["library"] == {"id": "aaaab", "version": 2, "uuid": U1}, "the library enemy's uuid goes into the package")
    lvl = {"custom_enemies": [clone_entry(0, "DLL_AAAAB")]}
    old = {"custom_enemies": [dict(clone_entry(0, "DLL_AAAAB"), clone={"name": "DLL_AAAAB", "image_base": "0x86100000"})]}
    own = {"custom_enemies": [{"id": "e1", "base": "own", "own": {"name": "DLL_AAAAB"}}]}
    check([sharepack._level_format(x) for x in (lvl, own, old)] == [16, 16, 5] and version.LEVEL_FORMAT >= 16 and
          [sharepack.pack_version_of(x) for x in (lvl, own, old)] == [14, 14, 3] and version.SHARE_PACK_VERSION >= 14,
          "a level with one is format 16 and share pack 14; with an address as before")


def test_library(tmp):
    from hodlib.scratch import ownedit, ownkind
    openhod = [True]
    with Patched((enemylib, "LIB", os.path.join(tmp, "library")), (ce, "module_store", lambda root=None: os.path.join(tmp, "store")),
                 (toolcaps, "is_openhod", lambda: openhod[0])):
        a, o = enemylib._new_clone("aaaab"), enemylib._new_own()
        check(a == {"name": "DLL_AAAAB"} and "image_base" not in o["own"], "OpenHoD: a new clone and a new own enemy name no address")
        openhod[0] = False
        a2, o2 = enemylib._new_clone("aaaac"), enemylib._new_own()
        check(enemyclone.is_slot(int(a2["image_base"], 16)) and enemyclone.is_slot(int(o2["own"]["image_base"], 16)),
              "another game: both get a free one, as before")
        openhod[0] = True
        e = enemylib.save({"id": "aaaab", "uuid": U1, "version": 0, "kind": "clone", "base": "DLL_FCzombi", "name": "A", "desc": "",
                           "bestiary": True, "clone": a})
        check(enemylib.load("aaaab")["clone"] == a and enemylib.used_slots() == set(), "saved, read back, and it takes no address")
        raises(lambda: enemylib.save(dict(e, clone=dict(a, image_base="0x86100000"))), enemylib.EnemyLibError, "keeps its base",
               "a saved one never gets an address later")
        entry, _ = enemylib.to_level(e)
        check(entry["clone"] == a and entry["library"]["uuid"] == U1, "its level entry: no address, and its uuid")
        v = enemylib.make_variant({"id": "aaaab"}, {"name": "B"}, tmp)
        check(set(v["clone"]) == {"name"} and v["clone"] != a, "a copy of it: a name of its own, no address")

        # building: the same image at another base goes along, for OpenHoD only
        built = []
        image = lambda base, name, ib, src, label=None, boss=None: ("%s@%08X" % (name, ib)).encode()   # noqa: E731
        write(os.path.join(tmp, "dlc", "dll", "enemy", "DLL_FCzombi.dll"), b"dll")
        with Patched((ce, "clone_image", image), (ce, "base_record", lambda b, f: (None, os.path.join(tmp, "dlc"))),
                     (enemyclone, "image_base", lambda x: 0x8BF00000), (enemymodule, "available", lambda p: ""),
                     (enemylib, "ROOT", tmp), (enemylib, "WORK", os.path.join(tmp, "work")),
                     (enemymodule, "PROFILES", {"harmonyrecomp": {"title": "W"}, "hodfork": {"title": "O", "relocatable": True}}),
                     (enemymodule, "build", lambda prof, x, n, ib, out, **kw: built.append((prof, ib, kw.get("reloc"))))):
            res = enemylib.build_modules("aaaab", tmp, log=lambda m: None)
            check(res["built"] == ["hodfork"] and res["skipped"] == {"harmonyrecomp": ce.NO_ADDRESS} and
                  built == [("hodfork", BASE, b"DLL_AAAAB@%08X" % relocmodule.other_base(BASE))],
                  "its build: OpenHoD's, from its image at two bases; the other game's says why not")
            e3 = enemylib.save({"id": "aaaac", "version": 0, "kind": "clone", "base": "DLL_FCzombi", "name": "C", "desc": "",
                                "bestiary": True, "clone": dict(a2, image_base="0x87000000")})
            del built[:]
            res = enemylib.build_modules(e3["id"], tmp, log=lambda m: None)
            check(res["built"] == ["harmonyrecomp", "hodfork"] and built == [("harmonyrecomp", 0x87000000, None), ("hodfork", 0x87000000,
                  b"DLL_AAAAC@%08X" % BASE)], "one with an address: built for it, and for OpenHoD from two bases too")
        check(enemylib.used_slots() == {0x87000000}, "used_slots: the one that names an address")
        put_module(os.path.join(tmp, "store", "DLL_AAAAD", "hodfork"), "DLL_AAAAD")
        put_module(os.path.join(tmp, "store", "DLL_AAAAE", "hodfork"), "DLL_AAAAE", ib=0x86500000, anywhere=False)
        check(enemylib.used_slots() == {0x87000000, 0x86500000} and sorted(ce.module_profiles("DLL_AAAAD")) == ["hodfork"],
              "kept builds: one that runs at any address is a build, and takes none")

        # an enemy made from scratch: its first projectile gets an id from its uuid, and takes no address
        from hodlib.scratch import selftest_m5
        art = os.path.join(tmp, "art")
        os.makedirs(art)
        shooter, ai = selftest_m5._shooter(art, name="DLL_" + o["id"].upper(), stem=o["id"])
        for k in ("image_base", "shot_base"):
            del shooter[k]
        before = enemylib.used_slots()
        o = enemylib.save(dict(o, own=shooter, ai=ai))
        key = (11, ownkind.shot_id(o["uuid"]))
        check("image_base" not in o["own"] and "shot_base" not in o["own"] and not o.get("ai_error") and
              o["own"]["shot_id"] == key[1] >= 0x10000 and ownkind.own_key(o["own"]) == key and
              enemylib.used_slots() == before, "an own enemy's projectiles: an id from its uuid, no address")
        check(ownkind.shot_id(U1) == ownkind.shot_id(U1.upper()) == 0x2176ECDB and
              len({ownkind.shot_id(str(uuid.uuid5(uuid.NAMESPACE_DNS, str(n)))) for n in range(2000)}) == 2000, "the same on every PC, its own for each")
        again = enemylib.save(json.loads(json.dumps(dict(o, own=dict(o["own"], shot_id=0x12345)))))
        check(again["own"]["shot_id"] == key[1], "kept by another save, whatever the page sends")
        bare = enemylib.save(dict(again, own=dict(again["own"], shots=[]), ai=None))
        check("shot_id" not in bare["own"], "its projectiles removed: no id")
        o = enemylib.save(dict(bare, own=dict(shooter), ai=ai))
        for k in range(70):   # (more than the 64 guest slots)
            d = enemylib.new("own", "own", tmp)
            s2 = dict(shooter, name="DLL_" + d["id"].upper(), stem=d["id"])
            enemylib.save(dict(d, own=s2, ai=ai))
        mine = [e for e in enemylib.list_all() if e["kind"] == "own" and e["own"].get("shots")]
        check(len(mine) == 71 and len({ownkind.own_key(e["own"]) for e in mine}) == 71 and enemylib.used_slots() == before,
              "71 enemies with projectiles: an id each, no slot taken")
        sep = enemylib.new_identity(mine[-1]["id"])
        check(sep["own"]["shot_id"] == ownkind.shot_id(sep["uuid"]) != mine[-1]["own"]["shot_id"], "a new identity: a new id")

        # one that has an address for its projectiles keeps the id made from it
        d = enemylib.new("own", "own", tmp)
        keeps = dict(shooter, name="DLL_" + d["id"].upper(), stem=d["id"], shot_base="0x86500000")
        d = enemylib.save(dict(d, own=keeps, ai=ai))
        check(d["own"]["shot_base"] == "0x86500000" and "shot_id" not in d["own"] and ownkind.own_key(d["own"]) == (11, 0x6005),
              "an enemy from before: its projectiles' address and id are kept")
        d = enemylib.save(dict(d, own={k: v for k, v in d["own"].items() if k != "shot_base"}))
        check(ownkind.own_key(d["own"]) == (11, 0x6005), "also when the page leaves its address out")
        own = dict(shooter, image_base="0x87000000", shot_base="0x86500000")
        check(ownkind.own_key(own) == (11, 0x6010), "one that names an address: its shots' id as before")
        with Patched((toolcaps, "is_openhod", lambda *a: False)):
            d = enemylib.new("own", "own", tmp)
            d = enemylib.save(dict(d, own=dict(shooter, name="DLL_" + d["id"].upper(), stem=d["id"], image_base="0x87000000"), ai=ai))
            check(int(d["own"]["shot_base"], 16) and "shot_id" not in d["own"], "for another game: an address, as before")
        raises(lambda: ownedit.validate(dict(shooter, shot_id=0x6005)), ownedit.OwnEditError, "id", "an id of another kind: refused")

        del built[:]
        with Patched((enemymodule, "available", lambda p: ""),
                     (enemymodule, "PROFILES", {"harmonyrecomp": {"title": "W"}, "hodfork": {"title": "O", "relocatable": True}}),
                     (enemymodule, "build", lambda prof, x, n, ib, out, log=None, guest_dir="dll/enemy", reloc=None: (
                         built.append((n, ib, reloc)), put_module(out, n, ib=ib)))):
            res = ownedit.build(o, ("harmonyrecomp", "hodfork"), assets=art, root=tmp, log=lambda m: None, check_stems=False)
        check(res["built"] == ["hodfork"] and res["skipped"] == {"harmonyrecomp": ce.NO_ADDRESS} and
              [(n, ib) for n, ib, _ in built] == [(o["own"]["name"], BASE), (ownkind.shot_module_name(o["own"]["name"]), BASE)],
              "it and its shot module are built for OpenHoD (%s)" % res["skipped"])
        for n, ib, other in built:
            with open(os.path.join(res["store"], n + ".xex"), "rb") as f:
                x = f.read()
            r = relocmodule.reloc(x, other)
            check(r.base == ib and relocmodule.move(x, r, relocmodule.other_base(ib)) == other, "%s: the two images are one module" % n)
        info = ownkind.read_store(res["store"])
        check((info["shot"]["type"], info["shot"]["id"]) == key and "shot_base" not in info, "its build record: the shots' id")
        check(ownedit.build_state(o, assets=art, root=tmp)["stale"] is False, "its build is current")

        # an older enemy with a library for the other game too, then its first projectile: the old library stays out
        d = enemylib.new("own", "own", tmp)
        n = "DLL_" + d["id"].upper()
        old = {k: v for k, v in dict(shooter, name=n, stem=d["id"], image_base="0x87000000", move={
            "think": "idle", "gravity": False, "box": None}).items() if k != "shots"}
        d = enemylib.save(dict(d, own=old))

        def build(x):
            with Patched((enemymodule, "available", lambda p: ""),
                         (enemymodule, "PROFILES", {"harmonyrecomp": {"title": "W"}, "hodfork": {"title": "O", "relocatable": True}}),
                         (enemymodule, "build", lambda prof, f, m, ib, out, log=None, guest_dir="", reloc=None: put_module(
                             out, m, ib=ib, prof=prof, anywhere=bool(reloc)))):
                return ownedit.build(x, ("harmonyrecomp", "hodfork"), assets=art, root=tmp, log=lambda m: None, check_stems=False)

        def staged(x, where):
            return ownkind.stage(os.path.join(tmp, where), dict(enemylib.to_level(x)[0], name=x["name"]))["profiles"]
        with Patched((ce, "target_is_openhod", lambda: openhod[0])):
            check(build(d)["built"] == ["harmonyrecomp", "hodfork"] and staged(d, "s1") == ["harmonyrecomp", "hodfork"], "built for both games")
            d = enemylib.save(dict(d, own=dict(d["own"], shots=shooter["shots"], move=shooter["move"]), ai=ai))
            check("shot_id" in d["own"] and build(d)["built"] == ["hodfork"], "with a projectile: built for OpenHoD")
            check(staged(d, "s2") == ["hodfork"] and os.listdir(os.path.join(tmp, "s2", "hodmods")) == ["hodfork"],
                  "it goes into a level, without the other game's old library")
            openhod[0] = False
            raises(lambda: staged(d, "s3"), ce.CustomEnemyError, "another build", "for the other game: refused as before")
            openhod[0] = True
            lib = os.path.join(tmp, "store", n, "hodfork", "%s.hodfork.json" % ownkind.shot_module_name(n))
            os.remove(lib)
            shutil.rmtree(os.path.join(tmp, "store", n, "harmonyrecomp"))
            raises(lambda: staged(d, "s4"), ce.CustomEnemyError, "missing", "without OpenHoD's own: refused")
        for bad in (0x6005, 0xFFFF, 0x80000000, "1", True):
            raises(lambda: ownkind.check_info(dict(info, shot=dict(info["shot"], id=bad)), "it"), ce.CustomEnemyError, "shot module",
                   "a build record with the id %r: refused" % (bad,))


# ------------------------------------------------------------------------------------------------ installing
def dlc(content):
    folder = os.path.join(content, "DLC04")
    write(os.path.join(folder, "000info", "package04.dat"), b"PackageInfo\r\n")
    r = bytearray(ce.RECORD)
    r[0x50:0x60] = b"DLL_FCzombi".ljust(16, b"\0")
    r2 = bytearray(ce.RECORD)
    r2[0x50:0x60] = b"DLL_FCghost".ljust(16, b"\0")
    write(os.path.join(folder, "data", "enemy", "EnemyParam04.dat"), b"")
    ce.write_records(os.path.join(folder, "data", "enemy", "EnemyParam04.dat"), [r, r2])
    for b in ("DLL_FCzombi", "DLL_FCghost"):
        write(os.path.join(folder, "dll", "enemy", b + ".dll"), b"XEX2" + b.encode())
        for f in ce.BASES[b][1]:
            write(os.path.join(folder, "data", "enemy", f, "x.bin"), b"art")


def install(content, game, pkg, enemy, lib, **kw):
    """A level in package `pkg` with one cloned enemy and its stand-in module, installed. -> (folder, its installed entry)"""
    dst = os.path.join(content, "HoDMod_%02d" % pkg)
    shutil.rmtree(dst, ignore_errors=True)
    write(os.path.join(dst, "000info", "package%02d.dat" % pkg), b"PackageInfo\r\n")
    write(os.path.join(dst, "data", "text", "textres%02d_en.txrc" % pkg), txrc.write([[[] for _ in range(17)]]))
    _, recipe = ce.placeholders({"custom_enemies": [enemy], "normal": {"enemies": [{"name": "@" + enemy["id"]}]}})
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(recipe))
    for prof, anywhere in (("hodfork", kw.get("anywhere", True)),) + ((("harmonyrecomp", False),) if kw.get("harmonyrecomp") else ()):
        put_module(os.path.join(dst, ep.FOLDER, prof), enemy["clone"]["name"], lib=lib, prof=prof, anywhere=anywhere,
                   ib=ce.clone_base(enemy["clone"]))
    return dst, ce.finalize(dst, pkg, content, game)[0]


def modules_of(dst, prof="hodfork"):
    return sorted(f for f in os.listdir(os.path.join(dst, ep.FOLDER, prof)))


def runs(o):
    """The module an installed entry's record runs: its own name, but for the case; or what its "runs" says (any_names)."""
    return (o.get("runs") or o["game_name"]).upper()


def test_install(tmp):
    for free in (False, True):   # (a game that knows a module by its record's name; one that runs any: every OpenHoD of today)
        print("-- records %s" % ("with any name" if free else "named by their module"))
        with Patched((ce, "any_names", lambda free=free: free)):
            installs(os.path.join(tmp, "free" if free else "flips"), free)


def installs(tmp, free):
    content, game = os.path.join(tmp, "content"), os.path.join(tmp, "game")
    os.makedirs(game)
    dlc(content)
    image = lambda base, name, ib, src, label=None, boss=None: ("%s %s@%08X" % (base, name, ib)).encode()   # noqa: E731
    target = [True]
    e = lambda u, name="DLL_AAAAB", **kw: clone_entry(1, name, library={"id": "aaaab", "version": 1, "uuid": u}, **kw)   # noqa: E731
    with Patched((ce, "clone_image", image), (enemyclone, "unpack", lambda p: b""), (ce, "target_is_openhod", lambda: target[0])):
        d1, o1 = install(content, game, 20, e(U1), b"build one")
        check(runs(o1) == "DLL_AAAAB", "the first level keeps the enemy's name")
        d2, o2 = install(content, game, 19, e(U1), b"build one")
        check(runs(o2) == "DLL_AAAAB" and modules_of(d1) == modules_of(d2), "the same enemy and build: one module for both")
        d3, o3 = install(content, game, 18, e(U2), b"build two", harmonyrecomp=True)
        name = runs(o3)
        first = next(ce.local_names(U2))
        check(name == first != "DLL_AAAAB" and ce.clone_letters_ok(name), "another enemy of that name: a name from its uuid (%s)" % name)
        info = read(os.path.join(d3, ep.FOLDER, "hodfork", "%s.hodfork.json" % name))
        check(modules_of(d3) == sorted(["%s.hodfork.json" % name, "harmonyrecomp_%s.dll" % name]) and
              modules_of(d3, "harmonyrecomp") == sorted(["%s.harmonyrecomp.json" % name, "harmonyrecomp_%s.dll" % name]) and
              ep._clean_info(info, name, "hodfork") and info["guest_path"] == ep.module_paths(name)[0] and
              info["relocatable"] is True, "its libraries and their descriptions follow")
        with open(os.path.join(d3, "dll", "enemy", (o3.get("runs") or o3["game_name"]) + ".dll"), "rb") as f:
            xex = f.read()
        rec = read(os.path.join(d3, *ce.RECIPE.split("/")))
        check(xex == b"DLL_FCzombi %s@%08X" % (name.encode(), BASE) and os.path.isdir(os.path.join(d3, "data", "enemy", name))
              and rec["enemies"][0]["clone"]["name"] == name and rec["installed"]["enemies"][0]["game_name"] == o3["game_name"] and
              ce.record_name(ce.read_records(os.path.join(d3, "data", "enemy", "EnemyParam18.dat"))[0]) == o3["game_name"],
              "so do its image, sprites, recipe and record")
        check(ce.finalize(d3, 18, content, game)[0]["game_name"] == o3["game_name"], "finalized again: the same")
        _, o3 = install(content, game, 18, e(U2), b"build two")
        check(runs(o3) == name, "installed again: the same name")
        _, o4 = install(content, game, 17, e(U2), b"build two")
        check(runs(o4) == name, "the second enemy in another level: shares its module")
        _, o5 = install(content, game, 10, e(U1), b"build one, built again")
        n5 = runs(o5)
        check(n5 == next(ce.local_names(U1)), "another build of the first enemy: a name of its own (%s)" % n5)
        _, o1 = install(content, game, 20, e(U1), b"build one, third time")
        check(runs(o1) not in ("DLL_AAAAB", n5), "a third build: the next name (%s)" % o1["game_name"])
        _, o6 = install(content, game, 9, dict(e(U1), base="DLL_FCghost"), b"build one")
        check(runs(o6) not in ("DLL_AAAAB", n5, runs(o1)), "the same library bytes for another base: not shared")

        # a package far down the list needs more letters for its case flip; past 5 letters there is no name at all
        far, past = ce.SAFE_PACKAGES[30], ce.SAFE_PACKAGES[31]
        _, o7 = install(content, game, far, e(U2, "DLL_AAAAB"), b"build seven")
        if free:
            check(runs(o7) in [n for _, n in zip(range(8), ce.local_names(U2))], "package %d: any local name does (%s)" % (far, runs(o7)))
            _, o8 = install(content, game, past, e(U2, "DLL_AAAAB"), b"build eight")
            check(runs(o8) != runs(o7), "package %d: the next one too (%s)" % (past, runs(o8)))
        else:
            check(sum(c.isalpha() for c in o7["game_name"][4:]) == 5 == ce.letters_needed(far),
                  "package %d: a local name of 5 letters (%s)" % (far, o7["game_name"]))
            raises(lambda: install(content, game, past, e(U2, "DLL_AAAAB"), b"build eight"), ce.CustomEnemyError, "too few letters",
                   "package %d: no name fits, said at once" % past)

        # fixed modules keep their address rules; one that runs at any address has no part in them
        for f in os.listdir(content):
            if f.startswith("HoDMod"):
                shutil.rmtree(os.path.join(content, f))
        at = lambda u, n, ib: e(u, n, clone={"name": n, "image_base": ib})   # noqa: E731
        install(content, game, 20, at(U1, "DLL_AAAAB", "0x86000000"), b"fixed", anywhere=False)
        raises(lambda: install(content, game, 19, at(U2, "DLL_AAAAC", "0x86000000"), b"fixed too", anywhere=False),
               ce.CustomEnemyError, "guest address", "two fixed modules at one address: refused as before")
        _, o = install(content, game, 19, e(U2, "DLL_AAAAC"), b"any")
        check(runs(o) == "DLL_AAAAC", "one that runs at any address beside a fixed one at its file's base: fine")
        _, o = install(content, game, 18, at(U2, "DLL_AAAAC", "0x86000000"), b"any, named base", harmonyrecomp=True)
        check(runs(o) not in ("DLL_AAAAB", "DLL_AAAAC"),
              "its library for another game takes no part on OpenHoD (and another build of DLL_AAAAC gets its own name)")
        target[0] = False
        raises(lambda: install(content, game, 18, at(U2, "DLL_AAAAD", "0x86000000"), b"x", anywhere=False),
               ce.CustomEnemyError, "guest address", "a fixed one for another game: as before")


# ------------------------------------------------------------------------------------------------ modules.txt
def fake_pe():
    b = bytearray(0x400)
    b[0:2] = b"MZ"
    struct.pack_into("<I", b, 0x3C, 0x80)
    b[0x80:0x84] = b"PE\0\0"
    return bytes(b)


def fork_game(root, name, marks):
    exe = os.path.join(root, name, "harmonyrecomp.exe")
    write(exe, b"MZ fake exe importing rexkernel.dll")
    write(os.path.join(root, name, "rexkernel.dll"), fake_pe())
    write(os.path.join(root, name, ep.FORK_STAMP), json.dumps({"hodfork": 1, "mod_host_api": 2, "marks": marks}))
    return exe


def put_level(market, folder, name, lib, shot=None, play=False, enemy=None, **kw):
    """An installed level (play: Play's copy) with one enemy (and the shot module of an own one). enemy: more of its
    recipe entry."""
    from hodlib.chapterpack import EDITOR_TEST_ID
    d = os.path.join(market, folder)
    put_module(os.path.join(d, ep.FOLDER, "hodfork"), name, lib=lib, **kw)
    write(os.path.join(d, "dll", "enemy", name + ".dll"), b"%08X" % kw.get("ib", BASE))
    if shot:
        put_module(os.path.join(d, ep.FOLDER, "hodfork"), "dllshot" + name[4:], lib=lib + b" shot")
        write(os.path.join(d, "dll", "shot", "dllshot%s.dll" % name[4:]), b"shot")
    if play:
        write(os.path.join(d, "editor_project.json"), json.dumps({"id": EDITOR_TEST_ID}))
    write(os.path.join(d, *ce.RECIPE.split("/")), json.dumps({"enemies": [dict({"id": "e1", "base": "DLL_FCzombi",
          "clone": {"name": name}}, **(enemy or {}))],
          "installed": {"enemies": [{"id": "e1", "name": name, "game_name": name, "clone": True}]}}))


def test_plan(tmp):
    new, old = fork_game(tmp, "new", MARKS), fork_game(tmp, "old", MARKS[:2])
    market = os.path.join(tmp, "market")
    count = enemyclone.SLOT_COUNT + 10
    names = []
    for n in range(count):
        names.append("DLL_AAA%s%s" % (chr(65 + n // 24), chr(65 + n % 24)))
        put_level(market, "L%03d" % n, names[-1], b"library %d" % n, shot=True)
    put_level(market, "M1", "DLL_FIXED", b"fixed", ib=BASE, anywhere=False)
    put_level(market, "M2", "DLL_FIXTO", b"fixed too", ib=BASE, anywhere=False)

    def xex_base(p):
        with open(p, "rb") as f:
            return int(f.read(), 16)
    with Patched((ep, "_approved_path", lambda: os.path.join(tmp, "approved.json")), (ep, "can_read_pe", lambda: False),
                 (ep, "_game_running", lambda e: False), (ep, "_xex_base", xex_base), (enemyclone, "layout_ok", lambda p: True),
                 (enemymodule, "engine_version", lambda: None)):
        for d in os.listdir(market):
            ep.approve_package(os.path.join(market, d))
        ep.sync(new, market)
        p = ep.plan(new, market)
        with open(os.path.join(tmp, "new", ep.FOLDER, "modules.txt"), encoding="utf-8") as f:
            lines = [x for x in f.read().splitlines() if x.startswith("module ")]
        check(len(lines) == 2 * count + 1 and sum(x.endswith("|any") for x in lines) == 2 * count and
              sum(x.startswith("module dll/shot/") for x in lines) == count > enemyclone.SLOT_COUNT,
              "%d enemies and %d shot modules that run at any address, one fixed: all in modules.txt" % (count, count))
        check(p["unusable"] == {"M2"} and len(p["problems"]) == 1 and "guest address" in p["problems"][0],
              "two fixed modules at one address: the second is left out, as before (%s)" % p["problems"])
        check([x for x in lines if not x.endswith("|any")] == [ep.modules_line(ep._clean_info(
            describe("DLL_FIXED", anywhere=False), "DLL_FIXED", "hodfork"), True)], "the fixed one's line names its address")
        q = ep.plan(old, market)
        check(len(q["unusable"]) == count + 1 and [i["name"] for _, i, _ in q["modules"]] == ["DLL_FIXED"] and
              sum("newer OpenHoD" in x for x in q["problems"]) == 2 * count and len(q["problems"]) == 2 * count + 1,
              "a build without the mark: none of them is listed, and why is said")

        # one name, two builds (a level copied here by hand: an install would have given it another name)
        shutil.rmtree(market)
        put_level(market, "L1", names[0], b"one")
        put_level(market, "L2", names[0], b"one")
        put_level(market, "L3", names[0], b"two")
        for d in os.listdir(market):
            ep.approve_package(os.path.join(market, d))
        p = ep.plan(new, market)
        check(p["unusable"] == {"L3"} and len(p["modules"]) == 1 and "another build" in "".join(p["why"]["L3"]) and
              len(p["problems"]) == 1, "the same build in two levels is one module; another build of that name never runs on it")
        # Play's copy of the same enemy, built again: Play's build runs for both, as with fixed modules
        u = lambda x: {"library": {"id": "aaaab", "uuid": x}}   # noqa: E731
        for anywhere in (True, False):
            for enemy, theirs, same in ((u(U1), u(U1), True), (u(U1), {}, True), (u(U1), u(U2), False),
                                        (dict(u(U1), base="DLL_FCghost"), u(U1), False)):
                if not anywhere and not same:
                    continue   # (a fixed one's address is what tells there)
                shutil.rmtree(market)
                put_level(market, "L1", names[0], b"one", enemy=theirs, anywhere=anywhere)
                put_level(market, "A0", names[0], b"one, built again", enemy=enemy, play=True, anywhere=anywhere)
                for d in os.listdir(market):
                    ep.approve_package(os.path.join(market, d))
                p = ep.plan(new, market)
                runs = [os.path.basename(m[0]) for m in p["modules"]]
                check((runs, p["unusable"], bool(p["problems"])) == ((["A0"], set(), False) if same else (["L1"], {"A0"}, True)),
                      "Play's copy, %s, %s: %s" % ("any address" if anywhere else "fixed", "the same enemy" if same else
                                                  "another enemy of that name", "its build runs" if same else "refused"))
        shutil.rmtree(market)
        put_level(market, "L1", names[0], b"one")
        put_level(market, "L2", names[0], b"one")
        put_level(market, "L3", names[0], b"two")
        # the first level's module was never let in: the other build must not stand in for it unsaid
        os.remove(os.path.join(tmp, "approved.json"))
        shutil.rmtree(os.path.join(market, "L2"))
        ep.approve_package(os.path.join(market, "L3"))
        p = ep.plan(new, market)
        check(p["unusable"] == {"L1"} and [os.path.basename(m[0]) for m in p["modules"]] == ["L3"] and
              "not installed through" in "".join(p["why"]["L1"]), "nor the other way round (%s)" % p["problems"])


def test_other_game(tmp):
    """A level made for OpenHoD in another game: why its enemy has no module there."""
    exe = os.path.join(tmp, "harmonyrecomp.exe")
    write(exe, b"MZ fake exe importing rexruntime.dll")
    write(os.path.join(tmp, "rexruntime.dll"), fake_pe())
    market = os.path.join(tmp, "market")
    put_level(market, "L1", "DLL_AAAAB", b"one")
    put_level(market, "L2", "DLL_AAAAC", b"two", enemy={"clone": {"name": "DLL_AAAAC", "image_base": "0x86100000"}})
    p = ep.plan(exe, market)
    check(p["profile"] == "harmonyrecomp" and p["unusable"] == {"L1", "L2"} and ce.NO_ADDRESS in "".join(p["why"]["L1"]) and
          "no usable enemy module" in "".join(p["why"]["L2"]), "another game: an enemy without an address says it was made for OpenHoD")


# ------------------------------------------------------------------------------------------------ the Mod Loader
def test_refusal():
    from modloader import modloader as ml
    m = lambda name, ib=BASE, anywhere=True: dict({"name": name, "image_base": "0x%08X" % ib,   # noqa: E731
        "layout": relocmodule.LAYOUT if anywhere else enemyclone.LAYOUT, "built_here": True}, **({"relocatable": True} if anywhere else {}))
    em = {"profile": "hodfork", "any_address": True, "present": [dict(m("DLL_AAAAB"), package="A"), dict(m("DLL_AAAAC", anywhere=False), package="B")]}
    why = lambda mod, em=em, prof="hodfork": ml.module_refusal({prof: [mod]}, em)   # noqa: E731
    check(why(m("DLL_ZZZZZ")) == "" and why(m("DLL_AAAAB")) == "", "the Mod Loader: no clash for a module that runs at any address")
    check("guest address" in why(m("DLL_ZZZZZ", anywhere=False)), "a fixed one beside a fixed one at its address: refused as before")
    check(why(m("DLL_ZZZZZ", anywhere=False), dict(em, present=em["present"][:1])) == "", "beside one that runs anywhere: fine")
    check("newer OpenHoD" in why(m("DLL_ZZZZZ"), dict(em, any_address=False)), "a game without the mark: refused, and why")
    check("another version of the tools" in why(m("DLL_ZZZZZ"), dict(em, profile="harmonyrecomp"), "harmonyrecomp"), "never for another game")
    check(ml.module_entries({"hodfork": [m("DLL_AAAAB")]}, "hodfork", "P")[0].get("relocatable") is True, "a plan's other installs say it too")


def test_kit_slots(tmp):
    """A game mod's kit at the base the files are stored at: only a fixed module there is in its way."""
    from hodlib import cotmkit

    class Spec:
        slots, enemies, mod_id, package_id = {"DLL_KITAA": BASE}, ["DLL_KITAA"], "a-mod", "p"
    for d, n, anywhere in (("L1", "DLL_AAAAB", True), ("L2", "DLL_AAAAC", False)):
        put_level(tmp, d, n, b"x", anywhere=anywhere)
    got = cotmkit.slot_clashes(tmp, Spec)
    check(len(got) == 1 and "DLL_AAAAC" in got[0], "an enemy kit's slot: only a fixed module is in its way (%s)" % got)


def main():
    root = tempfile.mkdtemp(prefix="anyaddr_")
    try:
        test_descriptions()
        test_level()
        for i, t in enumerate((test_library, test_install, test_plan, test_other_game, test_kit_slots)):
            d = os.path.join(root, str(i))
            os.makedirs(d)
            t(d)
        test_refusal()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%d failed" % len(FAILS) if FAILS else "all ok")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
