#!/usr/bin/env python3
"""Packs this folder into example-mod-enemies.hodmod: a mod you add in the Mod Loader whose enemy the Level Editor
lists and levels can place (docs/HODMOD_REFERENCE_FOR_AI.md 9.0a).

  .venv/Scripts/python.exe -I examples/mod_enemies/make_example.py [-o OUT.hodmod] [--check]

The .hodmod holds hodmod.json and every file under files/ (the manifest names each one). The zip is made the same way
every time (fixed time stamp, sorted entries). The manifest is format 2 (no slot, package or index numbers; its
"enemies" block); the Mist Bat's UUID is levelrefs.enemy_uuid(<mod uuid>,
"DLL_ExBat"), the one levels placed with the format 1 example know it by. Before writing, the manifest is checked as the
Mod Loader checks a mod you add: hodlib.hodmod.parse_manifest (the format 2 reader, then the enemy kit and script block
it gives, the files it names), the enemy kit is made of module-clone recipes only, its shots (none here) pass their
checks, and no file is native code. The enemy has no address slot (OpenHoD only, "needs_features": ["enemy-by-module"]).
--check: check only, write nothing. Exits 1 with the reason when anything fails.
"""
import argparse
import io
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from hodlib import aotcache, cotmkit, hodmod   # noqa: E402

STAMP = (2026, 12, 8, 0, 0, 0)   # (fixed zip time stamp: the same folder packs to the same bytes)
OUT = os.path.join(HERE, "example-mod-enemies.hodmod")


def collect(folder=HERE):
    """(manifest, {zip path: bytes}) of the folder: hodmod.json and every file under files/."""
    with open(os.path.join(folder, "hodmod.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    files = {}
    top = os.path.join(folder, "files")
    for d, _, names in os.walk(top):
        for n in names:
            p = os.path.join(d, n)
            rel = "files/" + os.path.relpath(p, top).replace(os.sep, "/")
            with open(p, "rb") as fh:
                files[rel] = fh.read()
    return manifest, files


def problems(manifest, files):
    """The reason the Mod Loader would refuse this mod as one you add, or None."""
    try:
        p = hodmod.parse_manifest(manifest, set(files))
    except hodmod.PatchError as e:
        return str(e)
    if not p.get("enemy_kit"):
        return "no enemy_kit block: the Level Editor would list no enemy of this mod"
    if any(r["kind"] != "module-clone" for r in p["enemy_kit"]["recipes"]):
        return "a mod you add makes its enemy kit with module-clone recipes only"
    bad = [n for n in files if n.lower().endswith(aotcache.NATIVE_EXTS)]
    if bad:
        return "native code is never carried: %s" % ", ".join(bad)
    try:
        hodmod.Patch(make_zip(manifest, files))   # (the Mod Loader's own read of the file: zip, Lua and file checks)
    except hodmod.PatchError as e:
        return str(e)
    return cotmkit.added_shots_problem(p)


def make_zip(manifest, files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("hodmod.json", json.dumps(manifest, indent=1, ensure_ascii=False).encode("utf-8"))] + \
                sorted(files.items()):
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--check", action="store_true", help="check only, write nothing")
    a = ap.parse_args()
    manifest, files = collect()
    why = problems(manifest, files)
    if why:
        print("refused: %s" % why)
        return 1
    if a.check:
        print("ok: %s (%d files)" % (manifest["id"], len(files)))
        return 0
    data = make_zip(manifest, files)
    with open(a.out, "wb") as f:
        f.write(data)
    print("wrote %s (%d bytes)" % (a.out, len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
