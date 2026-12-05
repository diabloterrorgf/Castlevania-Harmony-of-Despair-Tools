"""Writes tools/hodproxy/charhost_borrow.h: what the proxy needs to build another player module's state object in a
host player's slot (borrowed moves, spec v0.31, CHARACTER_PARTS_DESIGN.md section 9), read from each of the 12 player
modules' own code (the player's copy, unpacked in memory by hodlib.charviewer.module_image; needs capstone).

Per module: its image base (the template's module.image_base, checked against the image's PE header) and the size of
the ctrl its factory (export 1, rva 0x10000: `li r3,N` before the allocator call) allocates.
Per state 1-53, from the module's init (the code that fills ctrl+0x5C+4*id), followed instruction by instruction:
  - size:    the allocator call's `li r3,N` (the allocator word: the template's slot_object.alloc_word_rva);
  - ctor:    the first call made with that object in r3 (r4 the ctrl);
  - vtable:  the word stored at 0(obj) after it (or the one the constructor stores), checked against
             scan_charview.state_vtables;
  - stores:  the init's other stores into the object after the constructor (constant values: li/lis/addi registers,
             floats loaded from the image's data), which the proxy repeats. A store whose value the scan can't read
             leaves the state without data (`why`): the proxy refuses to borrow it;
  - tail:    the highest ctrl offset at or past 0x348 (the common 840-byte ctrl's end) the state's handlers (vtable words
             0-5) and the functions they call (3 levels) read or write, 0 none (the proxy refuses such a state on a host
             of another template: past an 840-byte ctrl's end, or on the host's own private field).
usage: python -I tools/hodproxy/gen_charhost_borrow.py [--check]   (--check: exit 1 when the header is out of date)
"""
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "charhost"))
import scan_charview as S   # noqa: E402

OUT = os.path.join(HERE, "charhost_borrow.h")
TEMPLATES = ("simon", "soma", "maria", "charlotte", "shanoa", "julius", "jonathan", "richter", "alucard", "axearmor",
             "fuma", "yoko")
SLOT0, NSTATES, TAIL, MAX_STORES = 0x5C, 54, 0x348, 8
VOLATILE = ["r0"] + ["r%d" % i for i in range(3, 13)] + ["f%d" % i for i in range(0, 14)]
STORE_BYTES = {"stw": 4, "sth": 2, "stb": 1, "stfs": 4}


def num(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def mem_op(o):
    m = re.match(r"([rf]\d+), (-?0x[0-9a-f]+|-?\d+)\((r\d+)\)$", o)
    return (m.group(1), int(m.group(2), 0), m.group(3)) if m else None


def factory_ctrl_size(M, alloc_abs):
    """The factory (export 1: the function that stores its r3 into the allocator word) and the `li r3,N` right before
    its allocator call: (factory rva, ctrl bytes), or (None, None)."""
    for fs, fe in M.funcs:
        his, found, li = {}, False, None
        for a, m, o in M.body(fs):
            ops = [x.strip() for x in o.split(",")]
            mo = mem_op(o)
            if m == "lis" and len(ops) == 2:
                his[ops[0]] = (S.imm(o) << 16) & 0xFFFFFFFF
            elif m == "stw" and mo and mo[0] == "r3" and mo[2] in his and (his[mo[2]] + mo[1]) & 0xFFFFFFFF == alloc_abs:
                found = True
            elif found and m == "li" and ops[0] == "r3":
                li = S.imm(o)
            elif found and m == "bctrl":
                return fs, li
            elif m in ("bl", "blr"):
                break
    return None, None


def init_objects(M, alloc_abs):
    """{state: {size, ctor, vt, stores: [(off, bytes, value or None)], at}} from every function that fills a slot."""
    out = {}
    ctor_cache = {}
    for fs, fe in M.funcs:
        body = M.body(fs)
        if not any(m == "stw" and (mo := mem_op(o)) and SLOT0 <= mo[1] < SLOT0 + 4 * NSTATES for _, m, o in body):
            continue
        reg, objs, ctr, skip = {"r3": ("ctrl", 0)}, {}, None, None   # (the init's r3: the ctrl)
        starts = {f[0] for f in M.funcs}
        for a, m, o in body:
            if skip is not None:
                if a < skip:
                    continue
                skip = None
            ops = [x.strip() for x in o.split(",")]
            mo = mem_op(o)

            def kill(r):
                reg.pop(r, None)

            if m == "li" and len(ops) == 2:
                reg[ops[0]] = ("c", S.imm(o) & 0xFFFFFFFF)
            elif m == "lis" and len(ops) == 2:
                reg[ops[0]] = ("c", (S.imm(o) << 16) & 0xFFFFFFFF)
            elif m in ("addi", "ori") and len(ops) == 3:
                s, v = reg.get(ops[1]), S.imm(o)
                if s and s[0] == "c" and v is not None:
                    reg[ops[0]] = ("c", ((s[1] + v) if m == "addi" else (s[1] | v)) & 0xFFFFFFFF)
                else:
                    kill(ops[0])
            elif m in ("mr", "fmr") and len(ops) == 2:
                if ops[1] in reg:
                    reg[ops[0]] = reg[ops[1]]
                else:
                    kill(ops[0])
            elif m == "slwi" and len(ops) == 3 and S.imm(o) == 0 and ops[1] in reg:
                reg[ops[0]] = reg[ops[1]]
            elif m == "lfs" and mo:
                s = reg.get(mo[2])
                r = (s[1] + mo[1] - M.ib) if s and s[0] == "c" else None
                if r is not None and 0 <= r < len(M.img) - 4 and M.code(s[1] + mo[1]) is None:
                    reg[mo[0]] = ("c", struct.unpack_from(">I", M.img, r)[0])
                else:
                    kill(mo[0])
            elif m == "lwz" and mo:
                s = reg.get(mo[2])
                reg[mo[0]] = ("load", (s[1] + mo[1]) & 0xFFFFFFFF) if s and s[0] == "c" else None
                if reg[mo[0]] is None:
                    kill(mo[0])
            elif m == "mtctr" and len(ops) == 1:
                ctr = reg.get(ops[0])
            elif m == "bctrl":
                size = reg.get("r3")
                is_alloc = ctr == ("load", alloc_abs) and size and size[0] == "c"
                for r in VOLATILE:
                    kill(r)
                if is_alloc:
                    k = len(objs)
                    objs[k] = {"size": size[1], "ctor": None, "vt": None, "stores": [], "at": a}
                    reg["r3"] = ("obj", k)
                ctr = None
            elif m == "bl" and int(o, 16) not in starts:
                pass   # (a register save / restore helper with no .pdata entry: the prologue's __savegprlr)
            elif m == "bl":
                t = int(o, 16)
                r3, r4 = reg.get("r3"), reg.get("r4")
                if r3 and r3[0] == "obj" and objs[r3[1]]["ctor"] is None and not objs[r3[1]]["stores"]:
                    ob = objs[r3[1]]
                    ob["ctor"] = t
                    ob["ctor_r4"] = r4
                    if M.func_of(t):
                        cv = S._ctor_vtable(M, t, ctor_cache)
                        if cv is not None:
                            ob["vt"] = cv
                for r in VOLATILE:
                    kill(r)
            elif m in STORE_BYTES and mo:
                src, base = reg.get(mo[0]), reg.get(mo[2])
                if base and base[0] == "obj":
                    ob = objs[base[1]]
                    if mo[1] == 0 and m == "stw":
                        ob["vt"] = (src[1] - M.ib) if src and src[0] == "c" else "?"
                    elif ob["ctor"] is not None:   # (a constant, or the ctrl: kind 1)
                        ob["stores"].append((mo[1], STORE_BYTES[m], (0, src[1]) if src and src[0] == "c" else
                                             (1, 0) if src == ("ctrl", 0) and m == "stw" else None))
                elif src and src[0] == "obj" and m == "stw" and SLOT0 <= mo[1] < SLOT0 + 4 * NSTATES \
                        and (mo[1] - SLOT0) % 4 == 0 and base == ("ctrl", 0):
                    sid = (mo[1] - SLOT0) // 4
                    out.setdefault(sid, dict(objs[src[1]], store_at=a))
            elif m == "b":
                tgt = int(o, 16)
                if tgt > a:
                    skip = tgt
            elif m in ("blr", "bctr"):
                reg.clear()
            elif ops and re.match(r"[rf]\d+$", ops[0]) and m not in ("cmpwi", "cmplwi", "cmpw", "cmplw", "fcmpu") \
                    and not m.startswith("st") and not m.startswith("b"):
                kill(ops[0])
                if m.endswith("u") and mo:   # (update forms: lwzu etc. change the base too)
                    kill(mo[2])
    return out


def scan_tail(M, f, kind, acc, depth, seen):
    """deps-style walk (the charparts v2 study): ctrl offsets >= 0x348 used through the state's ctrl (obj+4)."""
    if (f, kind) in seen or depth < 0:
        return
    seen.add((f, kind))
    st, ct = ({"r3"} if kind == "state" else set()), ({"r3"} if kind == "ctrl" else set())
    for a, m, o in M.body(f):
        ops = [x.strip() for x in o.split(",")]
        mm = mem_op(o)
        if m == "mr" and len(ops) == 2:
            for s in (st, ct):
                if ops[1] in s:
                    s.add(ops[0])
                elif ops[0] in s:
                    s.discard(ops[0])
            continue
        if mm:
            dst, off, base = mm
            if base in ct and TAIL <= off < 0x360:
                acc.add(off)
            if m.startswith("l"):
                bst = base in st
                st.discard(dst), ct.discard(dst)
                if bst and off == 4 and m == "lwz":
                    ct.add(dst)
            continue
        if m in ("bl", "bctrl"):
            if m == "bl":
                t = int(o, 16)
                if M.func_of(t):
                    if "r3" in ct:
                        scan_tail(M, t, "ctrl", acc, depth - 1, seen)
                    elif "r3" in st:
                        scan_tail(M, t, "state", acc, depth - 1, seen)
            for r in VOLATILE:
                st.discard(r), ct.discard(r)
            continue
        if ops and m not in STORE_BYTES and m not in ("cmpwi", "cmplwi", "cmpw", "cmplw") and not m.startswith("b"):
            st.discard(ops[0]), ct.discard(ops[0])


def module_data(key):
    M = S.Module(key)
    t = M.t
    ib = num(t["module"]["image_base"])
    if ib != M.ib:
        raise SystemExit("%s: template image_base %08X, image header %08X" % (key, ib, M.ib))
    alloc = num(t["states"]["slot_object"]["alloc_word_rva"])
    objs = init_objects(M, ib + alloc)
    vts = S.state_vtables(M)
    states = []
    for sid in range(1, NSTATES):
        ob = objs.get(sid)
        why = None
        if ob is None:
            why = "no object made by the init" if sid not in vts else "the init's object for it is not read"
        elif ob["ctor"] is None:
            why = "no constructor call"
        elif ob["vt"] in (None, "?"):
            why = "no vtable"
        elif vts.get(sid) != ob["vt"]:
            why = "vtable %s, scan_charview %s" % (hex(ob["vt"]), hex(vts[sid]) if sid in vts else None)
        elif any(v is None for _, _, v in ob["stores"]):
            why = "a store into the object whose value the scan can't read"
        elif len(ob["stores"]) > MAX_STORES:
            why = "more than %d stores into the object" % MAX_STORES
        elif any(off < 8 or off + n > ob["size"] for off, n, _ in ob["stores"]):
            why = "a store past the object"
        tail = 0
        if ob and ob["vt"] not in (None, "?"):
            acc, seen = set(), set()
            for j in range(6):
                f = M.code(M.word(ob["vt"] + 4 * j))
                if f is not None:
                    scan_tail(M, f, "state", acc, 3, seen)
            tail = max(acc) if acc else 0
        states.append({"state": sid, "why": why, "tail": tail,
                       **({} if why else {"size": ob["size"], "ctor": ob["ctor"], "vt": ob["vt"],
                                          "stores": ob["stores"]})})
    fac, csize = factory_ctrl_size(M, ib + alloc)
    if not csize:
        raise SystemExit("%s: no factory allocation of the ctrl found" % key)
    return {"name": key, "image_base": ib, "ctrl_size": csize, "factory": fac, "alloc": alloc, "states": states}


def cstr(s):
    return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')


def render(mods):
    L = ["// charhost_borrow.h: GENERATED by tools/hodproxy/gen_charhost_borrow.py from the 12 player modules' code (do not",
         "// edit). Borrowed moves (spec v0.31, CHARACTER_PARTS_DESIGN.md section 9): how each module's init builds each",
         "// state object (size, constructor, vtable, the init's own stores after the constructor) and the highest ctrl",
         "// offset at or past 0x348 the state's code uses (0: none). `why`: the scan could not read the state (no borrow).",
         "#pragma once",
         "#include <cstdint>",
         "#include <cstring>",
         "",
         "namespace charhost {",
         "",
         "struct BorrowStore { uint16_t off; uint8_t bytes, kind; uint32_t val; };   // (kind 0: val; 1: the ctrl)",
         "struct BorrowState {",
         "  int16_t state;",
         "  uint16_t size;            // the object's bytes (the init's allocator call)",
         "  uint32_t ctor_rva;        // the constructor the init calls (r3 the object, r4 the ctrl)",
         "  uint32_t vtable_rva;      // the state vtable (words 0-2 enter, update, exit)",
         "  uint16_t tail;            // the highest ctrl offset >= 0x348 its code uses (0: none)",
         "  uint8_t nstores;",
         "  BorrowStore stores[%d];   // the init's stores into the object after the constructor" % MAX_STORES,
         "  const char* why;          // not borrowable: why (nullptr: the data above holds)",
         "};",
         "struct BorrowModule {",
         "  const char* name;         // the template's name",
         "  uint32_t image_base;      // where the game loads the module (module.image_base)",
         "  uint32_t ctrl_size;       // the ctrl its factory allocates",
         "  const BorrowState* states;   // states 1-53, in order",
         "};",
         ""]
    for md in mods:
        L.append("static const BorrowState kBorrow_%s[53] = {" % md["name"])
        for s in md["states"]:
            if s["why"]:
                L.append("  {%d, 0, 0, 0, 0x%X, 0, {}, %s}," % (s["state"], s["tail"], cstr(s["why"])))
                continue
            st = ", ".join("{0x%X, %d, %d, 0x%08X}" % (o, n, v[0], v[1] & 0xFFFFFFFF) for o, n, v in s["stores"])
            L.append("  {%d, %d, 0x%X, 0x%X, 0x%X, %d, {%s}, nullptr}," % (s["state"], s["size"], s["ctor"], s["vt"],
                                                                              s["tail"], len(s["stores"]), st))
        L.append("};")
    L.append("static const BorrowModule kBorrowModules[] = {")
    for md in mods:
        L.append("  {%s, 0x%08X, %d, kBorrow_%s}," % (cstr(md["name"]), md["image_base"], md["ctrl_size"], md["name"]))
    L.append("};")
    L.append("static const int kNumBorrowModules = %d;" % len(mods))
    L += ["static inline const BorrowModule* borrow_module(const char* name) {",
          "  for (int i = 0; i < kNumBorrowModules; i++)",
          "    if (!strcmp(kBorrowModules[i].name, name)) return &kBorrowModules[i];",
          "  return nullptr;",
          "}",
          "static inline const BorrowState* borrow_state(const BorrowModule& m, int state) {",
          "  return state >= 1 && state <= 53 && m.states[state - 1].state == state ? &m.states[state - 1] : nullptr;",
          "}",
          "",
          "}  // namespace charhost",
          ""]
    return "\n".join(L)


def main():
    mods = [module_data(k) for k in TEMPLATES]
    if "--json" in sys.argv:
        print(json.dumps(mods, indent=1, default=str))
        return 0
    text = render(mods)
    old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else None
    if "--check" in sys.argv:
        if old != text:
            print("charhost_borrow.h is out of date: run tools/hodproxy/gen_charhost_borrow.py")
            return 1
        print("charhost_borrow.h is up to date")
        return 0
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    ok = sum(1 for md in mods for s in md["states"] if not s["why"])
    print("wrote %s: %d modules, %d borrowable states" % (OUT, len(mods), ok))
    return 0


if __name__ == "__main__":
    sys.exit(main())
