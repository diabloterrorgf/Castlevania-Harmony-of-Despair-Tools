"""Selftest of game mods' own packages (hodlib/modpackage.py): the block, renumbering, assembling and installing.

  .venv/Scripts/python.exe -I tools/hodlib/test_modpackage.py

No game is needed; writes only to a temp folder.
"""
import json
import os
import shutil
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, hodmod, modpackage, resources  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what, contains=""):
    try:
        fn()
    except exc as e:
        check(contains.lower() in str(e).lower(), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + ": did not raise")


def main():
    tmp = tempfile.mkdtemp(prefix="hodpkg_")
    try:
        run(tmp)
        test_shared_sprites()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


def run(tmp):
    # renumbering: only the names that carry the built number
    r = modpackage.renumber
    check(r("data/item/weaponset_dlc19.dat", 19, 42) == "data/item/weaponset_dlc42.dat", "a DLC table is renamed")
    check(r("data/text/textres19_en.txrc", 19, 7) == "data/text/textres07_en.txrc", "a text bank is renamed")
    check(r("data/item/icon/icon19_sub.dds", 19, 42) == "data/item/icon/icon42_sub.dds", "an icon sheet is renamed")
    check(r("000info/package19.dat", 19, 42) == "000info/package42.dat", "the package marker is renamed")
    check(r("data/opd/weapon/ar/P_ARSW19.OPD", 19, 42) == "data/opd/weapon/ar/P_ARSW19.OPD", "a sprite is never renamed")
    check(r("data/item/weaponset_dlc20.dat", 19, 42) == "data/item/weaponset_dlc20.dat", "another number is left alone")

    files = {"files/packages/rod/data/item/weaponset_dlc19.dat": b"WEPN-row",
             "files/packages/rod/data/text/textres19_en.txrc": b"text",
             "files/packages/rod/000info/package19.dat": b"PackageInfo\r\n",
             "files/packages/rod/data/opd/weapon/ar/P_ARSW1B.OPD": b"opd"}
    block = [{"id": "rod", "title": "Shield Rod", "built_package": 19, "max_package": 63,
              "add": {"data/opd/weapon/ar/T_ARSW1B.CSR": "res:raw/sotn/T.CSR"}}]
    specs = modpackage.parse(block, files)
    check(specs[0]["own"] and specs[0]["add"] == {"data/opd/weapon/ar/T_ARSW1B.CSR": "raw/sotn/T.CSR"}, "a valid block parses")
    for bad, what in (([dict(block[0], id="Bad")], "a bad id"), ([dict(block[0], built_package=0)], "number 0"),
                      ([dict(block[0], add={"../x": "res:a"})], "an add path outside the package"),
                      ([dict(block[0], add={"data/x": "files/x"})], "an add that is not res:"),
                      ([block[0], block[0]], "the same id twice"),
                      ([dict(block[0], add={"data/item/weaponset_dlc19.dat": "res:raw/a/b"})], "a file both carried and added")):
        raises(lambda b=bad: modpackage.parse(b, files), modpackage.ModPackageError, "refused: " + what)

    # assembling: res: files come from the mod's resources folder, only once taken
    class Res:
        def __init__(self, ok):
            self.ok = ok

        def path(self, name):
            if not self.ok:
                raise resources.ResourceError("res:%s has not been taken from your copy of the game" % name)
            p = os.path.join(tmp, "T.CSR")
            open(p, "wb").write(b"csr from the disc")
            return p
    out = modpackage.assemble(specs[0], files, Res(True), 42)
    check(sorted(out) == ["000info/package42.dat", "data/item/weaponset_dlc42.dat", "data/opd/weapon/ar/P_ARSW1B.OPD",
                          "data/opd/weapon/ar/T_ARSW1B.CSR", "data/text/textres42_en.txrc"], "assembled for package 42")
    check(out["data/opd/weapon/ar/T_ARSW1B.CSR"] == b"csr from the disc", "the added file is the resource's")
    raises(lambda: modpackage.assemble(specs[0], files, Res(False), 42), modpackage.ModPackageError,
           "a resource not taken yet stops it", "not been taken")
    check(modpackage.content_hash(out) != modpackage.content_hash(modpackage.assemble(specs[0], files, Res(True), 43)),
          "another number is another content")

    # installing like a chapter: folder, header, mod.json; taking out
    content, headers = os.path.join(tmp, "content"), os.path.join(tmp, "headers")
    tpl = os.path.join(tmp, "tpl.header")
    open(tpl, "wb").write(bytes(chapterpack.HEADER_SIZE))
    info = modpackage.install(out, content, headers, 42, tpl, "shield-rod", specs[0])
    folder = os.path.join(content, "HoDGameMod_42")
    check(os.path.isfile(os.path.join(folder, "data", "item", "weaponset_dlc42.dat")) and
          os.path.isfile(os.path.join(headers, "HoDGameMod_42.header")), "installed as HoDGameMod_42 with its header")
    hdr = open(os.path.join(headers, "HoDGameMod_42.header"), "rb").read()
    check(hdr[0x108:0x108 + 14] == b"HoDGameMod_42\0" and "Shield Rod" in hdr[8:264].decode("utf-16-be"),
          "the header names the folder and the title")
    inst = modpackage.installed(content)
    check(inst == {("shield-rod", "rod"): {"package": 42, "folder": folder, "sha256": info["content_sha256"],
                                           "name": "HoDGameMod_42"}}, "installed() finds it with its content hash")
    modpackage.install(out, content, headers, 42, tpl, "shield-rod", specs[0])
    check(len(os.listdir(content)) == 1, "a reinstall replaces it in place")
    raises(lambda: modpackage.install(out, content, headers, 21, tpl, "shield-rod", dict(specs[0], max_package=20)),
           modpackage.ModPackageError, "a number above max_package is refused", "1 to 20")
    raises(lambda: modpackage.install(out, content, headers, 100, tpl, "shield-rod", specs[0]),
           modpackage.ModPackageError, "a number above 99 is refused (max_package 63: no limit of its own)", "1 to 99")
    check(modpackage.uninstall(content, headers, 42) and not os.path.exists(folder)
          and not os.path.exists(os.path.join(headers, "HoDGameMod_42.header")), "taken out with its header")
    check(not modpackage.uninstall(content, headers, 42), "taking out twice does nothing")

    # in a .hodmod
    man = {"format": "hodmod", "format_version": 1, "id": "pkg-test", "uuid": "00000001-0000-4000-8000-000000000001", "version": 1, "title": "Package test",
           "needs": ["packages"], "packages": [dict(block[0], add={}, uuid="aaaaaaaa-0000-4000-8000-000000000001")]}
    pt = hodmod.Patch(hodmod.build_patch(man, files))
    check(pt.m["packages"][0]["built_package"] == 19 and pt.m["groups"] == [], "a .hodmod with a package reads")
    raises(lambda: hodmod.build_patch(dict(man, packages=[dict(block[0], uuid="aaaaaaaa-0000-4000-8000-000000000001")]), files), hodmod.PatchError,
           "res: files without a resources block are refused", "resources")
    raises(lambda: hodmod.build_patch(dict(man, needs=["memory-patch"]), files), hodmod.PatchError,
           "packages without naming it in needs", "needs")
    grp = {"id": "g", "when": "module:dllCharlotte.dll", "writes": [{"id": "w", "target": {"kind": "guest-module",
           "module": "dllCharlotte.dll", "rva": "0x30F8"}, "value_kind": "u32be", "expect": 1, "write": 2}]}
    raises(lambda: hodmod.build_patch(dict(man, needs=["packages", "memory-patch"], groups=[grp]), files), hodmod.PatchError,
           "a mod with packages can't also patch the game", "only for content that works on its own")
    item = {"id": "orb", "kind": "spell", "tested_index": 30, "blank": True, "uuid": "aaaaaaaa-0000-4000-8000-000000000004", "text": {"en": ["Orb", "An orb."]}}
    raises(lambda: hodmod.build_patch(dict(man, needs=["packages", "item-slots"], item_slots=[item]), files),
           hodmod.PatchError, "packages with item_slots and no enemy kit (nor a player character) are still refused",
           "only for content that works on its own")
    raises(lambda: modpackage.parse([dict(block[0], max_package=64)], files), modpackage.ModPackageError,
           "numbers above 63 are refused (their text would show another package's)", "1 to 63")
    other = dict(files, **{"files/packages/rod/data/text/textres03_en.txrc": b"x"})
    raises(lambda: modpackage.parse([dict(block[0], add={})], other), modpackage.ModPackageError,
           "a file named for another package (it would stand for that package's file) is refused", "another package's number")
    raises(lambda: modpackage.parse([dict(block[0], id=5)], files), modpackage.ModPackageError, "a package id that is a number")
    content2 = os.path.join(tmp, "content2")
    os.makedirs(os.path.join(content2, "HoDGameMod_٥٠"))
    os.makedirs(os.path.join(content2, "HoDGameMod_05"))
    check(sorted(v["name"] for v in modpackage.installed(content2).values()) == ["HoDGameMod_05"],
          "only HoDGameMod_ plus two ASCII digits counts as ours")
    open(os.path.join(content2, "HoDGameMod_07"), "wb").write(b"a stray file")
    check(sorted(v["name"] for v in modpackage.installed(content2).values()) == ["HoDGameMod_05"],
          "a stray file named like a package is no package")
    raises(lambda: modpackage.parse([dict(block[0], add={})], dict(files, **{"files/packages/rod/000info/package05x.dat": b"x"})),
           modpackage.ModPackageError, "no extra files in 000info (a second package marker)", "000info")
    two = dict(files, **{"files/packages/two/data/opd/weapon/ar/P_ARSW1B.OPD": b"same path"})
    raises(lambda: modpackage.parse([dict(block[0], add={}), {"id": "two", "built_package": 19}], two),
           modpackage.ModPackageError, "two packages of one mod with the same file are refused", "both carry")
    raises(lambda: modpackage.parse([dict(block[0], add={})], dict(files, **{"files/packages/rod/data/enemy/custom_enemies.json": b"{}"})),
           modpackage.ModPackageError, "custom enemies (run by the proxy) can't be in a package", "proxy")


def test_shared_sprites():
    print("-- sprites of one name in two installed packages (B-tools-format1-sprite-names)")
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="modpk_sprites_")

    def put(folder, rel, data):
        p = os.path.join(tmp, folder, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        return os.path.join(tmp, folder)
    try:
        a = put("HoDGameMod_21", "data/opd/one/p_wolf.opd", b"one")
        b = put("HoDGameMod_22", "data/opd/two/P_Wolf.opd", b"two")
        put("HoDGameMod_22", "data/opd/two/c_same.col", b"same")
        put("HoDGameMod_21", "data/opd/one/c_same.col", b"same")
        put("HoDGameMod_21", "data/text/wolf.txt", b"1")
        put("HoDGameMod_22", "data/text2/wolf.txt", b"2")
        c = put("HoDMod_40", "data/enemy/DLL_Aaaaa/p_level.opd", b"x")
        d = put("HoDMod_41", "data/enemy/DLL_Bbbbb/p_level.opd", b"y")
        got = modpackage.shared_sprites([a, b])
        check([(n.lower(), x, y) for n, x, y in got] == [("p_wolf.opd", a, b)], "two mods' packages: the sprite of one name with other bytes, whatever its letters; not the equal one, no other files (%s)" % got)
        check(modpackage.shared_sprites([], [c, d]) == [], "two levels: nothing (their sprites go with their stage)")
        put("HoDMod_41", "data/enemy/DLL_Bbbbb/f_wolf.csr", b"z")
        put("HoDGameMod_21", "data/opd/one/f_wolf.csr", b"q")
        got = modpackage.shared_sprites([a], [c, d])
        check(got == [("f_wolf.csr", a, d)], "a mod's package and a level: told (%s)" % got)
        # the Mod Loader's note names the mods
        from modloader import modloader as ml
        for f, m in ((a, "wolves"), (b, "dogs")):
            with open(os.path.join(f, "mod.json"), "w", encoding="utf-8") as h:
                json.dump({"hodmod": m, "package_id": "p"}, h)
            put(os.path.basename(f), "000info/package%s.dat" % f[-2:], b"PackageInfo\r\n")
        notes = ml._same_sprite_notes({}, tmp, [({"id": "wolves", "title": "Wolves"}, {"id": "p"}), ({"id": "dogs", "title": "Dogs"}, {"id": "p"})])
        check(len(notes) == 1 and notes[0].startswith("Wolves and Dogs have different sprite files of one name (p_wolf.opd)"), "the Mod Loader says it with the mods' names (%s)" % notes)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
