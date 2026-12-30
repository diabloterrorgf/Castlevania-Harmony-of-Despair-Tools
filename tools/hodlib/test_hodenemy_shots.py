"""The .hodenemy of an enemy made from scratch with projectiles brings what the enemy is and never its code (user 2026-12-22:
"Block it"): this PC builds the same enemy from it. An older file's build is left out. The XEX files are real builds in a temp
folder. No game, DLC or compiler is needed.

  .venv/Scripts/python.exe -I tools/hodlib/test_hodenemy_shots.py"""
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce, enemylib  # noqa: E402
from hodlib.scratch import ownedit, ownkind, selftest_m4, selftest_m5  # noqa: E402

FAILS = []
EID, IB, SB = "zshot", 0x86000000, 0x86100000
NAME = enemylib.clone_name(EID)
SHOT = ownkind.shot_module_name(NAME)


def check(cond, what, detail=""):
    print(("ok   " if cond else "FAIL ") + what + ("" if cond else " (%s)" % (detail,)))
    if not cond:
        FAILS.append(what)


def rezip(data, change):
    """The file with change(name, bytes) -> bytes, or None to leave the entry out."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as zi, zipfile.ZipFile(out, "w") as zo:
        for n in zi.namelist():
            b = change(n, zi.read(n))
            if b is not None:
                zo.writestr(n, b)
    return out.getvalue()


def main():
    tmp = tempfile.mkdtemp(prefix="hod_shots_")
    store, assets = os.path.join(tmp, "store"), os.path.join(tmp, "assets")
    os.makedirs(assets)
    saved = enemylib.LIB, enemylib.ASSETS, ce.module_store
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    ce.module_store = lambda root=None: store

    def fresh(data, keep_store=False):
        """Import into an empty library (and an empty store) -> its notes."""
        if not keep_store:
            shutil.rmtree(store, ignore_errors=True)
        shutil.rmtree(enemylib.LIB, ignore_errors=True)
        return enemylib.import_pack(data, replace=True)["notes"]
    try:
        own, ai = selftest_m5._shooter(assets, name=NAME, stem=EID, ib=IB, sb=SB)
        e = enemylib.save({"id": EID, "version": 0, "kind": "own", "base": "own", "name": "Spitter", "desc": "", "bestiary": True,
                           "hp": 40, "attack": 14, "defense": 0, "defense2": 0, "points": 200, "common": 0, "common_chance": 0,
                           "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11, "ai": ai, "own": own})
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        st = os.path.join(store, NAME, "own")
        info = ownkind.read_store(st)
        sh = ownkind.shot_of(info)
        selftest_m4._fake_modules(NAME, IB, info["sha256"][NAME + ".xex"], store)
        selftest_m5._fake_shot_modules(NAME, SHOT, sh["image_base"], info["sha256"][SHOT + ".xex"], store)
        want = {rel: open(os.path.join(st, rel), "rb").read() for rel in ownkind.shared_files(st, info)}
        with open(enemylib.export_pack(EID, os.path.join(tmp, "exp")), "rb") as f:
            data = f.read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = z.namelist()
            check(not any(n.startswith(("own/", "modules/")) for n in names) and not any(z.read(n)[:3] == b"XEX" for n in names),
                  "the file carries no code", names)

        notes = fresh(data)
        check(not os.path.isdir(st) and any("built on your PC" in n for n in notes), "imported: not built yet, said", notes)
        ownedit.build(enemylib.load(EID), profiles=(), assets=enemylib.ASSETS, log=lambda m: None)
        got = {rel: open(os.path.join(st, rel), "rb").read() for rel in want if os.path.isfile(os.path.join(st, rel))}
        check(got == want and NAME + ".xex" in got and SHOT + ".xex" in got, "built from the file's description: the very same enemy and projectiles",
              [k for k in want if got.get(k) != want[k]])

        old = rezip(data, lambda n, b: b)
        with io.BytesIO(old) as b:
            with zipfile.ZipFile(b, "a") as z:
                for rel, blob in want.items():
                    z.writestr("own/" + rel, blob)
            old = b.getvalue()
        notes = fresh(old)
        check(not os.path.isdir(st) and sum("code in the file was left out" in n for n in notes) == 1, "an older file with its author's build: read without it, said once", notes)
        ownedit.build(enemylib.load(EID), profiles=(), assets=enemylib.ASSETS, log=lambda m: None)
        before = open(os.path.join(st, "own.json"), "rb").read()
        fresh(old, keep_store=True)
        check(open(os.path.join(st, "own.json"), "rb").read() == before, "the build here already stays as it is")
    finally:
        enemylib.LIB, enemylib.ASSETS, ce.module_store = saved
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
