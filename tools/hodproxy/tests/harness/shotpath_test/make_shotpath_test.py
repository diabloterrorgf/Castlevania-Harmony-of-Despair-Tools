"""DEV ONLY, never shipped: the shot_path game check's test mods (runner queue 7d; WASM_LOADTIME_COMPILE.md §16).

Takes Dana's CotM enemies mod (tools/dana_mods/cotm-enemies.hodmod, a local test copy: no longer shipped) and adds a
WASM script with two shot_path functions (pathtest.c), and a "path" on the Poison Worm's small worms (pworm-small, a
declared clone of the legion_body shot module). Two variants, each a separate run, since a trapping function turns
the whole mod off at its drain:

  sine: pworm-small follows path "sine" with args [120, 24, 0.8]: forward 120 px/s, a 24 px wave every 0.8 s
  trap: pworm-small's path "trap" traps on the first call: the worms keep their own path, the log says why, the mod
        goes off at its next drain (default "native")

The same mod UUID as Dana's (levels with CotM enemies need it), version 90 + its title "(shot_path test ...)": Add it
over the installed CotM enemies; Add tools/dana_mods/cotm-enemies.hodmod back afterwards.

  .venv/Scripts/python.exe -I tools/hodproxy/tests/harness/shotpath_test/make_shotpath_test.py
  -> tools/hodproxy/tests/harness/shotpath_test/out/cotm-enemies-shotpath-{sine,trap}.hodmod (+ pathtest.wasm)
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

SRC = os.path.join(ROOT, "tools", "dana_mods", "cotm-enemies.hodmod")
OUT = os.path.join(HERE, "out")
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang.exe")
WASM_NAME = "files/behaviour/cotm/pathtest.wasm"
SHOT = "pworm-small"
VARIANTS = {
    "sine": {"pure": "sine", "path": {"pure": "sine", "args": [120, 24, 0.8]}},
    "trap": {"pure": "trap", "path": {"pure": "trap"}},
}


def build_wasm():
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "pathtest.wasm")
    subprocess.run([CLANG, "--target=wasm32", "-mcpu=mvp", "-O2", "-nostdlib", "-Wl,--no-entry",
                    "-Wl,-z,stack-size=4096", "-Wl,--initial-memory=131072", "-Wl,--max-memory=131072",
                    os.path.join(HERE, "pathtest.c"), "-o", out], check=True)
    raw = open(out, "rb").read()
    for exp in ("sine", "trap"):
        wasmpure.pure_check(raw, exp, "shot_path")   # (the loader's own pure profile; raises when it fails)
    return raw


def variant(name, raw):
    v = VARIANTS[name]
    with zipfile.ZipFile(SRC) as z:
        files = {n: z.read(n) for n in z.namelist()}
    m = json.loads(files["hodmod.json"])
    b = m["behaviour"]
    m["version"] = 90
    m["title"] = "CotM enemies (shot_path test: %s; DEV ONLY)" % name
    m["summary"] = ("DEV ONLY test copy of Dana's CotM enemies for the HoD proxy's shot_path check (%s): the Poison "
                    "Worm's small worms follow a WASM path. Never ship; Add the original back after the test." % name)
    b["scripts"].append({"id": "pathtest", "wasm": WASM_NAME})
    b["pure"] = [{"id": v["pure"], "script": "pathtest", "export": v["pure"], "kind": "shot_path", "default": "native"}]
    for s in b["shots"]:
        if s["id"] == SHOT:
            s["path"] = v["path"]
    files[WASM_NAME] = raw
    files["hodmod.json"] = json.dumps(m, indent=1, ensure_ascii=False).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", files.pop("hodmod.json"))
        for n in sorted(files):
            z.writestr(n, files[n])
    data = buf.getvalue()
    hodmod.Patch(data)   # (the Mod Loader's manifest check)
    blk = behaviourmod.parse_block(m["behaviour"], set(files), ["harmonyrecomp"])
    behaviourmod.check_files(blk, {n: files[n] for n in files})
    lines = behaviourmod._enemy_lines(blk["enemies"], fields=True)
    want = "option %s path %s" % (SHOT, v["pure"])
    assert any(want in ln for ln in lines) or any(ln.endswith("path %s" % v["pure"]) for ln in lines), lines
    path = os.path.join(OUT, "cotm-enemies-shotpath-%s.hodmod" % name)
    with open(path, "wb") as f:
        f.write(data)
    return path, hashlib.md5(data).hexdigest()


def main():
    raw = build_wasm()
    for name in VARIANTS:
        path, md5 = variant(name, raw)
        print("%s  md5 %s" % (os.path.relpath(path, ROOT), md5))


if __name__ == "__main__":
    main()
