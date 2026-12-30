"""A wasm script's source map reaches the engine's folder (behaviourmod.write_mods; Behaviour API follow-up B: the
engine's WASM tracebacks name file:line from <id>.wasm.map).
  python -I tools/hodlib/test_wasm_srcmap.py"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import behaviourmod as bt  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAIL.append(what)


def run(files, scripts):
    block = bt.parse_block({"api": 1, "scripts": scripts, "families": ["harmonyrecomp"]}, set(files), ("harmonyrecomp",))
    tmp = tempfile.mkdtemp(prefix="srcmap_")
    try:
        bt.write_mods(tmp, [("m", block, files, False)])
        d = os.path.join(tmp, "behaviour", "m")
        return {n: open(os.path.join(d, n), "rb").read() for n in os.listdir(d)}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    W = bt.WASM_HEAD
    MAP = b'{"version":3,"sources":["main.c"],"mappings":"AAAA"}'
    beam = [{"id": "beam", "wasm": "files/behaviour/beam.wasm"}]
    got = run({"files/behaviour/beam.wasm": W, "files/behaviour/beam.wasm.map": MAP}, beam)
    check(got.get("beam.wasm.map") == MAP and got.get("beam.wasm") == W, "the map beside the script is carried")
    got = run({"files/behaviour/x/beam2.wasm": W, "files/behaviour/beam.wasm.map": MAP},
              [{"id": "beam", "wasm": "files/behaviour/x/beam2.wasm"}])
    check(got.get("beam.wasm.map") == MAP, "files/behaviour/<id>.wasm.map is carried too")
    got = run({"files/behaviour/beam.wasm": W}, beam)
    check("beam.wasm.map" not in got, "no map: none written")
    got = run({"files/behaviour/beam.wasm": W, "files/behaviour/beam.wasm.map": b" " * (bt.SRCMAP_MAX + 1)}, beam)
    check("beam.wasm.map" not in got, "a map over 1 MB is left out")
    got = run({"files/behaviour/rod.lua": b"local x = 1\n", "files/behaviour/rod.lua.map": MAP},
              [{"id": "rod", "lua": "files/behaviour/rod.lua"}])
    check(sorted(got) == ["behaviour.txt", "rod.lua"], "a Lua script carries no map: %r" % sorted(got))
    print("%d failed" % len(FAIL))
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
