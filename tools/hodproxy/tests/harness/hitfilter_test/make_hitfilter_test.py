"""DEV ONLY, never shipped: the hit_filter game check's test mods (WASM_LOADTIME_COMPILE.md §18.1).

Two mods, each with one hit_filter function (hitfilter.c), each its own UUID; turn on ONE at a time:

  hitfilter-noshot  (5, 2) -> 0: enemy shots pass through the players; enemy contact (a body touching a player)
                    still hurts, and the player's whip / sword still hits enemies
  hitfilter-nosub   (4, 3) -> 0: sub-weapons (Simon's thrown sub-weapon: +8 0x08, vtable 821EE1E0) pass through
                    enemies; the whip (class 6: +8 0x20, vtable 821E9B78) still hits them (H2c, 2026-12-03)

Any stage with an enemy that shoots works (the census of 2026-12-03 saw enemy shots on the player in Chapter 1).
Needs a HoD proxy with hit_filter (the commit that wired it, or later): the log has "behaviour: ..." load lines for
the mod and the hub line for "hit filter (hit_filter, WASM 18)".

  .venv/Scripts/python.exe -I tools/hodproxy/tests/harness/hitfilter_test/make_hitfilter_test.py
  -> tools/hodproxy/tests/harness/hitfilter_test/out/hitfilter-{noshot,nosub}.hodmod (+ hitfilter.wasm)
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import behaviourmod, hodmod, wasmpure  # noqa: E402

OUT = os.path.join(HERE, "out")
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang.exe")
WASM_NAME = "files/behaviour/hitfilter.wasm"
# The Mod Loader refuses a behaviour mod with no builds list ("made for only"): as examples/wasm/pack_hodmod.py
BUILDS = [{"name": "harmonyrecomp-v0.6.0-2d977c2", "family": "harmonyrecomp", "tested": False},
          {"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}]
MODS = {   # export: (mod id, fixed UUID, title)
    "noshot": ("hitfilter-noshot", "9b51e2c4-7d03-4f6a-8e1b-2a4c6d8f0b13", "hit_filter test: no enemy shots (DEV ONLY)"),
    "nosub": ("hitfilter-nosub", "4e8f1a27-c6b5-4d39-a0e2-7f3b5c9d1e64", "hit_filter test: no sub-weapon hits (DEV ONLY)"),
}


def build_wasm():
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "hitfilter.wasm")
    subprocess.run([CLANG, "--target=wasm32", "-mcpu=mvp", "-O2", "-nostdlib", "-Wl,--no-entry",
                    "-Wl,-z,stack-size=4096", "-Wl,--initial-memory=131072", "-Wl,--max-memory=131072",
                    os.path.join(HERE, "hitfilter.c"), "-o", out], check=True)
    raw = open(out, "rb").read()
    for exp in MODS:
        wasmpure.pure_check(raw, exp, "hit_filter")   # (the loader's own pure profile; raises when it fails)
    return raw


def manifest(exp):
    mid, uuid, title = MODS[exp]
    return {
        "format": "hodmod", "format_version": 1, "id": mid, "uuid": uuid, "version": 1, "title": title,
        "summary": "DEV ONLY test mod for the HoD proxy's hit_filter pure kind (%s). Never ship." % exp,
        "author": "HoD Map Editor", "online": "safe", "needs": ["behaviour"], "builds": BUILDS,
        "behaviour": {
            "api": 1, "families": ["harmonyrecomp"],
            "scripts": [{"id": "hitfilter", "wasm": WASM_NAME}],
            "pure": [{"id": exp, "script": "hitfilter", "export": exp, "kind": "hit_filter"}],
        },
    }


def build_mod(exp, raw):
    m = manifest(exp)
    files = {WASM_NAME: raw}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", json.dumps(m, indent=1, ensure_ascii=False).encode("utf-8"))
        for n in sorted(files):
            z.writestr(n, files[n])
    data = buf.getvalue()
    hodmod.Patch(data)   # (the Mod Loader's manifest check)
    blk = behaviourmod.parse_block(m["behaviour"], set(files), ["harmonyrecomp"])
    behaviourmod.check_files(blk, files)
    path = os.path.join(OUT, m["id"] + ".hodmod")
    with open(path, "wb") as f:
        f.write(data)
    return path, hashlib.md5(data).hexdigest()


def main():
    raw = build_wasm()
    for exp in MODS:
        path, md5 = build_mod(exp, raw)
        print("%s  md5 %s" % (os.path.relpath(path, ROOT), md5))


if __name__ == "__main__":
    main()
