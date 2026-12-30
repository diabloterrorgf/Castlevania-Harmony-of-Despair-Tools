"""What the code editor of the pages (static/luaedit.js) knows of the words: the calls of an enemy's script and of a level's
script with what they do, and examples to start from.

    enemy_words()   {"calls": {name: {"sig", "text", "group", "options"}}, "hod": {...}, "shots": [...], "limits": [...]}
    level_words()   {"hod": {name: {"sig", "text"}}, "events": {name: "fn: ..."}}
    examples("enemy" | "level")   [{"id", "name", "what", "lua"}]
    check_level(text)   [luaenemy.Problem]: the engine's Lua reader, then the hod.* names"""
import os
import re

from . import luaast, luacheck, luaenemy, luanames
from .luaenemy import Problem

HERE = os.path.dirname(os.path.abspath(__file__))
API_FILE = os.path.join(HERE, "luals", "hod_api.lua")
FOLDERS = {"enemy": os.path.join(HERE, "enemy_examples"), "level": os.path.join(HERE, "level_examples")}
_api = None

# hod.* in an enemy's script (its other calls are me:...)
ENEMY_HOD = {"enemy": 'The enemy this script belongs to: local enemy = hod.enemy("its name"). Give it states.'}


def api():
    """(functions, events) of the hod.* list (luals/hod_api.lua)."""
    global _api
    if _api is None:
        fns, events, text = {}, {}, []
        with open(API_FILE, encoding="utf-8") as f:
            for ln in f:
                ln = ln.rstrip("\n")
                if ln.startswith("---@overload"):
                    m = re.match(r'---@overload fun\(event: "(\w+)", fn: fun\((.*?)\)', ln)
                    if m:
                        events[m.group(1)] = re.sub(r": [^,]+", "", m.group(2))
                elif ln.startswith("---@"):
                    pass
                elif ln.startswith("---"):
                    text.append(ln[3:].strip())
                else:
                    m = re.match(r"function (hod\.[\w.]+)\((.*)\) end", ln)
                    if m:
                        fns[m.group(1)[4:]] = {"sig": "%s(%s)" % (m.group(1), m.group(2)), "text": " ".join(text)}
                    text = []
        _api = fns, events
    return _api


def enemy_words():
    d = luaenemy.data()
    calls = {}
    for group, rows in luaenemy.DOCS:
        for name, text in rows:
            c = d["calls"][name]
            calls[name] = {"sig": luaenemy._signature(name, c), "text": re.sub(r"\s*(?:Lua only\.|WebAssembly: .*)", "", text), "group": group, "args": c["args"], "options": c.get("options", []), "returns": c["returns"]}
    fns = api()[0]
    hod = {n: {"sig": "hod.enemy(name)", "text": ENEMY_HOD[n]} if n in ENEMY_HOD else fns.get(n, {"sig": "hod.%s(...)" % n, "text": ""}) for n in d["hod"]}
    return {"calls": calls, "hod": hod, "shots": d["shots"], "limits": d["limits"]}


def level_words():
    fns, events = api()
    return {"hod": fns, "events": events}


def examples(kind):
    out = []
    for f in sorted(os.listdir(FOLDERS[kind]), key=lambda n: (int(re.match(r"\d*", n).group() or 0), n)):   # (10_ after 9_)
        if f.endswith(".lua"):
            with open(os.path.join(FOLDERS[kind], f), encoding="utf-8") as fh:
                text = fh.read()
            head = [ln[2:].strip() for ln in text.split("\n")[:2]]
            out.append({"id": f[:-4], "name": head[0], "what": head[1], "lua": text})
    return out


def check_level(text):
    if not text.strip():
        return []
    try:
        bad = luacheck.check([("level script", text.encode("utf-8"))])
    except OSError:
        bad = None
    if bad is None:   # (no reader here: the tools' own)
        try:
            luaast.parse(text)
        except luaast.LuaError as e:
            return [Problem(e.line, "error", luaenemy.plain(e.text))]
        except RecursionError:
            pass
    out = []
    for b in bad or []:
        m = re.match(r"level script:(\d+): (.*)", b, re.S)
        out.append(Problem(int(m.group(1)) if m else 1, "error", luaenemy.plain(m.group(2) if m else b)))
    for w in luanames.check([("level script", text)]) if not out else ():
        m = re.match(r"level script:(\d+): (.*)", w, re.S)
        t = m.group(2) if m else w
        t = re.sub(r"^(hod\.\S+) is not in this engine's hod\S* table(?: \((.*)\?\))?$", lambda k: "there is no %s%s" % (k.group(1), "; did you mean hod.%s?" % k.group(2) if k.group(2) else ""), t)
        out.append(Problem(int(m.group(1)) if m else 1, "warning", t))
    return sorted(out, key=lambda p: p.line)
