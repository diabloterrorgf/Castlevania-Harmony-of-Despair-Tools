"""The release HoD proxy holds no mod-specific code (user, 2026-12-01: from the release after 0.5.5 no compiled Dana
mods, nothing mod-specific in the proxy; tools/hodproxy/build.cmd builds it with HOD_RETIRED_NATHAN).

A hub feature is in a proxy build exactly when its id is linked as a whole string (features.h's kSpecs rows, which the
Mod Loader's hub_ready reads the same way), and each retired port logs under its own name. So a DLL is checked for:
the feature ids of the retired ports (nathan-dss, card-icon, and K7's familiars / shield-rod) and their own log
prefixes and data file names, and the retired switches that held one mod's data (Enhanced Level Editor Features' six
blocks and three mirror tags, now the mod's own kinds) and the mark named after the Catacombs kit (2026-12-05). The
engine's generic names (glyph as an item kind, host:soma) are not checked.

  python -I tools/hodlib/proxyrelease.py <dxgi.dll> [...]      exit 1 if one holds mod-specific code

The same rule covers the tools: Dana's ported mods' compiled module code (DANA_PACKAGES: Nathan's DSS module and the
CotM enemies' modules, Python and C++) stays in the checkout for development builds and is never packaged
(tools/build_exe.py leaves it out of the program, tools/make_package.py checks the package with dana_files and
dana_modules).
"""
import os
import sys

# (Dana's ported mods' compiled module code, tools/<package>: kept for dev builds and --nathan-compiled, never shipped)
DANA_PACKAGES = ("nathanmodule", "cotmmodule")


def dana_modules(names):
    """The Python module names (a compiled program's module list) that are Dana-port module code."""
    return sorted(n for n in names if n.split(".")[0] in DANA_PACKAGES)


def dana_file_names(tools_src):
    """The names of the files the Dana-port packages hold in this checkout (their Python and C++ sources, not their
    tests or caches): a copy of one under another folder is still found."""
    out = set()
    for pkg in DANA_PACKAGES:
        for root, dirs, files in os.walk(os.path.join(tools_src, pkg)):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "test", "tests")]
            out.update(f for f in files if f.endswith((".py", ".cpp", ".h")) and not f.startswith("test_")
                       and f != "__init__.py")
    return out


def dana_files(folder, tools_src):
    """[relative path] of the files under `folder` (a package) that are Dana-port module code: in a folder named as one
    of DANA_PACKAGES, or named as one of their source files (dana_file_names), compiled caches included."""
    names = dana_file_names(tools_src)
    found = []
    for root, dirs, files in os.walk(folder):
        rel_root = os.path.relpath(root, folder)
        parts = [] if rel_root == "." else rel_root.split(os.sep)
        for f in files:
            base = f.split(".")[0] if f.endswith((".pyc", ".pyo")) else None   # (x.cpython-315.pyc: from x.py)
            if (any(p in DANA_PACKAGES for p in parts) or f in names or
                    (base and base + ".py" in names)):
                found.append(os.path.join(rel_root, f).replace(os.sep, "/") if parts else f)
    return sorted(found)

# (the retired ports: feature ids as linked (with their terminating NUL), and strings only their code holds)
RETIRED = {
    "nathan-dss (nathan.h, the compiled Nathan)": [b"nathan-dss\0", b"nathan-dss.dat", b"nathan-dss: "],
    "card-icon (cardicon.h's legacy card-icon.txt)": [b"card-icon\0", b"card-icon: "],
    "familiars (K7 C3)": [b"familiars\0", b"familiars.dat", b"familiars: "],
    "shield-rod (K7 C2)": [b"shield-rod\0", b"shield-rod.dat", b"shield-rod: "],
    # (one mod's data compiled in: Enhanced Level Editor Features' six blocks (HOD_COLLSHAPES=1) and its HIDE/AUTO/DOOR
    # mirror tags (feature hidden-warp); the mod declares them as kinds. And the shot-module mark named after one kit.)
    "Enhanced Level Editor Features' legacy switches (collshapes.h, hiddenwarp.h)": [
        b"hidden-warp\0", b"H\0O\0D\0_\0C\0O\0L\0L\0S\0H\0A\0P\0E\0S\0\0\0", b"Enhanced Level Editor Features"],
    "the Catacombs kit's mark (hodshotmodules cotm)": [b"hodshotmodules cotm\0"],
    # (not a mod port: the dev hit-flags census build, HOD_HIT_CENSUS, which must never ship)
    "hitcensus (the dev hit-flags census build)": [b"hitcensus\0", b"hitcensus: "],
    # (not a mod port: the dev net probe build, HOD_NETPROBE, C-online-remote-mirror-rate; must never ship)
    "netprobe (the dev net probe build)": [b"netprobe\0", b"NETPROBE "],
}


def mod_specific(data):
    """[(port, marker)] of the retired ports' markers found in a proxy DLL's bytes ([] for a clean release build)."""
    return [(port, m.decode("ascii").rstrip("\0")) for port, marks in RETIRED.items() for m in marks if m in data]


def check_file(path):
    """Raises SystemExit naming what a DLL holds when it has a retired port's code built in."""
    with open(path, "rb") as f:
        found = mod_specific(f.read())
    if found:
        ports = sorted({p for p, _m in found})
        raise SystemExit("%s has mod-specific code built in (%s): build it with tools/hodproxy/build.cmd "
                         "(HOD_RETIRED_NATHAN)" % (path, "; ".join(ports)))


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    bad = 0
    for path in argv:
        with open(path, "rb") as f:
            found = mod_specific(f.read())
        print("%s: %s" % (path, "clean (no retired port built in)" if not found else
                          "MOD-SPECIFIC: " + ", ".join("%s [%s]" % (p, m) for p, m in found)))
        bad |= bool(found)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
