"""Static checks of the `hod.*` names a behaviour mod's Lua scripts use (Behaviour API v0.20 F; v0.21 J follow-up 4):
every `hod.<name>` and `hod.<table>.<name>` the scripts spell out is looked up in hod_names.json, the list of what
this HoD Tools' engine puts under `hod` (made from the engine itself by gen_hod_names.py). A name that isn't there is
a warning, not a refusal (a newer mod may use a newer engine's call; the engine itself fails a call to nil at the
first use): "<script>:<line>: hod.histroy is not in this engine's hod table (hod.history?)".

Nothing runs: a small Lua 5.4 tokenizer skips comments and strings (short, long brackets of any level) and finds
`hod` `.` name [`.`|`:` name]. Not seen: names reached through a local (`local i = hod.input; i.histroy`), computed
keys (`hod[k]`). A script that declares its own `hod` (`local hod`, `function hod`, a parameter named hod) is not
checked past that point; names a script assigns (`hod.mine = ...`) are its own."""
import difflib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES_FILE = os.path.join(HERE, "hod_names.json")
MAX_WARNINGS = 50   # per mod

_names_cache = None


def names():
    """{"log": "function", "debug": "table", "debug.dump": "function", ...} of this HoD Tools' engine."""
    global _names_cache
    if _names_cache is None:
        with open(NAMES_FILE, encoding="utf-8") as f:
            _names_cache = json.load(f)["names"]
    return _names_cache


_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_LONG = re.compile(r"\[(=*)\[")


def tokens(src):
    """[(kind, text, line)] of a Lua source: kind "name", "op" (one punctuation character, or "==" / "~=" / "<=" /
    ">=" / ".." / "..." / "::"), "str", "num". Comments are left out. Never raises on bad input (the syntax check is
    hodluac's): an unclosed string or comment ends the tokens. A line ends at LF, CR, CR LF or LF CR, as in Lua."""
    src = re.sub("\r\n|\n\r|\r", "\n", src)
    out, i, n, line = [], 0, len(src), 1
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
        elif c in " \t\r\f\v":
            i += 1
        elif src.startswith("--", i):
            m = _LONG.match(src, i + 2)
            if m:   # (a long comment)
                end = src.find("]" + m.group(1) + "]", m.end())
                stop = n if end < 0 else end + len(m.group(1)) + 2
            else:
                end = src.find("\n", i)
                stop = n if end < 0 else end
            line += src.count("\n", i, stop)
            i = stop
        elif c == "[" and _LONG.match(src, i):
            m = _LONG.match(src, i)
            end = src.find("]" + m.group(1) + "]", m.end())
            stop = n if end < 0 else end + len(m.group(1)) + 2
            out.append(("str", src[i:stop], line))
            line += src.count("\n", i, stop)
            i = stop
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                if src[j] == "\\" and j + 1 < n:
                    if src[j + 1] == "\n":
                        line += 1
                    elif src[j + 1] == "z":   # (\z skips the following white space, new lines too)
                        k = j + 2
                        while k < n and src[k] in " \t\r\n\f\v":
                            line += src[k] == "\n"
                            k += 1
                        j = k
                        continue
                    j += 2
                else:
                    j += 1
            out.append(("str", src[i:j + 1], line))
            i = j + 1
        elif c.isascii() and (c.isalpha() or c == "_"):   # (Lua names are ASCII; any other byte: one op)
            m = _NAME.match(src, i)
            out.append(("name", m.group(0), line))
            i = m.end()
        elif c.isascii() and c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isascii() and src[i + 1].isdigit()):
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] in "._" or (src[j] in "+-" and src[j - 1] in "eEpP")):
                j += 1
            out.append(("num", src[i:j], line))
            i = j
        else:
            for op in ("...", "..", "==", "~=", "<=", ">=", "::", "//", "<<", ">>"):
                if src.startswith(op, i):
                    out.append(("op", op, line))
                    i += len(op)
                    break
            else:
                out.append(("op", c, line))
                i += 1
    return out


def _suggest(bad, known):
    m = [k for k in known if sorted(k) == sorted(bad)][:1] or difflib.get_close_matches(bad, known, n=1, cutoff=0.6)   # (first: the same letters in another order)
    return " (%s?)" % m[0] if m else ""


def check_script(sid, src, known=None):
    """[warning] for one script (src: str or bytes)."""
    if isinstance(src, bytes):
        src = src.decode("utf-8", "replace")
    known = names() if known is None else known
    tops = sorted({k for k in known if "." not in k})
    toks = tokens(src)
    own, warns = set(), []
    for k, (kind, text, line) in enumerate(toks):
        if kind != "name" or text != "hod":
            continue
        prev = toks[k - 1] if k else ("op", "", 0)
        if prev[0] == "op" and prev[1] in (".", ":"):   # (a field named hod of something else)
            continue
        if prev[0] == "name" and prev[1] in ("local", "function", "for"):   # (the script's own hod from here on)
            break
        if prev[0] == "op" and prev[1] in (",", "(") and _declares_param(toks, k):
            break
        if not (k + 2 < len(toks) and toks[k + 1] == ("op", ".", toks[k + 1][2]) and toks[k + 2][0] == "name"):
            continue
        a = toks[k + 2][1]
        nxt = toks[k + 3] if k + 3 < len(toks) else ("op", "", 0)
        if nxt[0] == "op" and nxt[1] == "=":   # (hod.mine = ...: the script's own)
            own.add(a)
            continue
        if a in own:
            continue
        if a not in known:
            warns.append("%s:%d: hod.%s is not in this engine's hod table%s" % (sid, line, a, _suggest(a, tops)))
            continue
        if known[a] == "table" and nxt[0] == "op" and nxt[1] in (".", ":") and k + 4 < len(toks) and toks[k + 4][0] == "name":
            b = toks[k + 4][1]
            after = toks[k + 5] if k + 5 < len(toks) else ("op", "", 0)
            full = a + "." + b
            if full in known or (after[0] == "op" and after[1] == "=") or full in own:
                if after[0] == "op" and after[1] == "=":
                    own.add(full)
                continue
            subs = sorted(x.split(".", 1)[1] for x in known if x.startswith(a + "."))
            warns.append("%s:%d: hod.%s.%s is not in this engine's hod.%s%s" % (sid, toks[k + 4][2], a, b, a,
                                                                               _suggest(b, subs)))
    return warns


def _declares_param(toks, k):
    """Whether the hod at k is a parameter name: inside the ( ) right after `function [name]`."""
    j = k - 1
    while j >= 0 and not (toks[j][0] == "op" and toks[j][1] == "("):
        if toks[j][0] == "op" and toks[j][1] not in (",",):
            return False
        j -= 1
    if j < 1:
        return False
    j -= 1
    while j >= 0 and (toks[j][0] == "name" and toks[j][1] != "function" or toks[j][0] == "op" and toks[j][1] in (".", ":")):
        j -= 1
    return j >= 0 and toks[j][0] == "name" and toks[j][1] == "function"


def check(scripts, known=None):
    """scripts: [(script id, bytes)] (luacheck.lua_scripts) -> [warning], at most MAX_WARNINGS (then one "..." line).
    Never raises for a script (a bug here only loses that script's warnings: the line says so)."""
    out = []
    for sid, src in scripts:
        try:
            out += check_script(sid, src, known)
        except Exception as e:  # noqa: BLE001
            out.append("%s: the hod name check could not read it (%s)" % (sid, type(e).__name__))
    if len(out) > MAX_WARNINGS:
        out = out[:MAX_WARNINGS] + ["... %d more" % (len(out) - MAX_WARNINGS)]
    return out
