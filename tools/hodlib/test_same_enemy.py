"""One enemy in two levels ("same_as" on a level's custom enemy, T-tools-shared-enemy-uuid; identity.same_as): the author's choice
goes from the level file into the package, the shared chapter and openhod_ids.json, so OpenHoD counts the two together. Levels
without it stay as they were.

  .venv/Scripts/python.exe -I tools/hodlib/test_same_enemy.py

No game or DLC is needed: a fake DLC package is made in a temp folder.
"""
import json
import os
import shutil
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce, enemygrab, enemyproxy, forkids, identity, sharepack, version  # noqa: E402
from hodlib.test_enemy_any_name import BAT, FEATURE, built, fake_content, install  # noqa: E402
from hodlib.test_enemy_records_past_10 import FAILS, check, enemy, raises, write  # noqa: E402
from modloader import modloader as ml  # noqa: E402

A, B = "6b3f1c1e-6b1f-4c4e-9a43-1d2f3a4b5c6d", "7c401d2f-7c20-4d5f-8b54-2e304b5c6d7e"
BAT_A = identity.migrate_level_enemy(A, "e0")
LINK = {"uuid": BAT_A, "name": "Enemy 0"}


def said(dst):
    """{record: uuid} of the openhod_ids.json a start writes, as the game reads it."""
    forkids.sync_folders([dst])
    with open(os.path.join(dst, "openhod_ids.json"), "rb") as f:
        return {e["record"]: e["uuid"] for e in forkids.fork_reads(f.read())["enemies"]}


def identity_rules():
    c = {"id": "e1", "same_as": dict(LINK, uuid=BAT_A.upper())}
    check(identity.same_as(c) == BAT_A and identity.same_as({"same_as": BAT_A}) == BAT_A, "same_as: the reference, or the uuid alone")
    check(all(identity.same_as(x) is None for x in ({}, None, {"same_as": None}, {"same_as": {}}, {"same_as": {"uuid": 5}}, {"same_as": "x"},
                                                   {"same_as": []})), "nothing or damaged: none")
    check(identity.level_enemy_uuid(B, c) == BAT_A and identity.level_enemy_uuid(B, {"id": "e1"}) == identity.migrate_level_enemy(B, "e1"),
          "level_enemy_uuid: the other one's, else the level's own as ever")


def levels():
    plain, linked = {"uuid": B, "custom_enemies": [enemy(0, BAT)]}, {"uuid": B, "custom_enemies": [enemy(0, BAT, same_as=LINK)]}
    check(sharepack._level_format(plain) < 18 == sharepack._level_format(linked) <= version.LEVEL_FORMAT, "level format 18 with one, the old number without")
    check(sharepack.pack_version_of(plain) < 16 == sharepack.pack_version_of(linked) <= version.SHARE_PACK_VERSION, "share pack 16 with one")
    got = sharepack.level_identity(json.loads(json.dumps(linked)), B)["custom_enemies"][0]
    check(got["uuid"] == BAT_A and got["same_as"] == LINK, "a shared level that is imported keeps it")
    got = sharepack.level_identity({"uuid": B, "custom_enemies": [enemy(0, BAT, same_as={"uuid": "x"})]}, B)["custom_enemies"][0]
    check("same_as" not in got and got["uuid"] == identity.migrate_level_enemy(B, "e0"), "a damaged one goes: an enemy of its own")
    check(ce.check_project(plain)[0][0].get("same_as") is None and "same_as" not in ce.check_project(plain)[0][0], "checked: no key without one")
    check(ce.check_project(linked)[0][0]["same_as"] == LINK, "checked: kept")
    two = [enemy(0, BAT, same_as=LINK), enemy(1, BAT, same_as=LINK)]
    raises(lambda: ce.check_project({"uuid": B, "custom_enemies": two}), ce.CustomEnemyError, "two of one level can't be one enemy", "one enemy to the game")
    raises(lambda: ce.check_project({"custom_enemies": two}), ce.CustomEnemyError, "also in a chapter's recipe", "one enemy to the game")
    raises(lambda: ce.check_project({"uuid": A, "custom_enemies": [enemy(0, BAT), enemy(1, BAT, same_as=LINK)]}), ce.CustomEnemyError,
           "nor one the same as its neighbour", "one enemy to the game")
    raises(lambda: ce.check_project({"uuid": B, "custom_enemies": [enemy(0, BAT, same_as={"uuid": "x"})]}), ce.CustomEnemyError, "damaged: said", "choose it again")
    script = {"uuid": B, "custom_enemies": [enemy(0, BAT, same_as=LINK), enemy(1, BAT)], "level_script": "--@spawn %s\n" % BAT_A}
    check(ce.script_spawned_ids(script) == {"e0"}, "a level script names it by the shared uuid")


def installed(content):
    """Level A (20) and level B (21), each with a bat and one more, B's bat the same as A's."""
    a, b = os.path.join(content, "HoDMod_20"), os.path.join(content, "HoDMod_21")
    built(a, 20, [enemy(0, BAT, can_grab="yes"), enemy(1, BAT)], uuid=A, with_ids=False)
    built(b, 21, [enemy(0, "DLL_FCzombi"), enemy(1, BAT, same_as=LINK, can_grab="no")], uuid=B, with_ids=False)
    for project in (True, False):   # (the editor's own install; a chapter's, which has no project file)
        for dst, pkg in ((a, 20), (b, 21)):
            if not project:
                os.remove(os.path.join(dst, "editor_project.json"))
            out = install(dst, pkg, content, True)
            names = [o["game_name"] for o in out]
            got = said(dst)
            what = "%s, package %d" % ("the editor's install" if project else "a chapter's", pkg)
            first = got[names[0]]
            if pkg == 20:
                check(first != got[names[1]] and "same_as" not in out[1], what + ": the other bat has its own")
                if not project:   # (with a project that says no uuid the record's name decides, as ever)
                    check(first == BAT_A and got[names[1]] == identity.migrate_level_enemy(A, "e1"), what + ": as ever")
            else:
                check(got[names[1]] == BAT_A and out[1]["same_as"] == BAT_A, what + ": its bat is level A's")
                check(got[names[0]] != BAT_A and "same_as" not in out[0], what + ": its zombie is its own")
    check(ce.shared_files(b) and json.loads(ce.shared_files(b)[ce.RECIPE][1])["enemies"][1]["same_as"] == LINK, "the chapter others get says it too")
    pk = [{"kind": "mod", "package": n, "folder": d, "mod": {"uuid": u, "installed_chapter": n}, "stages": []} for n, d, u in ((20, a, A), (21, b, B))]
    nums = ml.installed_numbers(pk[::-1])["enemy_record"]   # (whatever their order)
    check(len(nums) == 3 and nums[BAT_A] == json.load(open(os.path.join(a, *ce.RECIPE.split("/"))))["installed"]["enemies"][0]["index"],
          "the numbers a stock save is read with: the lowest record")
    odd = os.path.join(content, "odd")   # (a package that says no stage: its enemies are the ones no list had)
    for rel, v in (("mod.json", {"uuid": B}), (ce.RECIPE, {"enemies": [], "installed": {"package": 24, "enemies": [
            {"id": "e1", "game_name": "DLL_x", "script": True, "same_as": BAT_A}, {"id": "e2", "game_name": "DLL_y", "script": True}]}})):
        write(os.path.join(odd, *rel.split("/")), json.dumps(v))
    check(forkids.enemy_uuids(odd) == {"DLL_x": BAT_A, "DLL_y": identity.migrate_level_enemy(B, "e2")}, "a package that says no stage, too")
    shutil.rmtree(odd)
    rows = enemygrab.type_rows(a) + enemygrab.type_rows(b)
    check(rows == [(BAT_A, "yes"), (BAT_A, "no")] and enemygrab.text(rows, {}).splitlines() == ["kinds 1", "type %s yes" % BAT_A], "one line for its grab switch")


def base_copies(content):
    """Copies of a base-game enemy: a second "uuid" line for one uuid would be refused by the game, with a line in its log."""
    for pkg, u, kw in ((22, A, {}), (23, B, {"same_as": LINK})):
        dst = os.path.join(content, "HoDMod_%d" % pkg)
        built(dst, pkg, [enemy(0, "zombi", **kw)], uuid=u, project=False)
        install(dst, pkg, content, True)
    text = enemyproxy.base_clone_settings(content, True, True, True, True)[0] or ""
    got = [ln.split(" ") for ln in text.splitlines()]
    clones, lines = [w[1] for w in got if w[0] == "clone"], [w for w in got if w[0] == "uuid"]
    check([w[2] for w in lines].count(BAT_A) == 1, "one uuid line for the enemy two levels share")
    check(not clones or all(w[1] in clones for w in lines), "each after its clone line")


def main():
    tmp = tempfile.mkdtemp(prefix="same_enemy_")
    keep = ce.target_is_openhod, ce.copies_anywhere, ce.any_names
    ce.target_is_openhod, ce.copies_anywhere, ce.any_names = lambda: True, lambda: True, lambda: FEATURE[0]
    try:
        identity_rules()
        levels()
        content = fake_content(tmp)
        installed(content)
        base_copies(content)
    finally:
        ce.target_is_openhod, ce.copies_anywhere, ce.any_names = keep
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
