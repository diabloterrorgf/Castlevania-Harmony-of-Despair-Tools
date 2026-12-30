"""Selftest of custom enemy records past a package's 10th (T-tools-enemy-records-past-10; OPENHOD_LIMITS.md E1):

  * the cap: MAX_ENEMIES (10) per level for the older PC build / stock, MAX_ENEMIES_OPENHOD on an OpenHoD build (check_project,
    finalize);
  * slot_order: past 10, base-game copies and recoloured DLC variants take the first 10 places (their names and sprite
    codes carry the slot as one digit); more than 10 of those refused;
  * record_index / portrait_number / compendium_number: the first 10 keep their stock numbers, later ones have no
    index, a picture enemy_<10000 + position>.dds (the fork's enemyrec::PortraitNumber) and a "No." from 1000;
  * finalize of a 15-enemy package (fake DLC): 15 records, the late ones' installed entries without "index" (so the
    Mod Loader's identity.json numbers skip them), their pictures under the overflow names, groups 9/10 with 15 names;
  * a level of 10 or fewer is built exactly as before (list order, stock numbers).

  .venv/Scripts/python.exe -I tools/hodlib/test_enemy_records_past_10.py

No game or DLC is needed: a fake DLC package is made in a temp folder.
"""
import json
import os
import shutil
import struct
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce  # noqa: E402
from hodlib import txrc  # noqa: E402

FAILS = []
BASES4 = ["DLL_FCzombi", "DLL_FCbat", "DLL_FCpanther", "DLL_FCghost"]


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


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)


def record(name, hp=10):
    r = bytearray(ce.RECORD)
    struct.pack_into(">I", r, 0x04, hp)
    r[0x50:0x60] = name.encode().ljust(16, b"\0")
    return r


def enemy(i, base, **kw):
    return dict({"id": "e%d" % i, "base": base, "name": "Enemy %d" % i, "desc": "", "bestiary": True}, **kw)


def fifteen():
    """15 plain DLC variants: 5 zombies, 5 bats, 4 panthers, 1 ghost (MAX_PER_BASE 5)."""
    bases = ["DLL_FCzombi"] * 5 + ["DLL_FCbat"] * 5 + ["DLL_FCpanther"] * 4 + ["DLL_FCghost"]
    return [enemy(i, b) for i, b in enumerate(bases)]


def place_all(enemies):
    return {"custom_enemies": enemies, "normal": {"enemies": [{"name": "@" + e["id"]} for e in enemies]}}


def numbers():
    check(ce.record_index(20, 0) == ce.global_index(20, 0) and ce.record_index(20, 9) == ce.global_index(20, 9),
          "record_index: the first 10 keep their stock index")
    check(ce.record_index(20, 10) is None and ce.record_index(20, 14) is None, "record_index: none past the 10th")
    check(ce.portrait_number(20, 3) == ce.global_index(20, 3) and ce.portrait_number(20, 10) == 10010 and
          ce.portrait_number(20, 98) == 10098, "portrait_number: stock index, then 10000 + position")
    own = {ce.own_portrait_number(p, k) for p in ce.SAFE_PACKAGES for k in range(ce.MAX_ENEMIES, ce.MAX_ENEMIES_OPENHOD)}
    check(len(own) == len(ce.SAFE_PACKAGES) * (ce.MAX_ENEMIES_OPENHOD - ce.MAX_ENEMIES) and min(own) > 10000 + ce.MAX_ENEMIES_OPENHOD,
          "own_portrait_number: no two packages have one, nor is it a portrait_number")
    nos = {ce.compendium_number(p, k) for p in ce.SAFE_PACKAGES for k in range(ce.MAX_ENEMIES_OPENHOD)}
    check(len(nos) == len(ce.SAFE_PACKAGES) * ce.MAX_ENEMIES_OPENHOD and max(nos) < 0x10000 and
          ce.compendium_number(20, 9) == 93 + sorted(ce.SAFE_PACKAGES).index(20) * 10 + 9,
          "compendium_number: unique for every package and slot, u16, the first 10 unchanged")


def caps():
    ce.target_is_openhod = lambda: False
    eleven = [enemy(i, b) for i, b in enumerate((["DLL_FCzombi"] * 5 + ["DLL_FCbat"] * 5 + ["DLL_FCghost"]))]
    check(ce.max_enemies() == ce.MAX_ENEMIES, "the older PC build / stock: 10 per level")
    raises(lambda: ce.check_project({"custom_enemies": eleven}), ce.CustomEnemyError,
           "the older PC build / stock refuses an 11th", "more on an OpenHoD build")
    check(len(ce.check_project({"custom_enemies": eleven[:10]})[0]) == 10, "10 still check on the older PC build")
    ce.target_is_openhod = lambda: True
    check(ce.max_enemies() == ce.MAX_ENEMIES_OPENHOD, "OpenHoD: %d per level" % ce.MAX_ENEMIES_OPENHOD)
    check(len(ce.check_project({"custom_enemies": fifteen()})[0]) == 15, "OpenHoD: 15 check")
    many = [enemy(i, BASES4[i % 4]) for i in range(ce.MAX_ENEMIES_OPENHOD + 1)]
    raises(lambda: ce.check_project({"custom_enemies": many}), ce.CustomEnemyError,
           "OpenHoD: one past MAX_ENEMIES_OPENHOD refused", "at most %d" % ce.MAX_ENEMIES_OPENHOD)


def order():
    ce.target_is_openhod = lambda: True
    ten = [enemy(i, b) for i, b in enumerate(["DLL_FCbat"] * 5 + ["zombi"] * 5)]
    p, recipe = ce.placeholders(place_all(ten))
    check([e["id"] for e in recipe["enemies"]] == ["e%d" % i for i in range(10)],
          "10 or fewer: list order kept (installed levels' names unchanged)")
    lst = fifteen()[:13] + [enemy(13, "zombi"), enemy(14, "DLL_FCghost")]
    art = {"DLL_FCghost": {"hue": 40}}   # (the ghost recoloured: its own-named sprite set needs a sprite code)
    p, recipe = ce.placeholders(dict(place_all(lst), enemy_art=art))
    ids = [e["id"] for e in recipe["enemies"]]
    check(ids[:2] == ["e13", "e14"] and ids[2:] == ["e%d" % i for i in range(13)],
          "past 10: the base-game copy and the recoloured variant first, the rest in list order (%s)" % ids)
    names = {e["name"] for e in p["normal"]["enemies"]}
    check(names == {"~CE%d" % k for k in range(15)} and
          p["normal"]["enemies"][0]["name"] == "~CE%d" % ids.index("e0"),
          "placeholders follow the record order")
    lots = [enemy(i, b) for i, b in enumerate(["zombi"] * 5 + ["imp"] * 5 + ["frank", "DLL_FCbat"])]
    raises(lambda: ce.slot_order(ce.check_project({"custom_enemies": lots, "enemy_art": art})[0], art),
           ce.CustomEnemyError, "more than 10 that need a stock place: refused", "at most 10 custom enemies made from")


def build(tmp):
    ce.target_is_openhod = lambda: True
    content = os.path.join(tmp, "content")
    dlc4 = os.path.join(content, "DLC04")
    write(os.path.join(dlc4, "000info", "package04.dat"), b"PackageInfo\r\n")
    ce.write_records(os.path.join(dlc4, "data", "enemy", "EnemyParam04.dat"), [record(b) for b in BASES4])
    for k, b in enumerate(BASES4):
        write(os.path.join(dlc4, "dll", "enemy", b + ".dll"), b"XEX2" + b.encode())
        for folder in ce.BASES[b][1]:
            write(os.path.join(dlc4, "data", "enemy", folder, "x.bin"), b"art")
        write(os.path.join(dlc4, "data", "enemy", "dictionary", "enemy_%03d.dds" % ce.global_index(4, k)),
              b"DDS " + b.encode())
    game = os.path.join(tmp, "game")
    os.makedirs(game)
    dst = os.path.join(content, "HoDMod_20")
    write(os.path.join(dst, "000info", "package20.dat"), b"PackageInfo\r\n")
    write(os.path.join(dst, "data", "text", "textres20_en.txrc"), txrc.write([[[] for _ in range(17)]]))
    p, recipe = ce.placeholders(place_all(fifteen()))
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(recipe))
    out = ce.finalize(dst, 20, content, game)
    check(len(out) == 15, "15 custom enemies installed in one package")
    recs = ce.read_records(os.path.join(dst, "data", "enemy", "EnemyParam20.dat"))
    check(len(recs) == 15 and len({ce.record_name(r) for r in recs}) == 15, "15 records with 15 game names")
    check(all(o.get("index") == ce.global_index(20, k) and "slot" not in o for k, o in enumerate(out[:10])),
          "the first 10: their stock index, as before")
    check(all("index" not in o and o.get("slot") == k + 10 and o.get("portrait_number") == 10010 + k
              for k, o in enumerate(out[10:])), "the 11th on: no index, its slot and picture number")
    dic = os.path.join(dst, "data", "enemy", "dictionary")
    check(all(os.path.isfile(os.path.join(dic, "enemy_%03d.dds" % ce.global_index(20, k))) for k in range(10)) and
          all(os.path.isfile(os.path.join(dic, "enemy_%d.dds" % (10000 + k))) for k in range(10, 15)),
          "pictures: enemy_<index>.dds for the first 10, enemy_<10000 + position>.dds after")
    pic = lambda n: open(os.path.join(dic, "enemy_%03d.dds" % n), "rb").read()   # noqa: E731
    check(all(pic(ce.own_portrait_number(20, k)) == pic(10000 + k) for k in range(10, 15)) and len(os.listdir(dic)) == 20,
          "each picture after the 10th also under a name no other level has")
    check([struct.unpack_from(">H", r, 0x2A)[0] for r in recs] == list(range(15)) and
          [struct.unpack_from(">H", r, 0x4E)[0] for r in recs] == [ce.compendium_number(20, k) for k in range(15)],
          "text entries 0-14 and Compendium numbers per slot")
    files = txrc.read(open(os.path.join(dst, "data", "text", "textres20_en.txrc"), "rb").read())[1]
    check(len(files[0][9]) == 15, "group 9 holds 15 names")
    inst = json.load(open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8"))["installed"]["enemies"]
    check(sum(isinstance(o.get("index"), int) for o in inst) == 10, "the recipe's installed list: 10 numbers")
    check([ce.entry_portrait_numbers(o) for o in inst] == [[ce.global_index(20, k)] for k in range(10)] +
          [[10000 + k, ce.own_portrait_number(20, k)] for k in range(10, 15)] and
          ce.entry_portrait_numbers({"portrait_number": 10010, "slot": 10}) == [10010], "entry_portrait_numbers reads each form")
    from modloader import modloader   # (identity.json numbers: only the first 10 get one)
    nums = modloader.installed_numbers([{"kind": "mod", "package": 20, "folder": dst, "stages": [],
                                         "mod": {"uuid": "6b3f1c1e-6b1f-4c4e-9a43-1d2f3a4b5c6d"}}])
    check(len(nums["enemy_record"]) == 10, "Mod Loader identity numbers: 10 enemy records, none for the late 5")

    # the same package on the older PC build: refused at install
    ce.target_is_openhod = lambda: False
    raises(lambda: ce.finalize(dst, 20, content, game), ce.CustomEnemyError, "the older PC build: a 15-enemy package refused",
           "at most 10")
    # a recoloured variant past the 10th (a recipe made by hand): refused
    ce.target_is_openhod = lambda: True
    bad = dict(recipe, art={"DLL_FCghost": {"hue": 30}})
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(bad))
    raises(lambda: ce.finalize(dst, 20, content, game), ce.CustomEnemyError,
           "a recoloured variant past the 10th refused", "first 10")
    shutil.rmtree(dst, ignore_errors=True)


def main():
    keep = ce.target_is_openhod, ce.copies_anywhere
    ce.copies_anywhere = lambda: False   # (an OpenHoD build without base-copies-any; with it: test_copy_sprites.test_300_copies)
    tmp = tempfile.mkdtemp(prefix="hod_enrec10_")
    try:
        numbers()
        caps()
        order()
        build(tmp)
    finally:
        ce.target_is_openhod, ce.copies_anywhere = keep
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
