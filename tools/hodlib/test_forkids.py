"""hodlib/forkids.py: the shared openhod_ids.json writer (T-recomp-fork-uuid-tools). Offline, temp folders only.
  py -3 -I tools/hodlib/test_forkids.py
The fork's own rules (src/hod/ids/registry.cpp ReadPackage / ReadList) are the test vectors: forkids.fork_reads takes a
file the way the fork does, and every file the writer makes must be accepted by it in full."""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import forkids, identity  # noqa: E402

FAILS = []
LEVEL = "11111111-1111-4111-8111-111111111111"
E1 = "22222222-2222-4222-8222-222222222222"
E2 = "33333333-3333-4333-8333-333333333333"
E3 = "55555555-5555-4555-8555-555555555555"
PKG = "44444444-4444-4444-8444-444444444444"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def put(folder, rel, v):
    p = os.path.join(folder, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(v, f)


def level_folder(root, name="HoDEditor_31", uuids=(E1, E2, None)):
    """An installed editor package: the project (with its enemies' uuids) and the recipe finalize made real."""
    f = os.path.join(root, name)
    put(f, "editor_project.json", {"uuid": LEVEL, "title": "My Level", "stage": "stage31_00", "custom_enemies": [
        {"id": "a", "name": "Worm", "uuid": uuids[0]}, {"id": "b", "name": "Bat", "uuid": uuids[1]},
        {"id": "c", "name": "NoId", "uuid": uuids[2]}]})
    put(f, "data/enemy/custom_enemies.json", {"enemies": [], "installed": {"package": 31, "enemies": [
        {"id": "a", "name": "Worm", "game_name": "DLL_aa1bC", "index": 56},
        {"id": "b", "name": "Bat", "game_name": "DLL_bb2cD", "index": 57},
        {"id": "c", "name": "NoId", "game_name": "DLL_cc3dE", "index": 58}]}})
    return f


tmp = tempfile.mkdtemp(prefix="forkids_")
try:
    # -- a level's own declarations
    f = level_folder(tmp)
    d = forkids.derive(f)
    check(d["chapters"] == [{"stage_dir": "stage31_00", "uuid": LEVEL, "name": "My Level"}], "the chapter: stage and the level's uuid")
    check(d["package"] == {"uuid": LEVEL, "name": "My Level"}, "no mod.json: the level's uuid owns the package")
    check([(e["record"], e["uuid"]) for e in d["enemies"]] == [("DLL_aa1bC", E1), ("DLL_bb2cD", E2)],
          "enemies: record names with their uuids; one with no uuid is left to the fork's derived one")
    how, note = forkids.write_folder(f)
    check(how == "written" and note is None, "written")
    data = open(os.path.join(f, "openhod_ids.json"), "rb").read()
    r = forkids.fork_reads(data)
    check(r is not None and r["package"] == LEVEL and len(r["enemies"]) == 2 and len(r["chapters"]) == 1,
          "the fork's reader takes it whole")
    check(json.loads(data)["version"] == 1 and json.loads(data)["written_by"] == "HoD Tools", "version 1, our mark")
    check(not os.path.exists(os.path.join(f, "openhod_ids.json.tmp")), "no temp file left")
    check(forkids.write_folder(f)[0] == "same", "a second write changes nothing")
    mt = os.path.getmtime(os.path.join(f, "openhod_ids.json"))
    forkids.write_folder(f)
    check(os.path.getmtime(os.path.join(f, "openhod_ids.json")) == mt, "an identical file is not touched")

    # -- the level changes: ours is replaced
    put(f, "editor_project.json", {"uuid": LEVEL, "title": "Renamed", "stage": "stage31_00", "custom_enemies": [
        {"id": "a", "name": "Worm", "uuid": E3}]})
    check(forkids.write_folder(f)[0] == "written" and
          json.loads(open(os.path.join(f, "openhod_ids.json")).read())["enemies"][0]["uuid"] == E3, "our own file is replaced")

    # -- an author's file is never overwritten
    own = {"version": 1, "enemies": [{"record": "DLL_aa1bC", "uuid": E2, "name": "mine"}]}
    put(f, "openhod_ids.json", own)
    how, note = forkids.write_folder(f)
    check(how == "kept" and note and "left as it is" in note and json.load(open(os.path.join(f, "openhod_ids.json"))) == own,
          "an author's file with other content is kept, and said")
    put(f, "openhod_ids.json", dict(forkids.derive(f), written_by=None))
    # (the same content as ours but no mark: still the author's)
    check(forkids.write_folder(f)[0] == "kept", "no mark, different bytes: kept")

    # -- a mod.json package uuid and a chapter pack's stage
    g = os.path.join(tmp, "HoDMod_40")
    put(g, "mod.json", {"uuid": PKG, "title": "Pack", "installed_stage": "stage40_00", "installed_package": 40})
    put(g, "editor_project.json", {"uuid": LEVEL, "title": "Pack level", "stage": "stage09_00", "custom_enemies": []})
    d = forkids.derive(g)
    check(d["package"]["uuid"] == PKG and d["chapters"][0]["stage_dir"] == "stage40_00" and d["chapters"][0]["uuid"] == LEVEL,
          "a pack: mod.json's package uuid and installed stage")

    # -- an installed chapter pack has no project file: its enemies' uuids come from the level's uuid and their ids
    c = level_folder(tmp, "HoDMod_41")
    os.remove(os.path.join(c, "editor_project.json"))
    put(c, "mod.json", {"uuid": LEVEL, "title": "Pack", "installed_stage": "stage41_00", "installed_package": 41})
    want = [("DLL_aa1bC", identity.migrate_level_enemy(LEVEL, "a")), ("DLL_bb2cD", identity.migrate_level_enemy(LEVEL, "b")),
            ("DLL_cc3dE", identity.migrate_level_enemy(LEVEL, "c"))]
    check([(e["record"], e["uuid"]) for e in forkids.derive(c)["enemies"]] == want, "a chapter pack's enemies: the editor's uuids")
    check(forkids.sync_folders([c]) == [] and
          [(e["record"], e["uuid"]) for e in forkids.fork_reads(open(os.path.join(c, "openhod_ids.json"), "rb").read())["enemies"]] == want,
          "the start-up pass writes them and the fork's reader takes them")
    check(forkids.enemy_uuids(c) == dict(want), "the clone lines get them too")
    put(c, "mod.json", {"title": "Pack", "installed_stage": "stage41_00"})
    check(forkids.derive(c) is None, "a pack with no uuid at all declares none")

    # -- a level saved with no stage name: the package's own stage (build_package's default)
    n = os.path.join(tmp, "HoDEditor_34")
    put(n, "editor_project.json", {"uuid": LEVEL, "title": "No stage key", "custom_enemies": []})
    os.makedirs(os.path.join(n, "data", "stage"))
    open(os.path.join(n, "data", "stage", "stage34_def.dat"), "wb").close()
    check(forkids.derive(n)["chapters"] == [{"stage_dir": "stage34_00", "uuid": LEVEL, "name": "No stage key"}],
          "no stage in the project: stageNN_00 from the package's def file")
    os.remove(os.path.join(n, "data", "stage", "stage34_def.dat"))
    check("chapters" not in forkids.derive(n), "no stage anywhere: no chapter entry")

    # -- Play's copy carries the real level's uuids: it declares nothing, and a file of ours there goes
    pl = level_folder(tmp, "HoDEditor_31p")
    forkids.write_folder(pl)
    put(pl, "editor_project.json", {"id": forkids.chapterpack.EDITOR_TEST_ID, "uuid": LEVEL, "title": "Play", "stage": "stage31_99",
                                    "custom_enemies": [{"id": "a", "uuid": E1}]})
    check(forkids.derive(pl) is None and forkids.write_folder(pl)[0] == "removed"
          and not os.path.exists(os.path.join(pl, "openhod_ids.json")), "Play's copy declares nothing")

    # -- nothing to declare
    h = os.path.join(tmp, "HoDEditor_32")
    put(h, "editor_project.json", {"title": "old level", "stage": "stage32_00"})
    check(forkids.derive(h) is None and forkids.write_folder(h)[0] == "none"
          and not os.path.exists(os.path.join(h, "openhod_ids.json")), "a level with no uuid declares nothing")
    forkids.write_folder(f)   # (kept) -> remove ours only
    k = level_folder(tmp, "HoDEditor_33")
    forkids.write_folder(k)
    put(k, "editor_project.json", {"title": "x"})
    check(forkids.write_folder(k)[0] == "removed" and not os.path.exists(os.path.join(k, "openhod_ids.json")),
          "our file goes when nothing is left to declare")

    # -- the fork's refusals, as vectors
    check(forkids.fork_reads(b"[1]") is None and forkids.fork_reads(b"{") is None, "not an object / not JSON: refused")
    check(forkids.fork_reads(b'{"version": 2}') is None and forkids.fork_reads(b'{"version": true}') is None, "not version 1")
    bad = {"version": 1, "enemies": [
        {"record": "A", "uuid": E1}, {"record": "A", "uuid": E2}, {"record": "B", "uuid": E1},
        {"record": "C", "uuid": "nope"}, {"record": "D", "uuid": "00000000-0000-0000-0000-000000000000"},
        {"uuid": E3}, {"record": "E", "uuid": E3}]}
    got = forkids.fork_reads(json.dumps(bad).encode())
    check([e["record"] for e in got["enemies"]] == ["A", "E"], "repeats, bad and nil uuids, no key: skipped as the fork does")
    cl, left = forkids.clean(bad)
    check([e["record"] for e in cl["enemies"]] == ["A", "E"] and len(left) == 5, "clean() leaves out the same entries, says which")
    check(forkids.fork_reads(json.dumps(cl).encode())["enemies"] == cl["enemies"], "a cleaned file is accepted in full")

    # -- the start pass
    notes = forkids.sync_folders([os.path.join(tmp, n) for n in sorted(os.listdir(tmp)) if n != "gone"])
    check(any("HoDEditor_31" in n and "left as it is" in n for n in notes), "start pass: the author's file is told")
    check(os.path.isfile(os.path.join(g, "openhod_ids.json")), "start pass: a pack gets its file")
    m = os.path.join(tmp, "HoDGameMod_05")
    put(m, "mod.json", {"kind": "hodmod", "uuid": PKG})
    put(m, "editor_project.json", {"uuid": LEVEL, "stage": "s"})
    forkids.sync_folders([m])
    check(not os.path.exists(os.path.join(m, "openhod_ids.json")), "start pass: a game mod's package is left to its assembly")
    check(forkids.sync_folders([os.path.join(tmp, "missing"), os.path.join(tmp, "x.old")]) == [], "missing and .old folders skipped")
    check(forkids.derive(os.path.join(tmp, "missing")) is None, "a missing folder declares nothing")
    put(f, "mod.json", ["damaged"])
    check(forkids.derive(f) is not None, "a damaged mod.json is no reason to fail")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
sys.exit(1 if FAILS else 0)
