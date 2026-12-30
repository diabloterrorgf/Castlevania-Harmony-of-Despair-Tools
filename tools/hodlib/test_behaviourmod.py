"""Offline test of behaviour.txt writing (hodlib/behaviourmod.py): row lines, the proxy's limits, row clashes;
the block's enemies, shots, assets and characters; rows derived from a mod's items and tables; .wasm files checked.

  .venv/Scripts/python.exe -I tools/hodlib/test_behaviourmod.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import behaviourmod as bt  # noqa: E402
from hodlib import gamefiles  # noqa: E402

ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
    except bt.BehaviourError:
        return True
    return False


def main():
    rows = bt.parse_rows([{"kind": 5, "index": 300}, {"kind": 1, "index": 0, "default": "native"},
                          {"kind": 11, "index": 65535, "default": "refuse"}])
    check(rows == [(5, 300, False), (1, 0, True), (11, 65535, False)], "parse_rows: %r" % rows)
    check(bt.parse_rows(None) == [] and bt.parse_rows([]) == [], "no rows")
    for bad in ("x", [1], [{"kind": 0, "index": 1}], [{"kind": 12, "index": 1}], [{"kind": 1, "index": -1}],
                [{"kind": 1, "index": 65536}], [{"kind": True, "index": 1}], [{"kind": 1.0, "index": 1}],
                [{"kind": 1, "index": "2"}], [{"kind": 1}], [{"kind": 1, "index": 1, "default": "skip"}],
                [{"kind": 1, "index": 1, "extra": 1}], [{"kind": 1, "index": 1}, {"kind": 1, "index": 1, "default": "native"}],
                [{"kind": 1, "index": 70000}]):
        check(refused(bt.parse_rows, bad), "parse_rows refuses %r" % (bad,))
    check(len(bt.parse_rows([{"kind": 1, "index": i} for i in range(500)])) == 500, "500 rows")

    t = bt.manifest_text(1, [("rod", "lua"), ("beam", "wasm")], ["spells"], rows, debug=True)
    check(t == "api 1\nlua rod\nwasm beam\ndata spells\ndebug 1\nrow 5 300\nrow 1 0 native\nrow 11 65535\n", repr(t))
    check(bt.manifest_text(1, [("a", "lua")]) == "api 1\nlua a\n", "minimal: no debug line when off")
    check(t.isascii(), "ASCII")
    # run-time spawn kinds (OpenHoD "spawn-enemy": the block's "spawn" -> spawn lines)
    u = "01234567-89ab-4def-8123-456789ABCDEF"
    check(bt.parse_spawn(None) == [] and bt.parse_spawn(["zombi", "DLL_FCzombi", "zombi.011", u]) ==
          ["zombi", "DLL_FCzombi", "zombi.011", u], "parse_spawn: names and a UUID")
    for bad in ("zombi", [""], ["x" * 16], ["a b"], [1], ["zombi", "zombi"],
                ["01234567-89ab-4def-8123-456789abcdeg"]):
        check(refused(bt.parse_spawn, bad), "parse_spawn refuses %r" % (str(bad)[:60],))
    check(bt.manifest_text(1, [("a", "lua")], spawns=["zombi", u]) == "api 1\nlua a\nspawn zombi\nspawn %s\n" % u,
          "manifest_text: spawn lines")
    check(refused(bt.manifest_text, 1, [("a", "lua")], spawns=["a b"]), "manifest_text refuses a bad spawn kind")
    for args, kw in (((0, [("a", "lua")]), {}), ((1, []), {}), ((1, [("A", "lua")]), {}), ((1, [("a", "js")]), {}),
                     ((1, [("a", "lua"), ("a", "wasm")]), {}), ((1, [("a", "lua")], ["a", "a"]), {}),
                     ((1, [("a", "lua")], ["bad.name"]), {}), ((1, [("s%d" % i, "js") for i in range(17)]), {}),
                     ((1, [("a", "lua")], (), [(1, 1, False), (1, 1, True)]), {}),
                     ((1, [("a", "lua")], (), [(0, 1, False)]), {}), ((1, [("a", "lua")], (), [(1, 70000, False)]), {})):
        check(refused(bt.manifest_text, *args, **kw), "manifest_text refuses %r" % (str(args)[:70],))
    # (the largest manifest the limits allow still fits the proxy's 4096 bytes)
    big = bt.manifest_text(99999, [("s%02d-" % i + "x" * 36, "wasm") for i in range(16)],
                           ["d%02d-" % i + "y" * 36 for i in range(32)],
                           [(11, 65535 - i, True) for i in range(64)], debug=True)
    check(len(big) <= bt.MANIFEST_MAX, "largest manifest: %d bytes" % len(big))
    # (each line as bh_loader.h reads it: "row" then kind, index, optional "native")
    for ln in t.splitlines():
        if ln.startswith("row "):
            parts = ln.split(" ")
            check(len(parts) in (3, 4) and 1 <= int(parts[1]) <= 11 and 0 <= int(parts[2]) <= 65535 and
                  (len(parts) == 3 or parts[3] == "native"), "row line shape: %r" % ln)

    c = bt.row_clashes([("a", [(5, 1, False), (5, 2, False)]), ("b", [(5, 3, False)]), ("c", [(5, 2, True)]),
                        ("d", [(5, 2, False)]), ("e", [(6, 2, False)])])
    check(set(c) == {"c", "d"} and "spell 2" in c["c"] and "added by a" in c["d"], "row_clashes: %r" % c)
    check(bt.row_clashes([("x", [(7, 9, False)]), ("y", [(7, 9, False)])]) == {"y": "its skill row kind 7 9 is also added by x"},
          "kind without a name")
    check(bt.row_clashes([("a", [(1, 1, False)]), ("b", [(1, 1, False), (1, 2, False)]), ("c", [(1, 2, False)])]) ==
          {"b": "its skill row weapon 1 is also added by a"}, "a refused mod claims nothing")
    blocks()
    compile_key()
    pure_key()
    shot_path_key()
    enemies()
    by_module()
    fields()
    shots()
    assets_characters()
    derived()
    wasm_files()
    built_files()
    hodmod_side()
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


LUA = b"hod.log('info', 'hi')\n"
WASM = bt.WASM_HEAD   # (an empty module: valid)
FILES = {"files/behaviour/rod.lua": LUA, "files/behaviour/beam.wasm": WASM,
         "files/behaviour/spells.json": b'\xef\xbb\xbf{"a": [1, 2, {"b": null}]}'}
BLOCK = {"api": 1, "scripts": [{"id": "rod", "lua": "files/behaviour/rod.lua"},
                               {"id": "beam", "wasm": "files/behaviour/beam.wasm"}],
         "data": {"spells": "files/behaviour/spells.json"}, "rows": [{"kind": 5, "index": 300}], "families": ["harmonyrecomp"]}
FAMS = ("dojutsu", "harmonyrecomp")


def compile_key():
    """A wasm script's "compile": "auto" | "never" (WASM_LOADTIME_COMPILE.md §13): never -> a nocompile line."""
    sc = [{"id": "rod", "lua": "files/behaviour/rod.lua"},
          {"id": "beam", "wasm": "files/behaviour/beam.wasm", "compile": "never"}]
    b = bt.parse_block(dict(BLOCK, scripts=sc), set(FILES), FAMS)
    check([s["compile"] for s in b["scripts"]] == ["auto", "never"], "compile: never kept, auto the default")
    t = bt.manifest_text(1, bt.script_lines(b))
    check(t == "api 1\nlua rod\nwasm beam\nnocompile beam\n", "compile never: a nocompile line after the scripts: %r" % t)
    b2 = bt.parse_block(dict(BLOCK, scripts=[sc[0], dict(sc[1], compile="auto")]), set(FILES), FAMS)
    check("nocompile" not in bt.manifest_text(1, bt.script_lines(b2)), "compile auto: no nocompile line")
    t3 = bt.manifest_text(1, [("a", "wasm", "never"), ("b", "lua"), ("c", "wasm", "never")])
    check(t3 == "api 1\nwasm a\nlua b\nwasm c\nnocompile a\nnocompile c\n", "two never scripts: %r" % t3)
    for bad, what in (([dict(sc[0], compile="never"), sc[1]], "on a Lua script"),
                      ([sc[0], dict(sc[1], compile="always")], "an unknown value"),
                      ([sc[0], dict(sc[1], compile=False)], "not a string"),
                      ([sc[0], dict(sc[1], compile=None)], "null")):
        check(refused(bt.parse_block, dict(BLOCK, scripts=bad), set(FILES), FAMS), "compile refused: %s" % what)
    for args in ((1, [("a", "lua", "never")]), (1, [("a", "wasm", "sometimes")])):
        check(refused(bt.manifest_text, *args), "manifest_text refuses compile %r" % (args[1],))
    # (16 never scripts with the longest ids, the most data files and rows: over 4096 bytes)
    big = [("s%02d-" % i + "x" * 36, "wasm", "never") for i in range(16)]
    check(len(bt.manifest_text(99999, big, ["d%02d-" % i + "y" * 36 for i in range(32)],
                               [(11, 65535 - i, True) for i in range(64)], True)) > bt.MANIFEST_MAX,
          "16 long never scripts at every limit: written, past an older engine's size")
    check(len(bt.manifest_text(1, big)) <= bt.MANIFEST_MAX, "16 long never scripts alone fit")


# tools/hodproxy/tests/harness/wasm_test/purebad.c built (build_pure.cmd): exports ok (pure), imp (reaches hod.rand), grow
PUREBAD = bytes.fromhex(
    "0061736d010000000111036000017c60037c7f7f017c60017c017c020c0103686f640472616e640000030504010102010405"
    "01700101010504010102020607017f014180280b071c04066d656d6f72790200026f6b000103696d7000020467726f770004"
    "0a43040c0020002001b7a02002b7a00b190002402001450d0020001083808080000f0b20002002b7a00b0b00200010808080"
    "8000a20b0e00200020014000b8a02002b7a00b0049046e616d65000d0c707572656261642e7761736d011f050008686f645f"
    "72616e6401026f6b0203696d700303766961040467726f77071201000f5f5f737461636b5f706f696e74657200260970726f"
    "647563657273010c70726f6365737365642d62790105636c616e670632302e312e38")


def shot_path_key():
    """A shot's "path" (WASM_LOADTIME_COMPILE.md 15.4): its option lines, and the pure function it names."""
    files = dict(FILES, **{"files/behaviour/beam.wasm": PUREBAD})
    pp = {"id": "pp", "script": "beam", "export": "ok", "kind": "shot_path"}
    dmg = {"id": "dmg", "script": "beam", "export": "ok", "kind": "damage_formula"}
    shot = {"id": "s1", "slot": "0x86000000", "think": "beside", "path": {"pure": "pp", "args": [2, -3.5, 0.25]}}
    b = bt.parse_block(dict(BLOCK, pure=[pp, dmg], shots=[shot]), set(files), FAMS)
    t = bt.manifest_text(1, bt.script_lines(b), enemies=b["enemies"], fields=True, pure=bt.pure_lines(b))
    check("shot s1 86000000 beside\noption s1 path pp\noption s1 path_args 2,-3.5,0.25\n" in t, "shot path lines: %r" % t)
    b = bt.parse_block(dict(BLOCK, pure=[pp], shots=[dict(shot, path={"pure": "pp"})]), set(files), FAMS)
    t = bt.manifest_text(1, bt.script_lines(b), enemies=b["enemies"], fields=True, pure=bt.pure_lines(b))
    check("option s1 path pp\n" in t and "path_args" not in t, "shot path without args: %r" % t)
    for path, pure, what in (({"pure": "dmg"}, [pp, dmg], "a damage_formula"), ({"pure": "nosuch"}, [pp], "no such id"),
                             ({"pure": "pp", "args": [1, 2]}, [pp], "two args"),
                             ({"pure": "pp", "args": [1, 2, 2e9]}, [pp], "an arg past 1e9"),
                             ({"pure": "pp", "args": [1, True, 3]}, [pp], "a bool arg"),
                             ({"pure": "pp", "args": [1, float("nan"), 3]}, [pp], "a NaN arg"),
                             ({"pure": "pp", "x": 1}, [pp], "an unknown key"), ("pp", [pp], "not a dict"),
                             ({"pure": "Pp"}, [pp], "a bad id"),
                             ({"pure": "pp", "args": [0.12345678901234, 0.12345678901234, 0.12345678901234]}, [pp],
                              "args too long written out")):
        check(refused(bt.parse_block, dict(BLOCK, pure=pure, shots=[dict(shot, path=path)]), set(files), FAMS),
              "shot path refused: %s" % what)
    check(refused(bt.parse_block, dict(BLOCK, pure=[pp], enemies=[dict(shot, id="e1", path={"pure": "pp"})]),
                  set(files), FAMS), "an enemy has no path key")


def pure_key():
    """behaviour.pure (WASM_LOADTIME_COMPILE.md §14): pure lines, the kinds, the profile at check_files."""
    files = dict(FILES, **{"files/behaviour/beam.wasm": PUREBAD})
    one = {"id": "dmg", "script": "beam", "export": "ok", "kind": "damage_formula"}
    b = bt.parse_block(dict(BLOCK, pure=[one, dict(one, id="d2", default=12.5), dict(one, id="d3", default=0)]),
                       set(files), FAMS)
    check([p["default"] for p in b["pure"]] == ["native", "12.5", "0"], "pure: defaults: %r" % b["pure"])
    t = bt.manifest_text(1, bt.script_lines(b), pure=bt.pure_lines(b))
    check(t == "api 1\nlua rod\nwasm beam\npure dmg beam damage_formula native ok\n"
              "pure d2 beam damage_formula 12.5 ok\npure d3 beam damage_formula 0 ok\n", "pure lines: %r" % t)
    bt.check_files(b, files)
    check(True, "an export that reaches no import passes the profile")
    for exp, says in (("imp", "reaches the import hod.rand"), ("grow", "memory.grow"), ("nosuch", "no function export")):
        bb = bt.parse_block(dict(BLOCK, pure=[dict(one, export=exp)]), set(files), FAMS)
        try:
            bt.check_files(bb, files)
            check(False, "pure: %s refused" % exp)
        except bt.BehaviourError as e:
            check(says in str(e) and str(e).startswith("behaviour.pure dmg: "), "pure %s: %s" % (exp, e))
    for bad, what in (([dict(one, script="rod")], "a Lua script"), ([dict(one, script="nosuch")], "no script"),
                      ([one, one], "id twice"),
                      ([dict(one, kind="nosuch")], "an unknown kind"), ([dict(one, default=-1)], "out of range"),
                      ([dict(one, default=float("nan"))], "NaN"), ([dict(one, default="12")], "a string number"),
                      ([dict(one, default=True)], "a bool"), ([dict(one, export="9x")], "a bad export"),
                      ([dict(one, export="a-b")], "a dash in the export"), ([dict(one, extra=1)], "an unknown key"),
                      ([{"id": "dmg", "script": "beam", "kind": "damage_formula"}], "no export"),
                      ({"dmg": one}, "not a list")):
        check(refused(bt.parse_block, dict(BLOCK, pure=bad), set(files), FAMS), "pure refused: %s" % what)
    for args in ([("x", "beam", "damage_formula", "native", "ok")], [("dmg", "rod", "damage_formula", "native", "ok")],
                 [("dmg", "beam", "damage_formula", "2e9", "ok")], [("dmg", "beam", "nosuch", "native", "ok")]):
        check(refused(bt.manifest_text, 1, [("rod", "lua"), ("beam", "wasm")], pure=args) == (args[0][0] != "x"),
              "manifest_text pure %r" % (args,))
    # (review round 1, as test_bh_pure's: a first global from 0 is no stack pointer; frames over 64; a start function)
    from hodlib import wasmpure

    def mk(secs):
        return bt.WASM_HEAD + b"".join(bytes([i, len(b)]) + bytes(b) for i, b in secs)
    t0 = [1, 0x60, 3, 0x7C, 0x7F, 0x7F, 1, 0x7C]
    cases = (
        (mk([(1, t0), (3, [1, 0]), (5, [1, 1, 1, 1]), (6, [1, 0x7F, 1, 0x41, 0, 0x0B]), (7, [1, 1, 0x66, 0, 0]),
             (10, [1, 11, 0, 0x23, 0, 0x41, 1, 0x6A, 0x24, 0, 0x20, 0, 0x0B])]), "global other than the stack pointer"),
        (mk([(1, t0), (3, [1, 0]), (5, [1, 1, 1, 1]), (7, [1, 1, 0x66, 0, 0]), (10, [1, 6, 1, 70, 0x7F, 0x20, 0, 0x0B])]),
         "more than 64"),
        (mk([(1, [2, 0x60, 3, 0x7C, 0x7F, 0x7F, 1, 0x7C, 0x60, 0, 0]), (3, [2, 0, 1]), (5, [1, 1, 1, 1]),
             (7, [1, 1, 0x66, 0, 0]), (8, [1]), (10, [2, 4, 0, 0x20, 0, 0x0B, 2, 0, 0x0B])]), "start function"),
        (mk([(1, t0), (3, [1, 0]), (5, [1, 1, 1, 1]), (7, [2, 3, 0x66, 0, 0x78, 0, 0, 1, 0x66, 0, 0]),
             (10, [1, 4, 0, 0x20, 0, 0x0B])]), "NUL"),
        (mk([(1, t0), (3, [1, 0]), (5, [1, 1, 9, 9]), (7, [1, 1, 0x66, 0, 0]), (10, [1, 4, 0, 0x20, 0, 0x0B])]),
         "over 8 pages"),
        (mk([(1, t0), (3, [1, 0]), (5, [1, 1, 1, 1]), (6, [1, 0x7F, 1, 0x41, 0x80, 0x82, 0x04, 0x0B]),
             (7, [1, 1, 0x66, 0, 0]), (10, [1, 4, 0, 0x20, 0, 0x0B])]), "past its initial memory"))
    for raw, says in cases:
        try:
            wasmpure.pure_check(raw, "f", "damage_formula")
            check(False, "pure_check refuses: %s" % says)
        except wasmpure.PureError as e:
            check(says in str(e), "pure_check refuses: %s (%s)" % (says, e))
    # eight pure lines with the longest ids and exports beside 16 long scripts: the 4 KB limit still decides
    big = [("s%02d-" % i + "x" * 36, "wasm") for i in range(16)]
    pl = [("p%d-" % i + "y" * 37, big[0][0], "damage_formula", "native", "e" * 64) for i in range(8)]
    t = bt.manifest_text(1, big, pure=pl)
    check(len(t) <= bt.MANIFEST_MAX and t.count("\npure ") == 8, "eight long pure lines fit beside 16 long scripts")


def blocks():
    import copy
    import json
    import shutil
    import tempfile
    from hodlib import hodmod
    b = bt.parse_block(BLOCK, set(FILES), FAMS)
    check(b["scripts"] == [{"id": "rod", "kind": "lua", "file": "files/behaviour/rod.lua", "compile": "auto"},
                           {"id": "beam", "kind": "wasm", "file": "files/behaviour/beam.wasm", "compile": "auto"}] and
          b["data"] == [{"name": "spells", "file": "files/behaviour/spells.json"}] and b["rows"] == [(5, 300, False)] and
          b["api"] == 1 and b["families"] == ["harmonyrecomp"], "parse_block: %r" % b)
    bad = [("assets", {"textures": [{"id": "a", "png": "files/behaviour/missing.png"}]}), ("api", 2), ("api", 0), ("api", True), ("scripts", []),
           ("scripts", [{"id": "a", "lua": "files/behaviour/rod.lua", "wasm": "files/behaviour/beam.wasm"}]),
           ("scripts", [{"id": "a"}]), ("scripts", [{"id": "A", "lua": "files/behaviour/rod.lua"}]),
           ("scripts", [{"id": "a", "lua": "files/behaviour/x.lua"}]), ("scripts", [{"id": "a", "lua": "files/rod.lua"}]),
           ("scripts", [{"id": "a", "lua": "files/behaviour/beam.wasm"}]),
           ("scripts", [{"id": "a", "lua": "files/behaviour/../behaviour/rod.lua"}]),
           ("scripts", [{"id": "a", "lua": "files/behaviour/rod.lua"}, {"id": "a", "wasm": "files/behaviour/beam.wasm"}]),
           ("data", {"Bad": "files/behaviour/spells.json"}), ("data", {"s": "files/behaviour/rod.lua"}), ("data", []),
           ("families", []), ("families", ["other"]), ("rows", [{"kind": 0, "index": 1}]), ("extra", 1)]
    for k, v in bad:
        blk = copy.deepcopy(BLOCK)
        blk[k] = v
        check(refused(bt.parse_block, blk, set(FILES), FAMS), "parse_block refuses %s=%r" % (k, v))
    check(refused(bt.parse_block, [], set(FILES), FAMS), "not an object")
    blk = copy.deepcopy(BLOCK)
    del blk["families"]
    check(refused(bt.parse_block, blk, set(FILES), FAMS), "families required")
    check(bt.parse_block(dict(BLOCK, data={}), set(FILES), FAMS)["data"] == [], "no data")

    bt.check_files(b, FILES)
    for name, raw in (("files/behaviour/rod.lua", b"\x1bLua"), ("files/behaviour/rod.lua", b"\xff\xfe"),
                      ("files/behaviour/rod.lua", b"x" * (bt.LUA_MAX + 1)), ("files/behaviour/beam.wasm", b"\0asm\x02\0\0\0"),
                      ("files/behaviour/beam.wasm", bt.WASM_HEAD + b"x" * bt.WASM_MAX),
                      ("files/behaviour/spells.json", b'{"a": 1, "a": 2}'), ("files/behaviour/spells.json", b'{"a": NaN}'),
                      ("files/behaviour/spells.json", b'[1,]'), ("files/behaviour/spells.json", b'\xff'),
                      ("files/behaviour/spells.json", b"[" * 33 + b"]" * 33),
                      ("files/behaviour/spells.json", b"[" * 5000 + b"]" * 5000),
                      ("files/behaviour/spells.json", b'{"a": 1} x'),
                      ("files/behaviour/spells.json", b'"' + b"x" * bt.DATA_MAX + b'"')):
        check(refused(bt.check_files, b, dict(FILES, **{name: raw})), "check_files refuses %s %r" % (name, raw[:12]))
    bt.check_json(b"[" * 32 + b"]" * 32, "32 deep")
    bt.check_json(b'{"a": {"a": 1}}', "same key at two levels")
    ok_depth = True
    check(ok_depth and bt._depth(5) == 0 and bt._depth({}) == 1 and bt._depth([[[]]]) == 3, "depth")

    tmp = tempfile.mkdtemp(prefix="behaviourmod_")
    try:
        os.makedirs(os.path.join(tmp, "behaviour", "old-mod"))
        open(os.path.join(tmp, "behaviour", "old-mod", "behaviour.txt"), "w").write("api 1\n")
        os.makedirs(os.path.join(tmp, "behaviour", "rods"))
        open(os.path.join(tmp, "behaviour", "rods", "stale.lua"), "w").write("x")
        v = bt.write_mods(tmp, [("rods", b, FILES, True), ("calm", bt.parse_block(
            {"api": 1, "scripts": [{"id": "rod", "lua": "files/behaviour/rod.lua"}], "families": ["harmonyrecomp"]},
            set(FILES), FAMS), FILES, False)])
        check(v == "rods,calm", "HOD_BEHAVIOUR value: %r" % v)
        d = os.path.join(tmp, "behaviour")
        check(sorted(os.listdir(d)) == ["calm", "rods"], "other mods' folders go: %r" % os.listdir(d))
        check(sorted(os.listdir(os.path.join(d, "rods"))) == ["beam.wasm", "behaviour.txt", "rod.lua", "spells.json"],
              "rods' files: %r" % os.listdir(os.path.join(d, "rods")))
        txt = open(os.path.join(d, "rods", "behaviour.txt"), "rb").read()
        check(txt == b"api 1\nlua rod\nwasm beam\ndata spells\ndebug 1\nrow 5 300\n", repr(txt))
        check(open(os.path.join(d, "calm", "behaviour.txt"), "rb").read() == b"api 1\nlua rod\n", "calm, no debug")
        check(open(os.path.join(d, "rods", "spells.json"), "rb").read() == FILES["files/behaviour/spells.json"] and
              open(os.path.join(d, "rods", "beam.wasm"), "rb").read() == WASM, "files as carried")
        check(bt.write_mods(tmp, []) == "" and os.listdir(d) == [], "none on: the folder emptied")
        check(refused(bt.write_mods, tmp, [("Bad", b, FILES, False)]), "bad mod id")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # (a whole .hodmod: the block, the Debug option the loader adds, the feature it implies)
    man = {"format": "hodmod", "format_version": 1, "id": "rods", "uuid": "11111111-1111-4111-8111-111111111111", "version": 1, "title": "Rods",
           "needs": ["behaviour"], "behaviour": BLOCK,
           "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}]}
    data = hodmod.build_patch(man, FILES)
    p = hodmod.Patch(data)
    check(p.m["behaviour"]["rows"] == [(5, 300, False)] and {"id": "behaviour", "families": ["harmonyrecomp"]} in p.m["features"],
          "Patch: block and implied feature: %r" % p.m["features"])
    check([o["id"] for o in p.m["options"]] == [bt.DEBUG_OPTION] and p.option_values() == {bt.DEBUG_OPTION: "off"},
          "the Debug option: %r" % p.m["options"])
    check(p.option_values({bt.DEBUG_OPTION: "on"}) == {bt.DEBUG_OPTION: "on"}, "Debug on")
    for change, files in ((dict(man, needs=["memory-patch"]), FILES), ({k: v for k, v in man.items() if k != "behaviour"}, FILES),
                          (dict(man, options=[{"id": bt.DEBUG_OPTION, "choices": [{"value": "x"}], "default": "x"}]), FILES),
                          (dict(man, features=[{"id": "behaviour", "families": ["harmonyrecomp"]}]), FILES),
                          (man, dict(FILES, **{"files/behaviour/rod.lua": b"\x1bLua"}))):
        try:
            hodmod.build_patch(change, files)
            check(False, "refused: %s" % json.dumps(change)[:100])
        except hodmod.PatchError:
            check(True, "")
    check(hodmod.proxy_checked("behaviour") and hodmod.proxy_checked("nathan-dss") and
          not hodmod.proxy_checked("collision-shapes"), "proxy_checked")
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modloader"))
    from hodmods import Mods
    check("behaviour" not in Mods.CODE and "nathan-dss" in Mods.CODE, "behaviour is not code: any mod may have it")
    mk = lambda mid, rows, chosen=None: {"id": mid, "title": mid.upper(), "chosen": chosen or {},
                                         "check": {"plan": {"features": ["behaviour"]}},
                                         "patch": type("P", (), {"m": {"behaviour": dict(p.m["behaviour"], rows=rows)},
                                                                 "files": FILES})()}
    other = {"id": "glyph", "title": "G", "check": {"plan": {"features": ["nathan-dss"]}}, "patch": type("P", (), {"m": {}})()}
    bm = Mods.behaviour_mods([mk("a", [(5, 1, False)], {bt.DEBUG_OPTION: "on"}), other, mk("b", [(5, 2, False)])])
    check([(x[0], x[3]) for x in bm] == [("a", True), ("b", False)], "behaviour_mods: order and Debug: %r" % bm)
    try:
        Mods.behaviour_mods([mk("a", [(5, 1, False)]), mk("b", [(5, 1, True)])])
        check(False, "a row clash refuses the start")
    except hodmod.PatchError as e:
        check("B: its skill row spell 1 is also added by A" in str(e), "clash message: %s" % e)


def by_module():
    """Enemies and shots without a slot (OpenHoD, T-recomp-fork-enemy-slots step 6): module lines, named preloads, no counts."""
    def msg(fn, *a, **k):
        try:
            fn(*a, **k)
        except bt.BehaviourError as ex:
            return str(ex)
        return ""
    kit = {"enemies": ["mist-bat", "other"], "shots": ["mist-ball"]}
    bat = {"id": "mistbat", "module": "mist-bat", "think": "beside", "base": "bat", "options": {"poison_touch": True},
           "preload_shots": [{"shot": "ball"}, {"category": 11, "id": 3}]}
    ball = {"id": "ball", "module": "mist-ball", "think": "instead", "base": "legion_body"}
    e = bt.parse_enemies([bat], shots=[ball], kit_modules=kit)
    check([(x["id"], x["module"], x["shot"], "slot" in x) for x in e] == [("mistbat", "mist-bat", False, False), (
        "ball", "mist-ball", True, False)] and e[0]["preload"] == [("shot", "ball"), (11, 3)], "parsed without a slot: %r" % e)
    paths = {"mist-bat": "dll/enemy/dll_qw3rt.dll", "mist-ball": "dll/shot/dllshotqwertyuiop.dll"}
    t = bt.manifest_text(2, [("w", "lua")], enemies=e, module_paths=paths, mod_uuid="b" * 32)
    check(t == ("api 2\nmod_uuid " + "b" * 32 + "\nlua w\n"
                "enemy mistbat module dll/enemy/dll_qw3rt.dll beside\noption mistbat template bat\n"
                "option mistbat poison_touch\npreload mistbat 11 3\n"
                "shot ball module dll/shot/dllshotqwertyuiop.dll instead\noption ball template legion_body\n"
                "preload mistbat shot ball\n"), "module lines, the named preload after the shot's line: %r" % t)
    check("no file name on this PC yet" in msg(bt.manifest_text, 2, [("w", "lua")], enemies=e), "no line without a path")
    for bad in ("dll/shot/dll_qw3rt.dll", "dll/enemy/DLL_QW3RT.dll", "dll/enemy/../x.dll", "dll/enemy/a b.dll", 5):
        check(msg(bt.manifest_text, 2, [("w", "lua")], enemies=e, module_paths=dict(paths, **{"mist-bat": bad})),
              "the path %r is refused" % (bad,))
    check(msg(bt.manifest_text, 2, [("w", "lua")], enemies=e, module_paths=dict(
        paths, **{"mist-ball": "dll/enemy/dll_qw3rt.dll"})), "two modules of one path are refused")
    check(bt.module_features(e) == ["enemy-by-module", "shots-by-name"] and bt.module_features(e[:1]) == [
        "enemy-by-module"] and bt.module_features(bt.parse_enemies([{"id": "a", "slot": "0x86000000", "think": "beside"}]))
        == [], "the features each needs")
    old = {"id": "old", "slot": "0x86000000", "think": "beside"}
    m = msg(bt.parse_enemies, [bat, old], shots=[ball], kit_modules=kit)
    check("behaviour.enemies[1] has a slot and behaviour.enemies[0] has none" in m, "a mix names both places: %s" % m)
    m = msg(bt.parse_enemies, [old], shots=[ball], kit_modules=kit)
    check("behaviour.enemies[0] has a slot and behaviour.shots[0] has none" in m, "an enemy with, a shot without: %s" % m)
    m = msg(bt.parse_enemies, [dict(bat, slot="auto")], kit_modules=kit)
    check("behaviour.enemies[0] has a slot and the enemy_kit has none" in m, "\"auto\" beside a kit without slots: %s" % m)
    m = msg(bt.parse_enemies, [dict(bat, module="DLL_Abcde")], kit_slots={"DLL_Abcde": 0x86000000})
    check("the enemy_kit has a slot and behaviour.enemies[0] has none" in m, "no slot beside a kit with slots: %s" % m)
    for en, sh, part, what in (([dict(bat, module="mist-ball")], [ball], "one of the enemy_kit's enemies", "a shot as an enemy"),
                               ([bat, dict(bat, id="b2")], [ball], "listed twice", "a module twice"),
                               ([bat], [dict(ball, id="mistbat")], "listed twice", "an id twice"),
                               ([bat], [], "not one of the block's shots", "a preload of no shot"),
                               ([dict(bat, preload_shots=[{"shot": "ball"}] * 2)], [ball], "listed twice", "a preload twice"),
                               ([{"id": "x", "think": "beside"}], [], "one of the enemy_kit's enemies", "no module")):
        m = msg(bt.parse_enemies, en, shots=sh, kit_modules=kit)
        check(part in m, "%s is refused: %s" % (what, m))
    check("{category, id}" in msg(bt.parse_enemies, [dict(old, preload_shots=[{"shot": "x"}])]), "a named preload needs the form")
    names = ["m%d" % i for i in range(100)]
    big = bt.parse_enemies([dict(bat, id="e%d" % i, module=n, preload_shots=[{"category": 11, "id": k} for k in range(9)])
                            for i, n in enumerate(names)], kit_modules={"enemies": names, "shots": []})
    t = bt.manifest_text(1, [("w", "lua")], enemies=big, module_paths={n: "dll/enemy/%s.dll" % n for n in names})
    check(len(big) == 100 and t.count("\nenemy ") == 100 and t.count("\npreload ") == 900 and len(t) > bt.MANIFEST_MAX,
          "100 enemies of 9 preloads, a behaviour.txt of %d bytes" % len(t))
    many = bt.parse_enemies([dict(old, id="o%d" % i, slot=0x86000000 + i * 0x100000) for i in range(16)])
    more = bt.parse_enemies([dict(old, id="p%d" % i, slot=0x87000000 + i * 0x100000) for i in range(6)])
    check(bt.enemy_clashes([("a", big), ("b", big), ("c", many), ("d", more)]) == {}, "they never clash and never count")
    blk = dict(BLOCK, enemies=[bat], shots=[ball])
    b = bt.parse_block(dict(blk, api=2), set(FILES), FAMS, kit_modules=kit)
    check(b["api"] == 2 and len(b["enemies"]) == 2, "a format 1 block with such shots says api 2")
    m = msg(bt.parse_block, dict(blk, api=1), set(FILES), FAMS, kit_modules=kit)
    check("behaviour.api: 2" in m, "and not api 1: %s" % m)
    check(msg(bt.parse_block, dict(blk, api=3), set(FILES), FAMS, kit_modules=kit), "nor api 3")
    only = dict(BLOCK, enemies=[dict(bat, preload_shots=[])])
    check([bt.parse_block(dict(only, api=n), set(FILES), FAMS, kit_modules=kit)["api"] for n in (1, 2)] == [1, 2],
          "enemies alone: api 1 or 2")
    check("API 2" in msg(bt.parse_block, dict(BLOCK, api=2), set(FILES), FAMS) and
          "API 2" in msg(bt.parse_block, dict(BLOCK, api=2, enemies=[old]), set(FILES), FAMS), "any other format 1 block: api 1")


def enemies():
    """The block's "enemies": enemy and option lines as the proxy reads them (CotM plan parts A, F, G)."""
    import copy
    worm = {"id": "pworm", "slot": "0x87600000", "think": "instead", "base": "bat",
            "options": {"poison_touch": True, "floor_walker": True, "no_collision_dying": True, "bank": "VX_ENEMY_X",
                        "no_corpses": False}}
    cerb = {"id": "cerbs", "slot": "87900000", "think": "beside", "base": "legion",
            "options": {"hide_layers": "1-30", "no_corpses": True, "own_shots_only": True}}
    bomb = {"id": "sbomb", "slot": 0x87D00000, "think": "instead", "base": "bat", "options": {"floor_walker": 8.5}}
    plain = {"id": "plain", "slot": "0x86000000", "think": "beside"}
    e = bt.parse_enemies([worm, cerb, bomb, plain])
    check([(x["id"], x["slot"], x["instead"]) for x in e] == [("pworm", 0x87600000, True), ("cerbs", 0x87900000, False),
                                                           ("sbomb", 0x87D00000, True), ("plain", 0x86000000, False)],
          "parse_enemies: ids, slots, think: %r" % e)
    t = bt.manifest_text(1, [("w", "lua")], rows=[(5, 1, False)], enemies=e,
                         store={"uuid": "a" * 32, "store_from": [], "debug_store": False})
    want = ("api 1\nlua w\nrow 5 1\n"
            "enemy pworm 87600000 instead\noption pworm template bat\noption pworm poison_touch\n"
            "option pworm floor_walker\noption pworm no_collision_dying\noption pworm bank VX_ENEMY_X\n"
            "enemy cerbs 87900000 beside\noption cerbs template legion\noption cerbs hide_layers 1-30\n"
            "option cerbs no_corpses\noption cerbs own_shots_only\n"
            "enemy sbomb 87D00000 instead\noption sbomb template bat\noption sbomb floor_walker 8.5\n"
            "enemy plain 86000000 beside\nuuid " + "a" * 32 + "\n")
    check(t == want, "enemy lines, each with its options, before the store lines: %r" % t)
    check(bt.parse_enemies(None) == [] and bt.parse_enemies([]) == [], "no enemies")
    check(bt.manifest_text(1, [("w", "lua")]) == "api 1\nlua w\n", "no enemy lines without enemies")
    check(len(bt.parse_enemies([dict(plain, id="e%d" % i, slot=0x89F00000 + i * 0x100000) for i in range(32)])) == 32,
          "32 enemies: no count of the tools")
    check(bt.parse_enemies([dict(plain, slot="0x89F00000")])[0]["slot"] == 0x89F00000 and
          bt.parse_enemies([dict(plain, slot="0x8BE00000")])[0]["slot"] == 0x8BE00000, "slots 32 and 63 are clone slots")
    bad = [[dict(plain, slot=s)] for s in ("0x85F00000", "0x88000000", "0x86080000", "nope", -1, True, None, "0x1_00",
                                           "0x89E00000", "0x8BF00000", "0x89F80000")] + [
        [dict(plain, id="Bad")], [dict(plain, id="x" * 41)], [dict(plain, think="over")], [dict(plain, think=None)],
        [plain, dict(plain, slot="0x86100000")], [plain, dict(plain, id="other")],
        [dict(plain, base="skeleton")], [dict(plain, options={"floor_walker": True})],
        [dict(plain, base="legion", options={"floor_walker": 3})], [dict(plain, options={"no_corpses": True})],
        [dict(plain, options={"own_shots_only": True})], [dict(plain, base="bat", options={"own_shots_only": 1})],
        [dict(plain, base="bat", options={"hide_layers": "1-30"})], [dict(plain, base="legion", options={"hide_layers": "0-3"})],
        [dict(plain, base="legion", options={"hide_layers": "5-2"})], [dict(plain, base="legion", options={"hide_layers": "1-31"})],
        [dict(plain, base="bat", options={"floor_walker": 65})], [dict(plain, base="bat", options={"floor_walker": "8"})],
        [dict(plain, options={"poison_touch": 1})], [dict(plain, options={"bank": "has space"})],
        [dict(plain, options={"bank": "x" * 32})], [dict(plain, options={"bank": ""})], [dict(plain, options={"poke": 1})],
        [dict(plain, options=[])], [dict(plain, stats={})], [dict(plain, script="w")], [dict(plain, extra=1)], ["x"],
        {"a": 1}]
    for v in bad:
        check(refused(bt.parse_enemies, v), "parse_enemies refuses %s" % repr(v)[:90])
    # spec v0.36: the dropped section 9 keys say where they live; touch is one field line
    def msg(**k):
        try:
            bt.parse_enemies([dict(plain, **k)])
        except bt.BehaviourError as ex:
            return str(ex)
        return ""
    for key, word in [("stats", "enemy_kit.enemies.<module>.stats"), ("drops", "common_chance"), ("soul", "soul_chance"),
                      ("compendium", "portrait.png"), ("sprites", "hod.enemy_sprite"), ("voice_bank", "VX_ENEMY_"),
                      ("script", "filter = {enemy =")]:
        m = msg(**{key: {}})
        check(m.startswith("behaviour.enemies[0].%s: " % key) and word in m and m.endswith("(spec v0.36)"),
              "%s refusal names where it lives: %r" % (key, m))
    check("enemy_kit.enemies.DLL_ab123.stats" in msg(stats={}, module="DLL_ab123"),
          "stats with a module names that module")
    check(bt.parse_assets({"textures": []}) == {"sprites": [], "sounds": [], "textures": []},
          "assets.textures is taken (spec v0.52; v0.36's refusal gone)")
    check(refused(bt.parse_enemies, [dict(plain, id="s2", touch={"status": ["curse"]})], shots=[
        {"id": "sh", "slot": "0x87A00000", "think": "beside", "touch": {"status": ["curse"]}}]),
          "touch on a shot is refused")

    def touch_lines(touch, **k):
        x = bt.parse_enemies([dict(plain, touch=touch, **k)])[0]
        return x["fields"], x
    for st, mask in [(["poison"], 0x4000), (["curse"], 0x2000), (["stone"], 0x8000),
                     (["poison", "curse", "stone"], 0xE000), (["stone", "poison"], 0xC000)]:
        f, x = touch_lines({"status": st})
        check(f == ["setup attributes or 0x%X" % mask] and x["own_fields"] == 0, "touch %s -> 0x%X: %r" % (st, mask, f))
    f, x = touch_lines({"status": ["curse"]}, options={"poison_touch": True}, fields=["setup attributes or 0x1"])
    check(f == ["setup attributes or 0x2000", "setup attributes or 0x4000", "setup attributes or 0x1"] and
          x["own_fields"] == 1, "touch first, then the old option's line, then its own: %r" % f)
    for bad_touch in [{"status": []}, {"status": ["poison", "poison"]}, {"status": ["fire"]}, {"status": "poison"},
                      {"status": ["poison"], "elements": ["fire"]}, {}, [], "poison", None, {"status": [1]},
                      {"status": ["poison", "curse", "stone", "poison"]}]:
        check(refused(bt.parse_enemies, [dict(plain, touch=bad_touch)]), "touch %r is refused" % (bad_touch,))
    own = ["setup attributes or 0x%X" % (1 << i) for i in range(31)]
    check(not refused(bt.parse_enemies, [dict(plain, fields=own, touch={"status": ["poison"]})]),
          "31 own lines + touch pass")
    check(bt.table_needs({"enemies": bt.parse_enemies([dict(plain, fields=own + ["setup attributes or 0x1"], touch={"status": ["poison"]})])}),
          "32 own lines + touch: more than an older engine takes")
    t = bt.manifest_text(1, [("w", "lua")], enemies=bt.parse_enemies([dict(plain, touch={"status": ["stone"]})]),
                         fields=True)
    check("field plain setup attributes or 0x8000\n" in t,"touch is written as one field line: %r" % t)

    blk = dict(copy.deepcopy(BLOCK), enemies=[worm, cerb])
    b = bt.parse_block(blk, set(FILES), FAMS)
    check([x["id"] for x in b["enemies"]] == ["pworm", "cerbs"], "parse_block keeps the enemies")
    check(bt.parse_block(BLOCK, set(FILES), FAMS)["enemies"] == [], "a block without enemies: none")
    big = [dict(worm, id="e%02d-%s" % (i, "x" * 30), slot=0x86000000 + i * 0x100000,
                options={"poison_touch": True, "floor_walker": 63.123456789, "no_collision_dying": True,
                         "bank": "B" * 31}) for i in range(16)]
    large = bt.parse_block(dict(copy.deepcopy(BLOCK), enemies=big), set(FILES), FAMS)
    need = bt.grown_needs(large)
    check(len(need) == 1 and need[0].startswith("a behaviour.txt of ") and need[0].endswith(" bytes (4096)"),
          "enemies that make behaviour.txt over 4 KB read, and need a newer engine: %r" % need)

    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="behaviourmod_e_")
    try:
        check(refused(bt.write_mods, tmp, [("big", large, FILES, False)]) and not os.path.exists(os.path.join(tmp, "behaviour")),
              "write_mods: over 4 KB refused for an older engine, nothing written")
        bt.write_mods(tmp, [("big", large, FILES, False)], grown=True)
        check(os.path.getsize(os.path.join(tmp, "behaviour", "big", "behaviour.txt")) > bt.MANIFEST_MAX,
              "write_mods: over 4 KB written for an engine whose tables grow")
        bt.write_mods(tmp, [("worms", b, FILES, False)])
        txt = open(os.path.join(tmp, "behaviour", "worms", "behaviour.txt"), "rb").read().decode("ascii")
        check("enemy pworm 87600000 instead\n" in txt and "option cerbs hide_layers 1-30\n" in txt and
              txt.index("enemy pworm") > txt.index("row 5 300"), "write_mods writes the enemy lines: %r" % txt)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    ew, ec = bt.parse_enemies([worm]), bt.parse_enemies([cerb])
    check(bt.enemy_clashes([("a", ew), ("b", ec)]) == {}, "enemy_clashes: none")
    c = bt.enemy_clashes([("a", ew), ("b", bt.parse_enemies([dict(cerb, slot="0x87600000")])), ("c", ew)])
    check(set(c) == {"b", "c"} and "87600000" in c["b"] and c["b"].endswith("an enemy of a"), "enemy_clashes: %r" % c)
    check(bt.enemy_clashes([("a", ew), ("c", ew)], refused={"a"}) == {}, "a refused mod claims no slot")
    many = lambda n, base: bt.parse_enemies([dict(plain, id="e%d" % i, slot=base + i * 0x100000) for i in range(n)])
    c = bt.enemy_clashes([("a", many(16, 0x86000000)), ("b", many(16, 0x87000000))])
    check(c == {}, "all 32 clone slots, two mods: fine")
    c = bt.enemy_clashes([("a", many(16, 0x89F00000)), ("b", many(16, 0x8AF00000))])
    check(c == {}, "slots 32-63 (0x89F00000-0x8BE00000), two mods: fine")
    fake = lambda mid, n: [{"id": "e%d" % i, "slot": 0x80000000 + (ord(mid) & 0x7) * 0x10000000 + i, "instead": False,
                            "options": []} for i in range(n)]   # (distinct slots for the ids a-d, the same every run: only the count matters here)
    c = bt.enemy_clashes([("a", fake("a", 16)), ("b", fake("b", 16)), ("c", fake("c", 16)), ("d", fake("d", 1))])
    check(c == {"d": "the behaviour mods on would have more than 48 enemies and shots in all, the most this game takes"},
          "the 49th enemy refuses its mod: %r" % c)
    check(bt.enemy_clashes([(x, fake(x, 16)) for x in "abcd"], grown=True) == {}, "64 enemies in all with an engine whose tables grow")
    c = bt.enemy_clashes([("a", ew), ("c", ew)], grown=True)
    check(set(c) == {"c"}, "... two mods at one slot clash there too: %r" % c)
    c = bt.enemy_clashes([("a", fake("a", 16)), ("b", fake("b", 16)), ("c", fake("c", 16)), ("d", fake("d", 1))],
                         refused={"b"})
    check(c == {}, "a refused mod's enemies don't count")

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modloader"))
    from hodmods import Mods
    from hodlib import hodmod
    mk = lambda mid, ens: {"id": mid, "title": mid.upper(), "chosen": {}, "check": {"plan": {"features": ["behaviour"]}},
                           "patch": type("P", (), {"m": {"behaviour": dict(b, rows=[], enemies=ens)}, "files": FILES})()}
    bm = Mods.behaviour_mods([mk("a", ew), mk("b", ec)])
    check([x[2]["enemies"] if False else [e["id"] for e in x[1]["enemies"]] for x in bm] == [["pworm"], ["cerbs"]],
          "behaviour_mods: the enemies go to the start build")
    try:
        Mods.behaviour_mods([mk("a", ew), mk("b", ew)])
        check(False, "an enemy slot clash refuses the start")
    except hodmod.PatchError as x:
        check("B: its enemy pworm's clone slot 87600000 is also an enemy of A" in str(x), "slot clash message: %s" % x)


def fields():
    """Spec v0.30: field lines from the catalogue, the old options translated (F), the proxy mark (hodfields 1)."""
    plain = {"id": "plain", "slot": "0x86000000", "think": "beside"}
    bat = dict(plain, id="bat", base="bat")
    leg = dict(plain, id="leg", slot="0x86100000", base="legion")
    check(bt.templates("enemy") == ("bat", "legion") and bt.templates("shot") == ("legion_body", "zombie_soul"),
          "the template names come from the catalogue")

    def lines(e, own=None):
        x = bt.parse_enemies([dict(e, fields=own) if own is not None else e])[0]
        t = bt.manifest_text(1, [("w", "lua")], enemies=[x], fields=True)
        return [ln[len("field %s " % x["id"]):] for ln in t.splitlines() if ln.startswith("field ")], t, x
    rows = [
        (dict(bat, options={"poison_touch": True}), ["setup attributes or 0x4000"]),
        (dict(bat, options={"floor_walker": True}), ["setup collision_on set 1", "setup floor_probe set [1,1,1,1]",
                                                     "setup sensor_x set 12", "setup sensor_y set 0",
                                                     "setup body_top set -34", "setup body_left set -8",
                                                     "setup body_right set -14", "setup floor_sensor set 8",
                                                     "setup collision_mask set 0x24012",
                                                     "setup collision_mask2 set 0", "setup body_bottom set -14",
                                                     "setup sprite.ground set 1"]),
        (dict(bat, options={"floor_walker": 8.5}), None),
        (dict(bat, options={"no_collision_dying": True}), ["death_start collision_on set 0"]),
        (dict(leg, options={"hide_layers": "1-30"}), ["activate layer[0].shown set 1", "activate layer[1..30].shown set 0",
                                                      "death_beside:after layer[0].shown set 1",
                                                      "death_beside:after layer[1..30].shown set 0"]),
        (dict(leg, options={"no_corpses": True}), ["died corpse_mask or 0x1FF", "death_beside corpse_mask or 0x1FF"]),
    ]
    for e, want in rows:
        got, t, x = lines(e)
        name = list(e["options"])[0]
        if want is None:
            check(got[7] == "setup floor_sensor set 8.5" and len(got) == 12, "floor_walker 8.5: its sensor line")
            continue
        check(got == want and "option %s %s" % (x["id"], name) not in t and x["translated"] == [name],
              "F: %s gives exactly its lines, and no option line" % name)
    _g, t, x = lines(dict(bat, options={"floor_walker": True, "poison_touch": True, "no_collision_dying": True,
                                        "own_shots_only": True, "bank": "VX_A"}))
    f = [ln.split(" ", 2)[2] for ln in t.splitlines() if ln.startswith("field ")]
    check(len(f) == 14 and f[0] == "setup attributes or 0x4000" and f[1] == "setup collision_on set 1" and
          f[-1] == "death_start collision_on set 0" and "option bat own_shots_only\n" in t and
          "option bat bank VX_A\n" in t and "option bat template bat\n" in t and
          t.index("option bat bank") < t.index("field bat"),
          "Skeleton Bomber's 14 lines in F's order, after the kept option lines (template, own_shots_only, bank)")
    legacy = bt.manifest_text(1, [("w", "lua")], enemies=[x])
    check("field " not in legacy and "option bat floor_walker\n" in legacy and "option bat poison_touch\n" in legacy,
          "without the mark: today's option lines, no field lines")
    got, _t, x = lines(dict(leg, options={"no_corpses": True}),
                       ["died:after corpse_mask clear 0x1", "after_think corpse_mask copy attributes",
                        "death_beside   layer[0..30].shown   set 0", "setup attributes set 0x10"])
    check(got == ["died corpse_mask or 0x1FF", "death_beside corpse_mask or 0x1FF", "died:after corpse_mask clear 0x1",
                  "after_think corpse_mask copy attributes", "death_beside layer[0..30].shown set 0",
                  "setup attributes set 0x10"] and x["own_fields"] == 4,
          "own field lines after the translated ones, spaces normalised")
    check(refused(bt.manifest_text, 1, [("w", "lua")], enemies=[x]),
          "own field lines without the mark: refused at the start")
    ok_lines = ["setup floor_probe[2] set 3", "setup floor_probe set 1", "died collision_on set 255",
                "after_think sensor_x copy sensor_y", "died sensor_x copy sensor_y -1.5", "setup body_top set -1e3",
                "after_think sprite.pos copy sprite.drawn_pos", "setup attributes clear 0xFFFFFFFF",
                "died collision_mask copy collision_mask2 -1", "after_think collision_on copy sprite.ground"]
    for ln in ok_lines:
        check(not refused(bt.parse_enemies, [dict(bat, fields=[ln])]), "accepted: %s" % ln)
    bad = [("setup nothing set 1", "unknown field"), ("setup corpse_mask or 1", "template legion"),
           ("never attributes set 1", "moment"), ("setup:before attributes set 1", "before"),
           ("died:middle collision_on set 1", "before"), ("setup attributes poke 1", "op"),
           ("setup collision_on set 256", "fit"), ("setup collision_on set -1", "fit"),
           ("setup sensor_x or 1", "whole-number"), ("setup floor_probe set [1,1,1]", "values"),
           ("setup floor_probe set [1,1,1,1,1]", "values"), ("setup floor_probe[4] set 1", "element"),
           ("setup floor_probe[1..2] set 1", "field name"), ("setup sensor_x copy attributes", "copy"),
           ("setup sensor_x copy sensor_y 1", "setup and activate"), ("after_think floor_probe copy floor_probe 1", "one-element"),
           ("setup attributes set", "one value"), ("setup attributes set 1 2", "one value"), ("setup attributes", "moment"),
           ("setup attributes set 0x1G", "whole number"), ("setup sensor_x set nan", "number"),
           ("setup sensor_x set 1e39", "fit"), ("setup attributes set 010", "leading zeros"),
           ("setup floor_probe set [01,1,1,1]", "leading zeros"), ("setup attributes set 0X10", "whole number"),
           ("after_think floor_probe[1] copy floor_probe[2]", "whole fields"),
           ("after_think floor_probe[1] copy sprite.ground", "whole fields"),
           ("setup sensor_x set 3.5e38", "fit"), ("setup attributes set " + "1" * 200, "whole number"), ("setup attributes set 1\nx", "ASCII"), (7, "ASCII")]
    for ln, part in bad:
        try:
            bt.parse_enemies([dict(bat, fields=[ln])])
            check(False, "refused: %r" % (ln,))
        except bt.BehaviourError as e:
            check(part in str(e), "refused: %r (%s)" % (ln, e))
    for ln, part in (("activate layer[0..31].shown set 0", "indexes 0-30"), ("activate layer.shown set 0", "array"),
                     ("activate layer[3].shown or 2", ""), ("activate layer[0..5].shown copy layer[6..30].shown", "copy"),
                     ("activate layer[0..5].shown copy layer[6..11].shown", "array"),
                     ("activate layer[2].shown copy layer[3].shown", "array"),
                     ("activate lay[0]er.shown set 1", "field name"), ("activate layer[3]shown set 1", "field name")):
        try:
            bt.parse_enemies([dict(leg, fields=[ln])])
            check(part == "", "legion: %r%s" % (ln, "" if part == "" else " refused"))
        except bt.BehaviourError as e:
            check(part and part in str(e), "legion refuses %r (%s)" % (ln, e))
    check(refused(bt.parse_enemies, [dict(plain, fields=["setup sensor_x set 1"])]),
          "a template field with no base is refused")
    check(not refused(bt.parse_enemies, [dict(plain, fields=["setup attributes or 0x4000"])]),
          "a base-catalogue field needs no template")
    check(refused(bt.parse_enemies, [dict(bat, fields="setup attributes set 1")]), "fields is a list")
    ent = {"id": "x" * 40, "slot": 0x86000000, "instead": False, "shot": False, "options": [], "own_fields": 1}
    check(refused(bt.manifest_text, 1, [("w", "lua")], enemies=[dict(ent, fields=["s" * 183])], fields=True) and
          not refused(bt.manifest_text, 1, [("w", "lua")], enemies=[dict(ent, fields=["s" * 182])], fields=True),
          "a field line with its id over 223 characters is refused (bh_loader.h)")
    many = bt.parse_enemies([dict(bat, fields=["setup attributes set 1"] * 500)])
    check(len(many[0]["fields"]) == 500 and bt.table_needs({"enemies": many}) == ["500 field lines of one enemy (32)"],
          "500 field lines of one enemy: read, and an engine without script-tables-any is told")
    def need(n):
        return bt.table_needs({"enemies": bt.parse_enemies([dict(bat, options={"floor_walker": True}, fields=["setup attributes set 1"] * n)])})
    check(need(21) and not need(20), "the translated lines count toward an older engine's 32")
    check(refused(bt.parse_enemies, [], what="behaviour.enemies",
                  shots=[{"id": "s", "slot": "0x86200000", "think": "beside", "fields": ["setup vel_x set 1"]}]),
          "no field lines on a shot")
    check(refused(bt.parse_enemies, [dict(plain, options={"own_shots_only": True})]) and
          not refused(bt.parse_enemies, [dict(leg, options={"own_shots_only": True})]),
          "own_shots_only needs a base, any enemy template")
    import copy
    import shutil
    import tempfile
    blk = dict(copy.deepcopy(BLOCK), enemies=[dict(bat, fields=["setup attributes or 0x4000"])])
    b = bt.parse_block(blk, set(FILES), FAMS)
    tmp = tempfile.mkdtemp(prefix="behaviourmod_f_")
    try:
        check(refused(bt.write_mods, tmp, [("m", b, FILES, False)]), "write_mods without fields: own lines refused")
        bt.write_mods(tmp, [("m", b, FILES, False)], fields=True)
        txt = open(os.path.join(tmp, "behaviour", "m", "behaviour.txt"), "rb").read().decode("ascii")
        check("field bat setup attributes or 0x4000\n" in txt, "write_mods(fields=True) writes the field lines")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    big = [dict(bat, id="e%02d-%s" % (i, "x" * 30), slot=0x86000000 + i * 0x100000,
                options={"floor_walker": True}) for i in range(8)]
    need = bt.grown_needs(bt.parse_block(dict(copy.deepcopy(BLOCK), enemies=big), set(FILES), FAMS))
    check(len(need) == 1 and "behaviour.txt" in need[0], "grown_needs: the field lines' length counts (4 KB): %r" % need)


def shots():
    print("-- shots and preloads (CotM plan parts C, D)")
    e = bt.parse_enemies([{"id": "cerbs", "slot": "0x87800000", "think": "instead", "base": "legion",
                           "preload_shots": [{"category": 11, "id": 3}, {"category": 0, "id": 0xFFFF}]}],
                         shots=[{"id": "body", "slot": "87A00000", "think": "beside", "base": "legion_body"},
                                {"id": "bolt", "slot": 0x87B00000, "think": "instead"},
                                {"id": "soul", "slot": 0x87C00000, "think": "beside", "base": "zombie_soul"}])
    check([(x["id"], x["shot"], x["preload"]) for x in e] == [("cerbs", False, [(11, 3), (0, 0xFFFF)]),
                                                              ("body", True, []), ("bolt", True, []),
                                                              ("soul", True, [])], "parsed: %r" % e)
    t = bt.manifest_text(1, [("m", "lua")], enemies=e)
    check(t.endswith("enemy cerbs 87800000 instead\noption cerbs template legion\npreload cerbs 11 3\n"
                     "preload cerbs 0 65535\nshot body 87A00000 beside\noption body template legion_body\n"
                     "shot bolt 87B00000 instead\nshot soul 87C00000 beside\noption soul template zombie_soul\n"),
          "the lines: %r" % t)

    def sh(**k):
        return [dict({"id": "s", "slot": "0x87A00000", "think": "beside"}, **k)]

    def en(**k):
        return [dict({"id": "e", "slot": "0x87800000", "think": "beside"}, **k)]
    for what, ens, s in [
            ("a shot with base bat", None, sh(base="bat")),
            ("a shot with options", None, sh(options={"poison_touch": True})),
            ("a shot with preloads", None, sh(preload_shots=[{"category": 1, "id": 1}])),
            ("a shot's id also an enemy's", en(id="s"), sh()),
            ("a shot's slot also an enemy's", en(slot="0x87A00000"), sh()),
            ("an enemy with base legion_body", en(base="legion_body"), None),
            ("an enemy with base zombie_soul", en(base="zombie_soul"), None),
            ("a preload twice", en(preload_shots=[{"category": 1, "id": 2}] * 2), None),
            ("category 12", en(preload_shots=[{"category": 12, "id": 2}]), None),
            ("a preload id over 0xFFFF", en(preload_shots=[{"category": 1, "id": 0x10000}]), None),
            ("a preload by name", en(preload_shots=["worm-shot"]), None)]:
        check(refused(bt.parse_enemies, ens, shots=s), "refused: " + what)
    for k, need in ((4, []), (5, ["5 preloaded shots for one enemy (4)"])):
        got = bt.grown_needs({"enemies": bt.parse_enemies(en(preload_shots=[{"category": 1, "id": i} for i in range(k)]))})
        check(got == need, "%d preloads: %r" % (k, got))
    for k, need in ((15, []), (16, ["17 enemies and shots (16 in one mod)"])):
        got = bt.grown_needs({"enemies": bt.parse_enemies([{"id": "e%d" % i, "slot": 0x89F00000 + i * 0x100000, "think": "beside"}
                                                           for i in range(k)], shots=sh())})
        check(got == need, "%d enemies and a shot: %r" % (k, got))
    c = bt.enemy_clashes([("a", e), ("b", [dict(e[1], id="other")])])
    check(c == {"b": "its shot other's clone slot 87A00000 is also an enemy of a"}, "a shot's slot clash: %r" % c)
    b = bt.parse_block(dict(BLOCK, shots=[{"id": "body", "slot": "0x87A00000", "think": "beside"}]), set(FILES), FAMS)
    check([x["id"] for x in b["enemies"]] == ["body"] and b["enemies"][0]["shot"], "parse_block: the block's shots")


def assets_characters():
    import json
    import shutil
    import tempfile
    print("-- assets and characters")
    a = bt.parse_assets({"sprites": [{"id": "rod", "path": "data/opd/weapon/ar/p_arsw1b.opd"},
                                     {"id": "art", "path": "data/opd/x.opd", "names": ["X", "x.opd"]}],
                         "sounds": [{"id": "voice", "bank": "data/sound/vx_nathn.xsb"},
                                    {"id": "fx", "bank": "data/sound/se_A.xsb", "wave": "data/sound/se_B.xwb"}]})
    want = {"sprites": {"rod": {"path": "data/opd/weapon/ar/p_arsw1b.opd", "names": None},
                        "art": {"path": "data/opd/x.opd", "names": ["X", "x.opd"]}},
            "sounds": {"voice": {"xsb": "data/sound/vx_nathn.xsb", "xwb": "data/sound/vx_nathn.xwb"},
                       "fx": {"xsb": "data/sound/se_A.xsb", "xwb": "data/sound/se_B.xwb"}}}
    check(bt.assets_data(a) == want, "assets_data: %r" % (bt.assets_data(a),))
    check(bt.parse_assets({"sprites": [{"id": "a", "path": "data/opd/a.opd"}],
                           "sounds": [{"id": "a", "bank": "data/sound/a.xsb"}]}),
          "a sprite and a bank may share an id (two maps)")

    def sp(**k):
        return {"sprites": [dict({"id": "a", "path": "data/opd/a.opd"}, **k)]}

    def so(**k):
        return {"sounds": [dict({"id": "a", "bank": "data/sound/a.xsb"}, **k)]}
    tx = {"textures": [{"id": "glow", "png": "files/behaviour/glow.png"}, {"id": "dot", "png": "files/art/dot.PNG"}]}
    got = bt.parse_assets(tx, names={"files/behaviour/glow.png", "files/art/dot.PNG"})
    check(got["textures"] == tx["textures"], "textures: parsed in order")
    info = {"glow": {"path": "data/opd/skill/p_tx000000.opd", "frame": 0, "w": 2, "h": 2},
            "dot": {"path": "data/opd/skill/p_tx000000.opd", "frame": 1, "w": 2, "h": 2}}
    check(bt.assets_data(got, info)["textures"] == info, "assets_data: the check's textures")
    check(refused(bt.assets_data, got) and refused(bt.assets_data, got, {"glow": info["glow"]}),
          "assets_data: textures without the check's frames are refused")
    for k, need in ((4, []), (20, ["20 sound banks (4 in one mod)"])):
        got = bt.parse_assets({"sounds": [{"id": "s%d" % i, "bank": "data/sound/b%d.xsb" % i} for i in range(k)]})
        check(len(got["sounds"]) == k and bt.grown_needs({"assets": got}) == need, "%d sound banks: %r" % (k, bt.grown_needs({"assets": got})))
    check("textures" not in bt.assets_data(bt.parse_assets({"sprites": []})), "assets_data: no textures key without them")

    def tx1(**k):
        return {"textures": [dict({"id": "a", "png": "files/behaviour/a.png"}, **k)]}
    for what, v in [("a texture not in the mod", tx1()), ("a texture outside files/", tx1(png="behaviour/a.png")),
                    ("a texture not .png", tx1(png="files/behaviour/a.bmp")), ("a texture with a bad id", tx1(id="A")),
                    ("a texture with another key", tx1(frames=2)), ("a texture without png", {"textures": [{"id": "a"}]}),
                    ("a texture id twice", {"textures": [{"id": "a", "png": "files/behaviour/a.png"}] * 2}),
                    ("%d sprites and textures" % bt.MAX_SPRITES, dict(tx1(), sprites=[{"id": "s%d" % i, "path": "data/opd/a.opd"}
                                                                     for i in range(bt.MAX_SPRITES)]))]:
        check(refused(lambda x: bt.parse_assets(x, names={"files/behaviour/a.png", "behaviour/a.png",
                                                          "files/behaviour/a.bmp"}) if what != "a texture not in the mod"
                      else bt.parse_assets(x, names=set()), v), "assets refused: " + what)
    check(bt.parse_assets(dict(tx1(), sprites=[{"id": "s%d" % i, "path": "data/opd/a.opd"} for i in range(bt.MAX_SPRITES - 1)]),
                          names={"files/behaviour/a.png"}),
          "%d sprites and textures fit (one more sprite)" % (bt.MAX_SPRITES - 1))
    for what, v in [("an unknown key", {"music": []}), ("a list", []),
                    ("upper case", sp(path="data/opd/A.opd")), ("no data/", sp(path="opd/a.opd")),
                    ("not .opd", sp(path="data/opd/a.dds")), ("dlc: form", sp(path="dlc:07/data/opd/a.opd")),
                    ("..", sp(path="data/opd/../a.opd")), ("//", sp(path="data//a.opd")),
                    ("/.", sp(path="data/.x.opd")), ("96 bytes", sp(path="data/" + "a" * 87 + ".opd")),
                    ("a bad id", sp(id="A")), ("5 names", sp(names=["a"] * 5)),
                    ("a name with a space", sp(names=["a b"])), ("a 32-byte name", sp(names=["a" * 32])),
                    ("an unknown sprite key", sp(frames=1)),
                    ("%d sprites" % (bt.MAX_SPRITES + 1),
                     {"sprites": [{"id": "s%d" % i, "path": "data/opd/a.opd"} for i in range(bt.MAX_SPRITES + 1)]}),
                    ("an id twice", {"sprites": [{"id": "a", "path": "data/opd/a.opd"}] * 2}),
                    ("banks that are no list", {"sounds": {"s": "data/sound/a.xsb"}}),
                    ("a bank not .xsb", so(bank="data/sound/a.xwb")), ("a bank elsewhere", so(bank="data/se/a.xsb")),
                    ("a bank name with -", so(bank="data/sound/a-b.xsb")),
                    ("a 41-character bank", so(bank="data/sound/%s.xsb" % ("a" * 41))),
                    ("a wave not .xwb", so(wave="data/sound/a.xsb"))]:
        check(refused(bt.parse_assets, v), "assets refused: " + what)
    check(bt.parse_assets({"sprites": [{"id": "a", "path": "data/" + "a" * 86 + ".opd"}]}), "95 bytes is taken")
    ch = {"hero": {"character": "00000000-0000-4000-8000-000000000009", "tested": 14}}
    check(bt.parse_characters(ch) == ch, "parse_characters keeps the references")
    for what, v in [("a list", []), ("empty", {}), ("a bad name", {"Hero": ch["hero"]}),
                    ("an item reference", {"h": {"character": "x", "item": "y"}}), ("no character", {"h": {"as": "id"}}),
                    ("257 characters", {"c%d" % i: ch["hero"] for i in range(257)})]:
        check(refused(bt.parse_characters, v), "characters refused: " + what)
    for n in bt.LOADER_DATA:
        check(refused(bt.parse_block, dict(BLOCK, data={n: "files/behaviour/spells.json"}), set(FILES), FAMS),
              "a data file named %s is the loader's" % n)
    b = bt.parse_block(dict(BLOCK, assets={"sprites": [{"id": "rod", "path": "data/opd/rod.opd"}]}, characters=ch),
                       set(FILES), FAMS)
    check(bt.data_names(b, True) == ["spells", "items", "assets", "characters"], "data_names: %r" % bt.data_names(b, True))
    seat = {"hero": {"uuid": "00000000-0000-4000-8000-000000000009", "name": None, "id": 14, "bit": 1 << 13,
                     "index": 13, "base": 0x85900000}}
    tmp = tempfile.mkdtemp(prefix="bhassets_")
    try:
        check(refused(bt.write_mods, tmp, [("m", b, FILES, False)]), "characters without this start's seats: refused")
        bt.write_mods(tmp, [("m", dict(b, characters_data=seat), FILES, False)])
        d = os.path.join(tmp, "behaviour", "m")
        txt = open(os.path.join(d, "behaviour.txt")).read()
        check("data spells\ndata assets\ndata characters\n" in txt, "the data lines: %r" % txt)
        check(json.load(open(os.path.join(d, "assets.json"))) == {"sprites": {"rod": {"path": "data/opd/rod.opd",
                                                                                      "names": None}}, "sounds": {}},
              "assets.json")
        check(json.load(open(os.path.join(d, "characters.json"))) == seat, "characters.json")
        bt.write_mods(tmp, [("m", dict(b, assets=None, characters=None), FILES, False)])
        check(sorted(os.listdir(d)) == ["beam.wasm", "behaviour.txt", "rod.lua", "spells.json"],
              "the loader's files go when the block has none: %r" % sorted(os.listdir(d)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def table(magic, count, first, size=4):
    import struct
    return magic.encode() + struct.pack(">IIII", 1, count, first, 0) + b"\0" * (count * size) + b"\0" * 4


def derived():
    print("-- rows derived from the mod's items, overlays and packages")
    p = {"item_slots": [{"id": "g", "uuid": "u1", "kind": "glyph"}, {"id": "a", "uuid": "u2", "kind": "armor"},
                        {"id": "w", "uuid": "u3", "kind": "weapon"}],
         "overlays": [{"id": "t", "target": "dlc:07/data/item/glyphset_dlc07.dat", "file": None,
                       "build": {"kind": "table-row", "params": {"magic": "GLYP", "first": 7, "rows": [{}, {}, {}]}}},
                      {"id": "u", "target": "dlc:07/data/item/spiritset_dlc07.dat", "file": None,
                       "build": {"kind": "table-row", "params": {"magic": "XXXX", "first": 90}}},
                      {"id": "f", "target": "dlc:08/data/item/learningset_dlc08.dat", "file": "files/l.dat",
                       "build": None},
                      {"id": "c", "target": "dlc:08/data/stage/x_set.dat", "file": None,
                       "build": {"kind": "chest-items", "params": {}}}],
         "packages": [{"id": "pk", "own": ["data/item/subweaponset_dlc17.dat", "data/opd/x.opd"],
                       "make": {"data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": {
                           "magic": "WEPN", "first": 0xA0}},
                           "data/player/x.def": {"kind": "def-clone", "params": {}}}}]}
    files = {"files/l.dat": table("LERN", 2, 25),
             "files/packages/pk/data/item/subweaponset_dlc17.dat": table("SWPN", 3, 19)}
    idx = {"u1": 12, "u2": 300, "u3": 0x91}
    got = bt.derive_rows(p, files, None, lambda it: idx[it["uuid"]])
    want = [(6, 12), (1, 0x91), (6, 8), (6, 9), (5, 26), (2, 20), (2, 21), (1, 0xA0)]
    check(got == want, "derive_rows: items (glyph 12, weapon 0x91; armour has no cast kind), the glyph recipe past 8, "
                       "the spell table's file past 26, the package's tables (%r)" % (got,))
    got = bt.derive_rows(p, files, [p["overlays"][2]], lambda it: idx[it["uuid"]])
    check(got == [(6, 12), (1, 0x91), (5, 26), (2, 20), (2, 21), (1, 0xA0)], "only the overlays that are on: %r" % got)
    got = bt.derive_rows(p, files, None, lambda it: idx[it["uuid"]],
                         lambda o: dict(o["build"]["params"], first=20) if o["id"] == "t" else o["build"]["params"])
    check((6, 20) in got and (6, 22) in got and (6, 8) not in got, "params(): this start's recipe params")
    check(bt.derive_rows(dict(p, item_slots=[dict(p["item_slots"][0])]), {}, [], lambda it: 12) ==
          [(6, 12), (1, 0xA0)], "a table file that isn't there adds nothing (the package's recipe still does)")
    check(bt.derive_rows({}, {}, None, None) == [], "a mod with nothing adds nothing")
    m = bt.merge_rows([(6, 8, True), (5, 300, False)], [(6, 8), (6, 9)])
    check(m == [(6, 8, True), (5, 300, False), (6, 9, False)], "merge_rows: listed first, a listed default kept: %r" % m)
    check(len(bt.merge_rows([(1, i, False) for i in range(60)], [(2, i) for i in range(500)])) == 560, "560 rows")
    b = bt.parse_block(BLOCK, set(FILES), FAMS)
    check(bt.fits(b, [(1, i, False) for i in range(1000)]) > 1000 * len("row 1 0\n"), "fits: 1,000 rows")
    # an engine without LISTS_FEATURE: said by list_needs, each list at its count and one past it
    check(bt.list_needs(b) == [] and bt.list_needs(b, [(1, i, False) for i in range(64)], [(13, i) for i in range(64)]) == [],
          "list_needs: nothing at 64")
    check(bt.list_needs(b, [(1, i, False) for i in range(65)], [(13, i) for i in range(70)]) ==
          ["65 skill rows (64)", "70 consumable items (64)"], "list_needs: rows past 64")
    many = dict(b, data=[{"name": "d%d" % i} for i in range(33)], spawn=["k%d" % i for i in range(33)],
                motions=[{"base": "charlotte", "action": i, "anim": 1} for i in range(17)])
    check(bt.list_needs(many) == ["33 data files (32)", "33 enemies to spawn (32)", "17 changed motions (16)"],
          "list_needs: data files, spawn and motion lines: %r" % bt.list_needs(many))
    full = dict(b, data=[{"name": "d%d" % i} for i in range(32)])
    check(bt.list_needs(full) == [] and bt.list_needs(full, characters=True) == ["33 data files (32)"],
          "list_needs: the Mod Loader's characters file counts")
    check(len(bt.parse_spawn(["k%d" % i for i in range(300)])) == 300, "300 spawn kinds")
    # any number of scripts, binary files and pure functions; an engine without COUNTS_FEATURE: count_needs
    wide = dict(BLOCK, scripts=[{"id": "s%d" % i, "lua": BLOCK["scripts"][0]["lua"]} for i in range(99)] +
                [{"id": "w", "wasm": "files/behaviour/w.wasm"}],
                bins={"b%d" % i: "files/behaviour/t.bin" for i in range(20)},
                pure=[{"id": "p%d" % i, "script": "w", "kind": "damage_formula", "export": "dmg"} for i in range(9)])
    wide = bt.parse_block(wide, set(FILES) | {"files/behaviour/w.wasm", "files/behaviour/t.bin"}, FAMS)
    check(bt.count_needs(wide) == ["100 scripts (16)", "20 binary files (8)", "9 pure functions (8)"] and bt.count_needs(b) == [],
          "count_needs: %r" % bt.count_needs(wide))
    # one character's data, and textures: char_needs
    big = dict(b, assets={"textures": [{}] * 40}, char_counts={"a": {"motions": 311, "commands": 64}, "b": {"motions": 5}},
               characters={"a": {"host": "simon", "held": [{}] * 4, "hurt": [{}] * 9}, "b": {"host": "soma", "held": [{}] * 5, "borrow": [{}] * 8}})
    check(bt.char_needs(big) == ["5 held rules of one character (4)", "9 hurt rules of one character (8)", "311 motions of one character (128)",
                                 "64 commands of one character (32)", "40 textures (16)"] and bt.char_needs(b) == [],
          "char_needs: %r" % bt.char_needs(big))
    moves = dict(b, characters={"a": {"host": "simon", "borrow": [
        {"name": "m", "fields": {str(4 * k): 0 for k in range(40)}, "remap": {str(k): 1 for k in range(1, 54)}}]}, "b": {"host": "soma"}})
    check(bt.table_needs(moves) == ["40 fields of one borrowed move (8)", "53 remaps of one borrowed move (8)"] and
          bt.table_needs(b) == [], "table_needs: %r" % bt.table_needs(moves))
    # held rules past the 16 an engine without HELD_FEATURE takes, and several for one state
    spin = dict(b, characters={"a": {"host": "simon", "held": [{"state": 2 + i % 5} for i in range(300)]}, "b": {"host": "soma"}})
    few = dict(b, characters={"a": {"host": "simon", "held": [{"state": 2 + i} for i in range(16)]}})
    check(bt.held_needs(spin) == ["300 held rules of one character (16)", "60 held rules for one state (1)"] and
          bt.held_needs(spin, False) == ["60 held rules for one state (1)"] and bt.held_needs(few) == bt.held_needs(b) == [],
          "held_needs: %r" % bt.held_needs(spin))
    text = bt.manifest_text(1, [(x["id"], x["kind"]) for x in wide["scripts"]], bins=[x["name"] for x in wide["bins"]],
                            pure=bt.pure_lines(wide))
    check(text.count("lua s") == 99 and text.count("bin b") == 20 and text.count("pure p") == 9, "all of them in behaviour.txt")
    import tempfile
    from hodlib import levelscript
    lv = {"id": "level-x", "title": "X", "lua": b"".join(b"--@spawn k%d\n" % i for i in range(40)), "chapter": 40, "uuid": "00000000-0000-4000-8000-0000000000aa"}
    for lists, n in ((False, 32), (True, 40)):
        with tempfile.TemporaryDirectory() as d:
            said = []
            levelscript.write(d, [lv], "", said.append, spawn_lines=True, lists=lists)
            with open(os.path.join(d, "behaviour", "level-x", "behaviour.txt"), encoding="ascii") as f:
                got = [x for x in f if x.startswith("spawn ")]
            check(len(got) == n and len(said) == (not lists) and all("k32, k33" in x for x in said),
                  "a level script's 40 kinds, lists=%s: %d (%r)" % (lists, len(got), said))
    check(len(bt.parse_motions([{"base": "charlotte", "action": i, "anim": 1} for i in range(200)])) == 200 and
          len(bt.motion_lines([("charlotte", i, 1) for i in range(200)])) == 200, "200 motions")


def wasm_files():
    print("-- .wasm files pass wasmcheck")
    b = bt.parse_block(BLOCK, set(FILES), FAMS)
    bad = bt.WASM_HEAD + b"\x01\x04\x01\x60\x00\x00" + b"\x02\x08\x01\x03env\x01f\x00\x00"   # (an import from "env")
    try:
        bt.check_files(b, dict(FILES, **{"files/behaviour/beam.wasm": bad}))
        check(False, "an import from env refused")
    except bt.BehaviourError as e:
        check(str(e).startswith("files/behaviour/beam.wasm: ") and "other than \"hod\"" in str(e), "the reason: %s" % e)
    bt.check_files(b, FILES)
    check(True, "an empty module is taken (and cached)")


def built_files():
    """Audit C3: behaviour data and bins carried or made by a resource recipe (bin lines, sizes, the start's bytes,
    hodmod's build checks, the run's outputs served)."""
    import copy
    import hashlib
    import shutil
    import tempfile
    import types
    from hodlib import hodmod, resrecipes
    print("-- behaviour data and bins made by a recipe (audit C3)")
    sha = "ab" * 32
    spells = {"build": {"kind": "sotn-shield-spells", "params": {}, "output": "shield-rod.dat"}, "sha256": sha.upper()}
    art = {"build": {"kind": "sotn-familiar-art", "params": {"behaviour": True}, "output": "art.json"}, "sha256": sha}
    files = dict(FILES, **{"files/behaviour/t.bin": b"\x01\x02"})
    blk = dict(copy.deepcopy(BLOCK), data={"spells": "files/behaviour/spells.json", "art": art},
               bins={"t": "files/behaviour/t.bin", "spells": spells})
    b = bt.parse_block(blk, set(files), FAMS)
    check(b["data"][1] == {"name": "art", "build": art["build"], "sha256": sha} and
          b["bins"] == [{"name": "t", "file": "files/behaviour/t.bin"},
                        {"name": "spells", "build": spells["build"], "sha256": sha}], "parse_block: %r" % b["bins"])
    check(bt.parse_block(BLOCK, set(FILES), FAMS)["bins"] == [], "no bins")
    for k, v in [("bins", {"t": "files/behaviour/spells.json"}), ("bins", {"t": "files/behaviour/x.bin"}),
                 ("bins", {"B": "files/behaviour/t.bin"}), ("bins", []),
                 ("bins", {"t": {"build": {}, "sha256": "12"}}), ("bins", {"t": {"build": {}}}),
                 ("bins", {"t": {"build": [], "sha256": sha}}), ("data", {"a": dict(art, extra=1)}),
                 ("data", {"items": art})]:
        x = dict(copy.deepcopy(BLOCK), **{k: v})
        check(refused(bt.parse_block, x, set(files), FAMS), "parse_block refuses %s=%r" % (k, v))
    text = bt.manifest_text(1, [("rod", "lua")], ["spells"], bins=["t", "spells"])
    check(text == "api 1\nlua rod\ndata spells\nbin t\nbin spells\n", "bin lines: %r" % text)
    for bad in (["t", "t"], ["T"]):
        check(refused(bt.manifest_text, 1, [("rod", "lua")], bins=bad), "manifest_text refuses bins %r" % bad)
    bt.fits(b)
    bt.check_files(b, files)   # (the built ones: at the start)
    check(refused(bt.check_files, b, dict(files, **{"files/behaviour/t.bin": b"x" * (bt.BIN_MAX + 1)})),
          "carried bins over 32 MB refused")
    tmp = tempfile.mkdtemp()
    try:
        built = {"data": {"art": b'{"frames": [1, 2]}'}, "bins": {"spells": b"\0\1\2\3"}}
        bt.write_mods(tmp, [("m", dict(b, built=built), files, False)])
        folder = os.path.join(tmp, "behaviour", "m")
        with open(os.path.join(folder, "behaviour.txt")) as f:
            txt = f.read()
        got = {}
        for n in os.listdir(folder):
            with open(os.path.join(folder, n), "rb") as f:
                got[n] = f.read()
        check("data art\n" in txt and "bin t\nbin spells\n" in txt, "behaviour.txt: %r" % txt)
        check(got.get("art.json") == built["data"]["art"] and got.get("spells.bin") == b"\0\1\2\3" and
              got.get("t.bin") == b"\x01\x02" and got.get("spells.json") == FILES["files/behaviour/spells.json"],
              "written files: %r" % sorted(got))
        check(refused(bt.write_mods, tmp, [("m", dict(b, built={"data": built["data"]}), files, False)]),
              "a bin not made this start refused")
        check(refused(bt.write_mods, tmp, [("m", dict(b, built=dict(built, data={"art": b"{x"})), files, False)]),
              "a made data file that isn't JSON refused")
        check(refused(bt.write_mods, tmp, [("m", dict(b, built=dict(built, bins={"spells": b"x" * (bt.BIN_MAX + 1)})),
                                            files, False)]), "made bins over 32 MB refused")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # hodmod: a build's kind, needs and output kind
    needs = ["behaviour", "resources", "sotn-convert"]
    hb = copy.deepcopy(b)
    hb["data"] = hb["data"][:1]   # (no kind makes a "data" output yet: ROM recipes part 3's art.json)
    hodmod._behaviour_builds(hb, needs)
    check(hb["bins"][1]["build"] == {"kind": "sotn-shield-spells", "params": {}, "output": "shield-rod.dat"},
          "a bin from a feature output: %r" % hb["bins"][1])
    check(hodmod.behaviour_builds({"behaviour": hb}) == [("behaviour bins spells", hb["bins"][1]["build"])],
          "behaviour_builds")
    for what, entry, nd, part in [
            ("a data file from a feature output", ("data", spells), needs, "not one for a behaviour data"),
            ("a game file", ("bins", {"build": {"kind": "sotn-shield-spells", "params": {},
                                                "output": "T_SFNOTICE.CSR"}, "sha256": sha}), needs, "not one for"),
            ("no capability", ("bins", spells), ["behaviour", "resources"], "without naming"),
            ("not a resource recipe", ("bins", {"build": {"kind": "table-row", "params": {}, "output": "x"},
                                               "sha256": sha}), needs, "resource recipe"),
            ("an unknown output", ("bins", {"build": dict(spells["build"], output="nope.dat"), "sha256": sha}), needs,
             "")]:
        x = copy.deepcopy(BLOCK)
        x[entry[0]] = {"q": entry[1]}
        try:
            hodmod._behaviour_builds(bt.parse_block(x, set(files), FAMS), nd)
            check(False, "refused: " + what)
        except hodmod.PatchError as e:
            check(part in str(e), "refused: %s (%s)" % (what, e))

    # the capability is recipe_capability(kind, parsed params) (a generic kind's is its ROM's, not RECIPES[kind])
    keep_cap = hodmod.recipe_capability
    seen = []
    hodmod.recipe_capability = lambda kind, params: seen.append((kind, params)) or "x-convert"
    try:
        x = copy.deepcopy(BLOCK)
        x["bins"] = {"q": spells}
        try:
            hodmod._behaviour_builds(bt.parse_block(x, set(files), FAMS), needs)
            check(False, "a capability from recipe_capability that is not in needs is refused")
        except hodmod.PatchError as e:
            check("x-convert" in str(e) and seen and seen[0][0] == "sotn-shield-spells" and seen[0][1] == {},
                  "capability asked with the parsed params: %s" % e)
        hodmod._behaviour_builds(bt.parse_block(x, set(files), FAMS), needs + ["x-convert"])
        check(True, "and accepted when named")
    finally:
        hodmod.recipe_capability = keep_cap

    # the run: its output is served (claimed) and the start's bytes come from it
    dat = b"spell data"
    real = (resrecipes.made, resrecipes.is_game)
    resrecipes.made = lambda kind, p, src, read, out_dir=None, files=None: ({"shield-rod.dat": dat}, {})
    resrecipes.is_game = lambda kind: True
    try:
        pm = {"overlays": [], "features": [], "packages": [], "behaviour": hb, "resources": None}
        patch = types.SimpleNamespace(m=pm, files=files)
        notes, bdata = [], {}
        hodmod._overlays(patch, {}, None, hodmod.Stack(None), None, notes, runs={}, feature_ids=["behaviour"],
                         bdata=bdata)
        check(bdata == {"bins": {"spells": dat}}, "the bin's bytes from the run: %r" % bdata)
        check(len(notes) == 1 and "spells" in notes[0], "sha256 differs: a note (%r)" % notes)
        hb["bins"][1]["sha256"] = hashlib.sha256(dat).hexdigest()
        notes, bdata = [], {}
        hodmod._overlays(patch, {}, None, hodmod.Stack(None), None, notes, runs={}, feature_ids=[], bdata=bdata)
        check(bdata == {} and notes == [], "no behaviour this start: nothing made")
        hodmod._overlays(patch, {}, None, hodmod.Stack(None), None, notes, runs={}, feature_ids=["behaviour"],
                         bdata=bdata)
        check(bdata == {"bins": {"spells": dat}} and notes == [], "tested sha256: no note")
        resrecipes.made = lambda kind, p, src, read, out_dir=None, files=None: (
            {"shield-rod.dat": dat, "T_SFNOTICE.CSR": b"x"}, {})
        try:
            hodmod._overlays(patch, {}, None, hodmod.Stack(None), None, [], runs={}, feature_ids=["behaviour"],
                             bdata={})
            check(False, "an output nobody serves is refused")
        except hodmod.PatchError as e:
            check("T_SFNOTICE.CSR" in str(e), "an output nobody serves is refused (%s)" % e)
    finally:
        resrecipes.made, resrecipes.is_game = real


def hodmod_side():
    from hodlib import charseats, hodmod
    exe = gamefiles.TEST_EXE
    print("-- the .hodmod: derived rows, character references (hodmod)")
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    u9 = "00000000-0000-4000-8000-000000000009"
    lua = {"files/behaviour/rod.lua": LUA}
    bh = {"api": 1, "scripts": [{"id": "rod", "lua": "files/behaviour/rod.lua"}], "families": ["harmonyrecomp"],
          "characters": {"hero": {"character": u9, "tested": 14, "name": "Nine"}},
          "rows": [{"kind": 1, "index": 0xA1, "default": "native"}]}
    recipe = {"kind": "table-row", "params": {"from": "data/player/weaponset.dat", "magic": "WEPN", "version": 3,
                                              "size": 150, "first": 0xA0, "rows": [{"row": 65}, {"row": 65}]}}
    pk = {"id": "rods", "title": "Rods", "built_package": 19, "uuid": "00000000-0000-4000-8000-00000000000a",
          "make": {"data/item/weaponset_dlc19.dat": recipe}}
    m = {"format": "hodmod", "format_version": 1, "id": "rods", "uuid": "11111111-1111-4111-8111-111111111111", "version": 1, "title": "Rods",
         "uuid": "00000000-0000-4000-8000-00000000000b", "needs": ["behaviour", "packages"], "behaviour": bh,
         "packages": [pk]}
    m.update(gamefiles.old_builds())
    p = hodmod.Patch(hodmod.build_patch(m, lua))
    check(p.m["behaviour"]["characters"] == bh["characters"], "the block keeps its character references")
    rows = bt.merge_rows(p.m["behaviour"]["rows"], hodmod.behaviour_rows(p, None, None))
    check(rows == [(1, 0xA1, True), (1, 0xA0, False)], "the package's weapon rows: 0xA0 added, 0xA1 listed native "
                                                       "(%r)" % rows)
    for what, ch, part in [("as in a reference", {"h": {"character": u9, "tested": 14, "as": "bit"}}, "character, name"),
                           ("another mod's character without tested", {"h": {"character": u9}}, "tested"),
                           ("a name, not a uuid", {"h": {"character": "nine"}}, "uuid")]:
        try:
            hodmod.Patch(hodmod.build_patch(dict(m, behaviour=dict(bh, characters=ch)), lua))
            check(False, "refused: " + what)
        except hodmod.PatchError as e:
            check(part in str(e), "refused: %s (%s)" % (what, e))
    big = {"kind": "table-row", "params": dict(recipe["params"], rows=[{"row": 65}] * 32)}
    sub = {"kind": "table-row", "params": {"from": "data/player/subweaponset.dat", "magic": "SWPN", "version": 3,
                                           "size": 70, "first": 30, "rows": [{"row": 1}] * 32}}
    p65 = hodmod.Patch(hodmod.build_patch(dict(m, behaviour=dict(bh, rows=[{"kind": 5, "index": 300}]),   # (+ 64)
                                             packages=[dict(pk, make={"data/item/weaponset_dlc19.dat": big,
                                                                         "data/item/subweaponset_dlc19.dat": sub})]),
                                        lua))
    rows = bt.merge_rows(p65.m["behaviour"]["rows"], hodmod.behaviour_rows(p65, None, None))
    check(len(rows) == 65 and bt.list_needs(p65.m["behaviour"], rows) == ["65 skill rows (64)"],
          "a mod whose tables add 65 rows is read, and an older engine's need said")
    # hod.modify_item: a .hodmod naming a data file `items` (the Mod Loader's, read as its declared items) is refused
    # when read; a script naming modify_item is found (the Mod Loader's notice and saves backup)
    for name in bt.LOADER_DATA:
        try:
            hodmod.Patch(hodmod.build_patch(dict(m, behaviour=dict(bh, data={name: "files/behaviour/x.json"})),
                                            dict(lua, **{"files/behaviour/x.json": b"{}"})))
            check(False, "a .hodmod's data file named %s is refused" % name)
        except hodmod.PatchError as e:
            check("the Mod Loader's own data file" in str(e), "a .hodmod's data file named %s: %s" % (name, e))
    check(not bt.grants_items(p.m["behaviour"], p.files), "grants_items: a script without modify_item")
    pg = hodmod.Patch(hodmod.build_patch(m, {"files/behaviour/rod.lua": LUA + b"\nhod.modify_item(nil, 1, 1)\n"}))
    check(bt.grants_items(pg.m["behaviour"], pg.files), "grants_items: a script naming modify_item")
    po = hodmod.Patch(hodmod.build_patch(dict(m, behaviour=dict(bh, items={"potion": {"official": 2,
                                                                                     "kind": "consumable"}})),
                                         {"files/behaviour/rod.lua": LUA + b"\nhod.modify_item(nil, 1, 1)\n"}))
    check(po.m["behaviour"]["items"] == {"potion": {"official": 2, "kind": "consumable"}} and
          bt.grants_items(po.m["behaviour"], po.files), "an official item entry reads; the grant notice applies")
    if not os.path.isfile(exe):
        print("(no older PC build here: check() was skipped)")
        return
    caps = set(hodmod.CAPABILITIES)
    r = hodmod.check(p, exe, None, None, caps)
    got = (r.get("plan") or {}).get("behaviour") or {}
    check(r["status"] != "incompatible" and got.get("rows") == [(1, 0xA1, True), (1, 0xA0, False)] and
          got.get("characters") == {"hero": {"uuid": u9, "name": "Nine", "id": 14, "bit": 1 << 13, "index": 13,
                                             "base": charseats.BASES[14]}},
          "check(): the rows and the tested seat 14 (%s, %r)" % (r["reason"], got))
    seats = charseats.assign([("00000000-0000-4000-8000-0000000000ff", "Other",
                               [{"uuid": u9, "name": "Nine", "seat": None, "pin": None}])])
    r = hodmod.check(p, exe, None, None, caps, seats=seats)
    got = ((r.get("plan") or {}).get("behaviour") or {}).get("characters") or {}
    check(r["status"] != "incompatible" and got.get("hero", {}).get("id") == 12,
          "check(seats=): this start's seat 12, the lowest free (%s, %r)" % (r["reason"], got))
    r = hodmod.check(p, exe, None, None, caps, seats=charseats.Seats())
    check(r["status"] == "incompatible" and "has no seat on this start" in r["reason"],
          "the character's mod off: incompatible (%s)" % r["reason"])
    # its own character beside another mod's, two references (round 1: the seats' names in check() kept apart)
    own = "00000000-0000-4000-8000-000000000003"
    dfn = "data/player/player_test13.def"
    clone = {"kind": "def-clone", "params": {"from": "dlc:15/data/player/player_simon.def", "from_sha256": "0" * 64,
                                             "size": 164, "check": [], "set": [[4, "u32", 13]]}}
    m2 = dict(m, packages=[dict(pk, make=dict(pk["make"], **{dfn: clone}))],
              characters=[{"uuid": own, "name": "Own", "package": "rods", "def": dfn}],
              behaviour=dict(bh, characters={"me": {"character": own}, "hero": bh["characters"]["hero"]}))
    p2 = hodmod.Patch(hodmod.build_patch(m2, lua))
    for sts, what in [(None, "no seats"), (charseats.assign([(m2["uuid"], "Rods", [{"uuid": own, "name": "Own",
                                                                                     "seat": None, "pin": None}]),
                                                             ("00000000-0000-4000-8000-0000000000ff", "Other",
                                                              [{"uuid": u9, "name": "Nine", "seat": 14,
                                                                "pin": None}])]), "this start's seats")]:
        real = hodmod.package_dlc
        hodmod.package_dlc = lambda patch: []   # (Simon's DLC, the def-clone's source, needn't be here for this)
        try:
            r = hodmod.check(p2, exe, None, None, caps, seats=sts)
        finally:
            hodmod.package_dlc = real
        got = ((r.get("plan") or {}).get("behaviour") or {}).get("characters") or {}
        check(r["status"] != "incompatible" and got.get("me", {}).get("id") == 12 and
              got.get("hero", {}).get("id") == 14,
              "own character 12 (the lowest free) and another's 14 (%s: %s, %r)" % (what, r["reason"], got))

if __name__ == "__main__":
    main()
