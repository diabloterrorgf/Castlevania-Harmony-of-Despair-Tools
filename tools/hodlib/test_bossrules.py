"""Boss rules outside the game (hodlib/bossrules.py, MULTI_BOSS.md §5): placements' flags become rows, rows are cleaned
as the loader cleans them, the kind file's text, installed packages are read for their rows, a level's build carries
them and needs Enhanced Level Editor Features, its chapter carries them, the level check's rules, the pause map's
extra boss rooms, and the HoD proxy's parser takes the loader's text (its source's row format). Nothing is installed.
  .venv/Scripts/python.exe -I tools/hodlib/test_bossrules.py"""
import json
import os
import re
import shutil
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import bossrules, toolcaps, build_package, chapterpack, hodmod, version  # noqa: E402
from hodlib import kinds as kinds_mod  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


R = {"x": 8256, "y": 768, "name": "DLL_Ryukotsu"}
D = {"x": 833, "y": 1624, "name": "DLL_FuDokugan"}

# ---------------------------------------------------------------- rows from placements
p = {"normal": {"enemies": [dict(R, boss_tag=True), dict(D, boss_tag=True, boss_need=True), {"x": 1, "y": 2, "name": "zomb"}],
                "gimmicks": []},
     "hard": {"enemies": [dict(D, boss_need=True), dict(R, boss_need=True)], "gimmicks": []}}
rows = bossrules.project_rows(p)
ok("flags become rows: the same in both layers is for both, the others carry their layer",
   rows == [dict(R, kind="tag", layer="normal"), dict(D, kind="tag", layer="normal"), dict(D, kind="need"),
            dict(R, kind="need", layer="hard")], rows)
ok("Hard with no placements plays Normal's: rows for both",
   bossrules.project_rows({"normal": {"enemies": [dict(D, boss_need=True)]}}) == [dict(D, kind="need")])
ok("an enemy made from scratch matches by position",
   bossrules.project_rows({"normal": {"enemies": [{"x": 5, "y": 6, "name": "@my_boss", "boss_need": True}]}}) ==
   [{"kind": "need", "x": 5, "y": 6, "name": "*"}])
ok("no flags: no rows", bossrules.project_rows({"normal": {"enemies": [R]}}) == [] and bossrules.project_rows(None) == [])
ok("only true counts", bossrules.project_rows({"normal": {"enemies": [dict(R, boss_tag=1, boss_need="yes")]}}) == [])
bad = [{"kind": "tag", "x": -1, "y": 0, "name": "a"}, {"kind": "x", "x": 1, "y": 1, "name": "a"},
       {"kind": "need", "x": 1, "y": 1, "name": "has space"}, {"kind": "need", "x": 1, "y": 0x80000, "name": "a"},
       {"kind": "need", "x": True, "y": 1, "name": "a"}, {"kind": "need", "x": 1, "y": 1, "name": "x" * 17}, {"kind": "need", "x": 1, "y": 1, "name": "a", "layer": "easy"},
       "junk"]
ok("bad rows are left out", bossrules.clean_rows(bad) == [] and bossrules.clean_rows("junk") == [])
many = [{"kind": "need", "x": i, "y": 0, "name": "a"} for i in range(300)]
gone = {}
ok("300 rows are kept; the game's file takes 256 and the rest is counted", len(bossrules.clean_rows(many)) == 300 and
   bossrules.text({"a": many, "b": many[:5]}, dropped=gone).count("\nneed ") == 256 and gone == {"a": 44, "b": 5}, gone)

FREE, gone = dict(toolcaps.FORK, **toolcaps.TABLES), {}
wide = [{"kind": "gate", "x": 1, "y": 1, "name": "a", "gate": g} for g in (255, 256, 65535)]
ok("level-tables: every row, groups to 65535", bossrules.text({"a": many, "b": many, "c": wide}, dropped=gone, caps=FREE).count("\n") == 604
   and not gone, gone)
ok("an older game: a group past 255 is left out and counted", bossrules.text({"c": wide}, dropped=gone).count("\ngate ") == 1 and gone == {"c": 2}, gone)
ok("a group past 65535 is no group", len(bossrules.clean_rows(wide + [dict(wide[0], gate=65536)])) == 3)

# ---------------------------------------------------------------- the kind file
t = bossrules.text({"stage31_99": rows, "stage05_00": [dict(D, kind="need")]})
ok("the kind file's text", t == "kinds 1\nneed stage05_00 833 1624 DLL_FuDokugan\ntag:n stage31_99 8256 768 DLL_Ryukotsu\n"
   "tag:n stage31_99 833 1624 DLL_FuDokugan\nneed stage31_99 833 1624 DLL_FuDokugan\nneed:h stage31_99 8256 768 DLL_Ryukotsu\n", t)
ok("no rows: no file", bossrules.text({}) == "" and bossrules.text({"s": []}) == "")
src = open(os.path.join(TOOLS, "hodproxy", "bossrules.h"), encoding="utf-8").read()
ok("the proxy reads the same row format", '"%7s %39s %u %u %23s %n"' in src and '":h"' in src and 'strcmp(r.name, "*")' in src and '"kinds 1"' in src and
   "boss_rules.txt" in src and bossrules.FILE == "boss_rules.txt")
fsrc = open(os.path.join(TOOLS, "hodproxy", "features.h"), encoding="utf-8").read()
ok("its hub rows are named boss-rules", fsrc.count('{"boss-rules", ') == 7 and bossrules.HUB_ID == "boss-rules" and
   hodmod.FEATURES.get("boss-rules") == hodmod.HUB_VAR and "boss-rules" in hodmod.ENGINE_FEATURES)


# enemy-switch groups (ENEMY_GATES.md): a placement's "gates" become gate rows, the file starts "kinds 2", a switch's
# word 1 names its group, a level with them needs the mod, the proxy parses the same gate row and has the mark
gp = {"normal": {"enemies": [{"name": "zombie", "x": 400, "y": 300, "gates": [3, 3, 7]},
                             {"name": "@my.enemy", "x": 500, "y": 300, "gates": [0, 65536, "x"]}],
                 "gimmicks": [{"name": "enemySwitch", "x": 10, "y": 10, "params": "0000000145470003"},
                              {"name": "+bossDoor", "x": 10, "y": 10, "params": "0000000000000001"}]}}
gr = bossrules.project_rows(gp)
ok("gate rows from placements (bad ids left out, one row per group)",
   gr == [{"kind": "gate", "x": 400, "y": 300, "name": "zombie", "gate": 3},
          {"kind": "gate", "x": 400, "y": 300, "name": "zombie", "gate": 7}], gr)
gt = bossrules.text({"stage31_99": gr})
ok("a file with gate rows starts kinds 2", gt == "kinds 2\ngate stage31_99 400 300 zombie 3\ngate stage31_99 400 300 zombie 7\n", gt)
ok("a file without them stays kinds 1", bossrules.text({"s": [{"kind": "need", "x": 1, "y": 2, "name": "a"}]}).startswith("kinds 1\n"))
ok("a switch's group from word 1", bossrules.switch_group(gp["normal"]["gimmicks"][0]) == 3 and
   bossrules.switch_group({"params": "00000001"}) == 0 and bossrules.switch_group({"params": "0000000145480003"}) == 0)
ok("a level with groups uses them", bossrules.uses_gates(gp) and not bossrules.uses_gates({"normal": {"enemies": [{"name": "a"}]}}))
ok("hard-only gate rows carry their layer",
   bossrules.project_rows({"normal": {"enemies": []}, "hard": {"enemies": [{"name": "a", "x": 2, "y": 4, "gates": [1]}]}}) ==
   [{"kind": "gate", "x": 2, "y": 4, "name": "a", "gate": 1, "layer": "hard"}])
ok("the proxy parses gate rows and logs the gates mark", '"%7s %39s %u %u %23s %u %n"' in src and '"kinds 2"' in src and
   'kGatesMark[] = "hodgates 1"' in src and bossrules.GATES_MARK == b"hodgates 1" and "kGateMagic = 0x4547" in src and
   bossrules.GATE_MAGIC == 0x45470000)

# Stage bosses (ANY_ENEMY_BOSS.md §5): "boss": true -> one boss row (its tag / need flags give no other rows), "kinds 3",
# the downgrade for an older proxy, the gated and music checks, and the proxy parses the kind and has the mark
bp = {"bgm": "BGM_1_1", "bgm_boss": "BGM_1_B1",
      "normal": {"enemies": [{"name": "ya_skl", "x": 600, "y": 200, "boss": True, "boss_tag": True},
                             {"name": "zombi", "x": 700, "y": 200, "boss_need": True}],
                 "gimmicks": [{"name": "treasureBox", "params": "0000000400000000"}]}}
br_ = bossrules.project_rows(bp)
ok("a Stage boss placement is one boss row", br_ == [{"kind": "boss", "x": 600, "y": 200, "name": "ya_skl"},
                                                     {"kind": "need", "x": 700, "y": 200, "name": "zombi"}], br_)
bt = bossrules.text({"stage31_99": br_})
ok("a file with a boss row starts kinds 3", bt == "kinds 3\nboss stage31_99 600 200 ya_skl\nneed stage31_99 700 200 zombi\n", bt)
bt_old = bossrules.text({"stage31_99": br_ + [{"kind": "gate", "x": 1, "y": 2, "name": "a", "gate": 4}]}, boss=False)
ok("an older proxy gets tag + need for it (kinds 2 with a gate row)",
   bt_old == "kinds 2\ntag stage31_99 600 200 ya_skl\nneed stage31_99 600 200 ya_skl\nneed stage31_99 700 200 zombi\n"
             "gate stage31_99 1 2 a 4\n", bt_old)
ok("boss rows survive cleaning (a chapter's manifest)", bossrules.clean_rows(br_) == br_ and
   bossrules.clean_rows([{"kind": "bos", "x": 1, "y": 1, "name": "a"}]) == [])
ok("a hard-only Stage boss carries its layer",
   bossrules.project_rows({"normal": {"enemies": []}, "hard": {"enemies": [{"name": "a", "x": 2, "y": 4, "boss": True}]}}) ==
   [{"kind": "boss", "x": 2, "y": 4, "name": "a", "layer": "hard"}])

# a Stage boss's camera intro off (MULTI_BOSS.md §5): "boss_intro": false -> "intro": False on his row -> "bossnopan" for a
# build with INTRO_FEATURE, the plain boss row for any other; nothing changes for a level without it
qp = {"normal": {"enemies": [{"name": "ya_skl", "x": 600, "y": 200, "boss": True, "boss_intro": False},
                             {"name": "zombi", "x": 700, "y": 200, "boss": True},
                             {"name": "bat", "x": 800, "y": 200, "boss_need": True, "boss_intro": False}]}}
qr = bossrules.project_rows(qp)
QUIET = {"kind": "boss", "x": 600, "y": 200, "name": "ya_skl", "intro": False}
ok("camera intro off: only on a Stage boss's row", qr == [QUIET, {"kind": "boss", "x": 700, "y": 200, "name": "zombi"},
                                                          {"kind": "need", "x": 800, "y": 200, "name": "bat"}], qr)
qt = bossrules.text({"stage31_99": qr}, intro=True)
ok("... bossnopan for a build that can do it", qt == "kinds 3\nbossnopan stage31_99 600 200 ya_skl\nboss stage31_99 700 200 zombi\n"
                                                     "need stage31_99 800 200 bat\n", qt)
ok("... any other game gets the plain boss row", bossrules.text({"stage31_99": qr}) == qt.replace("bossnopan", "boss"))
ok("... an older proxy the tag and need rows", bossrules.text({"s": [QUIET]}, boss=False, intro=True) ==
   "kinds 1\ntag s 600 200 ya_skl\nneed s 600 200 ya_skl\n")
ok("a file with only such rows starts kinds 3", bossrules.text({"s": [QUIET]}, intro=True) == "kinds 3\nbossnopan s 600 200 ya_skl\n")
ok("a level with every camera intro on: the same file on both", bossrules.text({"s": br_}, intro=True) == bossrules.text({"s": br_}))
ok("only false counts, and only on a boss row", bossrules.clean_rows([dict(QUIET, intro=v) for v in (0, None, "no", True)]) ==
   [{k: v for k, v in QUIET.items() if k != "intro"}] and "intro" not in bossrules.clean_rows([dict(QUIET, kind="need")])[0])
ok("rows with it survive cleaning; of two for one placement the visit stays", bossrules.clean_rows(qr) == qr and all(
   "intro" not in bossrules.clean_rows(v)[0] and len(bossrules.clean_rows(v)) == 1
   for v in ([QUIET, dict(br_[0])], [dict(br_[0]), QUIET])))
qh = bossrules.project_rows({"normal": qp["normal"], "hard": {"enemies": [dict(qp["normal"]["enemies"][0], boss_intro=True)]}})
ok("off on Normal only: a row for each difficulty", qh[0] == dict(QUIET, layer="normal") and
   {"kind": "boss", "x": 600, "y": 200, "name": "ya_skl", "layer": "hard"} in qh and
   "\nbossnopan:n s 600 200 ya_skl\n" in bossrules.text({"s": qh}, intro=True) and
   "\nboss:h s 600 200 ya_skl\n" in bossrules.text({"s": qh}, intro=True), qh)
ok("any number of them", bossrules.text({"s": [dict(QUIET, x=i) for i in range(5000)]}, intro=True,
                                         caps=dict(toolcaps.FORK, **toolcaps.TABLES)).count("\nbossnopan ") == 5000)
ok("intro_off counts them", bossrules.intro_off({"a": qr, "b": [QUIET]}) == 2 and bossrules.intro_off({"a": br_}) == 0)
ok("a co-op-only Stage boss is refused", bossrules.gated_needs({"normal": {"enemies": [{"name": "a", "x": 2, "y": 0x4004,
                                                                                         "boss": True}]}}))
ok("no level check lines for a Stage boss with its music and a chest", bossrules.problems(bp) == [], bossrules.problems(bp))
pm = bossrules.problems(dict(bp, bgm_boss=""))
ok("a Stage boss with no boss music of its own is warned", len(pm) == 1 and "boss music" in pm[0], pm)
pc = bossrules.problems({"normal": {"enemies": [{"name": "a", "x": 2, "y": 4, "boss": True}]}, "bgm_boss": "X"})
ok("a Stage boss with no chest is warned", any("boss chest" in m for m in pc), pc)
ok("the proxy parses boss rows, kinds 3, and logs the boss mark",
   '"kinds 3"' in src and '!strcmp(k, "boss")' in src and 'kBossMark[] = "hodboss 1"' in src and
   bossrules.BOSS_MARK == b"hodboss 1" and kinds_mod.BOSS_MARK == bossrules.BOSS_MARK)
ok("the proxy hooks the HP setter for the boss byte, only with boss rows",
   "kFnHpSetter = 0x82240538" in src and "kHpSetterRet = 0x8224C74C" in src and
   '0x82240538, 0x1EB0, 0x3A6B90832B66D35Cull, 50, &bossrules::hp_setter' in
   open(os.path.join(TOOLS, "hodproxy", "features.h"), encoding="utf-8").read() and "&bossrules::boot_boss" in
   open(os.path.join(TOOLS, "hodproxy", "features.h"), encoding="utf-8").read())
ok("Survival keeps the rows off in the proxy", "kModeOff = 0xFB8" in src and src.count("survival(b)") >= 4)


# the proxy's spawn_y (bossrules.h) in Python: the stage placer's y (low 14 bits, bit 0x2000 the sign)
def spawn_y(y):
    v = y & 0x3FFF
    if y & 0x2000:
        v |= 0xC000
    return v - 0x10000 if v & 0x8000 else v


ok("the placer's y: the gate bits are not the position", spawn_y(0x4000 | 768) == 768 and spawn_y(0x8000 | 20) == 20 and
   spawn_y(0x3FF0) == -16)

# ---------------------------------------------------------------- the level check's rules
ok("a gated flagged placement and no boss chest: two lines",
   len(bossrules.problems({"normal": {"enemies": [dict(D, y=0x4000 | 5, boss_need=True)], "gimmicks": []}})) == 2)
chest = {"x": 0, "y": 0, "name": "treasureBox", "params": "0000000400000000"}
ok("with a boss chest and no gate: none", bossrules.problems({"normal": {"enemies": [dict(D, boss_need=True)], "gimmicks": [chest]}}) == [])
ok("tags only: no chest needed", bossrules.problems({"normal": {"enemies": [dict(D, boss_tag=True)], "gimmicks": []}}) == [])
G = lambda y, **f: {"normal": {"enemies": [dict(D, y=y, **f)], "gimmicks": [chest]}}
ok("must be beaten, co-op only or solo only: an error each",
   len(bossrules.gated_needs(G(0x4000 | 5, boss_need=True))) == 1 and len(bossrules.gated_needs(G(0x8000 | 5, boss_need=True))) == 1
   and "only in co-op" in bossrules.gated_needs(G(0x4000 | 5, boss_need=True))[0])
ok("both gate bits (always) or a tag only: no error",
   bossrules.gated_needs(G(0xC000 | 5, boss_need=True)) == [] and bossrules.gated_needs(G(0x4000 | 5, boss_tag=True)) == []
   and bossrules.problems(G(0x4000 | 5, boss_tag=True)) == [])

# ---------------------------------------------------------------- installed packages
tmp = tempfile.mkdtemp()
try:
    def pkg(folder, stage, n, meta_name, meta):
        d = os.path.join(tmp, folder, "data", "stage")
        os.makedirs(d)
        sd = StageDef(stage, stage.replace("stage", "map"), 1, 0, 0, 0, 0, 0, "BGM_1_1", "")
        open(os.path.join(d, "stage%02d_def.dat" % n), "wb").write(sd.serialize())
        json.dump(meta, open(os.path.join(tmp, folder, meta_name), "w"))
    pkg("HoDMod_05", "stage05_00", 5, "mod.json", {"boss_rules": [dict(D, kind="need")]})
    pkg("HoDMod_06", "stage06_00", 6, "mod.json", {"boss_rules": "junk"})
    pkg("HoDEditor_31", "stage31_99", 31, "editor_project.json", p)
    pkg("HoDMod_08.abc.old", "stage08_00", 8, "mod.json", {"boss_rules": [dict(D, kind="need")]})
    os.makedirs(os.path.join(tmp, "HoDMod_09"))
    open(os.path.join(tmp, "HoDMod_09", "mod.json"), "w").write("{broken")
    got = bossrules.rows_from_content(tmp)
    ok("installed packages' rows by stage", got == {"stage05_00": [dict(D, kind="need")], "stage31_99": rows}, got)
    ok("no folder: none", bossrules.rows_from_content(os.path.join(tmp, "nope")) == {} and bossrules.rows_from_content(None) == {})
finally:
    shutil.rmtree(tmp, ignore_errors=True)
mls = open(os.path.join(TOOLS, "modloader", "modloader.py"), encoding="utf-8").read()
ok("Start writes the kind file and names the hub row",
   "bossrules.text(boss_rows, boss=" in mls and "boss_rows[s] = rows" in mls and 'plan["feats"][bossrules.HUB_ID]' in mls)

# ---------------------------------------------------------------- the pause map's extra boss rooms
ok("extra boss rooms: editor room numbers (room-id reuse allows past 255), each once", build_package.more_boss_rooms("3, 5,5 x 300 0") == [3, 5, 300] and
   build_package.more_boss_rooms([2, "4", None]) == [2, 4] and build_package.more_boss_rooms(None) == [])
hit = np.zeros(20 * 10, np.uint16)
hit[:100] = 1 << 8
hit[100:] = 2 << 8
img, marker, boxes, _ = build_package.minimap_image(hit, 20, 10, 1, [2])
im = np.asarray(img)
cx = lambda r: ((boxes[r][0] + boxes[r][2]) // 2, (boxes[r][1] + boxes[r][3]) // 2)
ok("both rooms red, the marker on the boss room", tuple(im[cx(1)[1], cx(1)[0]]) == (170, 50, 40) and
   tuple(im[cx(2)[1], cx(2)[0]]) == (170, 50, 40) and
   abs(marker[0] - cx(1)[0]) <= 1 and abs(marker[1] - cx(1)[1]) <= 1, (marker, boxes))

# ---------------------------------------------------------------- a level's build and its chapter
scratch = tempfile.mkdtemp(prefix="bossrules_")
try:
    lvl = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    lvl.update(package=31, chapter=31, stage="stage31_99", name="zz_bossrules_test", id="zzbossrules")
    en = lvl["normal"]["enemies"]
    assert en, "suite_ch1 has enemies"
    lvl["normal"]["enemies"] = [dict(en[0], boss_tag=True, boss_need=True)] + en[1:]
    lay = {"layer": "normal"} if lvl.get("hard") else {}
    want = [dict({"kind": "tag", "x": en[0]["x"], "y": en[0]["y"], "name": en[0]["name"]}, **lay),
            dict({"kind": "need", "x": en[0]["x"], "y": en[0]["y"], "name": en[0]["name"]}, **lay)]
    r = build_package.build(lvl, install=False, out_dir=os.path.join(scratch, "a"))
    ok("a level with flags: the package needs Enhanced Level Editor Features and carries the rows",
       "collision-shapes" in r.get("needs_hodmods") and r.get("boss_rules") == want, (r.get("needs_hodmods"), r.get("boss_rules")))
    lvl0 = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    lvl0.update(package=31, chapter=31, stage="stage31_99", name="zz_bossrules_test", id="zzbossrules")
    r0 = build_package.build(lvl0, install=False, out_dir=os.path.join(scratch, "b"))
    ok("none: no rows", r0.get("boss_rules") == [])
    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzbossrules", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "boss_rules": r["boss_rules"],
           "made_with": version.made_with(version.EDITOR, level_format=8)}
    pk = os.path.join(scratch, "t" + chapterpack.EXT)
    chapterpack.export_package(r["path"], hdr, pk, man)
    info = chapterpack.read_manifest(pk)
    ok("its .hodchapter carries the rows and needs the mod", info["boss_rules"] == want and
       "collision-shapes" in info["needs_hodmods"], (info["boss_rules"], info["needs_hodmods"]))
    lq = json.loads(json.dumps(lvl))
    lq["normal"]["enemies"][0] = dict(en[0], boss=True, boss_intro=False)
    rq = build_package.build(lq, install=False, out_dir=os.path.join(scratch, "q"))
    quiet = [dict({"kind": "boss", "x": en[0]["x"], "y": en[0]["y"], "name": en[0]["name"]}, **lay, intro=False)]
    chapterpack.export_package(rq["path"], hdr, pk, dict(man, boss_rules=rq["boss_rules"]))
    ok("camera intro off goes into the build and its .hodchapter", rq.get("boss_rules") == quiet and
       chapterpack.read_manifest(pk)["boss_rules"] == quiet, rq.get("boss_rules"))
    built = json.load(open(os.path.join(rq["path"], "editor_project.json"), encoding="utf-8"))
    ok("... and stays on the placement in the built level (Play's copy)", built["normal"]["enemies"][0].get("boss_intro") is False and
       bossrules.project_rows(built) == quiet, built["normal"]["enemies"][0])
    chapterpack.export_package(r["path"], hdr, pk, dict(man, boss_rules="junk"))
    info = chapterpack.read_manifest(pk)
    ok("junk rows are none", info["boss_rules"] == [], info["boss_rules"])
finally:
    shutil.rmtree(scratch, ignore_errors=True)

# ---------------------------------------------------------------- the boss-byte list (tools/hodproxy/bossbyte.h)
from hodlib import bossbyte, customenemies  # noqa: E402
ok("bossbyte: ALLOW is the header's list (bossbyte.py --check)", bossbyte.check() == "", bossbyte.check())
_hl = bossbyte.header_list()
ok("bossbyte: Dullahan and the 9 exe boss classes, Dullahan first",
   list(_hl)[0] == "dula00" and set(_hl) == {"dula00", "fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00",
                                              "x1dr01", "DRA3"}, list(_hl))
_hsrc = open(bossbyte.HEADER, encoding="utf-8").read()
ok("bossbyte: every line inside the markers is an entry (none skipped by the parse)",
   len(re.findall(r'^\s*\{"', _hsrc.split(bossbyte.BEGIN)[1].split(bossbyte.END)[0], re.M)) == len(_hl))
for _bad in ('{"zombi", 0x821E55F0},\n', '{"zombi", 0x821E55F0},   // maybe\n', '{"a", 0x1},   // tested: x\n'):
    try:
        bossbyte.parse("%s\n%s%s\n" % (bossbyte.BEGIN, _bad, bossbyte.END))
        ok("bossbyte: a line without its evidence or a full vtable is refused: %r" % _bad, False)
    except bossbyte.ListError:
        ok("bossbyte: a line without its evidence or a full vtable is refused: %r" % _bad.strip(), True)
_cpp = open(os.path.join(TOOLS, "hodproxy", "hodproxy.cpp"), encoding="utf-8").read()
_cls = {m.group(1): int(m.group(2), 16) for m in re.finditer(r'\{"(\w+)", 0x[0-9A-F]+, 0x([0-9A-F]+), 0x[0-9A-F]+, 0x[0-9A-F]+\}', _cpp)}
_br = open(os.path.join(TOOLS, "hodproxy", "bossrules.h"), encoding="utf-8").read()
_bvt = {int(x, 16) for x in re.findall(r"0x([0-9A-F]{8})", re.search(r"kBossClassVt\[\] = \{([^}]*)\}", _br).group(1))}
ok("bossbyte: each vtable is its class's in hodproxy.cpp's class table, or one of bossrules.h's kBossClassVt",
   all(_cls.get(n) == v or (n not in _cls and v in _bvt) for n, v in _hl.items()), {n: hex(v) for n, v in _hl.items()})
ok("bossbyte: every exe boss class (kBossClassVt) is on the list", _bvt <= set(_hl.values()))
ok("bossbyte: the proxy's P2 reads the list (bossrules.h includes bossbyte.h, no vt+20 rule left)",
   '#include "bossbyte.h"' in _br and "bossbyte::kAllow" in _br and "== kBaseUpdate" not in _br)
ok("bossbyte: the tools' names are base-game classes (BASE_GAME) but x1dr01 and DRA3 (Dracula's forms)",
   all(n in customenemies.BASE_GAME for n in _hl if n not in ("x1dr01", "DRA3")))
ok("bossbyte: allowed()", bossbyte.allowed("dula00") and bossbyte.allowed("death") and not bossbyte.allowed("zombi")
   and not bossbyte.allowed("ya_skl") and not bossbyte.allowed("honeb"))
_ed = open(os.path.join(TOOLS, "editor", "server.py"), encoding="utf-8").read()
_em = open(os.path.join(TOOLS, "editor", "enemymaker.py"), encoding="utf-8").read()
ok("bossbyte: the editor and the Enemy Maker get the list from hodlib/bossbyte.py",
   "bossbyte.NAMES" in _ed and "bossbyte.allowed" in _em)

# ---------------------------------------------------------------- the proxy's Stage boss rows (C++ harness, P1-P3)
CLANG =os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
if os.path.exists(CLANG):
    import subprocess
    bd = tempfile.mkdtemp()
    try:
        exe = os.path.join(bd, "t.exe")
        cmd = 'call "%s" >nul && "%s" -O1 -std=c++20 -D_CRT_SECURE_NO_WARNINGS -I"%s" "%s" -o "%s"' % (
            os.path.join(TOOLS, "vsenv.cmd"), CLANG, os.path.join(TOOLS, "hodproxy"),
            os.path.join(TOOLS, "hodproxy", "test_bossrules.cpp"), exe)
        bat = os.path.join(bd, "build.cmd")
        with open(bat, "w") as f:
            f.write("@echo off\n" + cmd + "\n")
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        ok("the proxy harness builds", r.returncode == 0, (r.stdout + r.stderr)[-1500:])
        if r.returncode == 0:
            r = subprocess.run([exe], cwd=bd, capture_output=True, text=True, timeout=60)
            for ln in r.stdout.splitlines():
                if ln.startswith(("ok  ", "FAIL")):
                    ok("proxy: " + ln[5:], ln.startswith("ok"))
            ok("the proxy harness ran to the end", r.returncode == 0 and "passed" in r.stdout, r.stdout[-800:])
    finally:
        shutil.rmtree(bd, ignore_errors=True)
else:
    print("(no portable clang: the proxy harness is skipped)")

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
