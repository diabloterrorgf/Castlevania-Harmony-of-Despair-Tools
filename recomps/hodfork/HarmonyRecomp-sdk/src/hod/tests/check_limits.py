"""Names every fixed count in OpenHoD's own source that limits_known.txt does not explain.

The rule: no fixed indexes, slots or counts, only real memory bounds (HoD Tools, docs/research/OPENHOD_LIMITS.md). A number
may stay when the game fixes it, when it is a guard an honest mod or level can't reach, or when it is not a limit at all;
then it stands in limits_known.txt with its reason. A new one fails the suite until it is lifted or explained there.

What counts as a fixed count (src/hod and src/online, without tests, generated and foreign code):
  const   a constant whose name says so (Max, Most, Limit, Cap, Slots, Ring, Rows, Entries, ...), whose value is a whole number,
          and which some array has as its size or something is compared with
  array   a global array g_x[N] or s_x[N] (each is one table for all mods), N a number of 4 or more or a constant of that value
  size    a comparison of a size() or count with a number from 256 on
Numbers from 65,535 on are not looked at: ids of 16 bits, and byte counts that only a broken file reaches.
The older proxy's side of an "#ifdef HOD_FORK_HOST" is not read: OpenHoD doesn't compile it.

  check_limits.py            the check
  check_limits.py --list     every one it finds, one a line, as limits_known.txt has them
  check_limits.py --selftest

A line of limits_known.txt: <file>:<name>  <class>  <reason>. The file is the path under src. Classes: game, guard, format,
log, view, own, open (a real limit that is not lifted yet: its reason names the task). A line nothing matches is an error too.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", ".."))
KNOWN = os.path.join(HERE, "limits_known.txt")
CLASSES = ("game", "guard", "format", "log", "view", "own", "open")
SKIP_DIRS = {"tests", "vendor", "lua", "wamr", "wasm3", "proof", "__pycache__", "enemyai", "dlc"}
# headers the engine's folder carries for the older proxy only, or whose tables are extracted game facts
SKIP_FILES = re.compile(r"(_gen\.(h|cpp|inc)|/bossrules\.h|/enemypaths\.h|/hiddenwarp\.h|/charhost_(borrow|groups|templates)\.h"
                        r"|/bh_enemy_templates\.h|/ovl_font(_outlined)?\.h|/ports/fs_\w+\.(h|cpp))$")
WORDS = ("Max|Most|Limit|Cap|Slots|Ring|Pool|Queue|Entries|Recs|Records|Rows|Banks|Keep|Kept|Sets|Tries|Owners|Players|Chars|"
         "Calls|Kinds|Groups|Blocks|Lines|Depth|Stamps|Mods|Seats|Count|Num|Letters")
NAME = re.compile(r"^(k(?:[A-Z][a-z0-9]*)*?(?:%s)(?:[A-Z][A-Za-z0-9]*)?)$" % WORDS)
OFFSET = re.compile(r"(At|Off|Offset|Bit|Bits|Id|Ms|Us|Px|Begin|End|Fn|Vt|Vtable|Head|Begun|Color|Str0|Mask)$")
CONST = re.compile(r"\b(k[A-Z]\w*)\s*(?:=\s*|\{)([^,;{}]+)")
ARRAY = re.compile(r"^\s*(?:(?:static|inline|extern|volatile|const|thread_local)\s+)*[A-Za-z_][\w:<>,\s*]*?\b([gs]_\w+)"
                   r"\[([^\]]+)\](?:\[[^\]]+\])*\s*(?:=|;|\{|,)")
SIZE = re.compile(r"((?:[\w.>()\-]+(?:size|count|length)\(\)|\b(?:n|size|count|len|bytes)\b)\s*(?:>=|>)\s*(\d{3,}))\b")
MOST = 0xFFFF   # (from here on: not a fixed count)


def number(text):
    """The value of a whole-number expression of literals, or None (names, floats: not a fixed count here)."""
    t = re.sub(r"\b(?:std::)?(?:u?int(?:8|16|32|64)_t|size_t|int|unsigned)\b|[(){}]", " ", text)
    t = re.sub(r"\b(0[xX][0-9A-Fa-f]+|\d+)[uUlLzZ]+\b", r"\1", t.replace("'", ""))
    if not re.fullmatch(r"[\s0-9A-Fa-fxX+*<\-]+", t) or not re.search(r"\d", t):
        return None
    try:
        v = eval(re.sub(r"\b0+(\d)", r"\1", t), {"__builtins__": {}}, {})   # (digits and + - * << only: the line above)
    except (SyntaxError, NameError, TypeError, ValueError):
        return None
    return v if isinstance(v, int) else None


def code_lines(text):
    """(line number, code without comments and texts) of what an OpenHoD build compiles."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    stack = []   # (is it a HOD_FORK_HOST test, is its running part compiled)
    for no, line in enumerate(text.splitlines(), 1):
        s = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
        s = re.sub(r"//.*", "", s)
        d = re.match(r"\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)", s)
        if d:
            word, what = d.group(1), d.group(2).strip()
            if word in ("ifdef", "ifndef"):
                known = {"HOD_FORK_HOST": True, "HOD_HIT_CENSUS": False}.get(what)
                stack.append([known is not None, True if known is None else known == (word == "ifdef")])
            elif word == "if":
                fork = {"defined(HOD_FORK_HOST)": True, "!defined(HOD_FORK_HOST)": False}.get(what.replace(" ", ""))
                stack.append([fork is not None, fork is not False])
            elif word == "else" and stack and stack[-1][0]:
                stack[-1][1] = not stack[-1][1]
            elif word == "endif" and stack:
                stack.pop()
            continue
        if all(on for _, on in stack):
            yield no, s


def found_in(rel, text):
    """[(key, line number, what it is)] of one file. An array's constant is looked up by find()."""
    out = []
    for no, s in code_lines(text):
        if re.search(r"\b(const|constexpr|enum)\b", s):
            for m in CONST.finditer(s):
                v = number(m.group(2))
                if v is not None and 1 < v < MOST and NAME.match(m.group(1)) and not OFFSET.search(m.group(1)):
                    out.append(("%s:%s" % (rel, m.group(1)), no, "= %s" % m.group(2).strip()))
        m = ARRAY.match(s)
        if m and "(" not in s[:m.start(1)] and 4 <= (number(m.group(2)) or 4) < MOST and "return" not in s:
            out.append(("%s:%s[]" % (rel, m.group(1)), no, "[%s]" % m.group(2).strip()))
        for m in SIZE.finditer(s):
            if not 256 <= int(m.group(2)) < MOST:
                continue
            out.append(("%s:%s" % (rel, re.sub(r"\s+", "", m.group(1)).lstrip("(")), no, ""))
    return out


def bounds(text):
    """The constants a text uses as an array's size, a template's number or in a comparison."""
    return set(re.findall(r"(?:\[\s*|[<>]=?\s*)(?:\w+(?:\.\w+)*::)*(k[A-Z]\w*)(?=\s*[\])>;,&|?*+/-])", text)) | set(
        re.findall(r"\b(k[A-Z]\w*)\s*[<>]", text))


def find(src=SRC):
    """{key: (line number, what it is)}, the arrays whose size is a constant that stands there itself left out."""
    got, used, values = {}, set(), {}
    for top in ("hod", "online"):
        for folder, dirs, files in os.walk(os.path.join(src, top)):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                rel = os.path.relpath(os.path.join(folder, name), src).replace(os.sep, "/")
                if name.endswith((".h", ".cpp")) and not SKIP_FILES.search("/" + rel):
                    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                        text = f.read()
                    code = "\n".join(s for _, s in code_lines(text))
                    used |= bounds(code)
                    for m in CONST.finditer(code):
                        values.setdefault(m.group(1), number(m.group(2)) or 0)
                    for key, no, what in found_in(rel, text):
                        got.setdefault(key, (no, what))
    got = {k: v for k, v in got.items() if v[1][:1] != "=" or k.split(":", 1)[1] in used}
    names = {k.split(":", 1)[1] for k, v in got.items() if v[1][:1] == "="}

    def stays(k, what):
        if what[:1] != "[" or number(what[1:-1]) is not None:
            return True
        size = what[1:-1].split("::")[-1]
        return size not in names and 4 <= values.get(size, 0) < MOST
    return {k: v for k, v in got.items() if stays(k, v[1])}


def known(path=KNOWN):
    """({key: (class, reason)}, [what is wrong with the file])."""
    out, bad = {}, []
    with open(path, encoding="utf-8") as f:
        for no, line in enumerate(f, 1):
            line = line.rstrip()
            if not line or line.startswith("#"):
                continue
            p = line.split(None, 2)
            if len(p) != 3 or p[1] not in CLASSES:
                bad.append("limits_known.txt line %d: <file>:<name>  <%s>  <reason>" % (no, " | ".join(CLASSES)))
            elif p[0] in out:
                bad.append("limits_known.txt line %d: %s stands there twice" % (no, p[0]))
            else:
                out[p[0]] = (p[1], p[2])
    return out, bad


def selftest():
    text = """static const int kMaxThings = 64;   // a cap
#ifdef HOD_FORK_HOST
static const int kMaxOther = INT32_MAX;
#else
static const int kMaxOther = 16;
#endif
constexpr float kMaxSpeed = 480.f; constexpr uint32_t kSlotsAt = 24, kRowsKept = 1u << 5;
static Thing g_things[kMaxThings];
static Grow<Thing, 64> g_grown;
  if (list.size() > 4096) return;   // "size() > 200"
  g_things[i] = x;
/* static int g_old[9]; */
"""
    got = [k for k, _, _ in found_in("a.h", text)]
    want = ["a.h:kMaxThings", "a.h:kRowsKept", "a.h:g_things[]", "a.h:list.size()>4096"]
    assert got == want, got
    assert number("64u << 20") == 64 << 20 and number("16 * 1024") == 16384 and number("0x10000") == 65536
    assert number("kOther + 1") is None and number("1.5") is None and number("08") == 8


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    selftest()
    if "--selftest" in sys.argv[1:]:
        print("check_limits selftest: ok")
        return 0
    got = find()
    if "--list" in sys.argv[1:]:
        for k, (no, what) in got.items():
            print("%s  %s" % (k, what))
        return 0
    have, bad = known()
    for k, (no, what) in got.items():
        if k not in have:
            bad.append("src/%s, line %d: %s %s: a fixed count that nothing explains. Let it grow, or say in "
                       "src/hod/tests/limits_known.txt why it stays" % (k.split(":")[0], no, k.split(":", 1)[1], what))
    bad += ["limits_known.txt: %s is not in the source any more: take its line out" % k for k in have if k not in got]
    for b in bad:
        print("FAIL " + b)
    print("fixed counts: %d in the source, %d to lift (class open), %d failed" % (
        len(got), sum(c == "open" for c, _ in have.values()), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
