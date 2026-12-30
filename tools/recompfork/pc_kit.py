"""What HoD Tools carries so that a player's PC can make OpenHoD's game itself (modloader/pc_code.py):

  py -3 -I tools/recompfork/pc_kit.py --tree TREE --install INSTALL --sdk-source SDK --before KIT [--out FOLDER] [--toolchain DIR] [--jobs N]

TREE: a fork checkout built for Windows (out/build/win-amd64-release), only read. Its build.ninja is the recipe. INSTALL: the game installed
from that build, the one that was tested: our program is taken from there. SDK: the checkout its SDK was built from (its CREDITS.md). FOLDER
(openhod_kit beside tools: make_package.py puts it into HoD Tools' download from there) gets
  program/   our finished program with the SDK's DLLs     programs/ the translator, Clang and the linker
  headers/   small ones of our own (windows_kit), the compiler's and the SDK's     config/ the translator's settings
  link/      link files made of names (the fork's scripts/game_dll.py), the SDK's    ours/ our add-ons to the game's modules, compiled
  licenses/  the licence of everything in it, and the list of them
  partition/ which function the translator puts in which file       recipe.json, made_from.json      seen.json for the next kit, not packed
  files.json every file with its size and SHA-256: modloader/pc_make.py looks whether an update was unzipped whole
--before: the kit players have now; without it (--no-before) every PC compiles the whole game again after the update (phone_objects.py).

Nothing the translator wrote and nothing compiled from it goes in, and nothing of Microsoft's development kits: the plan's sections 2 and
3 (docs/research/WINDOWS_BUILD_ON_PC_PLAN.md) say what may be passed on. pc_clean.py checks both. The kit names no folder of this PC."""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import app_licenses   # noqa: E402
import utf8_paths   # noqa: E402
import fork_env   # noqa: E402
from hodlib import buildtarget, msruntime   # noqa: E402
import phone_kit   # noqa: E402
import phone_libs   # noqa: E402
import phone_objects   # noqa: E402

CLANG = "clang+llvm-22.1.8-x86_64-pc-windows-msvc"
KIT = os.path.join(HERE, "windows_kit")
PROGRAM = buildtarget.program("windows-x64")
SPACE = 700 << 20
TRANSLATOR = ["rex%s.dll" % n for n in ("filesystem", "kernel", "xam", "xbdm", "hid", "apu", "ui", "gpu")]   # (what the translator loads by name: the SDK's app.cpp)
SDK_LIBS = ("rexppc", "rexkernel", "rexxam", "rexxbdm", "rexbase")
# Our add-ons that keep lists of their own: built with the C++ library's headers, without its exceptions, as our own program is.
WITH_LIBRARY = ("dll_fcdracula.cpp", "dll_ryukotsu.cpp")
# {link file: (the DLL every PC with the game has, its functions)}
SYSTEM = {
    "runtime": ("VCRUNTIME140.dll", ["memcmp", "memcpy", "memmove", "memset", "strchr", "strrchr", "__C_specific_handler", "__CxxFrameHandler3", "_purecall"]),
    "maths": ("api-ms-win-crt-math-l1-1-0.dll", ["ceil", "ceilf", "floor", "floorf", "fma", "fmaf", "pow", "sqrt", "sqrtf",
                                                    "atan2", "atan2f", "cos", "cosf", "fmod", "fmodf", "hypot", "round", "sin", "sinf"]),   # (from atan2 on: enemies' AI engine)
    "text": ("api-ms-win-crt-string-l1-1-0.dll", ["strcmp", "strlen", "strncmp", "strnlen"]),
    "print": ("api-ms-win-crt-stdio-l1-1-0.dll", ["__stdio_common_vsprintf", "__stdio_common_vsscanf"]),
    "memory": ("api-ms-win-crt-heap-l1-1-0.dll", ["calloc", "free", "malloc"]),
    "end": ("api-ms-win-crt-runtime-l1-1-0.dll", ["abort", "terminate", "_invalid_parameter_noinfo_noreturn", "_invoke_watson"]),
    "locks": ("MSVCP140.dll", ["_Mtx_lock", "_Mtx_unlock", "_Mtx_init_in_situ", "_Mtx_destroy_in_situ", "?_Throw_Cpp_error@std@@YAXH@Z",
                               "?_Xlength_error@std@@YAXPEBD@Z", "?_Xbad_alloc@std@@YAXXZ", "?_Raise_handler@std@@3P6AXAEBVexception@stdext@@@ZEA DATA"]),
    "windows": ("KERNEL32.dll", ["AcquireSRWLockExclusive", "GetEnvironmentVariableA", "GetModuleHandleW", "GetProcAddress", "ReleaseSRWLockExclusive",
                                 "SleepConditionVariableSRW", "VirtualProtect", "VirtualQuery", "WakeAllConditionVariable"]),
    "stack": ("ntdll.dll", ["__chkstk"]),   # (what a function with much of its own on the stack asks first)
}
# The licences: app_licenses.py's list without what only the Android app holds, and what only the SDK for Windows has.
ANDROID_ONLY = ("tools", "ndk", "roboto", "python", "numpy", "pillow", "expat", "libffi", "xz")
WINDOWS_ONLY = (("sdk:dxbc", "DXBC checksum by AMD", "graphics", "MIT", "", False),
                ("sdk:dxc", "DirectX Shader Compiler", "graphics", "University of Illinois Open Source License", "https://github.com/microsoft/DirectXShaderCompiler", False),
                ("sdk:tracy", "Tracy", "measuring, in the SDK's headers", "BSD 3-Clause", "https://github.com/wolfpld/tracy", False))
DROPPED = re.compile(r'(?:-Xclang )?--dependent-lib=\S+|-Xclang|-Winvalid-pch|"-fmacro-prefix-map=[^"]*"|-fmacro-prefix-map=\S+|-x c\+\+-header|-emit-pch|-c$')


def run(*command, **more):
    r = subprocess.run(command, capture_output=True, text=True, **more)
    if r.returncode:
        raise SystemExit("%s: %s" % (os.path.basename(command[0]), (r.stdout + r.stderr)[-4000:]))
    return r.stdout


def link_file(tools, folder, name, dll, names):
    path = os.path.join(folder, name)
    with open(path + ".def", "w", encoding="ascii", newline="\n") as f:
        f.write('LIBRARY "%s"\nEXPORTS\n%s' % (dll, "".join("  %s\n" % n for n in names)))
    run(os.path.join(tools, "llvm-lib.exe"), "/nologo", "/machine:x64", "/def:%s.def" % path, "/out:%s.lib" % path)
    os.remove(path + ".def")


def statements(ninja, pattern):
    """[(what is built, from what, {variable: value})] of the build file's statements whose target fits."""
    for target, inputs, rest in re.findall(r"(?m)^build (%s): \S+ (.*)\n((?:  .*\n)*)" % pattern, ninja):
        yield target, phone_kit.split(inputs.split(" | ")[0].split(" || ")[0]), dict(re.findall(r"(?m)^  (\w+) = (.*)$", rest))


def options(ninja):
    """The options of the translated files, the same for every one. An option that this script doesn't know goes along."""
    flags, defines = set(), set()
    for _, _, has in statements(ninja, r"\S+?[\\/]generated[\\/]\w+[\\/]\w+_recomp\.\d+\.cpp\.obj"):
        text = re.sub(r'(-Xclang )?-include(-pch)?( -Xclang)? ("[^"]*"|\S+)', " ", has["FLAGS"])
        flags.add(tuple(sorted(DROPPED.sub(" ", text).split())))   # (single words: the order says nothing)
        defines.add(tuple(d for d in has.get("DEFINES", "").split() if not re.search(r"_EXPORTS$|^-DCMAKE_INTDIR", d)))
    if len(flags) != 1 or len(defines) != 1:
        raise SystemExit("the translated files are compiled in %d ways with %d sets of definitions, not in one" % (len(flags), len(defines)))
    return list(flags.pop()) + list(defines.pop())


def program(install, build, to):
    """Our finished program with what lies beside it, as it was tested; nothing that was made from the game and nothing of the player's."""
    for n in (PROGRAM, "openhod.json", "openhod_game.dll"):
        if not os.path.isfile(os.path.join(install, n)):
            raise SystemExit("%s is no install made this way: it has no %s" % (install, n))
    if phone_objects.sha(os.path.join(install, PROGRAM)) != phone_objects.sha(os.path.join(build, PROGRAM)):
        raise SystemExit("%s is of another build than %s" % (install, build))
    for n in sorted(os.listdir(install)):
        if os.path.isfile(os.path.join(install, n)) and (n in (PROGRAM, "openhod.json") or n.endswith(".dll") and not re.match(r"harmonyrecomp_|openhod_game|steam_api", n)):
            shutil.copyfile(os.path.join(install, n), os.path.join(to, n))
    path = os.path.join(to, "openhod.json")
    with open(path, encoding="utf-8-sig") as f:
        stamp = json.load(f)
    stamp.pop("tools_dir", None)   # (a folder of this PC: forkinstall.stamp_tools_dir writes the player's)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(stamp, f, indent=2)
    if os.path.isdir(os.path.join(install, "shader_seed")):
        shutil.copytree(os.path.join(install, "shader_seed"), os.path.join(to, "shader_seed"))


def licences(out, tree, sdk_source, package):
    """The text of every licence. A part without one stops the kit: it may not be passed on."""
    parts = tuple(p for p in app_licenses.PARTS if p[0] not in ANDROID_ONLY) + WINDOWS_ONLY
    found = {k: v for k, v in app_licenses.sources(tree, sdk_source, package, "", "", "").items() if k not in ANDROID_ONLY}
    if "monocypher" not in found:   # (a tree from before rooms by code: its program holds none)
        parts = tuple(p for p in parts if p[0] != "monocypher")
    problems = app_licenses.make(os.path.join(out, "licenses"), found, "", "", True, parts=parts)[1]
    if problems:
        raise SystemExit("licences: " + "; ".join(problems))


def runtime(*folders):
    """Microsoft's C++ runtime stays out (the player installs it, hodlib/msruntime.py), and that file asks for one as new as ours."""
    brought = [n for f in folders for n in os.listdir(f) if msruntime.THEIRS.match(n)]
    if brought:
        raise SystemExit("Microsoft's C++ runtime must not go along: %s" % ", ".join(sorted(set(brought))))
    ours = max(tuple(int(n) for n in os.path.basename(f).split(".")[:2]) for f in glob.glob(os.path.join(glob.escape(fork_env.VS), "VC", "Tools", "MSVC", "14.*")))
    if ours > msruntime.NEEDED:
        raise SystemExit("our programs are built with Visual Studio's %d.%d tools: hodlib/msruntime.py NEEDED must ask for that" % ours)


def make(tree, out, toolchain, install, sdk_source, before=None, jobs=6):
    build = os.path.join(tree, "out", "build", "win-amd64-release")
    with open(os.path.join(build, "build.ninja"), encoding="utf-8") as f:
        ninja = f.read()
    clang = os.path.join(toolchain, CLANG)
    tools = os.path.join(clang, "bin")
    sdk = re.search(r'"([^"]+)/win-amd64/lib/rexbase\.lib"', ninja)[1] + "/win-amd64"
    shutil.rmtree(out, ignore_errors=True)
    for n in ("headers", "link", "ours", "config", "programs", "program"):
        os.makedirs(os.path.join(out, n))

    program(install, build, os.path.join(out, "program"))
    licences(out, tree, sdk_source, sdk)

    # headers
    shutil.copytree(KIT, os.path.join(out, "headers", "small"))
    shutil.copytree(glob.glob(os.path.join(glob.escape(clang), "lib", "clang", "*", "include"))[0], os.path.join(out, "headers", "clang", "include"),
                    ignore=lambda d, names: [n for n in names if n in ("cuda_wrappers", "openmp_wrappers", "ppc_wrappers", "llvm_libc_wrappers", "zos_wrappers", "hlsl")
                                             or re.match(r"arm|riscv|opencl|amdgpu|s390|vecintrin|altivec|hexagon|hvx|wasm|nvptx|spirv|sifive|andes|xtensa|lasx|lsx|larch|msa", n)])
    for n in ("rex", "simde"):
        shutil.copytree(os.path.join(sdk, "include", n), os.path.join(out, "headers", "rex", n))
    compile_line = ["--target=x86_64-pc-windows-msvc", "-nostdinc", "-I{kit}/headers/small/std", "-I{kit}/headers/small", "-isystem", "{kit}/headers/rex",
                    "-isystem", "{kit}/headers/clang/include", "-mno-incremental-linker-compatible"] + options(ninja)   # (that word: no time of day in the objects)

    # what is linked in
    link = os.path.join(out, "link")
    for n in ("program.lib", "replaced.obj", "game.def"):
        shutil.copyfile(os.path.join(build, "game_dll", n), os.path.join(link, n))
    for n in SDK_LIBS:
        shutil.copyfile(os.path.join(sdk, "lib", n + ".lib"), os.path.join(link, n + ".lib"))
    for name, (dll, names) in SYSTEM.items():
        link_file(tools, link, name, dll, names)
    run(os.path.join(tools, "clang++.exe"), *fill(out, compile_line), "-c", os.path.join(tree, "src", "gamedll", "module_start.cpp"), "-o", os.path.join(link, "module_start.obj"))

    # the modules
    base = ["/nologo", "/dll", "/nodefaultlib", "/machine:x64", "/opt:ref", "/opt:noicf", "/brepro", "/errorlimit:5"]
    known = ["{kit}/link/%s.lib" % n for n in SDK_LIBS + tuple(SYSTEM)]
    libraries = {}   # {translated folder: (library, our add-ons to it)}
    for library, inputs, _ in statements(ninja, r"harmonyrecomp_\w+\.dll(?: \S+\.lib)?"):
        made = {m[1] for m in (re.search(r"[\\/]generated[\\/](\w+)[\\/]", p) for p in inputs) if m}
        ours = [m[1].replace("\\", "/") for m in (re.search(r"\.dir[\\/](src[\\/].*)\.obj$", p) for p in inputs) if m]
        if len(made) != 1:
            raise SystemExit("%s comes from %d translated folders" % (library, len(made)))
        libraries[made.pop()] = library.split(" ")[0], ours
    with open(os.path.join(tree, "harmonyrecomp_manifest.toml"), encoding="utf-8") as f:
        head, *blocks = f.read().split("[[modules]]")
    modules = []
    for block in blocks:
        value = dict(re.findall(r'(?m)^(\w+) = "?([^"\n]+)"?$', block))
        folder, file = value["out_directory_path"].split("/")[-1], value["file_path"]
        dlc = re.match(r"assets/dlc/([0-9A-F]{42})/(.*)", file)
        library, sources = libraries.pop(folder)
        modules.append({"library": library, "folder": folder, "ours": [addon(tree, out, clang, compile_line, folder, s) for s in sources],
                        "link": ["/entry:OpenHodModuleStart", "{kit}/link/module_start.obj"] + known, "file": file,
                        "dlc": phone_kit.number(tree, dlc[1]) if dlc else None, "path": dlc[2] if dlc else file[len("assets/"):], "manifest": "[[modules]]" + block})
    if libraries or len(modules) < 100:
        raise SystemExit("the build doesn't look as this script knows it: %d modules, not in the manifest: %s" % (len(modules), sorted(libraries)))
    for p in glob.glob(os.path.join(glob.escape(tree), "harmonyrecomp*.toml")):
        if "manifest" not in os.path.basename(p):
            shutil.copyfile(p, os.path.join(out, "config", os.path.basename(p)))

    # the programs, ours included
    for source, n in ((os.path.join(tools, "clang.exe"), "clang.exe"), (os.path.join(tools, "lld-link.exe"), "lld-link.exe")):
        shutil.copyfile(source, os.path.join(out, "programs", n))
    wanted = ["rexglue.exe"] + TRANSLATOR   # (and the SDK's DLLs that these start with)
    for one in wanted:
        shutil.copyfile(os.path.join(sdk, "bin", one), os.path.join(out, "programs", one))
        wanted += [n for n in needs(tools, os.path.join(sdk, "bin", one)) if n not in wanted and os.path.isfile(os.path.join(sdk, "bin", n))]
    utf8_paths.give(os.path.join(out, "programs", "rexglue.exe"))   # (else it can't open its settings in C:\\Users\\Jörg; clang and lld-link can)
    runtime(os.path.join(out, "program"), os.path.join(out, "programs"))
    recipe = {"space": SPACE, "manifest": head, "modules": modules, "link": base, "module_flags": [], "compile": compile_line,
              "main": {"library": "openhod_game.dll", "folder": "default", "ours": [],
                       "link": ["/noentry", "/def:{kit}/link/game.def", "{kit}/link/replaced.obj", "{kit}/link/program.lib"] + known}}
    one = phone_objects.P._digest(digest(out, "headers"), phone_objects.sha(os.path.join(out, "programs", "clang.exe")), json.dumps(compile_line))
    recipe["compiler"], recipe["translator"] = one, phone_objects.sha(os.path.join(out, "programs", "rexglue.exe"))
    write(out, recipe)
    kept = phone_objects.add(out, tree, {"rexglue": [os.path.join(out, "programs", "rexglue.exe")], "clang": [os.path.join(out, "programs", "clang.exe")],
                                         "ld": [os.path.join(out, "programs", "lld-link.exe")]}, jobs, before, code=pc_tree)
    shutil.rmtree(os.path.join(out, "programs", "logs"), ignore_errors=True)   # (the translator's, from this PC)
    with open(os.path.join(out, "recipe.json"), encoding="utf-8") as f:
        recipe = json.load(f)
    recipe["stamp"] = phone_objects.P._digest(digest(out, "link", "ours", "config", "partition"), json.dumps(recipe, sort_keys=True))
    write(out, recipe)

    def git(*args):
        return run("git", "-C", tree, *args).strip()
    with open(os.path.join(out, "made_from.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain", "--untracked-files=no"))}, f)
    rows, zipped = listed(out)
    print("%d files, %.1f MB, %.1f MB in a zip" % (len(rows), sum(r[0] for r in rows.values()) / 1e6, zipped / 1e6))
    named = []
    for d, _, names in os.walk(out):
        for n in names:
            with open(os.path.join(d, n), "rb") as f:
                if phone_libs.holds_pc_path(f.read()):
                    named.append(os.path.relpath(os.path.join(d, n), out))
    print("%s: %d modules. After the update a PC compiles %d of %d files again" % (out, len(modules), kept[1] - kept[0], kept[1]))
    if named:
        print("WARNING: not to be shared, these name a folder of this PC: %s" % ", ".join(named[:10]))


def listed(out):
    """Writes files.json -> (its rows, the bytes the files take in a zip)."""
    rows, zipped = {}, 0
    for d, dirs, names in os.walk(out):
        dirs.sort()
        for n in sorted(names):
            if d == out and n in ("seen.json", "files.json"):
                continue
            path = os.path.join(d, n)
            with open(path, "rb") as f:
                zipped += len(zlib.compress(f.read(), 9))
            rows[os.path.relpath(path, out).replace(os.sep, "/")] = [os.path.getsize(path), phone_objects.sha(path)]
    with open(os.path.join(out, "files.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rows, f, indent=0)
    return rows, zipped


def pc_tree(folder, kit, programs, tree, jobs):
    import pc_code

    class Tree(phone_objects.Tree, pc_code.Code):
        """phone_objects' builder of all of a checkout's game files, the way a PC builds them"""
        COMPILER = "clang.exe"
    return Tree(folder, kit, programs, tree, jobs)


def fill(kit, args):
    return [a.replace("{kit}", kit.replace("\\", "/")) for a in args]


def write(out, recipe):
    with open(os.path.join(out, "recipe.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(recipe, f, indent=1)


def digest(out, *folders):
    h = hashlib.sha256()
    for folder in folders:
        for d, dirs, names in os.walk(os.path.join(out, folder)):
            dirs.sort()
            for n in sorted(names):
                h.update(os.path.relpath(os.path.join(d, n), out).replace(os.sep, "/").encode() + b"\0" + phone_objects.sha(os.path.join(d, n)).encode())
    return h.hexdigest()


def needs(tools, program):
    return re.findall(r"(?m)^\s*Name: (\S+\.dll)$", run(os.path.join(tools, "llvm-readobj.exe"), "--coff-imports", program))


def addon(tree, out, clang, compile_line, folder, source):
    """One of our own files that belongs to a module, compiled. It sees the module's translated header, as in our build."""
    name = "%s_%s.obj" % (folder, os.path.splitext(os.path.basename(source))[0])
    line = fill(out, compile_line)
    if os.path.basename(source) in WITH_LIBRARY:   # (the small headers of the SDK's, but the real C++ library, which Clang finds by itself)
        # (and Clang's headers once only: they go on to "the next file of this name", which would be their own copy instead of Microsoft's)
        kit = out.replace("\\", "/") + "/headers/"
        line = [a for a in line if a not in ("-nostdinc", "-I" + kit + "small/std")]
        at = line.index(kit + "clang/include")
        line = line[:at - 1] + line[at + 1:] + ["-D_HAS_EXCEPTIONS=0", "-fno-exceptions", "-fno-rtti"]
    run(os.path.join(clang, "bin", "clang++.exe"), *line, "-I" + os.path.join(tree, "src"), "-I" + tree, "-I" + os.path.join(tree, "generated", folder),
        "-include", os.path.join(tree, "generated", folder, "harmonyrecomp_pch.h"), "-ffile-prefix-map=%s=." % tree, "-c", os.path.join(tree, *source.split("/")),
        "-o", os.path.join(out, "ours", name))
    return name


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tree", required=True)
    p.add_argument("--install", required=True)
    p.add_argument("--sdk-source", required=True)
    p.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "openhod_kit"))
    p.add_argument("--toolchain", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "toolchain"))
    p.add_argument("--before", help="the kit before this one, with its seen.json")
    p.add_argument("--no-before", action="store_true", help="there is none")
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    if bool(a.before) == a.no_before:
        p.error("give --before KIT, or --no-before for the first one")
    if os.path.exists(os.path.join(a.out, "seen.json")):   # (it may be the only copy of what players have, and no package holds its seen.json)
        p.error("%s holds a kit already. Move it away, and give it as --before if players have it" % a.out)
    make(os.path.abspath(a.tree), os.path.abspath(a.out), os.path.abspath(a.toolchain), os.path.abspath(a.install), os.path.abspath(a.sdk_source), a.before and os.path.abspath(a.before), a.jobs)


if __name__ == "__main__":
    try:
        main()
    except phone_objects.P.CodeError as e:
        raise SystemExit("%s\n%s" % (e, e.log))
