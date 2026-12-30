"""Selftest of custom enemies whose records have any name (T-tools-nolimit-enemy-names; customenemies.any_names, an OpenHoD
build with the stamp feature "enemy-runs"):

  * 99 variants of one DLC enemy in one level, in any package: 99 names, one module file, a "runs" line each;
  * the same level installed for a game without the feature and for one with it: the same chapter hash, the same set
    files for other PCs and the same UUID for each enemy (saves, online), also where the level or the enemy says none;
  * a level installed before: its names and UUIDs stay as they are; installed again under the feature and back, its
    UUIDs stay too, and its old names are the same again;
  * a game without the feature: at most 5 copies and the old case flips; a level with "runs" is unusable there.

  .venv/Scripts/python.exe -I tools/hodlib/test_enemy_any_name.py

No game or DLC is needed: a fake DLC package is made in a temp folder.
"""
import json
import os
import re
import shutil
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce, enemyproxy, forkids, identity, stage  # noqa: E402
from hodlib.test_enemy_records_past_10 import FAILS, check, enemy, raises, record, write  # noqa: E402
from modloader import modlist  # noqa: E402

BAT = "DLL_FCbat"      # (5 letters: the packages past 21 had no name for it)
BASES = [BAT, "DLL_FCzombi", "DLL_FCghost"]
LEVEL = "6b3f1c1e-6b1f-4c4e-9a43-1d2f3a4b5c6d"
FEATURE = [False]


def fake_content(tmp):
    content = os.path.join(tmp, "content")
    dlc4 = os.path.join(content, "DLC04")
    write(os.path.join(dlc4, "000info", "package04.dat"), b"PackageInfo\r\n")
    ce.write_records(os.path.join(dlc4, "data", "enemy", "EnemyParam04.dat"), [record(b) for b in BASES])
    for b in BASES:
        write(os.path.join(dlc4, "dll", "enemy", b + ".dll"), b"XEX2" + b.encode())
        for folder in ce.BASES[b][1]:
            write(os.path.join(dlc4, "data", "enemy", folder, "x.bin"), b"art")
    os.makedirs(os.path.join(tmp, "game", "data", "enemy"))
    ce.write_records(os.path.join(tmp, "game", "data", "enemy", "EnemyParam.dat"), [record("zombi")])
    return content


def built(dst, pkg, enemies, project=True, uuid=LEVEL, with_ids=False):
    """A built package that places each enemy once, not installed yet."""
    write(os.path.join(dst, "000info", "package%02d.dat" % pkg), b"PackageInfo\r\n")
    _, recipe = ce.placeholders({"custom_enemies": enemies, "normal": {"enemies": [{"name": "@" + e["id"]} for e in enemies]}})
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(recipe))
    sf = stage.SetFile(players=[(10, 10)], enemies=[stage.Enemy(5 + k, 5, ce.PLACEHOLDER % k) for k in range(len(enemies))])
    write(os.path.join(dst, "data", "stage", "stage%02d_00_set.dat" % pkg), sf.serialize())
    if uuid:
        write(os.path.join(dst, "mod.json"), json.dumps({"uuid": uuid, "title": "T", "installed_stage": "stage%02d_00" % pkg}))
    if project:
        write(os.path.join(dst, "editor_project.json"), json.dumps(dict(
            {"id": "lvl", "title": "T", "custom_enemies": [dict(e, uuid=identity.migrate_level_enemy(LEVEL, e["id"])) if with_ids
                                                           else e for e in enemies]}, **({"uuid": uuid} if uuid else {}))))


def install(dst, pkg, content, feature):
    FEATURE[0] = feature
    return ce.finalize(dst, pkg, content, os.path.join(os.path.dirname(content), "game"))


def placed(dst, pkg):
    with open(os.path.join(dst, "data", "stage", "stage%02d_00_set.dat" % pkg), "rb") as f:
        return [e.name for e in stage.SetFile.parse(f.read()).enemies]


def uuids(dst):
    """{the enemy's id: its UUID in the game}: what forkids declares, else the fork's own (ids/registry.cpp)."""
    said = forkids.enemy_uuids(dst)
    with open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8") as f:
        inst = json.load(f)["installed"]["enemies"]
    return {o["id"]: said.get(o["game_name"]) or identity.migrate_child(LEVEL, "enemy", o["game_name"]) for o in inst}


def in_game(content, dst):
    """{the enemy's id: its UUID} as the fork makes them (ids/registry.cpp Build) from the installed openhod_ids.json, whoever
    wrote it, and the names the runs lines say a record is known by."""
    with open(os.path.join(dst, "openhod_ids.json"), "rb") as f:
        said = {e["record"]: e["uuid"] for e in (forkids.fork_reads(f.read()) or {"enemies": []})["enemies"]}
    text = enemyproxy.base_clone_settings(content, True, True, True, FEATURE[0])[0] or ""
    known = {w[1]: w[3] for w in (ln.split(" ") for ln in text.splitlines()) if w[0] == "runs" and len(w) == 4}
    with open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8") as f:
        inst = json.load(f)["installed"]["enemies"]
    return {o["id"]: said.get(o["game_name"]) or identity.migrate_child(
        LEVEL, "enemy", known.get(o["game_name"], o["game_name"])) for o in inst}


def names():
    FEATURE[0] = True
    got = {}
    for pkg in ce.SAFE_PACKAGES:
        for i in range(ce.MAX_ENEMIES_OPENHOD):
            got[ce.any_name(pkg, "e%d" % i, {})] = ce.fnv1(ce.any_name(pkg, "e%d" % i, {}))
    n = len(ce.SAFE_PACKAGES) * ce.MAX_ENEMIES_OPENHOD
    check(len(got) == n and len(set(got.values())) == n, "any_name: %d levels of 99: no two names or hashes alike" % len(ce.SAFE_PACKAGES))
    check(all(len(x) == 15 and enemyproxy.RUNS_NAME_RE.match(x) for x in got), "15 characters, as the fork reads them")
    check(all(len(b) <= 15 and enemyproxy.RUNS_NAME_RE.match(b) for b in ce.BASES), "every DLC enemy's module fits a runs line")
    first = ce.any_name(20, "e1", {})
    again = ce.any_name(20, "e1", {ce.fnv1(first): "x"})
    check(again != first and again == ce.any_name(20, "e1", {ce.fnv1(first): "y"}), "a taken name: the next one, the same each time")


def many(content):
    lvl = [enemy(i, BAT) for i in range(99)]
    FEATURE[0] = True
    check(ce.packages_for(lvl) == list(ce.SAFE_PACKAGES) and ce.packages_for(lvl, flips=True) == [],
          "99 bats fit every package; a chapter still says what the case flips fit")
    for pkg in (20, 9, 22, 99):
        dst = os.path.join(content, "HoDMod_%d" % pkg)
        built(dst, pkg, lvl)
        out = install(dst, pkg, content, True)
        recs = [ce.record_name(r) for r in ce.read_records(os.path.join(dst, "data", "enemy", "EnemyParam%02d.dat" % pkg))]
        check(len(set(recs)) == 99 and recs == [o["game_name"] for o in out] == placed(dst, pkg),
              "package %d: 99 bats, 99 names, each placed" % pkg)
        check(os.listdir(os.path.join(dst, "dll", "enemy")) == [BAT + ".dll"], "package %d: their module once" % pkg)
    text, notes = enemyproxy.base_clone_settings(content, True, True, True, True)
    lines = text.splitlines()
    runs = [ln for ln in lines if ln.startswith("runs ")]
    check(len(runs) == 4 * 99 and len(set(runs)) == 4 * 99 and all(re.fullmatch(r"runs DLL_\w{11} " + BAT + r" \w{1,15}", ln) for ln in runs)
          and lines.index(runs[0]) > lines.index("engine %d" % enemyproxy.EXE_ENGINE) and not notes, "a runs line for each, after engine")
    check(enemyproxy.base_clone_settings(content, True, True, True)[0] is None, "no runs line for a game that can't read it")
    ids = [u for pkg in (20, 9, 22, 99) for u in forkids.enemy_uuids(os.path.join(content, "HoDMod_%d" % pkg)).values()]
    check(len(ids) == 4 * 99, "each has a UUID")
    for pkg in (20, 9, 22, 99):
        shutil.rmtree(os.path.join(content, "HoDMod_%d" % pkg))


def bad_lines(content):
    """An installed enemy whose names no runs line can hold is left out, and said."""
    dst = os.path.join(content, "HoDMod_20")
    built(dst, 20, [enemy(0, BAT), enemy(1, BAT)])
    out = install(dst, 20, content, True)
    p = os.path.join(dst, *ce.RECIPE.split("/"))
    with open(p, encoding="utf-8") as f:
        rec = json.load(f)
    for bad in ("DLL_FC bat", "DLL_FCbatDLL_FCbat", 7):
        rec["installed"]["enemies"][0]["runs"] = bad
        write(p, json.dumps(rec))
        text, notes = enemyproxy.base_clone_settings(content, True, True, True, True)
        check([ln for ln in text.splitlines() if ln.startswith("runs ")] == ["runs %s %s %s" % (
            out[1]["game_name"], BAT, out[1]["flip"])] and len(notes) == 1 and str(bad) in notes[0], "module %r: no line, and said" % bad)
    shutil.rmtree(dst)


def limits():
    FEATURE[0] = False
    six = [enemy(i, BAT) for i in range(6)]
    raises(lambda: ce.check_project({"custom_enemies": six}), ce.CustomEnemyError, "without the feature: 6 of one refused", "at most 5")
    check(len(ce.check_project({"custom_enemies": six[:5]})[0]) == 5, "5 still check")
    check(ce.packages_for(six[:1]) == [20, 19, 18, 17, 10, 9, 21], "and a bat fits 7 packages, as before")
    FEATURE[0] = True
    check(len(ce.check_project({"custom_enemies": six})[0]) == 6, "with it: 6 check")


def same_as_before(content):
    """The same level installed for both kinds of game."""
    lvl = [enemy(0, BAT), enemy(1, "DLL_FCzombi"), enemy(2, BAT), enemy(3, "zombi"), enemy(4, BAT)]
    flips = [ce.variant_name(BAT, 20, 0), ce.variant_name("DLL_FCzombi", 20, 0), ce.variant_name(BAT, 20, 1), "zombi.203",
             ce.variant_name(BAT, 20, 2)]
    dst = os.path.join(content, "HoDMod_20")
    for what, kw in (("its enemies have UUIDs", {"with_ids": True}), ("only the level has one", {}),
                     ("a chapter pack (no project file)", {"project": False})):
        got = {}
        for feature in (False, True):
            shutil.rmtree(dst, ignore_errors=True)
            built(dst, 20, lvl, **kw)
            out = install(dst, 20, content, feature)
            got[feature] = (modlist.game_hash(dst), uuids(dst), [o["game_name"] for o in out])
        check(got[False][2] == flips, "%s: without the feature the old names" % what)
        check(got[True][2][3] == "zombi.203" and not set(got[True][2]) & set(flips[:3]), "%s: with it names of their own" % what)
        check(got[False][0] == got[True][0], "%s: one chapter hash for both games" % what)
        check(got[False][1] == got[True][1] and len(set(got[True][1].values())) == 5, "%s: the same UUIDs in both games" % what)
        # installed before (the old names), then the game learns the feature: nothing changes until it is installed again
        shutil.rmtree(dst)
        built(dst, 20, lvl, **kw)
        install(dst, 20, content, False)
        FEATURE[0] = True
        check(placed(dst, 20) == flips and uuids(dst) == got[False][1] and modlist.game_hash(dst) == got[False][0] and
              not enemyproxy.record_modules(content), "%s: an installed level keeps its names, UUIDs and hash" % what)
        install(dst, 20, content, True)   # (installed again, over itself)
        check(placed(dst, 20) == got[True][2] and uuids(dst) == got[False][1] and modlist.game_hash(dst) == got[False][0],
              "%s: installed again: names of their own, the same UUIDs and hash" % what)
        install(dst, 20, content, False)
        check(placed(dst, 20) == flips and uuids(dst) == got[False][1] and modlist.game_hash(dst) == got[False][0],
              "%s: and back for an older game: the old names again" % what)
    # past the old limit: two PCs agree too, whatever else they have
    shutil.rmtree(dst)
    hashes, FEATURE[0] = [], True
    for other in (False, True):
        built(dst, 20, [enemy(i, BAT) for i in range(8)])
        if other:   # (a package here has the first one's name)
            ce.write_records(os.path.join(content, "DLC04", "data", "enemy", "EnemyParam04.dat"),
                             [record(b) for b in BASES] + [record(ce.any_name(20, "e0", {}))])
        out = install(dst, 20, content, True)
        hashes.append((modlist.game_hash(dst), uuids(dst), out[0]["game_name"]))
        shutil.rmtree(dst)
    check(hashes[0][2] != hashes[1][2] and hashes[0][:2] == hashes[1][:2], "8 bats, one's name taken on one PC: the same hash and UUIDs")
    ce.write_records(os.path.join(content, "DLC04", "data", "enemy", "EnemyParam04.dat"), [record(b) for b in BASES])


def clones(tmp):
    """Enemies with a module of their own (any address): its name is this PC's where another has it; their records' names
    need none of its letters."""
    from hodlib import test_enemy_any_address as aa
    content, game = os.path.join(tmp, "clones", "content"), os.path.join(tmp, "clones", "game")
    os.makedirs(game)
    aa.dlc(content)
    image = lambda base, name, ib, src, label=None, boss=None: ("%s %s@%08X" % (base, name, ib)).encode()   # noqa: E731
    e = lambda u, name: aa.clone_entry(1, name, library={"id": "aaaab", "version": 1, "uuid": u})   # noqa: E731
    with aa.Patched((ce, "clone_image", image), (aa.enemyclone, "unpack", lambda p: b"")):
        res = {}
        for feature in (False, True):
            FEATURE[0] = feature
            shutil.rmtree(content)
            aa.dlc(content)
            d1, o1 = aa.install(content, game, 20, e(aa.U1, "DLL_AAAAB"), b"one")
            d2, o2 = aa.install(content, game, 19, e(aa.U2, "DLL_AAAAB"), b"two")   # (another enemy of that name)
            mine = next(ce.local_names(aa.U2))
            for d in (d1, d2):
                write(os.path.join(d, "mod.json"), json.dumps({"uuid": LEVEL, "installed_stage": "s"}))
                write(os.path.join(d, "editor_project.json"), json.dumps({"id": "l", "custom_enemies": [{"id": "e1"}]}))
            res[feature] = [(modlist.game_hash(d), uuids(d)) for d in (d1, d2)]
            check([x.upper() for x in os.listdir(os.path.join(d2, "dll", "enemy"))] == [mine + ".DLL"] and
                  "%s.hodfork.json" % mine in aa.modules_of(d2), "clones (%s): the renamed one's files have its name here" % feature)
        check(o1["runs"] == "DLL_AAAAB" and o2["runs"] == mine and o1["game_name"] != o2["game_name"] and
              o2["own_name"] == "DLL_AAAAB", "clones: each record says its module")
        check(res[False] == res[True], "clones: the same chapter hashes and UUIDs for both games")
        check(ce.finalize(d2, 19, content, game)[0]["game_name"] == o2["game_name"], "clones: installed again over itself: the same name")
        far = ce.SAFE_PACKAGES[70]   # (5 letters name 31 packages)
        d3, o3 = aa.install(content, game, far, e(aa.U2, "DLL_AAAAB"), b"two")
        sh = json.loads(ce.shared_files(d3)[ce.RECIPE][1])
        check(o3["runs"] == mine and "flip" not in o3 and sh["installed"]["enemies"][0]["game_name"] == "~CE0" and
              sh["enemies"][0]["clone"]["name"] == "DLL_AAAAB" and not {"runs", "own_name"} & set(sh["installed"]["enemies"][0]),
              "clones: a package no case flip fits works, and goes out by its place")
        write(os.path.join(d3, "mod.json"), json.dumps({"uuid": LEVEL, "installed_stage": "s"}))
        write(os.path.join(d3, "editor_project.json"), json.dumps({"id": "l", "custom_enemies": [{"id": "e1"}]}))
        check(list(forkids.enemy_uuids(d3).values()) == [identity.migrate_level_enemy(LEVEL, "e1")], "clones: and has a UUID")


def authors_ids(content):
    """An author's own openhod_ids.json names the records by their case flips: kept right in both directions."""
    from hodlib import ownfiles
    dst = os.path.join(content, "HoDMod_20")
    flip, u = ce.variant_name(BAT, 20, 0), "0b5e4b57-5c5e-4f0e-8d9b-0d6f4f1a2b3c"
    built(dst, 20, [enemy(0, BAT)])
    text = json.dumps({"version": 1, "enemies": [{"record": flip, "uuid": u}]})
    write(os.path.join(dst, ownfiles.IDS), text.encode())
    out = install(dst, 20, content, True)
    with open(os.path.join(dst, ownfiles.IDS), encoding="utf-8") as f:
        check(json.load(f)["enemies"][0]["record"] == out[0]["game_name"], "an author's own UUID file names the record as installed")
    check(ce.shared_files(dst)[ownfiles.IDS][1] == text.encode(), "and goes to other PCs as its author wrote it")
    shutil.rmtree(dst)
    # it leaves enemies out: the game makes their UUIDs, the same ones for both kinds of game, installed again or not
    lvl = [enemy(0, BAT), enemy(1, "DLL_FCzombi"), enemy(2, BAT), enemy(3, "zombi")]
    for what, doc in (("one listed", {"version": 1, "enemies": [{"record": flip, "uuid": u}]}), ("none listed", {"version": 1}),
                      ("a file the game refuses", {"version": 2, "enemies": [{"record": flip, "uuid": u}]})):
        got = []
        built(dst, 20, lvl)
        write(os.path.join(dst, ownfiles.IDS), json.dumps(doc).encode())
        for feature in (False, True, True, False):   # (each over the one before)
            install(dst, 20, content, feature)
            got.append((in_game(content, dst), modlist.game_hash(dst)))
        check(len(set(got[0][0].values())) == 4 and (u in got[0][0].values()) is (what == "one listed"), "%s: four UUIDs" % what)
        check(all(g[0] == got[0][0] for g in got), "%s: a reinstall changes no enemy's UUID" % what)
        check(all(g[1] == got[0][1] for g in got), "%s: nor the chapter hash" % what)
        shutil.rmtree(dst)


def older_game(content, tmp):
    dst = os.path.join(content, "HoDMod_20")
    built(dst, 20, [enemy(0, BAT)])
    install(dst, 20, content, True)
    keep = enemyproxy.runtime_of, enemyproxy.fork_has_feature
    try:
        enemyproxy.runtime_of = lambda exe: ("rexruntime.dll", "hodfork")
        for has in (False, True):
            enemyproxy.fork_has_feature = lambda exe, name, h=has: h and name == enemyproxy.FORK_RUNS_FEATURE
            p = enemyproxy.plan(os.path.join(tmp, "game", "harmonyrecomp.exe"), content)
            check(("HoDMod_20" in p["unusable"]) is not has and any("newest OpenHoD" in x for x in p["problems"]) is not has,
                  "a level with runs lines: %s" % ("runs on a game that reads them" if has else "unusable on an older one, and said"))
    finally:
        enemyproxy.runtime_of, enemyproxy.fork_has_feature = keep
    shutil.rmtree(dst)


def main():
    keep = ce.target_is_openhod, ce.copies_anywhere, ce.any_names
    ce.target_is_openhod, ce.copies_anywhere, ce.any_names = lambda: True, lambda: True, lambda: FEATURE[0]
    tmp = tempfile.mkdtemp(prefix="hod_enname_")
    try:
        content = fake_content(tmp)
        names()
        limits()
        bad_lines(content)
        many(content)
        same_as_before(content)
        authors_ids(content)
        older_game(content, tmp)
        clones(tmp)
    finally:
        ce.target_is_openhod, ce.copies_anywhere, ce.any_names = keep
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
