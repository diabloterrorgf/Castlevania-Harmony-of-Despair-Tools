"""Enemies in the phone's Mod Loader (modloader/phone.py, phone_content.py) on this PC: mods (format 2) whose enemies run on a script
or are copies of DLC enemies, and the chapters that place them. The app's archive is unpacked into a made-up app folder and told that
it is on Android, as test_phone_characters.py does it, in an app without a compiler: none of this needs one. What goes into the game is
compared with what the PC's own install makes of the same files.

  py -3 -u -I tools/recompfork/test_phone_enemies.py [--game GAME-DATA] [--dlc FOLDER] [--stamp openhod.json] [--lib FOLDER]

--dlc: the folder that holds 0000000000000000, with DLC 4 (the bat's). --stamp: of an OpenHoD that runs copies of DLC enemies
("dlc-copies"). --lib: the SDK's libraries for arm64. Everything is copied to %TEMP%; the player's files are only read. About a minute."""
import argparse
import glob
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [HERE, TOOLS, os.path.join(TOOLS, "modloader")]
import phone_tools   # noqa: E402
import test_phone_content   # noqa: E402
import test_phone_characters as TC   # noqa: E402  (its app process says it is on Android)
from hodlib import chapterpack, cotmkit, customenemies as ce, enemylib, forkids, hodmod2, mod2check, scriptenemies as se, toolcaps   # noqa: E402
from hodlib import test_scriptenemies as S   # noqa: E402

T = TC.T
check = T.check
EXAMPLE = os.path.join(T.ROOT, "examples", "mod_enemies", "example-mod-enemies.hodmod")
BAT = "7c1e4f2a-9b3d-4e5f-8a6b-2c4d6e8f0a1b"
IDS = {n: "3f2b8c1e-1d2a-4b5c-9d8e-7f6a5b4c3e%02x" % i for i, n in enumerate(("mod", "plain", "slow", "wasm", "level", "own", "twobosses", "old", "oldlevel"))}
# (an enemy's module: it imports me_play and exports think)
WASM = (b"\0asm\1\0\0\0" b"\x01\x0b\x02\x60\x02\x7f\x7c\x00\x60\x02\x7f\x7f\x00" b"\x02\x0f\x01\x03hod\x07me_play\x00\x01" b"\x03\x02\x01\x00"
        b"\x07\x09\x01\x05think\x00\x01" b"\x0a\x04\x01\x02\x00\x0b")


def files_in(folder):
    out = {}
    for d, _dirs, names in os.walk(folder):
        for n in names:
            with open(os.path.join(d, n), "rb") as f:
                out[os.path.relpath(os.path.join(d, n), folder).replace(os.sep, "/")] = hashlib.sha256(f.read()).hexdigest()
    return out


def build(path):
    """A mod's enemy kit on the author's PC, which a level that places its enemies is made with."""
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    p = mod2check.shim(hodmod2.parse(json.loads(files["hodmod.json"]), set(files)))
    shutil.copy(path, ce.ADDED_MODS_DIR)
    cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, cotmkit.spec_of(p, names=cotmkit.pick_names(p)), files)


def chapter(tmp, name, uuid, enemies):
    """A .hodchapter that places these custom enemies, one of each."""
    ens = [dict(e, id="abcdefgh"[i]) for i, e in enumerate(enemies)]
    lv = se.complete({"custom_enemies": ens, "normal": {"enemies": [{"name": "@" + e["id"]} for e in ens]}})
    dst, _notes = S.package(tmp, ce.placeholders(lv)[1])
    out = S.pack(tmp, dst, title=name, titles={"en": name}, uuid=uuid)
    path = os.path.join(tmp, name + ".hodchapter")
    os.replace(out, path)
    return path


def author(tmp, falls=True):
    """The mods and chapters, made as on their author's PC. falls: as in S.library_enemy."""
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), os.path.join(tmp, "assets")
    ce.ADDED_MODS_DIR, ce.MOD_ENEMY_STORE = os.path.join(tmp, "added"), os.path.join(tmp, "kits")
    for d in (enemylib.ASSETS, ce.ADDED_MODS_DIR):
        os.makedirs(d)
    ce.mod_turned_on = lambda mod: True
    library = S.library_enemy(enemylib.ASSETS, falls)
    with open(enemylib.export_pack(S.EID, os.path.join(tmp, "exp")), "rb") as f:
        enemy = f.read()
    files = {"files/spitter.hodenemy": enemy, "files/slow.lua": library["ai"]["lua"].replace("me:wait(1.5)", "me:wait(3)"), "files/w.wasm": WASM}
    spitters = T.hodmod(os.path.join(tmp, "spitters.hodmod"), {
        "format": "hodmod", "format_version": 2, "uuid": IDS["mod"], "id": "spitters", "version": 1, "title": "Spitters", "enemies": [
            {"id": "spitter", "uuid": IDS["plain"], "body": "own", "file": "files/spitter.hodenemy", "name": "Spitter"},
            {"id": "slow", "uuid": IDS["slow"], "body": "own", "file": "files/spitter.hodenemy", "name": "Slow Spitter",
             "stats": {"hp": 7}, "script": "files/slow.lua"},
            {"id": "wasm", "uuid": IDS["wasm"], "body": "own", "file": "files/spitter.hodenemy", "name": "Wasm Spitter", "script": "files/w.wasm"}]}, files)
    build(spitters)
    build(EXAMPLE)
    of_mods = [{"base": "mod:spitters/" + n, "name": n, "desc": "", "bestiary": True} for n in ("spitter", "slow", "wasm")] + [
        {"base": "mod:example-mod-enemies/mistbat", "name": "mistbat", "desc": "", "bestiary": True}]
    own, _ = enemylib.to_level(enemylib.load(S.EID))
    copy = {"name": "Big Bat", "base": "DLL_FCbat", "desc": "", "hp": 40, "bestiary": True, "clone": {"name": "DLL_Ab12C", "slot": 0}}
    two = [dict(copy, id="t%d" % i, name=n, base=b, clone={"name": m, "image_base": "0x8A000000"}) for i, (n, b, m) in enumerate((
        ("Count Two", "DLL_FcDracula", "DLL_Ab12D"), ("Legion Two", "DLL_Region", "DLL_Ab12E")))]
    return {"list": mod_list(tmp, spitters, EXAMPLE), "spitters": spitters, "slow.lua": files["files/slow.lua"].encode(), "spitter.lua": library["ai"]["lua"].encode(),
            "level": chapter(tmp, "Spitter hall", IDS["level"], of_mods), "own": chapter(tmp, "Own enemies", IDS["own"], [own, copy]),
            "old level": test_phone_content.chapter(tmp, "old level.hodchapter", "Old level", IDS["oldlevel"], needs_mods=[
                {"uuid": IDS["old"], "name": "Old bat", "added": True}], format=chapterpack.FORMAT_ADDED_MOD_ENEMIES),
            "two": test_phone_content.chapter(tmp, "two.hodchapter", "Two bosses", IDS["twobosses"], recipe={"version": 1, "enemies": two})}


def old_mod(tmp):
    """The example mod as it was in format 1: its bat is a module built on a PC."""
    with zipfile.ZipFile(EXAMPLE) as z:
        portrait = z.read("files/kit/portrait.png")
    return T.hodmod(os.path.join(tmp, "old.hodmod"), {
        "format": "hodmod", "format_version": 1, "id": "old-bat", "uuid": IDS["old"], "version": 1, "title": "Old bat", "summary": "x", "author": "me",
        "online": "safe", "needs": ["packages"], "needs_features": ["enemy-by-module"], "touches": [], "groups": [],
        "builds": [{"name": "harmonyrecomp-v0.6.0-2d977c2", "family": "harmonyrecomp", "tested": False}],
        "packages": [{"id": "kit", "title": "Old bat", "built_package": 10, "max_package": 63, "uuid": "c673eda4-58ab-5f84-8863-af6f5a558f09", "make": {}}],
        "enemy_kit": {"package": "kit", "recipes": [{"kind": "module-clone", "params": {
            "template": "DLL_FCbat", "name": "DLL_ExBat", "what": "Mist Bat", "art": "template",
            "strings": {"sprite": "data/enemy/{name}/p_FCbat.opd", "common_sprite": "data/enemy/{name}/p_none.opd", "module_name": "{name}"}}}],
            "enemies": {"DLL_ExBat": {"title": "Old Mist Bat", "desc": "A bat.", "boss": False, "template": "DLL_FCbat", "voice": None,
                                      "stats": {"hp": 24, "attack": 6, "defense": 0, "points": 12}, "kit_shots": []}},
            "shots": [], "items": [], "templates": [4], "files": {"DLL_ExBat/portrait.png": "files/kit/portrait.png"}}},
        {"files/kit/portrait.png": portrait, "files/packages/kit/data/x.txt": b"x"})


def main():
    top = T.main_checkout()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--game", default=os.path.join(top, "game", "game-data"))
    p.add_argument("--dlc", default=os.path.join(top, "recomps", "gamefiles", "user"))
    p.add_argument("--stamp", default=os.path.join(top, "recomps", "hodfork", "game_train14a", "openhod.json"))
    p.add_argument("--lib", default=os.path.join(top, "recomps", "hodfork", "sdk-train13", "android-arm64", "lib"))
    a = p.parse_args()
    if not (os.path.isfile(os.path.join(a.game, "default.xex")) and os.path.isfile(a.stamp) and os.path.isfile(os.path.join(a.lib, "librexkernel.so"))):
        print("skip: the game's files or an OpenHoD build are not in this checkout")
        return 0
    with open(a.stamp, encoding="utf-8") as f:
        stamp = json.load(f)
    stamp["features"] = sorted(set(stamp["features"]) | {S.FALL})      # (the example has a shot that falls, newer than that build)
    features = set(stamp["features"])
    toolcaps.has_feature = lambda name, exe=None: name in features   # (the author's game, and the PC's install below)
    toolcaps.is_openhod = lambda: True
    with tempfile.TemporaryDirectory(prefix="phonefoe_") as tmp:
        a.stamp = os.path.join(tmp, "openhod.json")
        with open(a.stamp, "w", encoding="utf-8") as f:
            json.dump(stamp, f)
        TC.T.tell_letters_apart(tmp)
        made = author(tmp)
        phone_tools.make(os.path.join(tmp, "tools.zip"))
        home = os.path.join(tmp, "v1")
        with zipfile.ZipFile(os.path.join(tmp, "tools.zip")) as z:
            z.extractall(home)
        lib = os.path.join(tmp, "lib_app")   # (the app's libraries, as LoaderService.java names them; no compiler and no kit)
        os.makedirs(lib)
        for path in glob.glob(os.path.join(glob.escape(a.lib), "librex*.so")):
            shutil.copy2(path, lib)
        with open(os.path.join(home, "app.json"), "w", encoding="utf-8") as f:
            json.dump({"lib": lib}, f)
        app = os.path.join(tmp, "app")
        T.BIG = ()
        T.app_folder(app, a.game, None, a.stamp)
        TC.add_dlc(app, a.dlc, 4)
        phone = T.Phone(app, home, python=("-I",))
        try:
            steps(tmp, app, phone, made)
        finally:
            phone.close()
        if T.FAILS:
            with open(phone.log, encoding="utf-8") as f:
                print(f.read()[-5000:])
    print("\n%s" % ("%d FAILED: %s" % (len(T.FAILS), T.FAILS) if T.FAILS else "all passed"))
    return 1 if T.FAILS else 0


def steps(tmp, app, phone, made):
    data = os.path.join(app, "modloader")
    start = os.path.join(data, "start.json")

    def many(*paths):
        out = []
        for path in paths:
            copy = os.path.join(tmp, "sent %d" % len(os.listdir(tmp)))
            shutil.copy(path, copy)
            out.append({"path": copy, "name": os.path.basename(path)})
        return phone("add_many", json.dumps({"files": out}))

    def installed():
        return sorted(os.path.basename(d) for d in glob.glob(os.path.join(glob.escape(TC.content(app)), "HoDMod_*")))

    r = phone("add", old_mod(tmp))
    why = r["ok"] and next(m["problem"] for m in r["mods"] if m["id"] == "old-bat")
    check(why and "Old Mist Bat" in why and "compiled code" in why and "author" in why, "an enemy with a module of its own: listed with the reason (%s)" % why)
    with open(os.path.join(data, "problems.json"), encoding="utf-8") as f:
        check(json.load(f).get("old-bat") == why, "the app's page reads it from a file (ModList.java)")
    phone.turn(old_bat=True)
    r = phone("prepare")
    check(not r["ok"] and "Old Mist Bat" in r["text"] and "turn it off" in r["text"], "and a start with it on is refused")
    phone("remove", "old-bat")
    phone.turn(old_bat=False)
    r = many(made["old level"], os.path.join(tmp, "old.hodmod"))
    check("needs the mod Old bat, which can't run on this device" in r["text"] and not installed(), "a chapter that needs it, chosen together with it: refused for that reason")
    phone("remove", "old-bat")

    r = phone("add", made["level"])
    check(not r["ok"] and "Add Example" in r["text"] and "Spitters first" in r["text"] and not installed(), "a chapter with a mod's enemies, without the mods: says to add them first")
    r = many(made["level"], made["list"])
    rows = shown(data)
    check(r["ok"] and r["text"].startswith("2 of 2") and [x["title"] for x in rows] == ["Spitter hall"], "chosen ahead of a list that holds the mods: it goes in")
    phone("drop", rows[0]["id"])
    for mid in ("spitters", "example-mod-enemies"):
        phone("remove", mid)
    r = many(made["level"], made["spitters"], EXAMPLE)
    check(r["ok"] and r["text"].startswith("3 of 3"), "chosen together with them it goes in, whatever comes first")
    mods = {m["id"]: m for m in phone("list")["mods"]}
    check(set(mods) == {"spitters", "example-mod-enemies"} and not any(m["problem"] or m["on"] for m in mods.values()), "both mods can run here, and are off: %s" % mods)
    with open(os.path.join(data, "options.json"), encoding="utf-8") as f:
        told = json.load(f)
    check("spitters" not in told and "behaviour-debug" in [o["id"] for o in told["example-mod-enemies"]]
          and {o["id"] for o in told["hitbox-overlay"] if o.get("keyboard")} == {"key_all", "key_hit", "key_hurt", "key_cells", "key_ai"},
          "what the player can choose in each mod is written for the app's page: %s" % list(told))
    r = phone("prepare")
    check(not r["ok"] and not os.path.exists(start), "while they are off the start is refused: %s" % r["text"][:160])
    check("turn them on under Mods" in r["text"] and "Game mods" not in r["text"], "in the app's words")
    phone.turn(spitters=True, example_mod_enemies=True)
    r = phone("prepare")
    check(r["ok"], "with both on it is prepared")
    if not r["ok"]:
        return
    env = json.load(open(start, encoding="utf-8"))
    check(sorted(env["mods"]) == ["example-mod-enemies", "spitters"] and "example-mod-enemies" in env["env"].get("HOD_BEHAVIOUR", ""), "the start names them, and the script of the copied bat")

    d = os.path.join(TC.content(app), installed()[0])
    got = {x["name"]: x for x in se.read_file(d)}
    check(sorted(got) == ["Slow Spitter", "Spitter", "Wasm Spitter"] and [got[n]["uuid"] for n in sorted(got)] == [IDS["slow"], IDS["plain"], IDS["wasm"]],
          "the three made from scratch are in the chapter, with their identities")
    if len(got) == 3:
        def script(n):
            with open(os.path.join(d, *got[n]["script"]["file"].split("/")), "rb") as f:
                return f.read()
        check(script("Spitter") == made["spitter.lua"] and script("Slow Spitter") == made["slow.lua"] and script("Wasm Spitter") == WASM, "each with its script, Lua and WebAssembly")
    with open(os.path.join(app, "hodmods", "baseclones.txt"), encoding="utf-8") as f:
        lines = [n for n in f if n.startswith("dlccopy ")]
    check(len(lines) == 1, "the copied bat runs on the DLC's module: %s" % lines)
    programs = [p for p in files_in(app) if p.endswith(".so") and "/" in p or "dll/enemy/" in p and "HoDMod_" in p]
    check(not programs and not os.path.exists(os.path.join(data, "player_modules")), "no library and no module was made: %s" % programs)

    # the same files on a PC
    content = os.path.join(tmp, "pc", "content")
    os.makedirs(content)
    for n in os.listdir(TC.content(app)):   # (the DLC: the copy's record comes from it)
        if not n.startswith("HoD"):
            shutil.copytree(os.path.join(TC.content(app), n), os.path.join(content, n))
    pkg = int(os.path.basename(d).rpartition("_")[2])
    mine = chapterpack.install(made["level"], content, os.path.join(tmp, "pc", "headers"), pkg, shown(data)[0]["chapter"], game_data=os.path.join(app, "assets", "data"))["folder"]
    forkids.write_folder(mine)   # (what each start on a PC does)
    here, there = files_in(d), files_in(mine)
    differ = sorted(n for n in set(here) | set(there) if here.get(n) != there.get(n))
    print("      %d files, not the same: %s" % (len(here), differ))
    check(len(here) > 10 and set(differ) <= {"mod.json"}, "the chapter's files are the PC's, but for the loader's own notes")

    phone.turn(spitters=False)
    r = phone("prepare")
    check(not r["ok"] and not os.path.exists(start), "one of them off: refused (%s)" % r["text"][:160])
    row = shown(data)[0]
    check(sorted(n["title"] for n in row["needs"]) == ["Example: a mod's own enemy (Mist Bat)", "Spitters"], "the page names the mods it needs: %s" % row["needs"])
    phone("take_out", row["id"])
    r = phone("prepare")
    check(r["ok"] and not installed(), "the chapter out: prepared")
    newer = newer_mod(tmp, made["spitters"], made["slow.lua"] + b"-- newer\n")
    check(phone("add", newer)["ok"], "a new version of the mod, which is off")
    r = phone("put_in", row["id"])
    check(r["ok"] and len(installed()) == 1, "in again while the mod is off")
    d = os.path.join(TC.content(app), installed()[0])
    lua = [os.path.join(d, *x["script"]["file"].split("/")) for x in se.read_file(d) if x["name"] == "Slow Spitter"]
    check(lua and open(lua[0], "rb").read().endswith(b"-- newer\n"), "with the new version's enemy")
    phone("drop", row["id"])
    phone.turn(example_mod_enemies=False)

    # enemies the chapter brings itself
    r = phone("add", made["own"])
    check(r["ok"] and len(installed()) == 1, "a chapter with an enemy made from scratch and a copy of the bat goes in")
    r = phone("prepare")
    with open(os.path.join(app, "hodmods", "baseclones.txt"), encoding="utf-8") as f:
        lines = [n for n in f if n.startswith("dlccopy ")]
    check(r["ok"] and len(lines) == 1, "and the start has them")
    before = installed()
    r = phone("add", made["two"])
    check(not r["ok"] and "Legion Two" in r["text"] and installed() == before, "copies of two of the big bosses still need code of their own: refused by name")


def shown(data):
    """The chapters on the app's page."""
    with open(os.path.join(data, "content.json"), encoding="utf-8") as f:
        return json.load(f)["chapters"]


def newer_mod(tmp, path, lua):
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    m = json.loads(files.pop("hodmod.json"))
    return T.hodmod(os.path.join(tmp, "newer.hodmod"), dict(m, version=m["version"] + 1), dict(files, **{"files/slow.lua": lua}))


def mod_list(tmp, *mods):
    """A .hodlist with these mods in it."""
    from modloader import modlist
    out, entries = os.path.join(tmp, "mods.hodlist"), []
    for path in mods:
        with zipfile.ZipFile(path) as z:
            m = json.loads(z.read("hodmod.json"))
        h = modlist.hodmod_hash(path)
        entries.append({"id": m["id"], "title": m["title"], "version": m["version"], "sha256": h, "uuid": m["uuid"], "file": "files/%s.hodmod" % h})
    modlist.write(out, {"format": "hodlist", "format_version": 1, "chapters": [], "game_mods": entries, "official_dlc": []},
                  {e["file"]: p for e, p in zip(entries, mods)})
    return out


if __name__ == "__main__":
    sys.exit(main())
