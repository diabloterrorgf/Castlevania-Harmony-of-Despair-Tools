"""Two enemies made from scratch whose game names are the same (B-tools-own-enemy-same-name-refused): on OpenHoD the
second one installed gets a name of this PC's own, as a cloned enemy does.

  * the files it is given are byte for byte what a build under that name gives (XEX, shot module, sprites, sound bank);
  * the same build in two levels shares one name, another build of one enemy gets its own unless its shots would mix;
  * what leaves this PC (chapters, their hashes) has the author's name; an install over itself keeps the name;
  * modules at fixed addresses (other games) are refused, as before.

  .venv/Scripts/python.exe -I tools/hodlib/test_enemy_own_same_name.py

No game, DLC or compiler is needed: the host libraries are stand-ins, the XEX files are real builds in a temp folder."""
import copy
import os
import shutil
import sys
import tempfile
import wave

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce  # noqa: E402
from hodlib import enemymodule, txrc  # noqa: E402
from hodlib import enemyproxy as ep  # noqa: E402
from hodlib import test_enemy_any_address as aa  # noqa: E402
from hodlib.scratch import ownedit, ownkind, selftest_m5  # noqa: E402

check, raises, read, write = aa.check, aa.raises, aa.read, aa.write
NAME, OTHER = "DLL_QWERT", "DLL_ZXCVB"
PROFILES = {"harmonyrecomp": {"title": "W"}, "hodfork": {"title": "O", "relocatable": True}}


def enemy(art, name, uid, power=14, shots=True):
    """A library enemy made from scratch with two sounds of its own, and two projectiles."""
    own, ai = selftest_m5._shooter(art, name=name, stem=name[4:].lower())
    for k in ("image_base", "shot_base"):
        own.pop(k, None)
    if shots:
        own["shots"][0]["sound"] = "Hiss"
        own["shot_id"] = ownkind.shot_id(uid)
    else:
        own.pop("shots")
        own["move"] = {"think": "idle", "gravity": False, "box": None}
        ai = None
    own["sound_on"] = {"hurt": "Roar", "death": None}
    own["power"] = power
    return {"id": "e1", "uuid": uid, "kind": "own", "base": "own", "name": "Spitter", "desc": "", "ai": ai, "own": own,
            "sounds": [{"name": "Roar", "file": "a.wav"}, {"name": "Hiss", "file": "b.wav"}]}


def build(e, art, root):
    with aa.Patched((enemymodule, "available", lambda p: ""), (enemymodule, "PROFILES", PROFILES),
                    (enemymodule, "build", lambda prof, f, n, ib, out, log=None, guest_dir="", reloc=None:
                     aa.put_module(out, n, lib=b"library of " + n.encode(), ib=ib, prof=prof, anywhere=bool(reloc)))):
        ownedit.build(e, ("hodfork",), assets=art, root=root, log=lambda m: None, check_stems=False)


def level(content, game, pkg, e, art, store, where=None):
    """The built enemy `e` in a level of package pkg, installed. -> (folder, its installed entry)"""
    dst = os.path.join(content, "HoDMod_%02d" % pkg)
    shutil.rmtree(dst, ignore_errors=True)
    write(os.path.join(dst, "000info", "package%02d.dat" % pkg), b"PackageInfo\r\n")
    write(os.path.join(dst, "data", "text", "textres%02d_en.txrc" % pkg), txrc.write([[[] for _ in range(17)]]))
    own = ownkind.clean(e["name"], e["own"])
    entry = {"id": "e1", "name": e["name"], "desc": "", "base": "own", "bestiary": True, "own": own, "sounds": e["sounds"],
             "library": {"id": "qwert", "version": 1, "uuid": e["uuid"]}, **({"ai": e["ai"]} if e["ai"] else {})}
    _, recipe = ce.placeholders({"custom_enemies": [entry], "normal": {"enemies": [{"name": "@e1"}]}})
    ce.write_recipe(dst, recipe, art, modules=store)
    return dst, ce.finalize(dst, pkg, content, game)[0]


def files(d, *sub):
    out = {}
    root = os.path.join(d, *sub)
    for dp, _, fs in os.walk(root):
        for f in fs:
            with open(os.path.join(dp, f), "rb") as h:
                out[os.path.relpath(os.path.join(dp, f), root).replace("\\", "/")] = h.read()
    return out


def shared(d):
    """The package as it leaves this PC: {path: bytes}, without what an install makes."""
    sh, gone = ce.shared_files(d), ce.package_mod_modules(d)
    return {sh[r][0] if r in sh else r: sh[r][1] if r in sh else b for r, b in files(d).items()
            if r in sh or not ce.generated(r, gone)}


def main():
    tmp = tempfile.mkdtemp(prefix="hod_ownname_")
    free = [True]
    keep = ce.target_is_openhod, ce.any_names
    ce.target_is_openhod, ce.any_names = lambda: True, lambda: free[0]
    try:
        art, content, game = (os.path.join(tmp, x) for x in ("art", "content", "game"))
        os.makedirs(art)
        os.makedirs(game)
        aa.dlc(content)
        for f in ("a.wav", "b.wav"):
            with wave.open(os.path.join(art, f), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(22050), w.writeframes(bytes(4410))

        def made(what, name, uid, **kw):
            e = enemy(art, name, uid, **kw)
            build(e, art, os.path.join(tmp, what))
            return e, ce.module_store(os.path.join(tmp, what))
        one, two = made("one", NAME, aa.U1), made("two", NAME, aa.U2)
        mine = next(n for n in ce.local_names(aa.U2) if not n.endswith("SEL"))

        # the bytes: a build renamed is the build of that name
        a, b = files(os.path.join(two[1], NAME, "own")), files(os.path.join(made("as", OTHER, aa.U2)[1], OTHER, "own"))
        for x, y in (("%s.xex" % NAME, "%s.xex" % OTHER), ("dllshotQWERT.xex", "dllshotZXCVB.xex")):
            check(a[x] != b[y] and ownkind.named_file(a[x], NAME, OTHER) == b[y], "%s renamed: the same bytes as a build of that name" % x)

        for free[0] in (False, True):
            shutil.rmtree(content)
            aa.dlc(content)
            what = "records with names of their own" if free[0] else "records with case flips"
            d1, o1 = level(content, game, 20, one[0], art, one[1])
            d2, o2 = level(content, game, 19, two[0], art, two[1])
            check("module" not in o1 and o2["module"] == mine and o2["own_name"] == NAME and
                  o2.get("runs", o2["game_name"]).upper() == mine, "%s: the second one is %s here" % (what, mine))
            # (what it has here is what a build of that name would have)
            e3, s3 = made("ref%d" % free[0], mine, aa.U2)
            d3, o3 = level(os.path.join(tmp, "alone%d" % free[0]), game, 19, e3, art, s3)
            for sub in (("dll",), ("data", "sound"), ("data", "enemy", mine)):
                check(files(d2, *sub) == files(d3, *sub) and files(d2, *sub), "%s: %s is that of a build named so" % (what, "/".join(sub)))
            info = ep.package_modules(content, "hodfork")
            check(sorted(i["name"] for f, i, _ in info if f == d2) == sorted([mine, ownkind.shot_module_name(mine)]) and
                  all(ep.own_build_mismatch(content, "HoDMod_19", i["name"], os.path.join(d2, *i["guest_path"].split("/")[:2], (
                      [f for f in os.listdir(os.path.join(d2, *i["guest_path"].split("/")[:2])) if f.lower() == i["pe_name"]][0])),
                      (i, "", "HoDMod_19", lib)) is None for f, i, lib in info if f == d2),
                  "%s: its modules say which files they were built from" % what)
            check(ce._recipe_enemy(d2, NAME)[0] == aa.U2 and read(os.path.join(d2, *ce.RECIPE.split("/")))["enemies"][0]["own"]["name"] == NAME,
                  "%s: the recipe keeps the author's name" % what)
            before = files(d2)
            check(ce.finalize(d2, 19, content, game)[0] == o2 and files(d2) == before, "%s: installed over itself: nothing changes" % what)
            _, o4 = level(content, game, 18, two[0], art, two[1])
            check(o4["module"] == mine, "%s: the same build in another level shares the name" % what)
            # what leaves this PC is what a PC without the first level has
            d5, o5 = level(os.path.join(tmp, "clean%d" % free[0]), game, 19, two[0], art, two[1])
            x, y = shared(d2), shared(d5)
            check("module" not in o5 and sorted(x) == sorted(y), "%s: a chapter of it holds the author's names (%s)" % (
                what, sorted(set(x) ^ set(y))[:4]))
            check([r for r in x if x[r] != y.get(r)] == [], "%s: and the same bytes (%s)" % (what, [r for r in x if x[r] != y.get(r)][:4]))
            # a PC with the first level gets that chapter (it holds dll/shot/ and the modules under the author's names)
            c6 = os.path.join(tmp, "chapter%d" % free[0])
            d7, _ = level(c6, game, 20, one[0], art, one[1])
            d6 = os.path.join(c6, "HoDMod_19")
            for r, data in y.items():
                write(os.path.join(d6, *r.split("/")), data)
            check(any(r.startswith("dll/shot/") for r in y), "%s: the chapter holds its projectiles' module" % what)
            o6 = ce.finalize(d6, 19, c6, game)[0]
            check(o6["module"] == mine and files(d6, "dll") == files(d2, "dll"), "%s: installed from a shared chapter: the files of its name here "
                  "and no others (%s)" % (what, sorted(files(d6, "dll"))))
            shutil.rmtree(d1)
            d8, o8 = level(content, game, 17, two[0], art, two[1])
            check(o8.get("module") == mine, "%s: the first level gone, the same build in one more level: still the one name" % what)
            check(ce.finalize(d2, 19, content, game)[0] == o2, "%s: and installed over itself beside that one" % what)
            for d in (d8, os.path.join(content, "HoDMod_18")):
                shutil.rmtree(d)
            check("module" not in ce.finalize(d2, 19, content, game)[0], "%s: installed again without the first level" % what)
            check(sorted(os.listdir(os.path.join(d2, "dll", "shot"))) == [ownkind.shot_module_name(
                next(iter(ce._installed_enemies(d2))).get("module") or NAME) + ".dll"], "%s: one shot module file" % what)

        # another build of the same enemy: its own name; with projectiles their id would be one for both: refused
        shutil.rmtree(content)
        aa.dlc(content)
        s1, s2 = made("plain", NAME, aa.U1, shots=False), made("plain2", NAME, aa.U1, shots=False)
        level(content, game, 20, s1[0], art, s1[1])
        _, o = level(content, game, 19, s2[0], art, s2[1])
        check("module" not in o, "two builds that are the same: shared")
        e = copy.deepcopy(s1[0])
        e["own"]["sound_on"] = {"hurt": "Hiss", "death": None}
        build(e, art, os.path.join(tmp, "plain3"))
        _, o = level(content, game, 19, e, art, ce.module_store(os.path.join(tmp, "plain3")))
        check(o.get("module") == next(n for n in ce.local_names(aa.U1) if not n.endswith("SEL")), "another build of one enemy: a name of its own")
        shutil.rmtree(content)
        aa.dlc(content)
        level(content, game, 20, one[0], art, one[1])
        e = copy.deepcopy(one[0])
        e["own"]["sound_on"] = {"hurt": "Hiss", "death": None}
        build(e, art, os.path.join(tmp, "one2"))
        raises(lambda: level(content, game, 19, e, art, ce.module_store(os.path.join(tmp, "one2"))), ce.CustomEnemyError,
               "same number", "another build of one with projectiles: refused, the game would mix them up")

        # modules at fixed addresses (the other games, older builds): one module a name, as before
        with aa.Patched((ce, "clash_profiles", lambda dst, name: [("hodfork", False)])):
            raises(lambda: level(content, game, 19, two[0], art, two[1]), ce.CustomEnemyError, "different build",
                   "modules at fixed addresses: refused as before")
    finally:
        ce.target_is_openhod, ce.any_names = keep
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(aa.FAILS))
    return 1 if aa.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
