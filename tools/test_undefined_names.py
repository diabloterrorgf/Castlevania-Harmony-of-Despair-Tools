"""No Python file of ours uses a name that is defined nowhere. Python only notices when that line runs: a missing import in
hodlib/mod2check.py took down the Mod Loader's whole list, for players with one kind of mod only, past every test (27 Dec 2026).
Reads the files git knows (work/ and docs/ are not shipped and left out), runs none of them. By Python's own symtable: a name a
file reads as a global must be set, imported or declared global somewhere in that file, or be built in.

  .venv/Scripts/python.exe -I tools/test_undefined_names.py             the check
  ...                         tools/test_undefined_names.py FOLDER ...  other folders (every .py in them)
"""
import builtins
import os
import subprocess
import symtable
import sys
import warnings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOT_SHIPPED = ("work/", "docs/")
KNOWN = set(dir(builtins)) | {"__file__", "__path__", "__builtins__", "__annotations__", "__conditional_annotations__", "__class__",
                              "__module__", "__qualname__", "__classdict__"}
# (path, name) -> why it is right although this check can't see it
ALLOWED = {
    ("tools/hodlib/test_ds_sprite.py", "FRAG"): "set through globals()",
}
FAILS = []


def check(c, what, detail=""):
    print(("ok   " if c else "FAIL ") + what + ("" if c else "\n       " + str(detail)))
    if not c:
        FAILS.append(what)


def undefined(src, name="x.py"):
    """[(line of the function that uses it, function, name)] of a file's text."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")   # (an old "\w" in a text is not our business here)
        top = symtable.symtable(src, name, "exec")
    tables, todo = [], [top]
    while todo:
        t = todo.pop()
        tables.append(t)
        todo += t.get_children()

    def here(s):
        return s.is_assigned() or s.is_imported() or s.is_namespace() or s.is_parameter()
    known = KNOWN | {s.get_name() for s in top.get_symbols() if here(s)}
    known |= {s.get_name() for t in tables[1:] for s in t.get_symbols() if s.is_declared_global() and here(s)}
    # (is_global is also true for the locals of a function that is itself called "top": hence here())
    return sorted({(t.get_lineno(), t.get_name(), s.get_name()) for t in tables for s in t.get_symbols()
                   if s.is_referenced() and (t is top or s.is_global()) and s.get_name() not in known
                   and not (t is not top and here(s) and not s.is_declared_global())})


def files(folders):
    if folders:
        return sorted(os.path.join(d, f) for top in folders for d, _s, fs in os.walk(top) for f in fs if f.endswith(".py"))
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--", "*.py"], capture_output=True, check=True).stdout.decode()
    return [os.path.join(ROOT, f) for f in out.split("\0") if f and not f.startswith(NOT_SHIPPED)]


def test_itself():
    def names(src):
        return [n for _l, _f, n in undefined(src)]
    check(names("def f(xs):\n    from . import a\n    return [a(x) for x in xs if isinstance(x, b.Ref)]\n") == ["b"], "a missing import inside a list is found")
    check(names("print(gone)\n") == ["gone"] and names("class A:\n    def f(self):\n        return other\n") == ["other"], "... in a file's own lines and a class")
    check(names("import os.path as p\ndef f():\n    global g\n    g = 1\ndef h():\n    return g, p, len, __file__\n") == [], "a name set by global, imports, built-ins")
    check(names("def top(k):\n    n = k\n    return n\ndef out():\n    v = 1\n    def inner():\n        return v\n    return inner, top\n") == [], "a function called top, an outer function's name")
    check(names("def top(k):\n    return k, lost\n") == ["lost"], "... and what is missing in it")
    check(names("try:\n    import x\nexcept ImportError as e:\n    x = e\nf = lambda q: [y for y in q if x]\nclass C:\n    z = 1\n    w = z\n") == [], "try, lambda, class values")


def main(folders):
    test_itself()
    fs, bad, used = files(folders), [], set()
    for path in fs:
        if not os.path.isfile(path):   # (deleted, not committed yet)
            continue
        rel = os.path.relpath(path, ROOT).replace("\\", "/") if path.startswith(ROOT) else path.replace("\\", "/")
        with open(path, "rb") as f:
            src = f.read()
        try:
            found = undefined(src, rel)
        except (SyntaxError, ValueError) as e:
            bad.append("%s can't be read: %s" % (rel, e))
            continue
        for line, func, name in found:
            if (rel, name) in ALLOWED:
                used.add((rel, name))
            else:
                bad.append("%s:%d %s uses %s, which nothing there defines or imports" % (rel, line, func, name))
    check(len(fs) > (0 if folders else 700), "%d Python files read" % len(fs))
    check(not bad, "every name is defined", "\n       ".join(bad))
    if not folders:
        check(used == set(ALLOWED), "no exception is left over", sorted(set(ALLOWED) - used))
    print("\n%s" % ("FAILED: %d" % len(FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
