"""Building a module for another system than Windows (docs/research/PLATFORMS_PLAN.md §2 G2): what enemymodule.build and
playermodule.build do differently when their `target` (a buildtarget.PLATFORMS id) isn't windows-x64. Only OpenHoD has
such builds. As on Windows, the commands are those of the recomp's own build tree: here the one its CMake preset for
the target made (out/build/android-arm64-release, ...), with the compiler of that tree (the NDK's, or a Linux clang).
Codegen runs on this PC for every target: the code it writes is the same.

The Windows build uses nothing from here but link_command's first half and `tag`, with the results it always had."""
import os
import re
import shlex
import subprocess

from . import buildtarget, modulelib

DEFAULT = buildtarget.DEFAULT
# The fork's CMakePresets.json names, and so the folders under out/build. No macOS and iOS: modulelib reads no Mach-O
# library and their game names no build of its SDK library yet, so it would load no module (its modules.h).
PRESETS = {"linux-x64": "linux-amd64-release", "linux-arm64": "linux-arm64-release",
           "android-arm64": "android-arm64-release"}


# The system modules are built for unless a caller names another: this PC's own.
HOST = modulelib.HOST if modulelib.HOST in PRESETS else DEFAULT


class TargetError(ValueError):
    pass


def tag(profile, target):
    """The profile's name in work folders, descriptions and their file names: "hodfork" for this PC's own system (and for
    Windows), "hodfork-android-arm64" for another."""
    return profile if target in (DEFAULT, HOST) else "%s-%s" % (profile, target)


def use(p, target):
    """The profile `p` (enemymodule.profile) for `target`: p itself for Windows."""
    if target == DEFAULT:
        return p
    if target not in buildtarget.PLATFORMS:
        raise TargetError("unknown build target %s" % target)
    if target not in PRESETS:
        raise TargetError("modules can't be built for %s yet" % buildtarget.name(target))
    if p.get("runtime_prefix") != "rex":
        raise TargetError("%s has no builds for %s" % (p["title"], buildtarget.name(target)))
    return dict(p, target=target, build_dir=p["build_dir"] if p.get("recipe") else
                os.path.join(os.path.dirname(p["build_dir"]), PRESETS[target]),
                runtime_dll=modulelib.library_file("rexkernel", target))


def of(p):
    return p.get("target", DEFAULT)


RUN = subprocess.run   # (how every program of a module build runs; hodlib/phonekit.py puts one in that can be stopped)


def run(cmd, **kw):
    """RUN of a command line as a build.ninja of this PC writes it."""
    return RUN(cmd if os.name == "nt" else shlex.split(cmd), **kw)


def compiler(rule):
    """The compiler of a CMake compile rule and the options it gives before the rule's variables (--target=...,
    --sysroot=...), as one piece of a command line; None when the rule names none."""
    m = re.match(r'(?:\$\{\w+\})*((?:"[^"]+"|[^\s"$]+)(?: +(?:"[^"]*"|[^\s"$])+)*)(?=\s|$)', rule)
    return m.group(1) if m else None


_RPATH = re.compile(r"""-Wl,-rpath(?:-link)?,(?:"[^"]*"|'[^']*'|[^\s"'])*""")
_DEPFILE = re.compile(r"""(?:-Wl,|-Xlinker )--dependency-file=(?:"[^"]*"|[^\s"])*""")   # (CMake's own, for its next build)


def link_command(p, cc, link, out, objs, work, name, unescape, remap, pdb_name_only):
    """The command that links a module's object files. `link`: the link variables of the reference module in the
    build tree; `name`: the library's name without its ending."""
    def var(k):
        return unescape(link.get(k, ""))
    if p.get("recipe"):
        from . import pckit, phonekit
        paths = os.path.abspath(out), [os.path.abspath(o) for o in objs]
        return pckit.link_command(p, link, *paths, work) if p.get("pc_kit") else phonekit.link_command(p, link, *paths)
    if of(p) != DEFAULT:
        out, objs = os.path.abspath(out), [os.path.abspath(o) for o in objs]   # (link_folder)
    files = " ".join('"%s"' % o for o in objs)
    if of(p) == DEFAULT:
        return '%s -nostartfiles -nostdlib %s %s -shared -o "%s" -Xlinker /MANIFEST:EMBED -Xlinker /implib:"%s" ' \
               '-Xlinker /version:0.0 %s%s %s' % (
                   cc, var("LANGUAGE_COMPILE_FLAGS"), var("LINK_FLAGS"), out, os.path.join(work, name + ".lib"),
                   pdb_name_only, files, remap(var("LINK_LIBRARIES"), p))
    # (the tree's own -rpath names this PC's folders: the game has loaded the SDK's libraries before any module, and a
    # library that is there is found by its name. The debug information isn't shipped)
    libs = _RPATH.sub("", var("LINK_PATH") + " " + var("LINK_LIBRARIES"))
    return '%s -fPIC %s %s %s -shared -Wl,-soname,%s -Wl,--no-undefined -Wl,--strip-debug -o "%s" %s %s' % (
        cc, var("LANGUAGE_COMPILE_FLAGS"), var("ARCH_FLAGS"), _DEPFILE.sub("", _RPATH.sub("", var("LINK_FLAGS"))), os.path.basename(out),
        out, files, libs)


def link_folder(p, work):
    """Where link_command's command runs: the build tree's own paths may be relative to it."""
    return work if of(p) == DEFAULT else p["build_dir"]


def engine_flags(p):
    """Compile flags tools/enemyai/hodai_engine.cpp needs off Windows: the Windows calls it makes come from the fork's
    compatibility windows.h. (The engine's own files stay as they are: enemymodule.engine_version hashes them, and
    every player's modules would be marked as built from an old engine.)"""
    if of(p) == DEFAULT:
        return " -fno-rtti" if p.get("pc_kit") else ""   # (names of types nothing asks for, from a library that isn't in the kit)
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(p["build_dir"]))), "src", "hod", "platform", "compat")
    if not os.path.isfile(os.path.join(d, "windows.h")):
        raise TargetError("%s is missing (an OpenHoD checkout without the platform layer)" % os.path.join(d, "windows.h"))
    return ' -I"%s" -D_WINDOWS_ -include windows.h' % d.replace("\\", "/")


def sdk_folders(p, link, unescape):
    """The folders of the SDK libraries the reference module links."""
    out = []
    for quoted, bare in re.findall(r'"([^"]+\.so)"|([^\s",]+\.so)(?=\s|$)', unescape(link.get("LINK_LIBRARIES", ""))):
        f = os.path.normpath(os.path.join(p["build_dir"], quoted or bare))
        if os.path.basename(f).startswith("librex") and os.path.isfile(f) and os.path.dirname(f) not in out:
            out.append(os.path.dirname(f))
    return out


def sdk_library(p, link, unescape):
    """The SDK library that loads modules (librexkernel.so), as the build tree links it; None when it isn't there."""
    files = (os.path.join(d, p["runtime_dll"]) for d in sdk_folders(p, link, unescape))
    return next((f for f in files if os.path.isfile(f)), None)


def imports(path, p, cc, link, unescape):
    """{SDK library: [symbol]} a module built here needs, as enemymodule.runtime_imports. A symbol that neither the
    SDK's libraries nor the system's have is refused: the game couldn't load the module."""
    if p.get("recipe"):
        from . import phonekit
        folders = phonekit.library_folders(p)
    else:
        folders = sdk_folders(p, link, unescape)
    for lib in modulelib.Elf(path).needed:
        if any(os.path.isfile(os.path.join(d, lib)) for d in folders):
            continue
        r = run("%s -print-file-name=%s" % (cc, lib), capture_output=True, text=True)   # (the compiler knows its sysroot)
        f = r.stdout.strip()
        if not r.returncode and os.path.isabs(f) and os.path.isfile(f):
            folders.append(os.path.dirname(f))
    out = modulelib.imports(path, p["runtime_prefix"], folders)
    lost = out.pop("", None)
    if lost:
        raise TargetError("the built module needs %d functions that no library it names has (%s)" % (
            len(lost), ", ".join(s[:60] for s in lost[:3])))
    return out
