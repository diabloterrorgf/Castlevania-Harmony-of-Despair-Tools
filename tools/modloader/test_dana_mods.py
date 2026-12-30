"""Dana's five mods as HoD Tools 1.0.0 ships them (hodlib/danamods.py, tools/pack_dana_mods.py): packed as their folders say,
exactly the five with nothing compiled and no picture nobody looked at; off until turned on; an older copy a player added stands
back, says so and can be deleted, a newer one is used; the phone's words. Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_dana_mods.py"""
import hashlib
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
import pack_dana_mods  # noqa: E402
from hodlib import danamods, hodmod, modpack, shippedmods  # noqa: E402
from modloader import hodmods, phone  # noqa: E402

fails = []
IDS = {"cotm-enemies": (8, '636c84c7aa55840e'), "familiars": (7, 'a1f2568b159698bf'), "glyphs": (8, 'ff62df1d2c3df9e6'), "nathan": (25, 'e3dd0babb2ac0a7b'), "rusty": (7, '4fe2a8085d5f7117')}   # (how many uuids each has, and their digest: compared with Dana's releases, 2026-12-27)
KICKS = {'graves_down_spike.png': 'd7035a9eb5d43ba8', 'graves_diagonal_spike.png': '5f042a187b8fdb62'}
MODS = os.path.join(TOOLS, "modloader", "mods")
SRC = pack_dana_mods.SRC


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def has(why, part, w):
    check(any(part in x for x in why), "%s (%s)" % (w, "; ".join(why)[:160] or "nothing found"))


try:
    pack_dana_mods.main(["--check"])
    same = True
except SystemExit:
    same = False
check(same, "the five .hodmod files are what their folders say (else: python tools/pack_dana_mods.py)")
check(sorted(os.listdir(SRC)) == sorted([*danamods.MODS, "LICENSE"]), "tools/modloader/dana: the five and Dana's license")
check(danamods.package_problems(MODS) == [], "the mods folder is as a package may hold it")
for mid in danamods.MODS:
    m = hodmod.Patch(os.path.join(MODS, mid + hodmod.EXT)).m
    check(m["author"].startswith(shippedmods.DANA_AUTHOR) and "Dana" in m["summary"], "%s names Dana" % mid)
    ids = sorted("%s %s" % (e["path"], e["uuid"]) for e in hodmod.Patch(os.path.join(MODS, mid + hodmod.EXT)).identities())
    check((len(ids), hashlib.sha256("\n".join(ids).encode()).hexdigest()[:16]) == IDS[mid],
          "%s: its items, characters and enemies keep their uuids (saves know them by these; a new one: look, then IDS)" % mid)
    why = phone.phone_games.never(m)
    check(why is None, "the app can take the game it is made from: %s" % (why or "yes"))

tmp = tempfile.mkdtemp(prefix="hod_dana_")
try:
    # ---- what the package check refuses
    box = os.path.join(tmp, "mods")
    shutil.copytree(MODS, box)
    os.remove(os.path.join(box, "rusty.hodmod"))
    has(danamods.package_problems(box), "rusty is missing", "one of the five missing")
    manifest, files = modpack.collect(os.path.join(SRC, "nathan"))
    for name, data, part in (("files/nathan/x.png", b"\x89PNG\r\n\x1a\n", "nobody looked at"), ("files/x.dll", b"MZ", "native code"),
                             ("files/x.xwb", b"WBND", "neither a script"), ("files/x.lua", b"\xff\xfe\x00", "isn't text")):
        has(danamods.problems("nathan", modpack.make_zip(manifest, dict(files, **{name: data}))), part, "a file it may not carry: " + name)
    has(danamods.problems("rusty", modpack.make_zip(manifest, files)), "aren't Dana's", "one mod under another's name")
    old = os.path.join(TOOLS, "dana_mods", "nathan.hodmod")
    if os.path.isfile(old):
        has(danamods.problems("nathan", old), "format 2", "the old format 1 Nathan")
        shutil.copyfile(old, os.path.join(box, "zz.hodmod"))
        has(danamods.package_problems(box), "not one of the five", "another file of Dana's")

    # ---- a player's own copies
    def version(mid, v):
        m, f = modpack.collect(os.path.join(SRC, mid))
        return modpack.make_zip(dict(m, version=v), f)
    now = shippedmods.load(MODS)
    b, d, store = os.path.join(tmp, "b"), os.path.join(tmp, "d"), {}
    shutil.copytree(MODS, b)
    M = hodmods.Mods(b, d, lambda n, x: store.get(n, x), lambda n, v: store.__setitem__(n, v), lambda c: None, None, lambda c: [])
    M.restore_files = lambda cfg: []
    check(all(not m.get("enabled") for m in M.list({}) if m["id"] in danamods.MODS) and
          {m["id"] for m in M.list({})} >= set(danamods.MODS), "a new player: all five in the list, off")
    os.makedirs(os.path.join(d, "hodmods"), exist_ok=True)
    for mid, v in (("rusty", now["rusty"]["version"] - 1), ("glyphs", now["glyphs"]["version"]), ("nathan", now["nathan"]["version"] + 1)):
        with open(os.path.join(d, "hodmods", mid + ".hodmod"), "wb") as f:
            f.write(version(mid, v))
    if os.path.isfile(os.path.join(TOOLS, "dana_mods", "familiars.hodmod")):   # (a format 1 one, as players have)
        shutil.copyfile(os.path.join(TOOLS, "dana_mods", "familiars.hodmod"), os.path.join(d, "hodmods", "familiars.hodmod"))
    store["hodmods.json"] = {"rusty": {"enabled": True, "options": {}, "order": 0}}
    paths, refused, up = M.layout()
    used = {os.path.basename(p): p for p, _b in paths}
    check(not refused and len(used) == len(paths), "no mod is there twice")
    for mid, own in (("rusty", False), ("glyphs", False), ("nathan", True), ("familiars", False)):
        check(used[mid + ".hodmod"].startswith(d) == own, "%s: %s is used" % (mid, "the player's newer copy" if own else "the tools' own"))
    check(up["rusty"]["shipped"] > up["rusty"]["version"] and not up["rusty"]["used"] and up["nathan"]["used"], "the list knows of both")
    M.remove_update({}, "rusty")
    M.__dict__.pop("_patches", None)
    check(not os.path.exists(os.path.join(d, "hodmods", "rusty.hodmod")) and "rusty" not in M.layout()[2] and
          store["hodmods.json"]["rusty"]["enabled"], "the older copy deleted: the tools' own stays, and stays on")
    # ---- Nathan's dive kicks are cut from the ROM (skipped without it)
    rom = os.path.join(os.path.dirname(TOOLS), "Castlevania - Circle of the Moon (USA).zip")
    if os.path.isfile(rom):
        import io
        import zipfile
        from PIL import Image
        from hodlib import cotm_nathan
        with zipfile.ZipFile(rom) as z:
            lib = cotm_nathan.Library(z.read(next(n for n in z.namelist() if n.lower().endswith(".gba"))))
        got = {n: hashlib.sha256(Image.open(io.BytesIO(b)).convert("RGBA").tobytes()).hexdigest()[:16] for n, b in cotm_nathan.dive_kick_poses(lib).items()}
        check(got == KICKS, "Nathan's two dive kicks, cut from the ROM: the pixels as looked at (%s)" % got)
    else:
        print("skip: no Circle of the Moon ROM here: Nathan's two dive kicks")
finally:
    shutil.rmtree(tmp, ignore_errors=True)
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
