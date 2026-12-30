"""Pure functions' kinds and the validator's "pure" profile (WASM_LOADTIME_COMPILE.md §4, P1; §14): the Mod Loader's
copy of tools/hodproxy/behaviour/bh_wasmpure.h (kPureKinds, wasm_pure_check), used by behaviourmod's "pure" entries.
The proxy checks again at load; the messages are the same.

    pure_check(raw, export, kind)   raises PureError; raw: a module wasmcheck.check accepted

A pure function: numbers in, numbers out, the same answer on every machine and tier. From the export (and the start
function) over the static call graph (call_indirect counts the whole table): its signature is its kind's, it reaches
no import, writes no global but the stack pointer (the first defined global, a mutable i32 with an i32.const start)
and never grows memory. Stores are confined to the 4 KB shadow stack by the injection pass (wasminject pure mode).
"""
from . import wasminject

I32, I64, F32, F64 = 0x7F, 0x7E, 0x7D, 0x7C

# name: (params, results, bake, available, lo, hi, site or why not yet)
KINDS = {
    "damage_formula": ((F64, I32, I32), (F64,), False, True, 0.0, 1e9,
                       "a player's incoming damage (amount, element bits, status bits) -> the new amount, after the "
                       "damage rules and before the hurt chain"),
    "cell_height": ((I32,), (I32,), True, True, 0, 16,
                    "a collision shape's body (a collision_shapes entry's \"height\"): column x 0-15 -> its top row "
                    "0-16 (body rows top..15; 16 an empty column), baked at the start, under the v2 body rule"),
    "stat_curve": ((I32, I32), (F64,), True, True, -1e9, 1e9,
                   "a player's STR / INT / DEF / LCK / ATK total (stat 2-6, the game's total floored 0-1023; the game "
                   "has no levels) -> the new total, interpolated between whole totals, before the modifiers"),
    "hit_filter": ((I32, I32, I32), (I32,), True, True, 0, 1,
                   "a hit the game found (attacker class, target class 0-7: 0 no object, 1 stage object, 2 player, 3 "
                   "enemy, 4 player sub-weapon, 5 enemy shot, 6 player main weapon (the whip), 7 other; how 0 "
                   "attack, 1 "
                   "contact, 2-3 reserved) -> 1 keep, 0 no hit; baked at the start (WASM_LOADTIME_COMPILE.md section "
                   "18): it only removes hits"),
    "shot_path": ((F64, F64, F64, F64, I32), (F64,), False, True, -1e9, 1e9,
                  "a declared shot's offset from where it started (t its age in seconds, p0-p2 its shot line's "
                  "path_args, axis 0 x / 1 y) -> pixels, x mirrored for a shot that starts moving left"),
}
MAX_PURE = 8   # (an engine without behaviourmod.COUNTS_FEATURE)
MAX_FRAME_LOCALS = 64   # params + locals of each reachable function (bh_wasmpure.h kPureMaxFrameLocals)
MAX_PAGES = 8           # a pure script's initial memory (kPureMaxPages)


class PureError(ValueError):
    pass


def pure_check(raw, name, kind):
    """Raises PureError when export `name` of the module can't be pure-function kind `kind` (a KINDS key)."""
    k = KINDS[kind]
    R = wasminject.Reader
    try:
        s = R(raw, 8)
        types, ftype, imp_names, fn, table = [], [], [], {}, []
        nimp = imp_globals = 0
        start = export_fn = sp = None
        pages = nsame = sp_start = 0
        while s.p < s.end:
            sid = s.byte()
            size = s.uleb()
            if s.end - s.p < size:
                raise PureError("bad section")
            r = R(raw, s.p, s.p + size)
            if sid == 1:
                for _ in range(r.uleb()):
                    r.byte()
                    ps = bytes(r.byte() for _ in range(r.uleb()))
                    rs = bytes(r.byte() for _ in range(r.uleb()))
                    types.append((ps, rs))
            elif sid == 2:
                for _ in range(r.uleb()):
                    r.name()
                    fnm = r.name()
                    kd = r.byte()
                    if kd == 0:
                        ftype.append(r.uleb())
                        imp_names.append(fnm)
                        nimp += 1
                    elif kd == 3:
                        imp_globals += 1
                        r.byte()
                        r.byte()
                    else:
                        raise PureError("an import other than a function")
            elif sid == 3:
                ftype += [r.uleb() for _ in range(r.uleb())]
            elif sid == 5:
                if r.uleb():
                    flags = r.byte()
                    pages = r.uleb()
                    if flags & 1:
                        r.uleb()
            elif sid == 6:
                if r.uleb() and r.p + 3 <= r.end and raw[r.p:r.p + 3] == b"\x7f\x01\x41":
                    r.p += 3   # (the stack pointer exactly as the injection pass reads it: a start above 0, then end)
                    v = wasminject._s32(r)
                    if v is not None and v > 0 and r.p < r.end and raw[r.p] == 0x0B:
                        sp, sp_start = imp_globals, v
            elif sid == 7:
                for _ in range(r.uleb()):
                    nm = r.name()
                    kd = r.byte()
                    idx = r.uleb()
                    if 0 in nm:
                        raise PureError("an export name with a NUL byte")
                    if kd == 0 and nm == name.encode():
                        export_fn = idx
                        nsame += 1
            elif sid == 8:
                start = r.uleb()
                raise PureError("a start function (a pure module runs none: wasm3 would run it at the first call, the "
                                "compiled tier at load)")
            elif sid == 9:
                for _ in range(r.uleb()):
                    r.uleb()
                    op = r.byte()
                    if op == 0x41:
                        r.sleb(32)
                    else:
                        r.uleb()
                    r.byte()
                    table += [r.uleb() for _ in range(r.uleb())]
            elif sid == 10:
                n = r.uleb()
                if n != len(ftype) - nimp:
                    raise PureError("code and function sections disagree")
                for i in range(n):
                    bs = r.uleb()
                    if r.end - r.p < bs:
                        raise PureError("a body past the section")
                    fn[nimp + i] = (r.p, r.p + bs)
                    r.p += bs
            s.p += size
    except wasminject.InjectError as e:
        raise PureError(str(e)) from None
    nf = len(ftype)
    en = name[:64]
    if export_fn is None:
        raise PureError("no function export %s" % en)
    if nsame > 1:
        raise PureError("export %s: two function exports of that name" % en)
    if pages > MAX_PAGES:
        raise PureError("its initial memory is over 8 pages (512 KB; a pure pool holds 16 copies)")
    if sp is not None and sp_start > pages * 65536:
        raise PureError("its stack pointer starts past its initial memory")
    if export_fn >= nf:
        raise PureError("export %s: a bad function index" % en)
    if export_fn < nimp:
        raise PureError("export %s re-exports an import" % en)
    ti = ftype[export_fn]
    if ti >= len(types):
        raise PureError("export %s: a bad type index" % en)
    if types[ti] != (bytes(k[0]), bytes(k[1])):
        raise PureError("export %s: not the signature of kind %s" % (en, kind))
    seen, work = set(), []

    def reach(f):
        if f >= nf:
            raise PureError("a call to a bad function index")
        if f < nimp:
            raise PureError("it reaches the import hod.%s (a pure function calls no import)" %
                            imp_names[f][:40].decode("utf-8", "replace"))
        if f not in seen:
            seen.add(f)
            work.append(f)

    reach(export_fn)
    if start is not None:
        reach(start)
    table_in = False
    while work:
        fi = work.pop()
        b0, b1 = fn[fi]
        r = R(raw, b0, b1)
        try:
            nloc = 0
            for _ in range(r.uleb()):
                nloc += r.uleb()
                r.byte()
            if nloc + len(types[ftype[fi]][0] if ftype[fi] < len(types) else b"") > MAX_FRAME_LOCALS:
                raise PureError("a function of more than 64 parameters and locals (a pure function's frames stay small)")
            while r.p < r.end:
                op = r.byte()
                i0 = r.p
                wasminject.skip_imm(r, op)
                if op == 0x10:
                    reach(R(raw, i0, r.p).uleb())
                elif op == 0x11 and not table_in:
                    table_in = True
                    for f in table:
                        reach(f)
                elif op == 0x24:
                    if R(raw, i0, r.p).uleb() != sp:
                        raise PureError("it writes a global other than the stack pointer (a pure function keeps no state)")
                elif op == 0x40:
                    raise PureError("it grows memory (memory.grow)")
        except wasminject.InjectError:
            raise PureError("a malformed body") from None
