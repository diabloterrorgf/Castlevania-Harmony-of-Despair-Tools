"""Named objects and blocks of a level's script (levelscript.py; OpenHoD "stage-orders", "stage-blocks"): the names of the level's
placements as lines at the script's end, those lines as `object` lines of behaviour.txt on a build that reads them, and which
levels are drawn from tiles for their script.
  py -3 -I tools/hodlib/test_levelobjects.py"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import levelscript as L   # noqa: E402

FAILS = []


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else "  %r" % (detail,)))
    if not ok:
        FAILS.append(what)


def gim(name, x, y, script_name=None):
    return dict({"name": name, "x": x, "y": y, "params": ""}, **({} if script_name is None else {"script_name": script_name}))


def build_check():
    """A small level whose script changes blocks and works a door, built as Export builds it: tile maps, the same picture, the names in its script."""
    import base64
    import json
    import numpy as np
    from hodlib import build_package, dds, tilemap, toolcaps
    from hodlib.arc import read_arc
    src = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "projects", "suite_ch1.json")
    if not os.path.exists(src):
        print("skip the build check (no projects/suite_ch1.json)")
        return
    with open(src, encoding="utf-8") as f:
        p = json.load(f)
    p.update(package=31, chapter=31, stage="stage31_96", name="zz_objects_test", id="zzobjects")
    door = next(g for g in p["normal"]["gimmicks"] if L.gimmick_name(g) == "shutterV")
    door["script_name"] = "gate"
    root = tempfile.mkdtemp(prefix="levelobjects_")
    keep = tilemap.openhod_target, toolcaps.has_feature
    feats = {L.OBJECTS_FEATURE, L.BLOCKS_FEATURE}
    try:
        tilemap.openhod_target = lambda: True
        toolcaps.has_feature = lambda name, exe=None: name in feats
        def build(where, **more):
            r = build_package.build(dict(p, **more), install=False, out_dir=os.path.join(root, where))
            return r, os.path.join(r["path"], "data", "arc")
        plain, arc0 = build("a")
        r, arc = build("b", level_script="hod.clear_blocks(0, 0, 32, 32)\nhod.switch('gate', true)\n")
        check(not tilemap.in_package(["data/arc/" + f for f in os.listdir(arc0)]), "a small level without such a script: pictures as before", os.listdir(arc0))
        for layer in ("bg", "fg"):
            with open(os.path.join(arc, "stage31_96_%s.tmap" % layer), "rb") as f:
                w, h, tiles, cells = tilemap.read_tmap(f.read())
            with open(os.path.join(arc0, "stage31_96_%s.arc" % layer), "rb") as f:
                pic = np.array(dds.decode(read_arc(f.read())[0][1]))[:h * 16, :w * 16]
            tiles = np.concatenate([np.zeros((1, 16, 16, 4), np.uint8), np.asarray(tiles, np.uint8).reshape(-1, 16, 16, 4)])
            mine = tiles[np.asarray(cells).reshape(h, w)].transpose(0, 2, 1, 3, 4).reshape(h * 16, w * 16, 4)
            seen = pic[..., 3] > 0
            check((w, h) == (int(p["width"]), int(p["height"])) and (mine[..., 3] == pic[..., 3]).all() and (mine[seen] == pic[seen]).all(), "with it: the %s layer as tiles, the same picture" % layer)
        check("--@object %d %d shutterV gate\n" % (door["x"], door["y"]) in r["level_script"] and not [n for n in r["warnings"] if "script" in n], "its script names the door", r["level_script"][-80:])
        feats.clear()
        r, arc = build("c", level_script="hod.clear_blocks(0, 0, 32, 32)\nhod.switch('gate', true)\n")
        check(not tilemap.in_package(["data/arc/" + f for f in os.listdir(arc)]) and len([n for n in r["warnings"] if "level script" in n]) == 2, "an older OpenHoD: pictures, and both things said", r["warnings"])
    finally:
        tilemap.openhod_target, toolcaps.has_feature = keep
        shutil.rmtree(root, ignore_errors=True)


def main():
    p = {"level_script": "hod.switch('Kellertür', true)", "normal": {"gimmicks": [
        gim("++shutterV", 1200, -40, "  Kellertür "), gim("switch", 0x18000, 5, "lever\n1"), gim("switch", 1, 2), gim("candle", 3, 4, " "),
        dict(gim("+ceilingGuilloti", 5, 6, "trap"), mid="6e650000000000000000"), dict(gim("+++++ceilingEgypt"[:16], 7, 8, "trap"), mid="7400000000000000")]},
        "hard": {"gimmicks": [gim("shutterV", 1200, -40, "Kellertür"), gim("bossDoor", 9, 9, "x" * 60)]}}
    rows = L.project_objects(p)
    check(rows == [(1200, 0xFFD8, "shutterV", "Kellertür"), (0x18000, 5, "switch", "lever 1"), (5, 6, "ceilingGuillotine", "trap"), (7, 8, "ceilingEgypt", "trap"), (9, 9, "bossDoor", "x" * 40)],
          "the named placements of every layer, each once", rows)
    text = L.package_script(p)
    check(text.startswith("hod.switch('Kellertür', true)\n--@object 1200 65496 shutterV Kellertür\n") and text.count("\n") == 6, "their lines at the script's end", text)
    check(L.objects(text.encode("utf-8")) == rows, "and read back", L.objects(text.encode("utf-8")))
    check(L.package_script(dict(p, level_script=" ")) == "" and L.package_script({"level_script": "x()"}) == "x()", "no script: no lines; no names: the script as it is")
    check(L.objects(b"--@object 1 2 switch\n--@object a b switch n\n  --@object 7 8 light  a b \r\n--@object 999999 1 light far\n") == [(7, 8, "light", "a b")], "bad lines are none")
    check([L.changes_blocks({"level_script": s}) for s in ("hod.copy_blocks(1,2,3,4,5,6)", "hod.clear_blocks(0,0,1,1)", "local r = hod.restore_blocks", "hod.solid_box(1)", "")] ==
          [True, True, True, False, False], "which scripts change blocks")
    root = tempfile.mkdtemp(prefix="levelobjects_")
    try:
        lv = [{"id": "level-a", "uuid": "00000000-0000-4000-8000-0000000000aa", "chapter": 40, "title": "T", "lua": text.encode("utf-8")}]
        path = os.path.join(root, "behaviour", "level-a", "behaviour.txt")
        for named in (True, False):
            log = []
            value, left = L.write(root, lv, "", log.append, named=named)
            with open(path, "rb") as f:
                got = f.read().decode("utf-8")
            check(value == "level-a" and not left and ("object 1200 65496 shutterV Kellertür\nobject 98304 5 switch lever 1\n" in got) == named, "behaviour.txt, a build %s" % ("with object lines" if named else "without"), got)
            check(bool(log) != named, "and a word about it only on a build without", log)
        log = []
        L.write(root, [dict(lv[0], lua=b"--@object 1 2 switch a\nhod.log('info', 1)\n")], "", log.append)
        check(not log, "names that the script doesn't use: no word", log)
        for survival in (True, False):
            log = []
            L.write(root, [dict(lv[0], lua=b"hod.on('tick', function() hod.end_survival() end)\n")], "", log.append, survival=survival)
            check(bool(log) != survival and (survival or "hod.end_survival" in log[0]), "a script that ends the Survival round, a build %s" % ("with it" if survival else "without: said"), log)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    build_check()
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
