"""hodsense part: what `run --check` can tell of a kit without a game, beyond its form (hs_run.validate): errors() are mistakes
that can only fail or be ignored in the run (the kit is refused), warnings() are signs that a check may pass or fail for the
wrong reason. Each kind is a fault that cost a run in the night of 2026-12-23 (KIT_GUIDE.md, section 6).

errors: an unknown key of the kit, a launch or setup; a hodsense command its own options refuse; an unknown button, pad string
  or wait condition; a "$name" no earlier step gives.
warnings: an expect that can't fail (hs_break); values of two games only compared with each other; a log text the installed
  build doesn't have (Texts: its exe, its DLLs, the kit's own scripts and mods); an API call or argument the build doesn't
  know (the schema inside its exe); a script's import that two folders answer; an enemy looked at with "dead" and not "dying";
  a stage wait under 90 s; set-up keys without effect."""
import ast
import contextlib
import difflib
import glob
import io
import itertools
import json
import os
import re
import shlex
import zipfile

import hs_break
import hs_slots

KIT_TEXT = {"checklist", "status", "needs", "note", "notes", "rule", "cause", "compare", "minutes", "minutes_total", "owners",
            "not_proven", "source_commit", "source_texts", "prelaunch"}   # (for people: the runner reads none of them)
KIT_KEYS = {"kit", "title", "base", "made_by", "status_rows", "alone", "case_mod", "record", "size", "setup", "launches",
            "_path"} | KIT_TEXT
LAUNCH_KEYS = {"id", "title", "setup", "cases", "record", "size", "note", "prelaunch"}   # (prelaunch: the hand start of a two-PC launch)
SETUP_KEYS = {"copy", "source", "kit", "proxy", "prepare", "files", "level", "mods", "music", "save_patch", "save_items", "env",
              "toml", "features", "kind_files", "netplay", "edit_at_start", "keep_alive", "start", "api_access", "launch_by",
              "pad", "ml_pads", "reuse", "cleanup", "attach", "exe", "data", "instances", "instance_levels", "steam_sockets", "note"}
PART_KEYS = {"level": {"json", "make", "id", "name", "title", "chapter", "play", "extra_chapters", "legacy_needs", "modules"},
             "start": {"fast", "direct", "number", "stage", "character", "character_id", "difficulty", "exe_alone"}}
CMD_KEYS = ("hs", "with_hs", "box_hs", "with_box_hs", "inst_hs")
STAGE_WAIT = 90   # (s: a stage's load with mods, beside another run)


def _near(key, known):
    m = difflib.get_close_matches(key, known, 1, 0.7)
    return " (meant: %s?)" % m[0] if m else ""


def setup_of(k, ln):
    return dict(k.get("setup") or {}, **(ln.get("setup") or {}))


def cases(k):
    for ln in k.get("launches") or []:
        for c in ln.get("cases") or []:
            if isinstance(c, dict):
                yield ln, c, "%s/%s" % (ln.get("id"), c.get("id"))


# ------------------------------------------------------------------------------------------------ errors
def key_errs(k):
    errs = ["unknown key %r of the kit%s: the runner would ignore it (text for people goes under \"note\")" % (x, _near(x, KIT_KEYS))
            for x in k if x not in KIT_KEYS]
    for where, s in [("setup", k.get("setup"))] + [("%s: setup" % ln.get("id"), ln.get("setup")) for ln in k.get("launches") or []]:
        for x in s if isinstance(s, dict) else ():
            if x not in SETUP_KEYS:
                errs.append("%s: unknown key %r%s: the set-up would ignore it" % (where, x, _near(x, SETUP_KEYS)))
        for part, known in PART_KEYS.items():
            v = s.get(part) if isinstance(s, dict) else None
            for x in v if isinstance(v, dict) else ():
                if x not in known:
                    errs.append("%s.%s: unknown key %r%s" % (where, part, x, _near(x, known)))
    for ln in k.get("launches") or []:
        errs += ["%s: unknown key %r of a launch%s: the runner would ignore it" % (ln.get("id"), x, _near(x, LAUNCH_KEYS))
                 for x in ln if x not in LAUNCH_KEYS]
    return errs


_PARSER = []


def command_err(line):
    """What hodsense's own options say against this command line, or None. A line with a "$" is not looked at."""
    if not isinstance(line, str) or "$" in line:
        return None
    if not _PARSER:
        import hodsense as hs
        _PARSER.append(hs.command_parser())
    try:
        argv = shlex.split(line)
    except ValueError as e:
        return str(e)
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            a = _PARSER[0].parse_args(argv)
    except SystemExit as e:
        said = [x for x in err.getvalue().splitlines() if ": error: " in x]
        return said[-1].split(": error: ", 1)[1] if said else str(e.code) if e.code else None
    except Exception as e:  # noqa: BLE001  (an option's own type function)
        return "%s: %s" % (type(e).__name__, e)
    if a.cmd == "wait":
        return condition_err(next((v for v in (getattr(a, x, None) for x in ("cond", "until", "what")) if isinstance(v, str)), None))
    if a.cmd == "walk" and a.to is None and a.enemy is None:
        return "walk needs --to X or --enemy SEL"
    return None


def condition_err(c):
    import hs_scene
    if not isinstance(c, str):
        return None
    if c.lower().startswith("expr:"):
        try:
            compile(c[5:], "<wait>", "eval")
        except SyntaxError as e:
            return "wait %r: %s" % (c, e)
        return None
    if re.fullmatch(r"(page|presence):\d+", c.lower()) or c.lower() in hs_scene.CONDS:
        return None
    return "wait: unknown condition %r (known: %s, page:N, presence:N, expr:...)" % (c, ", ".join(hs_scene.CONDS))


def pad_err(seq):
    import hodsense as hs
    try:
        bad = sorted({x for b, _ in hs.parse_seq(seq) for x in b.split("+") if x not in ("_", "") and x not in hs.PAD_BUTTONS})
    except (ValueError, AttributeError) as e:
        return "%r: %s (BUTTON:MS,.. in whole milliseconds)" % (seq, e)
    return "unknown button %s" % ", ".join(bad) if bad else None


def _refs(v, out):
    if isinstance(v, str) and v.startswith("$") and len(v) > 1:
        out.append(v)
    for x in v.values() if isinstance(v, dict) else v if isinstance(v, list) else ():
        _refs(x, out)
    return out


def step_errs(k):
    errs, given, last = [], set(), None
    for ln, c, where in cases(k):
        if ln is not last:
            given, last = {"_shots"}, ln
        for st in c.get("steps") or []:
            if not isinstance(st, dict):
                continue
            say = [command_err(st[x] + " --access x" if "box" in x and str(st[x]).startswith("api ") else st[x])   # (the runner
                   for x in CMD_KEYS if x in st]                                                                   #  adds it)
            say += [command_err(x) for x in (st.get("with_inst_hs") or {}).values()] if isinstance(st.get("with_inst_hs"), dict) else []
            say += [condition_err(st.get(x)) for x in ("wait", "until")]
            say += [pad_err(st[x]) for x in ("pad", "with_pad") if isinstance(st.get(x), str) and not st[x].startswith("$")]
            for x in ("press", "probe", "hold"):
                if isinstance(st.get(x), str) and not st[x].startswith("$"):
                    import hodsense as hs
                    bs = st[x].split("+") if x == "hold" else [st[x]]
                    say += ["%s: unknown button %r%s" % (x, b, " (press takes one button: hold \"A+B\")" if "+" in b else "")
                            for b in bs if b not in hs.PAD_BUTTONS]
            for ref in _refs(st, []):
                if ref[1:].split(".")[0] not in given:
                    say.append("%s: no earlier step of this launch gives %r" % (ref, ref[1:].split(".")[0]))
            errs += ["%s: %s" % (where, x) for x in say if x] if not c.get("needs") else []   # (such a case never runs)
            given |= {st[x] for x in ("as", "box_as", "with_as") if isinstance(st.get(x), str)}
        if "may_end" in c and not (c["may_end"] is True or isinstance(c["may_end"], list) and c["may_end"] and all(
                type(x) is int and 1 <= x <= 6 for x in c["may_end"])):
            errs.append("%s: may_end is [instance numbers] whose games the case's own scripts end, or true" % where)
        for kind in ("expect", "skip_if"):
            for e in c.get(kind) or []:
                if isinstance(e, dict) and "after_fail" in e and (kind == "expect" or e["after_fail"] is not True):
                    errs.append("%s: after_fail (true) goes only on a skip_if: it wins over a step that failed" % where)
                mx, mn = (e.get("max"), e.get("min", 1)) if isinstance(e, dict) else (None, 1)
                if kind == "expect" and "log" in e and mx is not None and mx < mn and not e.get("absent"):
                    errs.append("%s: log /%s/: min %s is over max %s: it can never pass" % (where, e.get("re") or e.get("text"), mn, mx))
    return errs


def errors(k):
    """Called by hs_run.validate with a kit of any shape: a shape it can't read is validate's own finding."""
    try:
        return key_errs(k) + step_errs(k)
    except (AttributeError, TypeError):
        return []


# ------------------------------------------------------------------------------------------------ the installed build
class Build:
    """The texts of an install: its exe and DLLs (format strings stand in them as written), read once."""
    _all = {}

    def __new__(cls, folder):
        key = os.path.normcase(os.path.abspath(folder))
        if key not in cls._all:
            cls._all[key] = b = object.__new__(cls)
            b.folder, b.data, b._strings, b._schema = folder, [], None, None
            for f in [hs_slots.game_exe(folder)] + sorted(glob.glob(os.path.join(glob.escape(folder), "rex*.dll"))):
                with contextlib.suppress(OSError):
                    with open(f, "rb") as fh:
                        b.data.append(fh.read())
        return cls._all[key]

    def schema(self):
        """The game API's own description of itself (api.describe), or None."""
        if self._schema is None:
            self._schema = False
            for d in self.data[:1]:
                at = d.find(b'"api.describe"')
                start = d.rfind(b"\0", 0, at) + 1 if at > 0 else 0
                end = d.find(b"\0", at)
                if at > 0 and end > 0:
                    with contextlib.suppress(ValueError):
                        self._schema = json.loads(d[start:end].decode("utf-8"))
        return self._schema or None

    def strings(self):
        if self._strings is None:
            self._strings = sorted({m.group().decode("latin-1") for d in self.data for m in re.finditer(rb"[\x20-\x7e\t]{5,2000}", d)
                                    if b" " in m.group() or b":" in m.group()})
        return self._strings


def literal_runs(rx):
    """The fixed texts a line must hold for this pattern to match, in order (none of an alternation, a class, an optional
    part), or None when the pattern can't be read."""
    try:
        import re._parser as sre
    except ImportError:
        import sre_parse as sre
    try:
        tree = sre.parse(rx, re.M)
    except (re.error, OverflowError):
        return None
    runs, cur = [], []

    def cut():
        if cur:
            runs.append("".join(cur))
            cur.clear()

    def go(t):
        for op, a in t:
            op = str(op)
            if op == "LITERAL":
                cur.append(chr(a))
            elif op == "SUBPATTERN":
                go(a[-1])
            elif op == "MAX_REPEAT" and a[0] >= 1 and len(a[2]) == 1 and str(a[2][0][0]) == "IN" and any(
                    str(x) == "CATEGORY" and str(y) == "CATEGORY_SPACE" for x, y in a[2][0][1]):
                cur.append(" ")      # (\s+)
            elif op in ("AT",):
                pass
            else:
                cut()
    go(tree)
    cut()
    return [x for run in runs for x in re.split(r"\b(?:\d[\w.]*|true|false|nil|null)\b", run) if x.strip()]   # (values, as a rule)


HOLE = re.compile(r"\{[^{}]*\}|%[-+ #0]*[\d*]*(?:\.[\d*]+)?(?:hh|h|ll|l|z|j|t|I64)?[a-zA-Z]")


def fits(run, fmt):
    """How many letters of `run` stand in the program text `fmt` itself when its {..} and %.. parts may stand for anything:
    0 .. the letters of run; None when it doesn't fit at all."""
    parts, at = [], 0
    for m in HOLE.finditer(fmt):
        parts += [fmt[at:m.start()], None]
        at = m.end()
    parts.append(fmt[at:])
    toks = [t for p in parts for t in ([None] if p is None else p)]
    best = {j: 0 for j in range(len(toks))}   # ({position in fmt: letters matched}, run from left to right)
    for ch in run:
        new = {}
        for j, got in best.items():
            js = [j]
            while js[-1] < len(toks) and toks[js[-1]] is None:     # (a hole may stand for nothing)
                js.append(js[-1] + 1)
            for i in js:
                if i < len(toks) and toks[i] is not None and toks[i] == ch:
                    new[i + 1] = max(new.get(i + 1, -1), got + ch.isalpha())
                if i < len(toks) and toks[i] is None:              # (.. or for this letter)
                    new[i] = max(new.get(i, -1), got)
        best = new
        if not best:
            return None
    return max(best.values())


class Texts:
    """Where a log line of this launch can come from: the build, the kit's own scripts, its level and mods, HoD Tools."""

    def __init__(self, build, files):
        self.build, self.own = build, []
        for f in files:
            with contextlib.suppress(OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError):
                if zipfile.is_zipfile(f):   # (a mod or a level: its scripts and names)
                    with zipfile.ZipFile(f) as z:
                        self.own += [z.read(i) for i in z.infolist() if i.filename.lower().endswith((".lua", ".json", ".txt"))
                                     and i.file_size < 4 << 20]
                elif os.path.getsize(f) < 4 << 20:
                    with open(f, "rb") as fh:
                        self.own.append(fh.read())

    def _stands(self, run):
        """Whether one text here holds `run`: as it is, or with 60 % of its letters where the text itself has them."""
        run = run.strip()
        b, words = run.encode("utf-8"), re.findall(r"[A-Za-z_]{4,}", run)
        if not words or any(b in d for d in self.build.data) or any(b in d for d in self.own):
            return True
        letters, key = sum(ch.isalpha() for ch in run), max(words, key=len)
        if not any(key.encode() in d for d in self.build.data + self.own):
            return False
        own = (s for d in self.own for s in re.findall(r"[\x20-\x7e]{5,400}", d.decode("latin-1")) if key in s)
        return any((fits(run, s) or 0) >= 0.6 * letters for g in ((s for s in self.build.strings() if key in s), own)
                   for s in itertools.islice(g, 4000))

    def _made_up(self, run):
        """Whether two or three texts one after the other give `run` ("openhod: grab: {}" with "hold {} handle .." in it).
        One of them at most is a lone word: a changed wording still has all its words somewhere in the build."""
        cuts = [m.start() for m in re.finditer(r" (?=\S)", run)][:40]
        good = {}

        def ok(a, b):
            if (a, b) not in good:
                good[a, b] = self._stands(run[a:b])
            return good[a, b]

        def lone(a, b):
            return len(re.findall(r"[A-Za-z_]{4,}", run[a:b])) == 1
        n = len(run)
        return any(ok(0, x) and ok(x, n) and lone(0, x) + lone(x, n) < 2 for x in cuts) or any(
            ok(0, x) and ok(x, y) and ok(y, n) and lone(0, x) + lone(x, y) + lone(y, n) < 2
            for i, x in enumerate(cuts) for y in cuts[i + 1:])

    def lacks(self, rx):
        """None when the pattern's fixed texts can come from here, else (the text nobody writes, the nearest one or "")."""
        for run in literal_runs(rx) or []:
            if len(re.findall(r"[A-Za-z_]{4,}", run)) < 2 or self._stands(run) or self._made_up(run):
                continue
            words = sorted(re.findall(r"[A-Za-z_]{4,}", run), key=len, reverse=True)
            pick = [s for w in words[:3] for s in self.build.strings() if w in s and len(s) < 600]
            best = max(pick[:3000], key=lambda s: difflib.SequenceMatcher(None, run, s[:300], autojunk=False).ratio(), default="")
            return run.strip(), best[:160]
        return None


def install_of(setup):
    """The folder of the build this launch copies, or None when it isn't there."""
    import hs_setup
    if setup.get("attach") or not isinstance(setup.get("source", "game"), str):
        return None
    d = os.path.join(hs_setup.games_dir(), setup.get("source", "game"))
    return d if os.path.isfile(hs_slots.game_exe(d)) else None


# ------------------------------------------------------------------------------------------------ the kit's scripts
def scripts(k, base):
    """The Python files a kit's steps and set-ups start."""
    out = []

    def add(argv):
        for a in argv if isinstance(argv, list) else [argv]:
            if isinstance(a, str) and a.endswith(".py"):
                p = os.path.normpath(os.path.join(base, a))
                if p not in out and os.path.isfile(p):
                    out.append(p)
    for ln in k.get("launches") or []:
        s = setup_of(k, ln)
        for argv in s.get("prepare") or []:
            add(argv)
        if isinstance(s.get("level"), dict):
            add(s["level"].get("make"))
        for c in ln.get("cases") or []:
            for st in c.get("steps") or []:
                add(st.get("run"))
    return out


def _paths_added(tree, here):
    """The folders a script puts into sys.path, as far as its text says: constants joined onto its own folder or REPO."""
    names, out = {}, []

    def value(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.Name):
            return here if n.id == "__file__" else names.get(n.id)
        if isinstance(n, ast.Call) and isinstance(n.func, (ast.Attribute, ast.Name)):
            f = n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
            a = [value(x) for x in n.args]
            if not a or any(x is None for x in a):
                return None
            return {"join": lambda: os.path.join(*a), "dirname": lambda: os.path.dirname(a[0]), "abspath": lambda: a[0],
                    "normpath": lambda: os.path.normpath(a[0]), "realpath": lambda: a[0], "str": lambda: a[0]}.get(f, lambda: None)()
        return None
    here = os.path.abspath(here)
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1:
            t = n.targets[0]
            if isinstance(t, ast.Name):
                v = value(n.value)
                if v is not None:
                    names.setdefault(t.id, v)
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and any(ast.unparse(t).startswith("sys.path[") for t in n.targets):   # (sys.path[:0] = [..])
            out += [x for x in map(value, getattr(n.value, "elts", [])) if x]
        if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and isinstance(n.iter, (ast.Tuple, ast.List)):
            loop = [value(x) for x in n.iter.elts]
            if any(isinstance(m, ast.Attribute) and m.attr == "path" for m in ast.walk(n)):
                out += [x for x in loop if x]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("insert", "append") and \
                ast.unparse(n.func.value) == "sys.path" and n.args:
            v = value(n.args[-1])
            if v:
                out.append(v)
    return [os.path.normpath(x) for x in out if os.path.isdir(x)]


def _imports(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            yield from (a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            yield n.module.split(".")[0]


def import_warnings(files):
    """Two folders that both answer one import of a kit's script: which one wins depends on the order they were added in
    (script_enemies_speed SP1: another kit's make_kit). A module's own sys.path lines count for all of one process; HoD
    Tools' own files are not looked into."""
    out = set()
    tools = os.path.normcase(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for f in files:
        trees, dirs, todo = {}, {}, [f]
        while todo and len(trees) < 60:
            p = todo.pop()
            if p in trees or os.path.normcase(os.path.abspath(p)).startswith(tools + os.sep) or re.search(r"[\\/]tools[\\/](hodsense|hodlib)[\\/]", p):
                continue
            try:
                with open(p, encoding="utf-8") as fh:
                    trees[p] = ast.parse(fh.read())
            except (OSError, SyntaxError, ValueError):
                continue
            for d in ([os.path.dirname(f)] if p == f else []) + _paths_added(trees[p], p):
                dirs.setdefault(os.path.normcase(os.path.realpath(d)), d)
            for name in {n for t in trees.values() for n in _imports(t)}:
                todo += [q for q in (os.path.join(d, name + ".py") for d in dirs.values()) if os.path.isfile(q) and q not in trees]
        for p, tree in trees.items():
            for name in set(_imports(tree)):
                got = [d for d in dirs.values() if os.path.isfile(os.path.join(d, name + ".py"))]
                if len(got) > 1:
                    out.add("%s: import %s: %d folders have one (%s): the first in sys.path wins" % (
                        os.path.basename(p), name, len(got), ", ".join(sorted(os.path.basename(d) for d in got))))
    return sorted(out)


# ------------------------------------------------------------------------------------------------ warnings
def _is_dead_only(text):
    return bool(re.search(r"""\[?\(?['"]dead['"]""", text)) and not re.search(r"""dying|['"]hp['"]|enemies\(""", text)


def effect_warnings(k):
    out = []
    for ln in k.get("launches") or []:
        s = setup_of(k, ln)
        dead = ("start", "edit_at_start", "features", "kind_files") if s.get("launch_by") else \
            ("toml", "start", "features", "kind_files", "edit_at_start") if s.get("instances") else ()
        for x in dead:
            if s.get(x):
                out.append("%s: setup.%s has no effect with %s" % (ln.get("id"), x, "launch_by" if s.get("launch_by") else "instances"))
    return out


def api_warnings(k, where, st, schema):
    import hs_api   # noqa: F401  (tools/ into sys.path)
    from hodlib import openhodapi as oa
    name, args = st.get("api"), st.get("args") or {}
    if not schema or not isinstance(name, str) or st.get("expect_error"):
        return []
    plain = {a: v for a, v in args.items() if not (isinstance(v, str) and v[:1] in "$@")} if isinstance(args, dict) else {}
    decl = (schema["functions"].get(name) or {}).get("args", {})
    try:
        if name not in schema["functions"]:
            raise oa.ApiError("unknown", name)
        for a in args:
            if a not in decl:
                raise oa.ApiError("bad args", "unknown arg '%s'" % a)
        oa.check_call({"functions": {name: {"args": {a: d for a, d in decl.items() if a in plain or a not in args}}}}, name, plain)
    except oa.ApiError as e:
        return ["%s: api %s: this build's game API says: %s" % (where, name, e)]
    return []


def gathered(ws):
    """The same warning of several cases as one line with the cases' names."""
    out = {}
    for w in ws:
        m = re.match(r"(\S+/\S+): (.*)", w, re.S)
        for start in ("\"dead\" alone", "both games are only compared", "wait stage has", "this check can't fail"):
            if m and m.group(2).startswith(start):
                out.setdefault(start, []).append(m.groups())
                break
        else:
            out[w] = None
    return [w if v is None else "%s: %s%s" % (v[0][0], v[0][1], " (%d more: %s)" % (
        len(v) - 1, ", ".join(dict.fromkeys(x.split("/")[1] for x, _ in v[1:]))[:200]) if len(v) > 1 else "") for w, v in out.items()]


def came(run_dir, rx):
    """Whether this kit's last run found lines for a log pattern (its evidence keeps the pattern's first 80 characters)."""
    try:
        with open(os.path.join(run_dir, "results.json")) as f:
            return any(re.search(r"/%s/ x[1-9]" % re.escape(rx[:80]), e) for c in json.load(f) for e in c["evidence"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def warnings(k, base, helpers, runs=None, build=True):
    """[text] for a kit that has no errors. helpers: Runner.env's names; runs: the runs folder (values of the newest run)."""
    out = effect_warnings(k)
    last, texts, schema, told = None, None, None, set()
    files = scripts(k, base)
    beside = sorted({p for d in {os.path.dirname(f) for f in files} for sub in ("", "*") for ext in ("py", "lua", "json", "txt")
                     for p in glob.glob(os.path.join(glob.escape(d), sub, "*." + ext))})[:600]
    for s in [setup_of(k, ln) for ln in k.get("launches") or []]:
        beside += [p for m in s.get("mods") or [] if isinstance(m, dict) and isinstance(m.get("file"), str)
                   for p in [os.path.join(base, m["file"])] if p not in beside and os.path.isfile(p)]
    values, last_run = {}, None
    if runs:
        d = hs_break.newest(runs, str(k.get("kit")))
        values = hs_break.load(d) if d else {}
        last_run = hs_break.newest(runs, str(k.get("kit")), "results.json")
    for ln, c, where in cases(k):
        if ln is not last:
            last = ln
            d = install_of(setup_of(k, ln)) if build else None
            b = Build(d) if d else None
            texts, schema = Texts(b, beside) if b else None, b.schema() if b else None
            if build and not d and not setup_of(k, ln).get("attach"):
                no = "the build %r isn't there: log texts and API calls are not checked against it" % setup_of(k, ln).get("source", "game")
                out += [no] if no not in out else []
        for st in c.get("steps") or []:
            out += api_warnings(k, where, st, schema)
            if st.get("wait") == "stage" and isinstance(st.get("timeout", 30), (int, float)) and st.get("timeout", 30) < STAGE_WAIT:
                out.append("%s: wait stage has %s s: a load may take longer (give it %d or more)" % (where, st.get("timeout", 30), STAGE_WAIT))
        for e in c.get("expect") or []:
            if isinstance(e.get("expr"), str):
                if hs_break.can_fail(e["expr"], helpers) is False and not (e["expr"].strip() == "True" and e.get("show")):
                    out.append("%s: this check can't fail, whatever the game does: %s" % (where, e["expr"][:160]))
                if _is_dead_only(e["expr"]):
                    out.append("%s: \"dead\" alone: a killed enemy stays listed as dying (dead false) while it falls; ask for dying or "
                               "hp <= 0 too: %s" % (where, e["expr"][:120]))
            elif "log" in e and not e.get("absent") and e.get("min", 1) <= 0 and e.get("max") is None and not e.get("as"):
                out.append("%s: min 0 and no max: this log check can't fail: %s" % (where, e.get("re") or e.get("text")))
        for x in hs_break.twins(c):
            out.append("%s: both games are only compared with each other: %s. Both may be wrong alike: add what the value must be" % (where, x))
        v = values.get(re.sub(r"[^\w.-]", "_", str(c.get("id"))))
        for src in hs_break.unfailed(c.get("expect") or [], v, lambda vs, lg: _env(helpers, vs, lg)) if v else ():
            out.append("%s: with the last run's values no change of any one of them breaks this check: %s" % (where, src[:160]))
        for kind in ("expect", "skip_if"):
            for e in c.get(kind) or [] if texts else ():
                rx = e.get("re") or (r"\s+".join(re.escape(w) for w in e["text"].split()) if isinstance(e.get("text"), str) else None)
                src = str(e.get("log", ""))
                if not rx or not (src in ("game", "path:") or re.search(r"(?:harmonyrecomp|OpenHoD)[^/\\]*\.log$|_game$", src)) or rx in told:
                    continue
                no = texts.lacks(rx)
                if no:
                    told.add(rx)
                    out.append("%s: no text of this build gives %r, so %s%s" % (
                        where, no[0], "\"absent\" always holds" if e.get("absent") or e.get("max") == 0 else "the line can't come",
                        " (it came in the last run: right if the build says the same)" if last_run and came(last_run, rx) else
                        " (nearest: %r)" % no[1] if no[1] else ""))
    for f in files:
        with contextlib.suppress(OSError, UnicodeDecodeError):
            with open(f, encoding="utf-8") as fh:
                t = fh.read()
            if re.search(r"stage\.enemies|['\"]enemies['\"]", t) and _is_dead_only(t):
                out.append("%s looks at an enemy's \"dead\" and never at \"dying\": a killed enemy stays listed while it falls" % os.path.basename(f))
    return gathered(out) + import_warnings(files)


def _env(helpers, vars_, logs):
    e = dict(helpers)
    e.update(n=lambda name: len(logs.get(name) or []), matches=lambda name: list(logs.get(name) or []),
             first=lambda name: (logs.get(name) or [None])[0])
    e.update(vars_)
    return e
