"""Build a character with a body from the player's own DS ROM, through the Mod Loader's own steps (T-charmods-ds-body):
the page's make call adds the mod and takes its files out of the ROM, a rebuild replaces it, and a character made with
the older "Character from a ROM" button still adds and takes its files. A scratch mods folder; nothing is installed and
the game is never started. Skipped without the game or the Dawn of Sorrow / Portrait of Ruin ROM (HOD_ROM_DIR).

  .venv/Scripts/python.exe -I tools/modloader/test_charbuild_rom.py
"""
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from modloader import hodmods, modloader  # noqa: E402
from charhost import charbuild, romchar, test_romchar as TR  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def done(mods, mid):
    """The mod's extraction job when it ended, and its sources' states."""
    for _ in range(600):
        j = mods.jobs.view(mid)
        if not j or j["state"] != "running":
            break
        time.sleep(0.1)
    return j, mods.resources_of(mods.patch_of(mid)).status()


def main():
    dos, por = TR._rom("ACV"), TR._rom("ACB")
    if not os.path.isfile(TR.EXE) or not dos:
        print("skip: the game or the Dawn of Sorrow ROM is not here")
        return 0
    tmp = tempfile.mkdtemp(prefix="hod-cbrom-")
    saved = {k: getattr(modloader, k) for k in ("HODMODS", "config", "game_running")}
    try:
        b, d = os.path.join(tmp, "b"), os.path.join(tmp, "d")
        os.makedirs(b)
        mods = hodmods.Mods(b, d, lambda n, x: x, lambda n, v: None, lambda c: None, None, lambda c: [])
        cfg = {"exe": TR.EXE}
        modloader.HODMODS, modloader.config, modloader.game_running = mods, lambda: {}, lambda: False
        parts = {"schema": charbuild.SCHEMA, "name": "Rom Soma", "frame": "jonathan", "body": {"rom": "soma-dos"}}
        r = charbuild.handle_post("/api/charbuild/make", {"parts": parts, "rom": dos}, cfg, modloader._charbuild_add)
        check(r.get("ok") and r["hodmod"].get("job"), "Build adds it and starts taking its files (%s)" % r.get("error"))
        j, st = done(mods, r["hodmod"]["id"])
        check(j and j["state"] == "done" and all(s["state"] == "ready" for s in st["sources"]), "its files are there (%s)" % (
            (j, [s["state"] for s in st["sources"]]),))
        r2 = charbuild.handle_post("/api/charbuild/make", {"parts": dict(r["parts"], stats={"hp": 500}), "rom": dos}, cfg,
                                   modloader._charbuild_add)
        check(r2.get("ok") and r2["hodmod"]["id"] == r["hodmod"]["id"], "built again: the same mod (%s)" % r2.get("error"))
        j, st = done(mods, r["hodmod"]["id"])
        check(all(s["state"] == "ready" for s in st["sources"]), "... with its files")
        r = charbuild.handle_post("/api/charbuild/make", {"parts": parts}, cfg, modloader._charbuild_add)
        check("Dawn of Sorrow ROM" in r.get("error", ""), "no ROM chosen: refused, nothing added")
        if por:
            data, _info = romchar.build(por, "jonathan-por", exe=TR.EXE)
            a = modloader._charbuild_add(data, "romchar-jonathan-por-jonathan.hodmod", por)
            j, st = done(mods, a["id"])
            check(a["id"] == romchar.mod_id("jonathan-por", "jonathan") and all(s["state"] == "ready" for s in st["sources"]),
                  "a character of the older button still adds and takes its files")
    finally:
        for k, v in saved.items():
            setattr(modloader, k, v)
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
