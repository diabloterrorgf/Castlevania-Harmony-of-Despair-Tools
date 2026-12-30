"""OpenHoD game API model: write model_gen.h from fields.toml (HoD Map Editor docs/research/OPENHOD_GAME_API.md §4.1).

    python src/hod/api/model/gen_model.py            write model_gen.h when it is out of date
    python src/hod/api/model/gen_model.py --check    exit 1 when model_gen.h is out of date, or a fact's code check
                                                    fails against generated/default (when that folder is there)

model_gen.h holds the id enums, the fact tables (kGlobals, kFields: every row with its source) and one typed view per
object (PlayerView, EnemyView, StageManagerView, SaveView ...) whose getters read big-endian guest memory through
model.h's Read functions. A code check (`check = { fn, uses }`) is verified against the function's generated asm
comments: each `uses` regex must match one of its lines. That is the build-time half of the fact check; the boot half
(model.cpp Model::Check) asks the running build whether the function exists and reads only.
"""
from __future__ import annotations

import math
import re
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = HERE / "fields.toml"
OUT = HERE / "model_gen.h"
GENERATED = ROOT / "generated" / "default"

TYPES = {"u8": ("uint8_t", 1, "ReadU", "kU8"), "u16": ("uint16_t", 2, "ReadU", "kU16"),
         "u32": ("uint32_t", 4, "ReadU", "kU32"), "s32": ("int32_t", 4, "ReadS", "kS32"),
         "f32": ("float", 4, "ReadF", "kF32"), "ptr": ("uint32_t", 4, "ReadU", "kPtr")}
TAG = re.compile(r"\[(code|proxy|sense|save|game|data|docs|guess)\]")
NAME = re.compile(r"^[a-z][a-z0-9_]*$")
RANGES = {"u8": (0, 0xFF), "u16": (0, 0xFFFF), "u32": (0, 0xFFFFFFFF), "s32": (-0x80000000, 0x7FFFFFFF),
          "f32": (-math.inf, math.inf), "ptr": (0x10000, 0xFFFEFFFF)}


# rows = "<name>": a save row per character (chars/rowblocks.h RowField): its number, offset in the save model, stride
ROWS = {"equip": (0, 0x28, 60), "playtime": (1, 0x2478, 4), "init": (5, 0x2628, 1), "mastery": (6, 0x2638, 200),
        "quantity": (7, 0x32B8, 1)}


class ModelError(ValueError):
    pass


def camel(name: str) -> str:
    return "".join(p.capitalize() for p in name.split("_"))


def type_of(t: str):
    """(c type, size, reader, Type enum, string length) of a row type."""
    m = re.fullmatch(r"str(\d+)", t)
    if m:
        n = int(m.group(1))
        if not 1 <= n <= 256:
            raise ModelError("type %s: a string of 1..256 bytes" % t)
        return "std::string", n, "ReadStr", "kStr", n
    if t not in TYPES:
        raise ModelError("unknown type %r (u8 u16 u32 s32 f32 ptr strN)" % t)
    c, n, r, e = TYPES[t]
    return c, n, r, e, 0


def check_of(row, where):
    c = row.get("check")
    if c is None:
        return None
    if not isinstance(c, dict) or set(c) - {"fn", "uses"} or not isinstance(c.get("fn"), int):
        raise ModelError("%s: check = { fn = 0x..., uses = [regex, ...] }" % where)
    uses = c.get("uses", [])
    if isinstance(uses, str):
        uses = [uses]
    if not uses:
        raise ModelError("%s: check.uses names at least one line of the function" % where)
    for u in uses:
        re.compile(u)
    return {"fn": c["fn"], "uses": list(uses)}


def load(text: str) -> dict:
    doc = tomllib.loads(text)
    default_builds = doc.get("defaults", {}).get("builds", [])
    globals_, objects, fields = doc.get("global", []), doc.get("object", []), doc.get("field", [])
    gi, oi = {}, {}
    for i, g in enumerate(globals_):
        w = "global %s" % g.get("name")
        if not NAME.match(g.get("name", "")) or g["name"] in gi:
            raise ModelError("%s: a new lower_case name" % w)
        if g.get("kind") not in ("slot", "object") or not isinstance(g.get("addr"), int):
            raise ModelError("%s: kind slot|object and addr" % w)
        if not 0x82000000 <= g["addr"] < 0x83000000:
            raise ModelError("%s: addr outside the executable's image" % w)
        if not TAG.search(g.get("source", "")):
            raise ModelError("%s: source needs a tag ([code] [proxy] [sense] [save] [game] [data] [docs] [guess])" % w)
        if len(g.get("depends", [])) > 1:
            raise ModelError("%s: depends on at most one global" % w)
        for d in g.get("depends", []):
            if d not in gi:
                raise ModelError("%s: depends on %s, which must come first" % (w, d))
        g["check"] = check_of(g, w)
        gi[g["name"]] = i
    for i, o in enumerate(objects):
        w = "object %s" % o.get("name")
        if not NAME.match(o.get("name", "")) or o["name"] in oi:
            raise ModelError("%s: a new lower_case name" % w)
        oi[o["name"]] = i
    fi = {}
    for i, f in enumerate(fields):
        w = "field %s.%s" % (f.get("object"), f.get("name"))
        if f.get("object") not in oi:
            raise ModelError("%s: no such object" % w)
        if not NAME.match(f.get("name", "")):
            raise ModelError("%s: a lower_case name" % w)
        key = "%s.%s" % (f["object"], f["name"])
        if key in fi:
            raise ModelError("%s: twice" % w)
        if not isinstance(f.get("at"), int) or not 0 <= f["at"] < 0x10000:
            raise ModelError("%s: at = an offset 0..0xFFFF" % w)
        c, size, reader, enum, slen = type_of(f.get("type", ""))
        f["_c"], f["_size"], f["_reader"], f["_enum"], f["_slen"] = c, size, reader, enum, slen
        src = f.get("source", "")
        if not TAG.search(src):
            raise ModelError("%s: source needs a tag" % w)
        f["guess"] = bool(f.get("guess")) or "[guess]" in src
        f["check"] = check_of(f, w)
        if f["guess"] and f["check"]:
            raise ModelError("%s: a [guess] row has no check (it is kept out of the boot-check set)" % w)
        lo, hi = RANGES.get(f["type"], (0, 0))
        if "range" in f:
            if f["type"] == "ptr" or slen:
                raise ModelError("%s: range is for numbers" % w)
            lo, hi = f["range"]
            if not lo <= hi:
                raise ModelError("%s: range lo > hi" % w)
        f["_lo"], f["_hi"] = lo, hi
        if f.get("writable"):
            if f["type"] == "ptr" or slen or "limits" not in f:
                raise ModelError("%s: a writable row is a number with limits = [lo, hi]" % w)
            if not (lo <= f["limits"][0] <= f["limits"][1] <= hi):
                raise ModelError("%s: limits must lie inside range" % w)
        idx = f.get("index", [])
        if len(idx) > 2 or any(len(x) != 4 or not NAME.match(x[0]) or x[1] > x[2] or x[3] < 1 for x in idx):
            raise ModelError("%s: index = [[name, first, last, stride], ...] (at most two)" % w)
        if "rows" in f:
            r = ROWS.get(f["rows"])
            if not r or "via" in f or f["at"] != r[1] or not idx or list(idx[0]) != ["character", 1, 16, r[2]]:
                raise ModelError("%s: rows = one of %s, at its offset, its first index [\"character\", 1, 16, stride]" % (
                    w, " ".join(sorted(ROWS))))
        if "wide" in f and (f["wide"] not in ("current", "byte") or f["type"] != "u8" or f.get("writable") or idx or
                            "via" in f):
            raise ModelError("%s: wide = \"current\" | \"byte\", for a plain read-only u8" % w)
        f["builds"] = f.get("builds", default_builds)
        fi[key] = i
    for f in fields:
        w = "field %s.%s" % (f["object"], f["name"])
        if "to" in f and (f["type"] != "ptr" or f["to"] not in oi):
            raise ModelError("%s: to names an object and needs type ptr" % w)
        if "via" in f:
            v = "%s.%s" % (f["object"], f["via"])
            if v not in fi or fields[fi[v]]["type"] != "ptr" or "via" in fields[fi[v]]:
                raise ModelError("%s: via names a ptr field (not itself read through via) of the same object" % w)
    for o in objects:
        r = o.get("reach", "")
        w = "object %s" % o["name"]
        if r == "table":
            continue
        if r.startswith("global:") and r[7:] in gi:
            continue
        if r.startswith("field:") and r[6:] in fi and fields[fi[r[6:]]]["type"] == "ptr":
            continue
        if r.startswith("noted:") and len(r) > 6:   # (an object whose address the fork's own code records)
            continue
        raise ModelError("%s: reach = table | global:<name> | field:<object>.<ptr field> | noted:<name>" % w)
    if any(o.get("reach") == "table" for o in objects) and "entity_manager.table_begin" not in fi:
        raise ModelError("objects reached through the table need field entity_manager.table_begin")
    return {"globals": globals_, "objects": objects, "fields": fields, "gi": gi, "oi": oi, "fi": fi}


def deps(m):
    """Per field: (root global or -1, the field its object is reached through or -1, its via field or -1)."""
    out = []
    obj = {o["name"]: o for o in m["objects"]}
    for f in m["fields"]:
        r = obj[f["object"]]["reach"]
        root, parent = -1, -1
        if r == "table":
            parent = m["fi"]["entity_manager.table_begin"]
        elif r.startswith("global:"):
            root = m["gi"][r[7:]]
        elif r.startswith("field:"):
            parent = m["fi"][r[6:]]   # (noted: no root, no parent: the code that records it vouches for it)
        via = m["fi"]["%s.%s" % (f["object"], f["via"])] if "via" in f else -1
        out.append((root, parent, via))
    for i in range(len(out)):   # (every chain ends at a global: no loops)
        seen, j = set(), i
        while j >= 0:
            if j in seen:
                raise ModelError("field %s.%s: its reach chain loops" % (m["fields"][i]["object"], m["fields"][i]["name"]))
            seen.add(j)
            j = out[j][1]
    return out


def extent(f):
    """The last byte + 1 a field may read from its object (a via field reads elsewhere: 0)."""
    if "via" in f:
        return 0
    n = f["at"] + f["_size"]
    for _, first, last, stride in f.get("index", []):
        n += (last - first) * stride
    return n


def cnum(v):
    if v == math.inf:
        return "kInf"
    if v == -math.inf:
        return "-kInf"
    return "%d.0" % v if isinstance(v, int) else repr(float(v))


def cstr(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render(m) -> str:
    G, O, F = m["globals"], m["objects"], m["fields"]
    D = deps(m)
    L = ["// Generated by gen_model.py from fields.toml: do not edit (python src/hod/api/model/gen_model.py).",
         "// Included by model.h only.",
         "#pragma once", "",
         "namespace hod::api::model {", "",
         "inline constexpr double kInf = __builtin_huge_val();", "",
         "enum class Global : uint8_t {"]
    L += ["  %s," % g["name"] for g in G] + ["};", "inline constexpr int kGlobalCount = %d;" % len(G), ""]
    L += ["enum class Field : uint16_t {"]
    L += ["  %s_%s," % (f["object"], f["name"]) for f in F] + ["};", "inline constexpr int kFieldCount = %d;" % len(F), ""]
    span = {}
    for f, (root, parent, via) in zip(F, D):
        if root >= 0:
            span[root] = max(span.get(root, 4), extent(f))
    L.append("inline constexpr GlobalInfo kGlobals[kGlobalCount] = {")
    for i, g in enumerate(G):
        c = g["check"] or {"fn": 0}
        dep = m["gi"][g["depends"][0]] if g.get("depends") else -1
        L.append("    {%s, %s, 0x%08Xu, %du, 0x%08Xu, %d, %s}," % (
            cstr(g["name"]), "true" if g["kind"] == "slot" else "false", g["addr"],
            4 if g["kind"] == "slot" else span.get(i, 4), c["fn"], dep, cstr(g["source"])))
    L += ["};", ""]
    L.append("inline constexpr FieldInfo kFields[kFieldCount] = {")
    for f, (root, parent, via) in zip(F, D):
        c = f["check"] or {"fn": 0}
        idx = f.get("index", [])
        ix = [(x[1], x[2], x[3]) for x in idx] + [(0, 0, 0)] * (2 - len(idx))
        wl, wh = f.get("limits", [0, 0]) if f.get("writable") else (0, 0)
        L.append("    {%s, %s, Type::%s, 0x%Xu, %du, %s, %s, %s, %s, %s, %s, 0x%08Xu, %d, %d, %d, {{%du, %du, %du}, "
                 "{%du, %du, %du}}, %d, %s, %s}," % (
                     cstr(f["object"]), cstr(f["name"]), f["_enum"], f["at"], f["_slen"] or f["_size"],
                     cnum(f["_lo"]), cnum(f["_hi"]), "true" if f.get("writable") else "false", cnum(wl), cnum(wh),
                     "true" if f["guess"] else "false", c["fn"], root, parent, via,
                     ix[0][0], ix[0][1], ix[0][2], ix[1][0], ix[1][1], ix[1][2], len(idx), cstr(f["source"]),
                     cstr(" ".join(f["builds"]))))
    L += ["};", ""]
    obj_fields = {o["name"]: [f for f in F if f["object"] == o["name"]] for o in O}
    later = []
    for o in O:
        L.append("class %sView;" % camel(o["name"]))
    L.append("")
    for o in O:
        cls = camel(o["name"]) + "View"
        L += ["// %s (reach: %s)" % (o.get("what", o["name"]), o["reach"]),
              "class %s {" % cls, " public:",
              "  %s() = default;" % cls,
              "  %s(const Model& m, uint32_t addr) : m_(&m), addr_(addr) {}" % cls,
              "  uint32_t addr() const { return addr_; }",
              "  explicit operator bool() const { return m_ && addr_; }"]
        for f in obj_fields[o["name"]]:
            fid = "Field::%s_%s" % (f["object"], f["name"])
            idx = f.get("index", [])
            params = ", ".join("uint32_t %s" % x[0] for x in idx)
            rows = ROWS[f["rows"]] if "rows" in f else None
            if rows:   # (the character's row first: a mod character's is in its own block; the rest indexes inside it)
                idx = idx[1:]
            guard = " || ".join(("%s < %du || %s > %du" % (x[0], x[1], x[0], x[2])) if x[1] else
                                ("%s > %du" % (x[0], x[2])) for x in idx)
            off = "".join((" + (%s - %du) * %du" % (x[0], x[1], x[3])) if x[1] else (" + %s * %du" % (x[0], x[3]))
                          for x in idx)
            base, pre = "addr_", []
            if guard:
                pre.append("if (%s) return std::nullopt;" % guard)
            if "via" in f:
                v = m["fields"][m["fi"]["%s.%s" % (f["object"], f["via"])]]
                pre.append("const auto b = ReadU(m_, Field::%s_%s, addr_ + 0x%Xu); if (!b) return std::nullopt;" % (
                    f["object"], f["via"], v["at"]))
                base = "*b"
            addr = "%s + 0x%Xu%s" % (base, f["at"], off)
            if rows:
                row = "const uint32_t at = CharRow(addr_, 0x%Xu, %du, character, %d); if (!at) return %%s;" % (
                    rows[1], rows[2], rows[0])
                pre.append(row % "std::nullopt")
                addr = "at" + off
            if "wide" in f:
                call = "ReadWide(m_, %s, %s, %s)" % (fid, addr, "addr_" if f["wide"] == "current" else "0")
                rtype = "std::optional<uint32_t>"
            elif f["_reader"] == "ReadStr":
                call, rtype = "ReadStr(m_, %s, %s)" % (fid, addr), "std::optional<std::string>"
            elif f["_reader"] == "ReadU":
                call, rtype = "ReadU(m_, %s, %s)" % (fid, addr), "std::optional<%s>" % f["_c"]
                if f["_c"] != "uint32_t":
                    call = "Narrow<%s>(%s)" % (f["_c"], call)
            else:
                call, rtype = "%s(m_, %s, %s)" % (f["_reader"], fid, addr), "std::optional<%s>" % f["_c"]
            L.append("  // %s%s" % (f["source"][:110], " [guess]" if f["guess"] and "[guess]" not in f["source"] else ""))
            L.append("  %s %s(%s) const { %s }" % (rtype, f["name"], params, " ".join(pre + ["return %s;" % call])))
            if "to" in f:
                tcls = camel(f["to"]) + "View"
                L.append("  %s %s_view(%s) const;" % (tcls, f["name"], params))
                later.append("inline %s %s::%s_view(%s) const {\n  const auto p = %s(%s);\n  return p ? %s(*m_, *p) : "
                             "%s();\n}" % (tcls, cls, f["name"], params, f["name"], ", ".join(x[0] for x in idx), tcls,
                                           tcls))
            if f.get("writable"):
                wfn = {"f32": "WriteF", "s32": "WriteS"}.get(f["type"], "WriteU")
                wpre = ("if (%s) return false; " % guard) if guard else ""
                if rows:
                    wpre += row % "false" + " "
                if "via" in f:
                    wpre += "const auto b = ReadU(m_, Field::%s_%s, addr_ + 0x%Xu); if (!b) return false; " % (
                        f["object"], f["via"], v["at"])
                L.append("  bool set_%s(%s%s%s v) const { %sreturn %s(m_, %s, %s, v); }" % (
                    f["name"], params, ", " if params else "", f["_c"], wpre, wfn, fid, addr))
        L += [" private:", "  const Model* m_ = nullptr;", "  uint32_t addr_ = 0;", "};", ""]
    L += later + [""]
    for o in O:
        if o["reach"].startswith("global:"):
            L.append("inline %sView %sOf(const Model& m) { return %sView(m, GlobalObject(m, Global::%s)); }" % (
                camel(o["name"]), camel(o["name"]), camel(o["name"]), o["reach"][7:]))
    L += ["", "}  // namespace hod::api::model", ""]
    return "\n".join(L)


def bodies(fns, generated: Path):
    """{function: [asm comment lines]} of the generated code for the functions asked (None: no generated code)."""
    if not generated.is_dir():
        return None
    want = {"sub_%08X" % f: f for f in fns}
    out = {}
    for p in sorted(generated.glob("harmonyrecomp_recomp.*.cpp")):
        cur = None
        with p.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("DEFINE_REX_FUNC("):
                    cur = want.get(line[16:28])
                    if cur is not None:
                        out[cur] = []
                elif cur is not None and line.startswith("\t// "):
                    out[cur].append(line[4:].strip())
    return out


def code_facts(m, generated: Path | None = None):
    """Failures of the code checks against the generated code: [] all hold; None: no generated code to check."""
    generated = GENERATED if generated is None else generated
    checks = [("global " + g["name"], g["check"]) for g in m["globals"] if g["check"]]
    checks += [("field %s.%s" % (f["object"], f["name"]), f["check"]) for f in m["fields"] if f["check"]]
    b = bodies({c["fn"] for _, c in checks}, generated)
    if b is None:
        return None
    bad = []
    for what, c in checks:
        lines = b.get(c["fn"])
        if lines is None:
            bad.append("%s: sub_%08X is not in the generated code" % (what, c["fn"]))
            continue
        for u in c["uses"]:
            rx = re.compile(u)
            if not any(rx.search(l) for l in lines):
                bad.append("%s: sub_%08X has no line matching %s" % (what, c["fn"], u))
    return bad


def same(path: Path, text: str) -> bool:
    # (line endings ignored: a checkout with core.autocrlf may hold the header with CRLF)
    return path.exists() and path.read_bytes().replace(b"\r\n", b"\n") == text.encode("utf-8")


def main(argv: list[str]) -> int:
    check = argv[1:] == ["--check"]
    if argv[1:] and not check:
        print(__doc__)
        return 2
    try:
        m = load(SOURCE.read_text(encoding="utf-8"))
        text = render(m)
    except (ModelError, tomllib.TOMLDecodeError, re.error, KeyError, TypeError, ValueError) as e:
        print("gen_model: fields.toml: %s" % e, file=sys.stderr)
        return 1
    bad = code_facts(m)
    for b in bad or []:
        print("gen_model: fact failed: %s" % b, file=sys.stderr)
    stale = not same(OUT, text)
    facts = "not checked (no generated/default)" if bad is None else "%d failed" % len(bad) if bad else "hold"
    if check:
        if stale:
            print("gen_model: %s is out of date: run python src/hod/api/model/gen_model.py" % OUT.relative_to(ROOT),
                  file=sys.stderr)
        else:
            print("gen_model: model_gen.h is current (%d fields, %d globals); code facts %s" % (
                len(m["fields"]), len(m["globals"]), facts))
        return 1 if stale or bad else 0
    if stale:
        OUT.write_bytes(text.encode("utf-8"))
        print("gen_model: wrote %s (%d fields); code facts %s" % (OUT.relative_to(ROOT), len(m["fields"]), facts))
    else:
        print("gen_model: up to date (%d fields); code facts %s" % (len(m["fields"]), facts))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
