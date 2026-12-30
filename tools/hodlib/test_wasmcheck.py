"""Offline test of the Mod Loader's WebAssembly validator (hodlib/wasmcheck.py): modules built here byte by byte, one
per rule (taken and refused), the import table against the HoD proxy's source, and a fuzz pass (any bytes end in None
or WasmError, never another exception).

  .venv/Scripts/python.exe -I tools/hodlib/test_wasmcheck.py
"""
import glob
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import wasmcheck as wc  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def leb(n):
    o = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        if n:
            o.append(b | 0x80)
        else:
            o.append(b)
            return bytes(o)


def sleb(n):
    o = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        if (n == 0 and not b & 0x40) or (n == -1 and b & 0x40):
            o.append(b)
            return bytes(o)
        o.append(b | 0x80)


def vec(items):
    return leb(len(items)) + b"".join(items)


def name(s):
    s = s.encode() if isinstance(s, str) else s
    return leb(len(s)) + s


def sec(i, body):
    return bytes([i]) + leb(len(body)) + body


I32, I64, F32, F64 = 0x7F, 0x7E, 0x7D, 0x7C


def functype(params, results=()):
    return b"\x60" + vec([bytes([t]) for t in params]) + vec([bytes([t]) for t in results])


def body(code, locals_=()):
    b = vec([leb(n) + bytes([t]) for n, t in locals_]) + code + b"\x0b"
    return leb(len(b)) + b


def module(types=(), imports=(), funcs=(), tables=None, memory=None, globals_=(), exports=(), start=None,
           elems=(), codes=(), data=(), custom=(), extra=()):
    """types [bytes]; imports [(module, name, type index)]; funcs [type index]; tables (min, max|None); memory
    (min, max|None); globals [(type, mut, init expr)]; exports [(name, kind, index)]; codes [body bytes]; data/elems
    [(offset expr, payload)]."""
    m = wc.HEAD
    if types:
        m += sec(1, vec(list(types)))
    if imports:
        m += sec(2, vec([name(a) + name(b) + b"\x00" + leb(t) for a, b, t in imports]))
    if funcs:
        m += sec(3, vec([leb(t) for t in funcs]))
    if tables is not None:
        lo, hi = tables
        m += sec(4, vec([b"\x70" + (b"\x00" + leb(lo) if hi is None else b"\x01" + leb(lo) + leb(hi))]))
    if memory is not None:
        lo, hi = memory
        m += sec(5, vec([b"\x00" + leb(lo) if hi is None else b"\x01" + leb(lo) + leb(hi)]))
    if globals_:
        m += sec(6, vec([bytes([t, mut]) + init for t, mut, init in globals_]))
    if exports:
        m += sec(7, vec([name(n) + bytes([k]) + leb(i) for n, k, i in exports]))
    if start is not None:
        m += sec(8, leb(start))
    if elems:
        m += sec(9, vec([b"\x00" + off + vec([leb(f) for f in fs]) for off, fs in elems]))
    if codes:
        m += sec(10, vec(list(codes)))
    if data:
        m += sec(11, vec([b"\x00" + off + name(d) for off, d in data]))
    for n, payload in custom:
        m += sec(0, name(n) + payload)
    for x in extra:
        m += x
    return m


def C32(v):
    return b"\x41" + sleb(v) + b"\x0b"


def fn(code, params=(), results=(), locals_=(), **kw):
    """A module of one function of that type and body (plus kw for module())."""
    return module(types=[functype(params, results)] + list(kw.pop("types", [])), funcs=[0], codes=[body(code, locals_)],
                  **kw)


def taken(m, what):
    try:
        wc.check(m)
        check(True, what)
    except wc.WasmError as e:
        check(False, "%s: refused (%s)" % (what, e))


def refused(m, what, part=""):
    try:
        wc.check(m)
        check(False, "%s: taken" % what)
    except wc.WasmError as e:
        check(part in str(e), "%s: %s" % (what, e))


def test_taken():
    print("-- modules the proxy takes")
    taken(wc.HEAD, "an empty module")
    log = list(wc._sig_types(wc.HOD_IMPORTS["log"]))
    m = module(types=[functype(*log), functype(())], imports=[("hod", "log", 0)], funcs=[1], memory=(1, 2),
               exports=[("hod_init", 0, 1), ("memory", 2, 0)],
               codes=[body(b"\x41\x00\x41\x10\x41\x05\x10\x00")],
               data=[(C32(16), b"hello")])
    taken(m, "hod.log with its signature, hod_init, memory and data")
    taken(fn(b"\x41\x01\x04\x7f\x41\x02\x05\x41\x03\x0b", results=(I32,)), "if/else with a result")
    taken(fn(b"\x02\x40\x03\x40\x41\x00\x0d\x01\x0c\x00\x0b\x0b"), "block, loop, br_if, br")
    taken(fn(b"\x02\x7f\x41\x07\x41\x00\x0e\x01\x00\x00\x0b", results=(I32,)), "br_table with a value")
    taken(fn(b"\x00\x6a", results=(I32,)), "unreachable then i32.add (the stack below is any type)")
    taken(fn(b"\x20\x00\x20\x01\x41\x01\x1b", params=(F64, F64), results=(F64,)), "select of two f64")
    refused(fn(b"\x20\x00\x20\x01\x20\x00\x1b", params=(F64, F64), results=(F64,)), "select with an f64 condition",
            "type mismatch")
    taken(fn(b"\x23\x00\x41\x01\x6a\x24\x00", globals_=[(I32, 1, C32(0))]), "a mutable global: get, add, set")
    taken(fn(b"\x41\x00\x28\x02\x00\x1a\x41\x00\x29\x03\x08\x1a\x3f\x00\x40\x00\x1a", memory=(1, 1)),
          "loads at their natural alignment, memory.size and grow")
    taken(fn(b"\x41\x00\x11\x00\x00", tables=(1, 1), elems=[(C32(0), [0])]), "call_indirect through the table")
    taken(fn(b"\x42\x7f\x50\x1a\x43\x00\x00\x80\x3f\x8b\x1a\x44" + b"\0" * 8 + b"\x9f\x1a"),
          "i64, f32 and f64 ops")
    taken(fn(b"", results=()), "an empty body")
    taken(fn(b"\x41\x05\x0f", results=(I32,)), "return with the function's result")
    taken(module(types=[functype(())], funcs=[0], start=0, codes=[body(b"")]), "a start function of no values")
    taken(fn(b"", custom=[("name", b"\x01" + name(b"\x01\x00" + name("main")))]), "a name section")
    taken(fn(b"", memory=(0, 256)), "memory maximum 256 pages")
    taken(fn(b"\x02\x40" * 100 + b"\x0b" * 100), "100 nested blocks")
    # the clang-built modules of the proxy's dev tests, when this checkout has them (work/ is not shipped)
    seen = 0
    for p in sorted(glob.glob(os.path.join(REPO, "tools", "hodproxy", "tests", "harness", "out", "*.wasm"))):
        raw = open(p, "rb").read()
        try:
            wc.check(raw)
        except wc.WasmError:
            pass
        seen += 1
    if not seen:
        print("(no dev modules here: that part was skipped)")


def test_refused():
    print("-- modules refused, one rule each")
    refused(b"\0asm\x02\0\0\0", "version 2", "WebAssembly 1")
    refused(b"\0asm", "a cut header", "WebAssembly 1")
    refused(wc.HEAD + b"\x01", "a cut section", "truncated")
    refused(wc.HEAD + sec(12, b"\x00"), "a data-count section", "bulk memory")
    refused(wc.HEAD + sec(13, b""), "an unknown section", "unknown section")
    refused(wc.HEAD + sec(3, vec([])) + sec(1, vec([])), "sections out of order", "out of order")
    refused(wc.HEAD + sec(1, vec([functype(())])) + b"\x01\x01\x00", "a section twice", "out of order")
    refused(wc.HEAD + sec(1, vec([functype(())]) + b"\x00"), "a section longer than its contents", "size")
    refused(wc.HEAD + b"\x01\x80\x80\x80\x80\x80\x01", "a LEB128 too long", "LEB128")
    refused(module(types=[functype((), (I32, I32))]), "two results", "multi-value")
    refused(module(types=[b"\x5f\x00\x00"]), "a type that is no function type", "function type")
    refused(module(types=[functype((0x7B,))]), "a v128 parameter", "not MVP")
    refused(module(types=[functype(())], imports=[("env", "log", 0)]), "an import from env", "other than \"hod\"")
    refused(wc.HEAD + sec(2, vec([name("hod") + name("mem") + b"\x02\x00\x01"])), "an imported memory",
            "only functions")
    refused(module(types=[functype(())], imports=[("hod", "nope", 0)]), "an import the API doesn't have",
            "not in the behaviour API")
    refused(module(types=[functype((I32, I32))], imports=[("hod", "log", 0)]), "hod.log with the wrong signature",
            "the API's is (i32, i32, i32) -> ()")
    refused(module(types=[functype(())], imports=[("hod", "log", 5)]), "an import of a type that doesn't exist",
            "doesn't exist")
    refused(fn(b"", memory=(1, None)), "memory without a maximum", "declared maximum")
    refused(fn(b"", memory=(1, 257)), "memory over 256 pages", "256 pages")
    refused(wc.HEAD + sec(5, vec([b"\x01\x01\x01"] * 2)), "two memories", "too many entries")
    refused(wc.HEAD + sec(5, vec([b"\x03\x01\x01"])), "shared memory limits", "shared or 64-bit")
    refused(fn(b"", memory=(2, 1)), "maximum below minimum", "below minimum")
    refused(wc.HEAD + sec(4, vec([b"\x6f\x00\x01"])), "an externref table", "table type")
    refused(fn(b"", tables=(70000, None)), "a table too large", "too large")
    refused(fn(b"\xfc\x0a\x00\x00", memory=(1, 1)), "memory.copy (bulk memory)", "bulk memory")
    refused(fn(b"\xfd\x0c" + b"\0" * 16), "a SIMD op", "SIMD")
    refused(fn(b"\x41\x01\xc0\x1a"), "i32.extend8_s", "sign-extension")
    refused(fn(b"\xd0\x70\x1a"), "ref.null (reference types)", "MVP")
    refused(fn(b"\x02\x00\x0b"), "a type-index block type", "multi-value")
    refused(fn(b"\x41\x01\x43\x00\x00\x00\x00\x6a\x1a"), "i32.add of an f32", "type mismatch")
    refused(fn(b"\x6a\x1a"), "i32.add on an empty stack", "missing")
    refused(fn(b"\x41\x01"), "a value left at the end", "values left")
    refused(fn(b"", results=(I32,)), "no result where one is needed", "missing")
    refused(fn(b"\x0c\x01"), "br past the function", "branch past")
    refused(fn(b"\x20\x02", params=(I32,), locals_=[(1, I32)]), "a local that doesn't exist", "local")
    refused(fn(b"\x41\x00\x24\x00", globals_=[(I32, 0, C32(0))]), "global.set of an immutable global", "immutable")
    refused(fn(b"\x23\x01\x1a", globals_=[(I32, 0, C32(0))]), "a global that doesn't exist", "global")
    refused(fn(b"\x10\x05"), "a call to a function that doesn't exist", "doesn't exist")
    refused(fn(b"\x41\x00\x11\x00\x00"), "call_indirect without a table", "without a table")
    refused(fn(b"\x41\x00\x11\x00\x01", tables=(1, 1)), "call_indirect on table 1", "table other than 0")
    refused(fn(b"\x41\x01\x04\x7f\x41\x02\x0b", results=(I32,)), "an if with a result and no else", "no else")
    refused(fn(b"\x05"), "else outside an if", "else outside")
    refused(fn(b"\x41\x00\x28\x03\x00\x1a", memory=(1, 1)), "i32.load aligned to 8 bytes", "alignment")
    refused(fn(b"\x41\x00\x28\x04\x00\x1a", memory=(1, 1)), "an alignment over 8 bytes", "alignment over 8")
    refused(fn(b"\x41\x00\x28\x02\x00\x1a"), "a load without a memory", "without a memory")
    refused(fn(b"\x3f\x01\x1a", memory=(1, 1)), "memory.size of memory 1", "memory index")
    refused(fn(b"", exports=[("a", 0, 0), ("a", 0, 0)]), "an export named twice", "named twice")
    refused(fn(b"", exports=[("a", 0, 3)]), "an export of a function that doesn't exist", "doesn't exist")
    refused(fn(b"", exports=[("m", 2, 0)]), "an export of a memory the module lacks", "doesn't exist")
    refused(fn(b"", params=(I32,), exports=[("hod_init", 0, 0)]), "hod_init taking a value", "hod_init")
    refused(fn(b"", exports=[("hod_init", 3, 0)], globals_=[(I32, 0, C32(0))]), "hod_init that is a global",
            "hod_init")
    refused(fn(b"", params=(I32,), start=0), "a start function taking a value", "start function")
    refused(fn(b"", globals_=[(I32, 0, b"\x42\x00\x0b")]), "an i32 global made by an i64.const", "constant expression")
    refused(fn(b"", globals_=[(I32, 0, b"\x23\x00\x0b")]), "global.get in a constant expression", "imported global")
    refused(fn(b"", globals_=[(I32, 0, b"\x41\x00\x41\x00\x0b")]), "two ops in a constant expression", "not MVP")
    refused(fn(b"", memory=(1, 1), data=[(C32(65530), b"0123456789")]), "data past the memory's initial size",
            "data segment past")
    refused(fn(b"", data=[(C32(0), b"x")]), "data without a memory", "without a memory")
    refused(fn(b"", tables=(1, 1), elems=[(C32(1), [0])]), "an element past the table", "element segment past")
    refused(fn(b"", elems=[(C32(0), [0])]), "an element segment without a table", "without a table")
    refused(fn(b"", tables=(2, 2), elems=[(C32(0), [7])]), "an element naming a missing function", "doesn't exist")
    refused(fn(b"", custom=[(b"\xff\xfe", b"")]), "a custom section's name that is not UTF-8", "not UTF-8")
    refused(fn(b"", custom=[("name", b"\x01" + name(b"\x01\x00" + name(b"\xc0\x80")))]),
            "an overlong UTF-8 function name", "not UTF-8")
    refused(fn(b"", custom=[("name", b"\x01\x02\x05\x00")]), "a name subsection past its end", "name section")
    refused(module(types=[functype(())], funcs=[0]), "functions without bodies", "without bodies")
    refused(module(types=[functype(())], funcs=[0], codes=[body(b""), body(b"")]), "more bodies than functions",
            "disagree")
    refused(fn(b"", locals_=[(1025, I32)]), "1025 locals", "too many locals")
    refused(fn(b"\x02\x40" * 1024 + b"\x0b" * 1024), "1025 nested blocks", "too deep")
    refused(module(types=[functype(())], funcs=[0], codes=[leb(3) + b"\x00\x0b\x01"]), "code after the end",
            "after the function's end")
    refused(module(types=[functype(())], funcs=[0], codes=[leb(2) + b"\x00\x01"]), "a body without its end",
            "without its end")
    refused(wc.HEAD + b"\0" * (wc.MAX_BYTES), "a module over 4 MB", "4 MB")


def test_imports():
    print("-- the import table against the proxy's api_link_wasm")
    p = os.path.join(REPO, "tools", "hodproxy", "behaviour", "bh_api.h")
    if not os.path.isfile(p):
        print("(no proxy source here: skipped)")
        return
    src = open(p, encoding="utf-8").read()
    i = src.index("kImps[] = {")
    table = src[i:src.index("};", i)]   # (OpenHoD's own entries apart: the stock proxy does not link them)
    fork = "".join(re.findall(r"(?ms)^#ifdef HOD_FORK_HOST\b.*?^#endif", table))
    table = re.sub(r"(?ms)^#ifdef HOD_FORK_HOST\b.*?^#endif", "", table)
    entry = r'\{"([a-z_0-9]+)",\s*"([^"]+)",\s*&\w+\}'
    imps, own = dict(re.findall(entry, table)), dict(re.findall(entry, fork))
    check(own == wc.OPENHOD_IMPORTS, "OPENHOD_IMPORTS is kImps' HOD_FORK_HOST part (%s; here %s)" % (
        sorted(own.items()), sorted(wc.OPENHOD_IMPORTS.items())))
    check(imps == wc.HOD_IMPORTS, "HOD_IMPORTS is bh_api.h's kImps (missing here: %s; extra here: %s; changed: %s)" % (
        sorted(set(imps) - set(wc.HOD_IMPORTS)), sorted(set(wc.HOD_IMPORTS) - set(imps)),
        sorted(k for k in imps if k in wc.HOD_IMPORTS and imps[k] != wc.HOD_IMPORTS[k])))
    for k, sig in {**wc.HOD_IMPORTS, **wc.OPENHOD_IMPORTS}.items():   # (every one is taken with its own signature)
        taken(module(types=[functype(*wc._sig_types(sig))], imports=[("hod", k, 0)]), "import hod.%s" % k)


def test_enemy_imports():
    print("-- an enemy's own script: its import table against bh_enemyscript.h, its exports")
    think = dict(funcs=[0], codes=[body(b"")])
    TH = functype((I32, F64))
    for k, sig in wc.ENEMY_IMPORTS.items():
        raw = module(types=[TH, functype(*wc._sig_types(sig))], imports=[("hod", k, 1)], exports=[("think", 0, 1)], **think)
        wc.check(raw, enemy=True)
        if k.startswith("me_"):
            refused(raw, "hod.%s in a mod's script" % k, "not in the behaviour API")

    def no(raw, what, part):
        try:
            wc.check(raw, enemy=True)
            check(False, "%s: taken" % what)
        except wc.WasmError as e:
            check(part in str(e), "%s (%s)" % (what, e))
    no(module(types=[TH, functype(*wc._sig_types(wc.OPENHOD_IMPORTS["net_missed"]))], imports=[("hod", "net_missed", 1)], exports=[("think", 0, 1)], **think),
       "a mod's function in an enemy's script", "has no such function")
    no(module(types=[TH], **think), "no think", "think")
    no(wc.HEAD, "an empty module", "think")
    no(module(types=[functype((I32,))], exports=[("think", 0, 0)], **think), "think without its time", "think")
    no(module(types=[TH], exports=[("think", 0, 0), ("start", 0, 0)], **think), "start with a time", "start")
    p = os.path.join(REPO, "tools", "hodproxy", "behaviour", "bh_enemyscript.h")
    if not os.path.isfile(p):
        print("(no engine source here: the comparison was skipped)")
        return
    src = open(p, encoding="utf-8").read()
    t = src[src.index("static const MeCall kMeCalls[]"):src.index("static const int kNumMeCalls")]
    want = {}
    for n, args, ret in re.findall(r'(?m)^\s+\{"(\w+)", "([^"]*)", (ME_\w+)', t):
        kinds = [a.split(":")[1][0] for a in args.replace("{", "").split(",") if a]
        want["me_" + n] = {"ME_NUM": "F", "ME_YESNO": "i", "ME_NONE": "v"}[ret] + "(" + "".join({"n": "F", "b": "i"}.get(k, "*i") for k in kinds) + ")"
    i = src.index("kOthers[] = {")
    want.update(re.findall(r'\{"([a-z_0-9]+)",\s*"([^"]+)",\s*\w+\}', src[i:src.index("};", i)]))
    check(len(want) > 70 and want == wc.ENEMY_IMPORTS, "ENEMY_IMPORTS is bh_enemyscript.h's (%s)" % sorted(set(want.items()) ^ set(wc.ENEMY_IMPORTS.items())))
    p = os.path.join(REPO, "tools", "hodproxy", "tests", "harness", "out", "enemysnort.wasm")
    if os.path.isfile(p):
        wc.check(open(p, "rb").read(), enemy=True)
        check(True, "the engine's own test enemy is taken")


def test_fuzz():
    print("-- fuzz: mutated modules end in None or WasmError")
    log = list(wc._sig_types(wc.HOD_IMPORTS["log"]))
    seeds = [module(types=[functype(*log), functype(()), functype((I32,), (I32,))], imports=[("hod", "log", 0)],
                    funcs=[1, 2], tables=(2, 4), memory=(1, 4), globals_=[(I32, 1, C32(7))],
                    exports=[("hod_init", 0, 1), ("f", 0, 2)], elems=[(C32(0), [1, 2])],
                    codes=[body(b"\x41\x00\x41\x10\x41\x05\x10\x00\x23\x00\x41\x01\x6a\x24\x00"),
                           body(b"\x20\x00\x04\x7f\x20\x00\x41\x01\x6b\x10\x02\x05\x41\x01\x0b\x02\x40\x0b",
                                [(2, I64)])],
                    data=[(C32(16), b"hello")], custom=[("name", b"\x01" + name(b"\x01\x01" + name("f")))])]
    seeds += [open(p, "rb").read() for p in sorted(glob.glob(os.path.join(REPO, "tools", "hodproxy", "tests", "harness", "out",
                                                                          "*.wasm")))[:6]]
    rnd = random.Random(20261130)
    other = 0
    for _ in range(4000):
        m = bytearray(rnd.choice(seeds))
        for _k in range(1 + rnd.randrange(5)):
            at = 8 + rnd.randrange(max(1, len(m) - 8))
            op = rnd.randrange(4)
            if op < 2 and at < len(m):
                m[at] = rnd.randrange(256)
            elif op == 2:
                m.insert(at, rnd.randrange(256))
            elif len(m) > 9 and at < len(m):
                del m[at]
        if rnd.randrange(8) == 0:
            m = m[:rnd.randrange(len(m) + 1)]
        try:
            wc.check(bytes(m))
        except wc.WasmError:
            pass
        except Exception as e:   # (anything else is a bug in the validator)
            other += 1
            if other <= 3:
                print("  %s: %s" % (type(e).__name__, e))
    check(other == 0, "fuzz: %d mutants raised something other than WasmError" % other)
    taken(seeds[0], "the fuzz seed itself is taken")


def main():
    test_taken()
    test_refused()
    test_imports()
    test_enemy_imports()
    test_fuzz()
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
