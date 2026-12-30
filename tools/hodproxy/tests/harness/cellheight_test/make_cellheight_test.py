"""DEV ONLY, never shipped: the cell_height game check's test mod and level (WASM_LOADTIME_COMPILE.md §17.1).

The mod "cellheight-test" (its own UUID) has a WASM script with two cell_height functions (cellheight.c) and three
collision shapes:

  step       solid, "height": "step"  : columns 0-7 top row 3, 8-15 top row 10 (a high left part, a low right one)
  step-mask  solid, the same body as a mask (the control: step must stand and walk exactly like it)
  toolow     solid, "height": "toolow": top row 14 everywhere, refused by the v2 rules at the start: the cell acts like
             its stock code (the game's own reading of the raw code), with one "kinds: warning:" line naming toolow

The level projects/zz_test_cellheight.json is Chapter 1 (projects/suite_ch1.json) with those shapes on the start
floor (floor row 147, shapes on row 146): step at x 28-31, step-mask at x 34-37, toolow at x 42-43. No enemies near.
It needs the mod (needs_mods) and a HoD proxy with "hodkinds 3" (6f50e98 or later).

  .venv/Scripts/python.exe -I tools/hodproxy/tests/harness/cellheight_test/make_cellheight_test.py
  -> tools/hodproxy/tests/harness/cellheight_test/out/cellheight-test.hodmod (+ cellheight.wasm), projects/zz_test_cellheight.json

Expected in game: the proxy log has "kinds: collision_shapes on (stage ...)" and one "kinds: warning:" line for toolow;
walking right from the start, the player meets step's left part as a 13-row body (top row 3: jump onto it), stands
on row 3 of the left part and row 10 of the right part, exactly as on step-mask; toolow (code 0x13 in its room) is
refused and the game reads the raw code 0x13 itself (bits 0x01 floor + 0x02 walls, and 0x10, which no stock stage
uses: expected a full solid block, a 16-px wall to jump over). The check: not a 2-row sliver at the cell's bottom.
The script also prints the start's kind file (kinds.files_text) for the level: "kinds 3", step and toolow as
"pure:<id>", step-mask as its mask.
"""
import base64
import copy
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import behaviourmod, hodmod, kinds, wasmpure  # noqa: E402

OUT = os.path.join(HERE, "out")
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang.exe")
WASM_NAME = "files/behaviour/cellheight.wasm"
MOD_UUID = "6c0a7d52-3f1e-4b8a-9d2c-c311e0a1d7f4"   # (fixed: the level names it)
MOD_ID = "cellheight-test"
F = 147   # suite_ch1's start floor row (solid)
PLACE = [("step", range(28, 32)), ("step-mask", range(34, 38)), ("toolow", range(42, 44))]
STEP_MASK = ["." * 16] * 3 + ["#" * 8 + "." * 8] * 7 + ["#" * 16] * 6   # (rows 0-2 open, 3-9 left, 10-15 all)


def build_wasm():
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "cellheight.wasm")
    subprocess.run([CLANG, "--target=wasm32", "-mcpu=mvp", "-O2", "-nostdlib", "-Wl,--no-entry",
                    "-Wl,-z,stack-size=4096", "-Wl,--initial-memory=131072", "-Wl,--max-memory=131072",
                    os.path.join(HERE, "cellheight.c"), "-o", out], check=True)
    raw = open(out, "rb").read()
    for exp in ("step", "toolow"):
        wasmpure.pure_check(raw, exp, "cell_height")   # (the loader's own pure profile; raises when it fails)
    return raw


def manifest():
    return {
        "format": "hodmod", "format_version": 1, "id": MOD_ID, "uuid": MOD_UUID, "version": 1,
        "title": "cell_height test (DEV ONLY)",
        "summary": "DEV ONLY test mod for the HoD proxy's cell_height pure kind: collision shapes whose bodies a "
                   "WebAssembly function makes at the start. Never ship.",
        "author": "HoD Map Editor", "online": "safe", "needs": ["behaviour"],
        "behaviour": {
            "api": 1, "families": ["harmonyrecomp"],
            "scripts": [{"id": "cellheight", "wasm": WASM_NAME}],
            "pure": [{"id": "step", "script": "cellheight", "export": "step", "kind": "cell_height"},
                     {"id": "toolow", "script": "cellheight", "export": "toolow", "kind": "cell_height"}],
            "collision_shapes": [
                {"id": "step", "name": "Step (cell_height)", "kind": "solid", "height": "step"},
                {"id": "step-mask", "name": "Step (mask)", "kind": "solid", "mask": STEP_MASK},
                {"id": "toolow", "name": "Too low (cell_height, refused)", "kind": "solid", "height": "toolow"},
            ],
        },
    }


def build_mod(raw):
    m = manifest()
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
    k = kinds.parse_block(m["behaviour"])
    got = {s["id"]: s for s in k["collision_shapes"]}
    assert got["step"]["pure"] == "step" and got["toolow"]["pure"] == "toolow" and got["step-mask"]["mask"], got
    path = os.path.join(OUT, MOD_ID + ".hodmod")
    with open(path, "wb") as f:
        f.write(data)
    return path, hashlib.md5(data).hexdigest()


def build_level():
    p = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    W, H = p["width"], p["height"]
    hit = np.frombuffer(base64.b64decode(p["hit"]), "<u2").reshape(H, W).copy()
    table, codes = [], {}
    for shape, xs in PLACE:
        for x in xs:
            y = F - 1
            assert (hit[y, x] & 0xFF) == 0 and (hit[F, x] & 0xFF) in (1, 3), (x, y, hex(hit[y, x]), hex(hit[F, x]))
            room = int(hit[y, x]) >> 8
            key = (room, shape)
            if key not in codes:
                used = {c for (r, _s), c in codes.items() if r == room}
                codes[key] = next(c for c in range(0x11, 0x20) if c not in used)
                table.append({"room": room, "code": codes[key], "mod": MOD_UUID, "shape": shape})
            hit[y, x] = (room << 8) | codes[key]
    p["hit"] = base64.b64encode(hit.tobytes()).decode()

    def near(e):
        ex, ey = (e["x"] >> 1) // 16, (e["y"] & 0x3FFF) // 16
        return 10 <= ex <= 60 and 135 <= ey <= 150
    for mode in ("normal", "hard"):
        pl = p[mode]
        pl["enemies"] = [e for e in pl["enemies"] if not near(e)]
        pl["spawners"] = [s for s in pl["spawners"]
                          if not (10 <= s["x1"] // 16 <= 60 and 135 <= (s["y1"] & 0x3FFF) // 16 <= 150)]
    p.update(name="zz_test_cellheight", title="cell_height test", id="cellheighttst", collision_ext=True, format=9,
             collision_shapes=sorted(table, key=lambda r: (r["room"], r["code"])), needs_mods=[MOD_UUID],
             former_names=[])
    for k in ("package", "chapter", "stage"):
        p.pop(k, None)
    path = os.path.join(ROOT, "projects", "zz_test_cellheight.json")
    json.dump(p, open(path, "w", encoding="utf-8"))
    return path, table


def main():
    raw = build_wasm()
    path, md5 = build_mod(raw)
    print("%s  md5 %s" % (os.path.relpath(path, ROOT), md5))
    lpath, table = build_level()
    print("%s  shapes %s" % (os.path.relpath(lpath, ROOT), table))
    merged = kinds.merge([(MOD_ID, MOD_UUID, manifest()["title"], kinds.parse_block(manifest()["behaviour"]))])
    st = kinds.stage_tables([{"title": "cell_height test", "stages": ["stage33_00"],
                              "table": kinds.check_stage_table(table), "needs": [MOD_ID]}], merged)
    txt = kinds.files_text(merged, st)["collision_shapes.txt"]
    assert txt.startswith("kinds 3\n") and "pure:step" in txt and "pure:toolow" in txt, txt
    print(txt)


if __name__ == "__main__":
    main()
