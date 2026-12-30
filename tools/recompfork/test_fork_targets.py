"""What each OpenHoD build target compiles and links (docs/research/PLATFORMS_PLAN.md G6). No network, no game files.

usage: py -3 -I tools/recompfork/test_fork_targets.py [--tree FORK_CHECKOUT] [--list]

CMake configures the checkout's real CMakeLists.txt once per target, in a copy under %TEMP% whose source files are
empty and whose ReXGlue SDK and GameNetworkingSockets are stand-ins, and its file API says which sources and
libraries each target gets. Nothing is compiled for the target. Checks: windows-x64 has exactly the Windows parts;
no other target has a Windows library, an .asm file or a Windows define. --list prints every target's libraries and
sources. It needs the PC's normal build tools (fork_env.py). Files a target names that the checkout doesn't have yet
are listed as "waiting", not failed (WAMR's aarch64 and POSIX files come with T-recomp-fork-x1-aot).
"""
import argparse
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "hodproxy", "behaviour", "wamr"))
import build_fork  # noqa: E402
import build_gns  # noqa: E402
import fork_env as fe  # noqa: E402
import vendor_wamr  # noqa: E402

FAILS = []
WIN_LIBS = {"ws2_32", "iphlpapi", "bcrypt", "winmm", "crypt32", "kernel32", "user32", "gdi32", "advapi32", "shell32",
            "ole32", "oleaut32", "uuid", "comdlg32", "winspool", "dxgi", "d3d12", "xinput", "wininet", "winhttp"}
WIN_LINKS = ["ws2_32", "iphlpapi", "bcrypt", "winmm", "crypt32"]
SYSTEM = {"linux": ["pthread", "dl", "m"], "android": ["log", "android", "dl", "m"], "macos": ["corefoundation"],
          "ios": ["corefoundation"]}
STUB = """
add_library(SDL3::SDL3 INTERFACE IMPORTED)
add_executable(rex::rexglue IMPORTED)
set_target_properties(rex::rexglue PROPERTIES IMPORTED_LOCATION_RELEASE "/target-sdk/rexglue")
function (rexglue_project name)
  file(GENERATE OUTPUT "${CMAKE_BINARY_DIR}/codegen_tool.txt" CONTENT "$<TARGET_FILE:rex::rexglue>")
  add_library(${name}_dllstub OBJECT src/main.cpp)
endfunction ()
function (rexglue_setup_host_library name)
  target_include_directories(${name} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
endfunction ()
add_library(rex::ppc SHARED IMPORTED)
set_target_properties(rex::ppc PROPERTIES IMPORTED_IMPLIB_RELEASE "/target-sdk/lib/rexppc.lib" IMPORTED_LOCATION_RELEASE "/target-sdk/bin/rexppc.dll")
function (rexglue_setup_target name)
  if (WIN32)   # (cmake/game_dll.cmake takes the translated game out of the program again)
    add_library(${name}_recompiled OBJECT src/main.cpp)
    target_link_libraries(${name} PRIVATE ${name}_recompiled)
  endif ()
endfunction ()
"""


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def put(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def mirror(tree, top):
    """The checkout's build files as they are, and an empty file for each source -> (folder, the files that exist)."""
    dst = os.path.join(top, "tree")
    names = []
    for d, _, files in os.walk(os.path.join(tree, "src")):
        names += [os.path.relpath(os.path.join(d, n), tree).replace("\\", "/") for n in files]
    for n in names:
        if n.endswith("vendor/flags.txt"):
            os.makedirs(os.path.dirname(os.path.join(dst, n)), exist_ok=True)
            shutil.copyfile(os.path.join(tree, n), os.path.join(dst, n))
        else:
            put(os.path.join(dst, n))
    shutil.copyfile(os.path.join(tree, "CMakeLists.txt"), os.path.join(dst, "CMakeLists.txt"))
    if os.path.isfile(os.path.join(tree, "version.txt")):   # (CMakeLists.txt reads it; a checkout from before it has none)
        shutil.copyfile(os.path.join(tree, "version.txt"), os.path.join(dst, "version.txt"))
    shutil.copytree(os.path.join(tree, "cmake"), os.path.join(dst, "cmake"))
    put(os.path.join(dst, "harmonyrecomp_manifest.toml"))
    for n in ("module_registry", "harmonyrecomp_init"):   # (of the translated game, cmake/game_dll.cmake names them)
        put(os.path.join(dst, "generated", "default", n + ".cpp"))
    put(os.path.join(top, "sdk", "lib", "cmake", "rexglue", "rexglueConfig.cmake"), STUB)
    put(os.path.join(top, "sdk", "lib", "cmake", "rexglue", "rexglueConfigVersion.cmake"),
        "set(PACKAGE_VERSION 0.14.0)\nset(PACKAGE_VERSION_COMPATIBLE TRUE)\nset(PACKAGE_VERSION_EXACT TRUE)\n")
    for t in fe.TARGETS:   # GameNetworkingSockets: the files build_gns.py leaves
        lib = os.path.join(top, "gns-out", fe.GNS_DIRS[t], "lib")
        for n in (("GameNetworkingSockets_s.lib", "protobuf.lib") if t == "windows-x64" else
                  ("libGameNetworkingSockets_s.a", "libprotobuf.a", "libcrypto.a")):
            put(os.path.join(lib, n))
    return dst, set(names)


def configure(top, tree, target, env, defines=()):
    """Configure `tree` for `target` -> (exit code, output, build folder). Not-Windows targets use Clang as a cross
    compiler for that CPU, under CMake's Linux rules: only HOD_TARGET decides what the fork's own files pick."""
    build = os.path.join(top, "build-" + target)
    shutil.rmtree(build, ignore_errors=True)
    put(os.path.join(build, ".cmake", "api", "v1", "query", "codemodel-v2"))
    cmd = ["cmake", "-S", tree, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_C_COMPILER=clang",
           "-DCMAKE_CXX_COMPILER=clang++", "-DCMAKE_PREFIX_PATH=" + os.path.join(top, "sdk")]
    if target != "windows-x64":
        cpu = "x86_64" if target.endswith("x64") else "aarch64"
        tc = os.path.join(top, "cross-%s.cmake" % cpu)
        put(tc, "set(CMAKE_SYSTEM_NAME Linux)\nset(CMAKE_SYSTEM_PROCESSOR %s)\n"
                "set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)\n"
                "foreach (l C CXX ASM)\n  set(CMAKE_${l}_COMPILER_TARGET %s-unknown-linux-gnu)\n"
                "  set(CMAKE_${l}_COMPILER_WORKS TRUE)\nendforeach ()\n" % (cpu, cpu))
        cmd += ["-DCMAKE_TOOLCHAIN_FILE=" + tc, "-DHOD_TARGET=" + target]
    cmd += list(defines)
    r = subprocess.run([fe.which("cmake", env)] + cmd[1:], env=env, capture_output=True, text=True, errors="replace")
    return r.returncode, r.stdout + r.stderr, build


def read_model(build, tree):
    """{sources: {path under the checkout: [defines]}, links: [names], langs, flags} from CMake's file API."""
    reply = os.path.join(build, ".cmake", "api", "v1", "reply")

    def load(n):
        with open(os.path.join(reply, n), encoding="utf-8") as f:
            return json.load(f)
    index = next(n for n in sorted(os.listdir(reply), reverse=True) if n.startswith("index-"))
    model = load(load(index)["reply"]["codemodel-v2"]["jsonFile"])
    sources, links, langs, flags = {}, [], set(), {}
    for t in model["configurations"][0]["targets"]:
        obj = load(t["jsonFile"])
        groups = obj.get("compileGroups", [])
        for s in obj.get("sources", []):
            path = s["path"].replace("\\", "/")
            if "compileGroupIndex" not in s or path.startswith(build.replace("\\", "/")):
                continue
            g = groups[s["compileGroupIndex"]]
            sources[path] = [d["define"] for d in g.get("defines", [])]
            langs.add(g["language"])
            flags[path] = " ".join(f["fragment"] for f in g.get("compileCommandFragments", []))
            flags[path] += " " + " ".join(i["path"] for i in g.get("includes", []))
        if obj["name"] == "harmonyrecomp":
            links = [f["fragment"] for f in obj["link"]["commandFragments"] if f["role"] == "libraries"]
    return {"sources": sources, "links": " ".join(links).split(), "langs": langs, "flags": flags}


def lib_name(link):
    n = os.path.basename(link.strip('"').replace("\\", "/"))
    n = re.sub(r"^-l", "", n)
    return re.sub(r"\.(lib|a)$", "", n, flags=re.I).lower()


def windows_parts(model):
    """Everything of Windows in a target that must have none."""
    bad = ["library " + x for x in model["links"] if lib_name(x) in WIN_LIBS or x.strip('"').lower().endswith(".lib")]
    for path, defines in model["sources"].items():
        low = path.lower()
        if low.endswith(".asm") or "/platform/windows/" in low:
            bad.append("source " + path)
        bad += ["define %s (%s)" % (d, path) for d in defines if "/behaviour/wamr/src/" in low
                and d.startswith(("BH_PLATFORM_WINDOWS", "HAVE_STRUCT_TIMESPEC", "_WINSOCK", "_CRT_"))]
        if "shared/platform/windows" in model["flags"][path].replace("\\", "/").lower():
            bad.append("Windows include folder (%s)" % path)
    bad += ["language " + x for x in model["langs"] if x == "ASM_MASM"]
    return sorted(set(bad))


def add_waiting(tree, have, output):
    """Create the files CMake could not find, when they are WAMR's per-platform ones -> their names."""
    out = []
    for m in re.finditer(r"Cannot find source file:\s+(\S[^\n]*)", output):
        path = os.path.relpath(m.group(1).strip(), tree).replace("\\", "/")
        if "/behaviour/wamr/" in path and path not in have:
            put(os.path.join(tree, path))
            out.append(path)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--tree", default=os.path.join(fe.FORK, "HarmonyRecomp-sdk"))
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.isfile(os.path.join(a.tree, "cmake", "hod_targets.cmake")):
        sys.exit("%s has no cmake/hod_targets.cmake: an older checkout (--tree names another)" % a.tree)
    env = fe.build_env()
    top = os.path.realpath(tempfile.mkdtemp(prefix="hod_targets_"))
    try:
        tree, have = mirror(os.path.abspath(a.tree), top)
        with open(os.path.join(tree, "cmake", "hod_targets.cmake"), encoding="utf-8") as f:
            named = re.search(r"set\(HOD_TARGETS ([^)]*)\)", f.read()).group(1).split()
        check(sorted(named) == sorted(fe.TARGETS), "the fork and HoD Tools know the same targets")
        models, waiting = {}, {}
        for t in fe.TARGETS:
            code, out, build = configure(top, tree, t, env)
            found = add_waiting(tree, have, out) if code else []
            for _ in range(4):   # (CMake stops at the first missing files of each library)
                if not code or not found:
                    break
                waiting.setdefault(t, []).extend(found)
                code, out, build = configure(top, tree, t, env)
                found = add_waiting(tree, have, out) if code else []
            check(code == 0, "%s configures" % t)
            if code:
                print(out[-3000:])
                continue
            models[t] = read_model(build, tree)
        for t, m in models.items():
            links = [lib_name(x) for x in m["links"]]
            if os.path.isfile(os.path.join(tree, "cmake", "map_source_paths.cmake")):   # (a tree from before it has none)
                want = ["-prefix-map=%s/=" % d.replace("\\", "/") for d in (
                    tree, os.path.join(top, "build-" + t), os.path.join(top, "sdk"), os.path.join(top, "gns-out", fe.GNS_DIRS[t]))]
                bare = [s for s, f in m["flags"].items() if not s.endswith((".s", ".asm", ".rc")) and not all(w in f for w in want)]
                check(not bare, "%s: no source's build names its folders %s" % (t, bare[:4]))
            wamr = [s for s in m["sources"] if "/behaviour/wamr/src/" in s]
            if t not in ("macos-arm64", "ios-arm64"):   # (no WAMR there)
                key = {"windows-x64": "x86_64", "linux-x64": "x86_64-linux"}.get(t, "aarch64")
                check(sorted(s.split("/wamr/src/")[1] for s in wamr) == sorted(vendor_wamr.sources_for(key)),
                      "%s builds the WAMR files vendor_wamr.py lists for %s" % (t, key))
                defines = set(m["sources"][next(s for s in wamr if s.endswith("/aot_loader.c"))])
                check(defines >= set(vendor_wamr.DEFINES_BY_TARGET.get(key, ["BUILD_TARGET_X86_64", "BH_PLATFORM_WINDOWS",
                                     "HAVE_STRUCT_TIMESPEC"])), "%s: WAMR's CPU defines" % t)
                check(all("assembler-with-cpp" in m["flags"][s] and "--noexecstack" in m["flags"][s]
                          for s in wamr if s.endswith(".s")),
                      "%s preprocesses WAMR's assembly and asks for no executable stack" % t)
            if a.list:
                print("\n%s\n  libraries: %s\n  sources (%d):" % (t, " ".join(m["links"]), len(m["sources"])))
                print("\n".join("    " + s for s in sorted(m["sources"])))
            gns = ["gamenetworkingsockets_s", "protobuf"] if t == "windows-x64" else \
                ["libgamenetworkingsockets_s", "libprotobuf", "libcrypto"]
            check([x for x in links if x in gns] == gns and "/%s/" % fe.GNS_DIRS[t] in " ".join(m["links"]).replace("\\", "/"),
                  "%s links its own GameNetworkingSockets" % t)
            if t == "windows-x64":
                check([x for x in links if x in WIN_LINKS][:5] == WIN_LINKS, "%s links %s" % (t, " ".join(WIN_LINKS)))
                check(any(s.endswith("invokeNative_em64.asm") for s in wamr) and
                      any(s.endswith("aot_reloc_x86_64.c") for s in wamr), "%s builds WAMR's Windows x64 files" % t)
                check(all("-fsigned-char" not in f for f in m["flags"].values()), "%s has no new compile flag" % t)
                continue
            bad = windows_parts(m)
            check(not bad, "%s has nothing of Windows%s" % (t, ": " + ", ".join(bad[:8]) if bad else ""))
            osname, cpu = t.split("-")
            check([x for x in links if x in SYSTEM[osname]][:len(SYSTEM[osname])] == SYSTEM[osname], "%s links %s" % (t, " ".join(SYSTEM[osname])))
            check(all("-fsigned-char" in m["flags"][s] for s in m["sources"] if not s.endswith(".s")),
                  "%s compiles every source with signed chars" % t)
            if osname in ("macos", "ios"):
                check(not wamr and "HOD_WASM_AOT=0" in m["sources"]["src/hod/behaviour/bh_host.cpp"],
                      "%s leaves WAMR out" % t)
            else:
                want = ("aot_reloc_x86_64.c", "invokeNative_em64.s") if cpu == "x64" else \
                    ("aot_reloc_aarch64.c", "invokeNative_aarch64.s")
                arch = sorted(os.path.basename(s) for s in wamr if "/arch/" in s)
                check(arch == sorted(want), "%s builds WAMR's files for its CPU: %s" % (t, " ".join(arch)))
        own = {t: {s for s in m["sources"] if "/behaviour/wamr/" not in s} for t, m in models.items()}
        # (Android's one more: the program that starts the game library from a shell, for tests)
        shell = {t for t, s in own.items() if "src/android/shell_main.cpp" in s}
        check(shell == {t for t in own if t.startswith("android-")}, "only Android builds the shell starter: %s" % sorted(shell))
        # (Windows' one more: the program's icon; its version resource is made in the build folder)
        icon = {t for t, s in own.items() if "src/icon/openhod.rc" in s}
        check(icon <= {"windows-x64"}, "only Windows has the icon's resource file: %s" % sorted(icon))
        # (Windows' two more: the translated game is a DLL of its own there, cmake/game_dll.cmake)
        dll = {"generated/default/module_registry.cpp", "src/gamedll/program_side.cpp"}
        check({t for t, s in own.items() if dll & s} <= {"windows-x64"}, "only Windows makes the game a DLL of its own")
        own = {t: s - {"src/android/shell_main.cpp", "src/icon/openhod.rc"} - dll for t, s in own.items()}
        odd = set.union(*own.values()) - set.intersection(*own.values())
        check(not odd, "every target compiles the same sources apart from WAMR's %s" % sorted(odd)[:8])
        # the check itself: a Windows library for every target is found
        path = os.path.join(tree, "CMakeLists.txt")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(text + "\ntarget_link_libraries(harmonyrecomp PRIVATE ws2_32)\n")
        code, _, build = configure(top, tree, "android-arm64", env)
        check(code == 0 and windows_parts(read_model(build, tree)) == ["library -lws2_32"],
              "a Windows library added for every target is caught")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        code, out, _ = configure(top, tree, "linux-x64", env, ["-DHOD_TARGET=windows-arm64"])
        check(code != 0 and "no build target" in out, "an unknown target is refused")
        os.remove(os.path.join(top, "gns-out", "android-arm64", "lib", "libcrypto.a"))
        code, out, _ = configure(top, tree, "android-arm64", env)
        check(code != 0 and "build_gns.py" in out, "missing GameNetworkingSockets files are named")
        # the build's own codegen step runs this PC's tool in a build for another platform
        for extra, want in (([], "/target-sdk/rexglue"), (["-DHOD_HOST_REXGLUE=C:/host-sdk/rexglue.exe"],
                                                          "C:/host-sdk/rexglue.exe")):
            code, _, build = configure(top, tree, "linux-arm64", env, extra)
            tool = os.path.join(build, "codegen_tool.txt")
            got = open(tool, encoding="utf-8").read() if code == 0 and os.path.isfile(tool) else "(no build)"
            check(got == want, "codegen runs %s" % want)
        # the detection, without HOD_TARGET
        probe = os.path.join(top, "probe.cmake")
        put(probe, 'include("%s")\nhod_detect_target(t)\nmessage(STATUS "target=${t}")\n'
            % os.path.join(tree, "cmake", "hod_targets.cmake").replace("\\", "/"))
        for system, cpu, want in (("Windows", "AMD64", "windows-x64"), ("Linux", "x86_64", "linux-x64"),
                                  ("Linux", "aarch64", "linux-arm64"), ("Darwin", "arm64", "macos-arm64"),
                                  ("Android", "aarch64", "android-arm64"), ("iOS", "arm64", "ios-arm64")):
            r = subprocess.run([fe.which("cmake", env), "-DCMAKE_SYSTEM_NAME=" + system, "-DCMAKE_SYSTEM_PROCESSOR=" + cpu,
                                "-P", probe], env=env, capture_output=True, text=True)
            check("target=%s\n" % want in r.stdout + r.stderr, "%s %s is %s" % (system, cpu, want))
        test_build_py(os.path.abspath(a.tree))
        test_scripts()
        for t, files in waiting.items():
            print("waiting %s: %s" % (t, " ".join(os.path.basename(f) for f in files)))
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print("test_fork_targets: %s" % ("%d FAILED" % len(FAILS) if FAILS else "OK"))
    return 1 if FAILS else 0


def test_build_py(tree):
    """The checkout's scripts/build.py: the preset and whether it is a cross build, per PC and target."""
    spec = importlib.util.spec_from_file_location("fork_build_py", os.path.join(tree, "scripts", "build.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sdk = pathlib.Path("sdk")
    for system, cpu, target, want in (("Windows", "AMD64", None, ("win-amd64", False)),
                                      ("Windows", "AMD64", "windows-x64", ("win-amd64", False)),
                                      ("Windows", "AMD64", "android-arm64", ("android-arm64", True)),
                                      ("Linux", "x86_64", "linux-x64", ("linux-amd64", False)),
                                      ("Linux", "x86_64", "linux-arm64", ("linux-arm64", True)),
                                      ("Darwin", "arm64", None, ("mac-arm64", False)),
                                      ("Darwin", "arm64", "macos-arm64", ("mac-arm64", False)),
                                      ("Darwin", "arm64", "ios-arm64", ("ios-arm64", True))):
        with mock.patch.object(mod.platform, "system", lambda: system), \
                mock.patch.object(mod.platform, "machine", lambda: cpu):
            check(mod.target_presets(target, sdk, sdk, False) == want,
                  "build.py on %s %s, --target %s: %s" % (system, cpu, target, want))


def test_scripts():
    """build_fork.py and build_gns.py: the commands per target."""
    win, tree = "windows-x64", os.path.join(fe.FORK, "HarmonyRecomp")
    steps = build_fork.plan(win, tree, "OUT", "SDK", ["--jobs", "4"], host=win)
    check(steps[0][0] == [build_fork.PYTHON, os.path.join("scripts", "build.py"), "--sdk-dir", "SDK", "--install-to", "OUT",
                          "--jobs", "4"], "windows-x64 runs build.py as build-sdknewest.cmd does")
    check([os.path.basename(c[2]) for c, _ in steps[1:]] == ["tree_defaults.py", "write_stamp.py", "ship_steam.py"],
          "windows-x64 gets its DLC content, stamp and Steam files")
    steps = build_fork.plan("linux-x64", tree, "OUT", "SDK", [], host=win)
    check("--target" in steps[0][0] and steps[0][0][steps[0][0].index("--host-sdk-dir") + 1].endswith("win-amd64"),
          "another target runs codegen with this PC's SDK")
    check(steps[2][0][-1] == "linux-x64" and steps[3][0][-2:] == ["--platform", "linux-x64"] and len(steps) == 4,
          "the stamp names the target; Steam's files are the Linux ones")
    check(len(build_fork.plan("android-arm64", tree, "OUT", "SDK", [], host=win)) == 3, "no Steam files on Android")
    check("--allow-names" in build_fork.plan(win, tree, "OUT", "SDK", ["--debug"], host=win)[2][0]
          and "--allow-names" not in build_fork.plan(win, tree, "OUT", "SDK", [], host=win)[2][0],
          "only a debug build may name its folders")
    for t in fe.TARGETS:
        cmds = build_gns.plan(t, "OUT", "BUILD", "SSL", host=win, ndk="NDK")
        given = [[x for x in c if x.startswith("-DCMAKE_PROJECT_INCLUDE=")] for c in cmds if "-S" in c]
        check(len(given) == 2 and all(len(g) == 1 and os.path.isfile(g[0].split("=", 1)[1]) for g in given),
              "%s: protobuf and GNS are built with map_source_paths.cmake" % t)
        text = " ".join(" ".join(c) for c in build_gns.plan(t, "OUT", "BUILD", "SSL", host=win, ndk="NDK"))
        crypto = "BCrypt" if t == win else "OpenSSL"
        check("-DUSE_CRYPTO=%s " % crypto in text and ("protoc.exe" in text) == (t != win), "%s: GNS with %s" % (t, crypto))
        check(" -DENABLE_ICE=ON " in text and " -DUSE_STEAMWEBRTC=OFF " in text, "%s: the players' GNS has its own relay client (room codes)" % t)
    check("Android NDK" in fe.why_not("android-arm64", win, ndk=None) and not fe.why_not("android-arm64", win, ndk="x")
          and "Mac" in fe.why_not("ios-arm64", win) and not fe.why_not(win, win), "why a target can't be built here")


if __name__ == "__main__":
    sys.exit(main())
