"""The Yoko dive kick mod (tools/modloader/mods/yoko-dive-kick.hodmod, make_hodmods.py yoko_dive_kick) outside the
game: an opd-append recipe may now make an official DLC's sprite (dlc:NN/data/opd/...), a carried file there is still
refused; then, when the dev game (recomps/gamefiles; read only) and its Yoko DLC are here, the built mod
checked against it: the sprite comes out as the mod's sha256 says with the three kick frames (boxes) and two
animations. Version 3 (T-recomp-fork-yoko-dive-kick) is a behaviour script: can_kick add 1 for character 8 and the
"motions" yoko 45 / 46 -> the recipe's two new animations (40 / 41 on the game's own file) in behaviour.txt, no code
write, and the builder's checks of her stock module words still hold. Nothing is installed and the game is never
started.
  .venv/Scripts/python.exe -I tools/hodlib/test_yoko_kick_mod.py"""
import hashlib
import os
import shutil
import struct
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod, gamepaths, hodmod, opd, xexclone  # noqa: E402
from hodlib import gamefiles  # noqa: E402
sys.path.insert(0, os.path.join(TOOLS, "modloader"))
import hodmods  # noqa: E402
import make_hodmods  # noqa: E402

FAILS = []
GAME = gamefiles.GAME
EXE = os.path.join(GAME, "harmonyrecomp.exe")
BUILT = os.path.join(TOOLS, "modloader", "mods", "yoko-dive-kick.hodmod")
TARGET = "dlc:14/data/opd/player/yoko/p_yoko.opd"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except hodmod.PatchError as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (no error)")


def manifest(overlay):
    return {"format": "hodmod", "format_version": 1, "id": "kick-test", "version": 1, "title": "t", "summary": "t",
            "author": "t", "online": "safe", "needs": ["file-overlay", "sprite-edit"], "touches": [],
            "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}],
            "overlays": [overlay], "uuid": "2d43171f-69b5-4474-abc6-61bbc1a28d85"}


def rules():
    recipe = {"kind": "opd-append", "frames": [{"copy": 1, "boxes": [[0, 0, 1, 1]]}],
              "anims": [{"like": 0, "keys": [["new:0", 4]]}]}
    ov = {"id": "frames", "build": recipe, "target": TARGET, "expect_sha256": "0" * 64, "sha256": "1" * 64}
    p = hodmod.Patch(hodmod.build_patch(manifest(ov)))
    check(p.m["overlays"][0]["target"] == TARGET, "an opd-append on an official DLC's sprite reads")
    raises(lambda: hodmod.build_patch(manifest(dict(ov, build=None, file="files/p_yoko.opd")),
                                      {"files/p_yoko.opd": b"x"}),
           "a carried file on an official DLC's sprite is still refused", "never a carried file")
    raises(lambda: hodmod.build_patch(manifest(dict(ov, target="dlc:14/data/player/player_yoko.def"))),
           "an opd-append still makes only .opd files", ".opd")


def built():
    if not os.path.isfile(BUILT):
        check(False, "the built yoko-dive-kick.hodmod is here")
        return
    p = hodmod.Patch(BUILT)
    m = p.m
    check(m["id"] == "yoko-dive-kick" and m["version"] == 4 and m["overlays"][0]["target"] == TARGET and
          not m["groups"] and set(m["needs"]) == {"behaviour", "file-overlay", "sprite-edit"},
          "the built mod (v4): one sprite recipe in package 14, no code writes, behaviour")
    bh = m["behaviour"]
    check([(x["base"], x["action"]) for x in bh["motions"]] == [("yoko", 45), ("yoko", 46)] and
          [s["id"] for s in bh["scripts"]] == ["dive-kick"], "behaviour: the dive-kick script, motions yoko 45 / 46")
    with zipfile.ZipFile(BUILT) as z:
        lua = z.read(make_hodmods.YOKO_KICK_SCRIPT).decode()
    check("local YOKO = 8" in lua and 'stat = "can_kick", add = 1' in lua, "the script: can_kick add 1 for character 8")
    check(hodmod.fork_row(p).startswith("T-recomp-fork-yoko-dive-kick, done"),
          "an older (memory-write) copy on OpenHoD is told version 3 runs there")
    gd = hodmod.exe_game_data(EXE) if os.path.isfile(EXE) else None
    content = os.path.join(GAME, "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
    if not gd or not os.path.isdir(content):
        print("skip  the dev game (recomps/gamefiles) is not here")
        return
    stack = hodmod.Stack(gd, None, content)
    stock = stack.get(TARGET)
    if stock is None:
        print("skip  the Yoko DLC (package 14) is not installed in the dev game")
        return
    res = hodmod.check(p, EXE, gd, None, None, None, stack)
    check(res["status"] in ("compatible", "potential") and res["plan"],
          "yoko-dive-kick.hodmod on the dev game: %s (%s)" % (res["status"], res["reason"]))
    if not res["plan"]:
        return
    new = res["plan"]["files"].get(TARGET)
    check(new is not None and hashlib.sha256(new).hexdigest() == m["overlays"][0]["sha256"] and
          hashlib.sha256(stock).hexdigest() == m["overlays"][0]["expect_sha256"],
          "her sprite starts from the game's own and comes out as the mod's sha256 says")
    fr, an = opd.records(new, "frame"), opd.records(new, "anim")
    check(len(fr) == 163 and len(an) == 42, "160 + 3 frames, 40 + 2 animations")
    from hodlib.sprites import Opd
    tmp = os.path.join(os.environ.get("TEMP", HERE), "p_yoko_kick_check.opd")
    open(tmp, "wb").write(new)
    o = Opd(tmp)
    os.remove(tmp)
    boxes = [[-8, -42, 18, 22], [-2, -16, 24, 20]]
    check(all([list(b) for b in o.frames[i].hitboxes] == boxes for i in (160, 161, 162)) and
          [len(o.frames[i].parts) for i in (160, 161, 162)] == [len(o.frames[i].parts) for i in (100, 101, 102)],
          "frames 160-162: copies of her lunge 100-102 with a body box and a leg attack box")
    check(o.anims[40].keys == [(160, 12)] and {k[0] for k in o.anims[41].keys} == {161, 162},
          "animation 40 holds the straight kick's frame, 41 alternates the diagonal's two")
    img = xexclone.unpack_bytes(stack.get("dlc:14/data/player/dllYoko.dll"), "dllYoko.dll")
    w = lambda rva: struct.unpack_from(">I", img, rva)[0]   # noqa: E731
    check((w(make_hodmods.YOKO_ACT45_RVA), w(make_hodmods.YOKO_ACT45_RVA + 8)) ==
          (make_hodmods.YOKO_ACT45, make_hodmods.YOKO_ACT46) and w(make_hodmods.YOKO_VT150_RVA) == make_hodmods.YOKO_RET0,
          "her module: actions 45 / 46 still hold 22 / 21 and vt+0x258 her shared return 0 (the motions replace them)")
    got = res["plan"]["behaviour"]["motions"]
    check(got == [("yoko", 45, 40), ("yoko", 46, 41)], "a start: motion lines yoko 45 -> 40, 46 -> 41 (%s)" % (got,))
    (mid, block, mfiles, dbg), = hodmods.Mods.behaviour_mods([{"id": p.id, "title": m["title"], "patch": p,
                                                              "chosen": p.option_values({}), "check": res}])
    root = tempfile.mkdtemp()
    try:
        behaviourmod.write_mods(root, [(mid, block, mfiles, dbg)])
        txt = open(os.path.join(root, "behaviour", mid, "behaviour.txt")).read()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    check("motion yoko 45 40\n" in txt and "motion yoko 46 41\n" in txt, "behaviour.txt: %r" % txt)


rules()
built()
print("%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
