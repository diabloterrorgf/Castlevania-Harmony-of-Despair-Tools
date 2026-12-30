"""The official enemies' own AI, written down: one JSON file per base in tools/hodlib/ai_originals/<kind>_<base>.json.

The Enemy Maker's AI page shows it for an enemy made from that base ("Its own AI": a summary, its states, and the AI in
our HoD Script, read-only, with "Copy to my AI"). Read-only descriptions of the real code (docs/research/ENEMY_AI.md
"Its own AI"); nothing here runs in the game.

  kind   "basegame" for the exe classes (customenemies.BASE_GAME), "dlc" for the DLC bases (customenemies.BASES, the
         bases of enemyclone.py); a DLC file is dlc_<base>.json with the base's full name (dlc_DLL_FCzombi.json),
         dlc_FCzombi.json is read too
  file   {"base", "kind", "title", "summary": [str], "states": [{"name", "what"}], "script": HoD Script,
          "fidelity": "close" | "partial" | "rough", "not_expressible": [str], "sources": [str]}
  lua/   the same AIs in Lua, for OpenHoD's script enemies: made from these by `python -m hodlib.enemylua --originals`
"""
import builtins
import json
import os

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_originals")
FIDELITY = ("close", "partial", "rough")
FIELDS = ("base", "kind", "title", "summary", "states", "script", "fidelity", "not_expressible", "sources")
SUMMARY_MIN, SUMMARY_MAX = 3, 8


class AIOriginalError(ValueError):
    pass


def kind_of(base):
    """"basegame", "dlc", or None for a name that is neither (never a path)."""
    from . import customenemies
    if not isinstance(base, str) or not base:
        return None
    if base in customenemies.BASE_GAME:
        return "basegame"
    if base in customenemies.BASES:
        return "dlc"
    return None


def _paths(kind, base):
    names = [kind + "_" + base + ".json"]
    if kind == "dlc" and base.startswith("DLL_"):
        names.append(kind + "_" + base[4:] + ".json")
    return [os.path.join(FOLDER, n) for n in names]


def path_of(kind, base):
    """The file of that base, or None when there is none (or the base is not one of that kind)."""
    if kind not in ("basegame", "dlc") or kind_of(base) != kind:
        return None
    for p in _paths(kind, base):
        if os.path.isfile(p):
            return p
    return None


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError, RecursionError) as e:
        raise AIOriginalError("%s can't be read: %s" % (os.path.basename(path), e))
    if not isinstance(d, dict):
        raise AIOriginalError("%s is not a JSON object" % os.path.basename(path))
    return d


def load(kind, base):
    """That base's file as a dict, or None when it has none. AIOriginalError for a damaged file."""
    p = path_of(kind, base)
    return _read(p) if p else None


def files():
    """Every file in the folder (sorted paths)."""
    if not os.path.isdir(FOLDER):
        return []
    return [os.path.join(FOLDER, f) for f in sorted(os.listdir(FOLDER)) if f.endswith(".json")]


def all():   # noqa: A001  (the spec's name)
    """Every readable file's dict (damaged ones left out: check_file says why)."""
    out = []
    for p in files():
        try:
            out.append(_read(p))
        except AIOriginalError:
            continue
    return out


def _strings(v, what, problems, lo=0, hi=None):
    if not isinstance(v, list) or not all_str(v):
        problems.append("%s must be a list of non-empty strings" % what)
        return
    if len(v) < lo or (hi is not None and len(v) > hi):
        problems.append("%s has %d entries (%s)" % (what, len(v), "%d to %d" % (lo, hi) if hi else "at least %d" % lo))


def all_str(v):
    return builtins.all(isinstance(x, str) and x.strip() for x in v)   # (all() here is this module's)


def validate(d):
    """Problems of one file's dict (an empty list: fine): its fields and their types, a known base of that kind, a
    title, the summary's length, the fidelity, and the script compiling (enemyai.compile_script)."""
    from . import enemyai
    if not isinstance(d, dict):
        return ["not a JSON object"]
    problems = []
    missing = [k for k in FIELDS if k not in d]
    if missing:
        problems.append("missing: " + ", ".join(missing))
    extra = sorted(k for k in d if k not in FIELDS)
    if extra:
        problems.append("unknown fields: " + ", ".join(extra))
    base, kind = d.get("base"), d.get("kind")
    if kind not in ("basegame", "dlc"):
        problems.append('kind must be "basegame" or "dlc"')
    elif kind_of(base) is None:
        problems.append("base %r is not a base-game class or a DLC base" % (base,))
    elif kind_of(base) != kind:
        problems.append("base %s is %s, not %s" % (base, kind_of(base), kind))
    if not isinstance(d.get("title"), str) or not d.get("title", "").strip():
        problems.append("title must be a non-empty string")
    if "summary" in d:
        _strings(d["summary"], "summary", problems, SUMMARY_MIN, SUMMARY_MAX)
    st = d.get("states")
    if "states" in d:
        if not isinstance(st, list) or not st:
            problems.append("states must be a non-empty list")
        else:
            for i, s in enumerate(st):
                if not isinstance(s, dict) or set(s) != {"name", "what"} or not all_str([s.get("name"), s.get("what")]):
                    problems.append("states[%d] must be {\"name\": str, \"what\": str}" % i)
    if "fidelity" in d and d["fidelity"] not in FIDELITY:
        problems.append("fidelity must be one of " + ", ".join(FIDELITY))
    for k in ("not_expressible", "sources"):
        if k in d:
            _strings(d[k], k, problems)
    sc = d.get("script")
    if "script" in d:
        if not isinstance(sc, str) or not sc.strip():
            problems.append("script must be a non-empty string")
        else:
            try:
                enemyai.compile_script(sc, base=base if isinstance(base, str) else None)
            except enemyai.ScriptError as e:
                problems.append("script: %s" % e)   # (its text names the line)
            except Exception as e:  # noqa: BLE001  (any other failure of the compiler is a problem of this script)
                problems.append("script: %s: %s" % (type(e).__name__, e))
    return problems


def check_file(path):
    """validate() plus what only the file shows: readable, and its name fits its base and kind."""
    try:
        d = _read(path)
    except AIOriginalError as e:
        return [str(e)]
    problems = validate(d)
    base, kind = d.get("base"), d.get("kind")
    if isinstance(base, str) and kind in ("basegame", "dlc"):
        if os.path.basename(path) not in [os.path.basename(p) for p in _paths(kind, base)]:
            problems.append("file name should be %s_%s.json" % (kind, base))
    return problems


def for_base(base):
    """What the Enemy Maker shows for an enemy made from `base` (enemymaker.py's ai_original op)."""
    from . import customenemies
    kind = kind_of(base)
    out = {"found": False, "kind": kind, "base": base if kind else "",
           "title": customenemies.BASE_GAME_TITLES.get(base, "") if kind == "basegame" else ""}
    if not kind:
        return out
    try:
        d = load(kind, base)
    except AIOriginalError as e:
        out["error"] = str(e)
        return out
    if d is None:
        return out
    if d.get("base") != base:   # (a file under that base's name that describes another base: damaged, not shown)
        out["error"] = "its file is for %r, not %s" % (d.get("base"), base)
        return out
    bad = validate(d)
    if bad:   # (a half-written file: said, not shown)
        out["error"] = "its file has problems: " + "; ".join(bad)[:300]
        return out
    out.update(found=True, title=d["title"], summary=list(d["summary"]), states=[dict(s) for s in d["states"]],
               script=d["script"], fidelity=d["fidelity"], not_expressible=list(d["not_expressible"]))
    lua = os.path.join(FOLDER, "lua", os.path.basename(path_of(kind, base))[:-5] + ".lua")   # (hodlib/enemylua.py --originals)
    if os.path.isfile(lua):
        with open(lua, encoding="utf-8") as f:
            out["lua"] = f.read()
    return out
