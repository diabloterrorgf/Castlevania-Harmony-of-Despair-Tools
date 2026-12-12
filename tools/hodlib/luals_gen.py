"""Writes the editor autocomplete for `hod.*` scripts (LuaLS / EmmyLua annotations) from the behaviour API spec.

  python -I tools/hodlib/luals_gen.py            writes tools/hodlib/luals/hod_api.lua (+ index.json)
  python -I tools/hodlib/luals_gen.py --check    exits 1 when the written files differ from what the spec makes now,
                                                 or when the spec's API index and the engine's names disagree
  python -I tools/hodlib/luals_gen.py --coverage prints the same disagreements without writing

Single source of truth: the ```hodapi blocks in the "API index" section at the end of
docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md. Nothing is written by hand here. Run it again after the spec's index
changes (a new `hod.*` call, a new event, a new option key): the hot-reload and debug-panel work add calls this way.

The block's line forms (the spec's index section repeats them):
  class Name [: Parent]  -- doc        a table type; the `.field` lines after it are its fields
  .field name[?]: type  -- doc
  alias Name = type  -- doc
  fn hod.name(arg: type, arg2?: type, ...: type) -> ret1, ret2  -- doc
  event name(arg: type, ...) -> ret  -- doc      one `hod.on(name, fn)` event
  const hod.NAME: type = value  -- doc
  global name(arg: type) -> ret  -- doc   a function the SCRIPT defines for the engine to call (on_unload, on_reload)
  skip hod.name  -- why               named in the spec's prose, not in the engine (the check ignores it)
A doc may go on over following lines that start with two spaces. `#` lines and blank lines are ignored.

Checks (--check / --coverage): every name in hod_names.json (what the engine really exposes; gen_hod_names.py) has an
`fn` or `const` line; every `fn`/`const` line names something the engine has (so a call dropped from the engine is
dropped from the index); every `hod.name(` the spec's prose spells out is an `fn`/`const`/`skip` line. The offline
tests (test_luals_gen.py) run them."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SPEC = os.path.join(ROOT, "docs", "research", "behaviour_api", "BEHAVIOUR_API_SPEC.md")
OUT_DIR = os.path.join(HERE, "luals")
OUT_LUA = os.path.join(OUT_DIR, "hod_api.lua")
OUT_INDEX = os.path.join(OUT_DIR, "index.json")
NAMES = os.path.join(HERE, "hod_names.json")
SECTION = "## API index"

HEAD = """\
---@meta
-- hod.* API for LuaLS (sumneko Lua) and EmmyLua: made by tools/hodlib/luals_gen.py from the "API index" at the end of
-- docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md. Do not edit: change the spec's index and run the generator again.
-- Spec version: %s

"""


LUA_KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "goto", "if", "in", "local",
                "nil", "not", "or", "repeat", "return", "then", "true", "until", "while"}


class IndexError_(ValueError):
    pass


def spec_text(path=SPEC):
    with open(path, encoding="utf-8") as f:
        return f.read()


def spec_version(text):
    m = re.search(r"^# v(\d+\.\d+)[^\n]*", text, re.M)
    vs = re.findall(r"^# v(\d+\.\d+)\b", text, re.M)
    if not vs:
        return "unknown"
    return "v" + max(vs, key=lambda v: tuple(int(x) for x in v.split(".")))


def index_blocks(text):
    """The text of every ```hodapi fenced block (in the API index section, or anywhere after its heading)."""
    i = text.find("\n" + SECTION)
    if i < 0:
        raise IndexError_("the spec has no '%s' section" % SECTION)
    tail = text[i:]
    return re.findall(r"```hodapi[ \t]*\n(.*?)\n```", tail, re.S)


def _split_doc(line):
    # the doc starts at the first ' -- ' (a type never holds it)
    k = line.find(" -- ")
    if k < 0:
        return line.strip(), ""
    return line[:k].strip(), line[k + 4:].strip()


def _split_args(s):
    """Top-level comma split (types may hold fun(a, b), {..}, <..>, ("a"|"b") strings)."""
    out, depth, cur, q = [], 0, "", None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in "\"'":
            q = ch
        elif ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _arg(a):
    m = re.match(r"^(\.\.\.|[A-Za-z_]\w*\??)\s*:\s*(.+)$", a)
    if not m:
        raise IndexError_("bad argument %r" % a)
    return m.group(1), m.group(2).strip()


def parse(text):
    """-> {"classes": [..], "aliases": [..], "fns": [..], "events": [..], "consts": [..], "skips": [..]}."""
    r = {"classes": [], "aliases": [], "fns": [], "events": [], "consts": [], "skips": [], "globals": []}
    cls = None
    last = None   # the item a continuation line extends
    for block in index_blocks(text):
        for n, raw in enumerate(block.split("\n"), 1):
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            if raw.startswith("  ") and last is not None:
                last["doc"] = (last["doc"] + " " + raw.strip()).strip()
                continue
            line = raw.strip()
            body, doc = _split_doc(line)
            try:
                if line.startswith("class "):
                    m = re.match(r"^class\s+(\w+)(?:\s*:\s*(\w+))?$", body)
                    if not m:
                        raise IndexError_("bad class line")
                    cls = {"name": m.group(1), "parent": m.group(2), "doc": doc, "fields": []}
                    r["classes"].append(cls)
                    last = cls
                elif line.startswith("."):
                    if cls is None:
                        raise IndexError_("a .field line before any class")
                    m = re.match(r"^\.(?:field\s+)?([A-Za-z_]\w*)(\?)?\s*:\s*(.+)$", body)
                    if not m:
                        raise IndexError_("bad field line")
                    f = {"name": m.group(1), "opt": bool(m.group(2)), "type": m.group(3).strip(), "doc": doc}
                    cls["fields"].append(f)
                    last = f
                elif line.startswith("alias "):
                    m = re.match(r"^alias\s+(\w+)\s*=\s*(.+)$", body)
                    if not m:
                        raise IndexError_("bad alias line")
                    last = {"name": m.group(1), "type": m.group(2).strip(), "doc": doc}
                    r["aliases"].append(last)
                elif line.startswith("fn "):
                    m = re.match(r"^fn\s+(hod(?:\.\w+)+)\s*\((.*)\)\s*(?:->\s*(.+))?$", body)
                    if not m:
                        raise IndexError_("bad fn line")
                    args = [_arg(a) for a in _split_args(m.group(2))]
                    rets = _split_args(m.group(3)) if m.group(3) else []
                    last = {"name": m.group(1), "args": args, "rets": rets, "doc": doc}
                    r["fns"].append(last)
                elif line.startswith("event "):
                    m = re.match(r"^event\s+([\w:<>\-]+)\s*\((.*)\)\s*(?:->\s*(.+))?$", body)
                    if not m:
                        raise IndexError_("bad event line")
                    args = [_arg(a) for a in _split_args(m.group(2))]
                    last = {"name": m.group(1), "args": args, "ret": (m.group(3) or "").strip(), "doc": doc}
                    r["events"].append(last)
                elif line.startswith("const "):
                    m = re.match(r"^const\s+(hod(?:\.[\w-]+)+)\s*:\s*([^=]+?)\s*(?:=\s*(.+))?$", body)
                    if not m:
                        raise IndexError_("bad const line")
                    last = {"name": m.group(1), "type": m.group(2).strip(), "value": (m.group(3) or "").strip(),
                            "doc": doc}
                    r["consts"].append(last)
                elif line.startswith("global "):
                    m = re.match(r"^global\s+([A-Za-z_]\w*)\s*\((.*)\)\s*(?:->\s*(.+))?$", body)
                    if not m:
                        raise IndexError_("bad global line")
                    last = {"name": m.group(1), "args": [_arg(a) for a in _split_args(m.group(2))],
                            "rets": _split_args(m.group(3)) if m.group(3) else [], "doc": doc}
                    r["globals"].append(last)
                elif line.startswith("skip "):
                    m = re.match(r"^skip\s+(hod(?:\.\w+)+)$", body)
                    if not m:
                        raise IndexError_("bad skip line")
                    last = {"name": m.group(1), "doc": doc}
                    r["skips"].append(last)
                else:
                    raise IndexError_("unknown line form")
            except IndexError_ as e:
                raise IndexError_("API index: %s: %r" % (e, raw[:100])) from None
    seen = set()
    for key in ("fns", "consts", "skips"):
        for it in r[key]:
            if it["name"] in seen:
                raise IndexError_("API index: %s is listed twice" % it["name"])
            seen.add(it["name"])
    return r


# ----------------------------------------------------------------------------------------------------- the output
def _doc_lines(doc, indent=""):
    out = []
    for part in doc.split("\n"):
        part = part.strip()
        if part:
            out.append("%s---%s" % (indent, part))
    return out


def _lua_val(c):
    t = c["type"]
    if c["value"]:
        return c["value"] if re.match(r"^-?[\w.\"' ]+$", c["value"]) and c["value"] != "..." else "nil"
    if t.startswith("integer") or t.startswith("number"):
        return "0"
    if t.startswith("string"):
        return '""'
    if t.startswith("boolean"):
        return "false"
    return "nil"


def _lua_path(name):
    """hod.menu_screens.menu-823E6340 -> hod.menu_screens["menu-823E6340"] (a part that isn't a Lua name)."""
    head, *rest = name.split(".")
    return head + "".join(("." + p) if re.match(r"^[A-Za-z_]\w*$", p) else '["%s"]' % p for p in rest)


def render(idx, version):
    o = [HEAD % version]
    if not any(a["name"] == "Handle" for a in idx["aliases"] + idx["classes"]):
        o.append("---@alias Handle userdata\n")
    for a in idx["aliases"]:
        o += _doc_lines(a["doc"])
        o.append("---@alias %s %s" % (a["name"], a["type"]))
        o.append("")
    for c in idx["classes"]:
        o += _doc_lines(c["doc"])
        o.append("---@class %s%s" % (c["name"], (" : " + c["parent"]) if c["parent"] else ""))
        for f in c["fields"]:
            nm = '["%s"]' % f["name"] if f["name"] in LUA_KEYWORDS else f["name"]   # (`repeat` and the like)
            ty = f["type"] + "?" if (f["opt"] and nm != f["name"]) else f["type"]   # (a ["key"] field has no `?` form)
            o.append("---@field %s%s %s%s" % (nm, "?" if f["opt"] and nm == f["name"] else "", ty,
                                               (" " + f["doc"].replace("\n", " ")) if f["doc"] else ""))
        o.append("")
    # events: one alias per name and the hod.on overloads
    ev = idx["events"]
    if ev:
        o.append("---@alias HodEvent")
        for e in ev:
            o.append('---| "%s"%s' % (e["name"], (" # " + e["doc"].split(". ")[0][:100]) if e["doc"] else ""))
        o.append("")
    o.append("---The behaviour API: every call a Lua behaviour script can make.")
    o.append("---@class hod")
    o.append("hod = {}")
    o.append("")
    made = {"hod"}
    items = sorted(idx["fns"] + idx["consts"], key=lambda x: x["name"])

    def ensure_tables(name):
        parts = name.split(".")
        for i in range(2, len(parts)):
            t = ".".join(parts[:i])
            if t not in made:
                made.add(t)
                o.append("%s = {}" % t)

    for it in items:
        ensure_tables(it["name"])
        if "args" in it:
            o += _doc_lines(it["doc"])
            if it["name"] == "hod.on" and ev:
                for e in ev:
                    sig = ", ".join("%s: %s" % (a, t) for a, t in e["args"])
                    r = (": " + e["ret"]) if e["ret"] else ""
                    if ":" in e["name"] and "<" in e["name"]:
                        nm = "string"
                    else:
                        nm = '"%s"' % e["name"]
                    fnt = "fun(%s)%s" % (sig, r)
                    o.append("---@overload fun(event: %s, fn: %s, opts?: OnOpts)" % (nm, "(%s)" % fnt if r else fnt))
            for k, (a, t) in enumerate(it["args"]):
                if it["name"] == "hod.on" and k == 0 and ev:
                    t = "HodEvent|string"   # (completion lists the event names; net:<name> stays a string)
                if a == "...":
                    o.append("---@param ... %s" % t)
                else:
                    o.append("---@param %s %s" % (a, t) if not a.endswith("?") else "---@param %s %s" % (a, t))
            for rt in it["rets"]:
                o.append("---@return %s" % rt)
            names = ", ".join("..." if a == "..." else a.rstrip("?") for a, _ in it["args"])
            o.append("function %s(%s) end" % (it["name"], names))
            o.append("")
        else:
            o += _doc_lines(it["doc"])
            o.append("---@type %s" % it["type"])
            o.append("%s = %s" % (_lua_path(it["name"]), _lua_val(it)))
            o.append("")
    for g in idx["globals"]:   # (functions the script writes; declared so the editor knows their shape)
        o += _doc_lines(g["doc"])
        for a, t in g["args"]:
            o.append("---@param %s %s" % (a, t))
        for rt in g["rets"]:
            o.append("---@return %s" % rt)
        o.append("function %s(%s) end" % (g["name"], ", ".join(a.rstrip("?") for a, _ in g["args"])))
        o.append("")
    return "\n".join(o).rstrip("\n") + "\n"


def index_json(idx, version):
    return json.dumps({"spec": version, "fns": sorted(f["name"] for f in idx["fns"]),
                       "consts": sorted(c["name"] for c in idx["consts"]),
                       "events": sorted(e["name"] for e in idx["events"]),
                       "globals": sorted(g["name"] for g in idx["globals"]),
                       "classes": sorted(c["name"] for c in idx["classes"])}, indent=1) + "\n"


# ------------------------------------------------------------------------------------------------------ the checks
def engine_names(path=NAMES):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["names"]


def problems(text, idx, names=None):
    """Disagreements between the index, the engine's names and the spec's prose (strings; empty = all agree)."""
    names = names or engine_names()
    out = []
    listed = {x["name"] for x in idx["fns"] + idx["consts"]}
    skipped = {x["name"] for x in idx["skips"]}
    engine = {"hod." + k for k, t in names.items() if t in ("function", "number")}
    for k in sorted(engine - listed):
        out.append("the engine has %s but the API index has no fn/const line for it" % k)
    for k in sorted(listed - engine):
        out.append("the API index lists %s but the engine (hod_names.json) has no such name: remove it, or `skip` it"
                   % k)
    for k in sorted(skipped & engine):
        out.append("the API index skips %s but the engine has it" % k)
    # every hod.name( the spec's prose spells out
    body = text[:text.find("\n" + SECTION)] if "\n" + SECTION in text else text
    prose = set(re.findall(r"`hod\.([a-z_]+(?:\.[a-z_]+)?)\(", body))
    prose |= set(re.findall(r"\bhod\.([a-z_]+(?:\.[a-z_]+)?)\(", body))
    known = listed | skipped
    tables = {n.rsplit(".", 1)[0] for n in listed | skipped if n.count(".") > 1}
    for p in sorted(prose):
        full = "hod." + p
        if full in known or full in tables:
            continue
        out.append("the spec's text names %s( but the API index has no fn/const/skip line for it" % full)
    return out


def build(path=SPEC):
    text = spec_text(path)
    idx = parse(text)
    ver = spec_version(text)
    return text, idx, render(idx, ver), index_json(idx, ver)


def main(argv):
    text, idx, lua, ij = build()
    probs = problems(text, idx)
    if "--coverage" in argv or "--check" in argv:
        for p in probs:
            print(p)
        if "--check" in argv:
            for path, want in ((OUT_LUA, lua), (OUT_INDEX, ij)):
                try:
                    have = open(path, encoding="utf-8", newline="").read()
                except OSError:
                    have = None
                if have != want:
                    probs.append("%s is out of date: run python -I tools/hodlib/luals_gen.py" % os.path.relpath(path, ROOT))
                    print(probs[-1])
        print("%d calls, %d constants, %d events, %d classes; %s" % (len(idx["fns"]), len(idx["consts"]),
              len(idx["events"]), len(idx["classes"]), "%d problem(s)" % len(probs) if probs else "in sync"))
        return 1 if probs else 0
    os.makedirs(OUT_DIR, exist_ok=True)
    for path, data in ((OUT_LUA, lua), (OUT_INDEX, ij)):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(data)
    print("wrote %s (%d calls, %d constants, %d events, %d classes)" % (os.path.relpath(OUT_LUA, ROOT), len(idx["fns"]),
          len(idx["consts"]), len(idx["events"]), len(idx["classes"])))
    for p in probs:
        print("note:", p)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
