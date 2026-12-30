"""The tools a fork build uses, per build target (docs/research/PLATFORMS_PLAN.md G6): shared by build_fork.py,
build_gns.py and test_fork_targets.py. Target ids are hodlib/buildtarget.py's PLATFORMS.

On a Windows PC: Clang 22 from toolchain\\, CMake and Ninja from the Visual Studio 2022 Build Tools, vcvars64 and the
project's .venv Python, as build-sdknewest.cmd sets them up. Elsewhere: what is on PATH. Nothing here downloads.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
FORK = os.path.join(ROOT, "recomps", "hodfork")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import buildtarget  # noqa: E402

TARGETS = tuple(buildtarget.PLATFORMS)
# Folder names under sdk-gfx\ and (GNS) gns-out\. The fork's cmake/hod_targets.cmake HOD_GNS_PLATFORM must agree
# (test_fork_targets.py checks it).
SDK_DIRS = {"windows-x64": "win-amd64", "linux-x64": "linux-amd64", "linux-arm64": "linux-arm64",
            "macos-arm64": "mac-arm64", "android-arm64": "android-arm64", "ios-arm64": "ios-arm64"}
GNS_DIRS = {t: ("win-amd64" if t == "windows-x64" else t) for t in TARGETS}
VS = r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools"
LLVM = os.path.join(ROOT, "toolchain", "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin")
ANDROID_API = 29   # (ANDROID_PLAN.md §2: Android 10 and later)


def ndk_dir(env=None):
    """The Android NDK folder: ANDROID_NDK_HOME, or the newest toolchain\\android-ndk-*; None when there is none."""
    given = (env or os.environ).get("ANDROID_NDK_HOME")
    if given:
        return given if os.path.isfile(os.path.join(given, "build", "cmake", "android.toolchain.cmake")) else None
    top = os.path.join(ROOT, "toolchain")
    found = [n for n in (os.listdir(top) if os.path.isdir(top) else []) if n.startswith("android-ndk-r")
             and os.path.isfile(os.path.join(top, n, "build", "cmake", "android.toolchain.cmake"))]
    return os.path.join(top, max(found)) if found else None


def why_not(target, host=None, ndk=False):
    """Why this PC can't compile for `target`, or "". ndk: the folder to use (False: look for it)."""
    host = host or buildtarget.host()
    if target == host:
        return ""
    if target == "android-arm64":
        if not (ndk_dir() if ndk is False else ndk):
            return "no Android NDK in toolchain\\ (android-ndk-r30 or newer; or set ANDROID_NDK_HOME)"
        return ""
    if target.startswith(("macos", "ios")):
        return "a %s build needs a Mac" % buildtarget.name(target)
    return "a %s build runs on that system (on a Windows PC: in WSL2)" % buildtarget.name(target)


def build_env():
    """The environment for CMake, Ninja and Clang."""
    if os.name != "nt":
        return dict(os.environ)
    bat = os.path.join(VS, "VC", "Auxiliary", "Build", "vcvars64.bat")
    # (a batch file's settings reach us only through `set` run after it in the same cmd)
    out = subprocess.run('"%s" /d /s /c ""%s" >nul && set"' % (os.environ.get("COMSPEC", "cmd.exe"), bat),
                         capture_output=True, text=True, errors="replace")
    if out.returncode:
        sys.exit("error: vcvars64.bat failed: is the Visual Studio 2022 Build Tools C++ part installed?")
    env = dict(line.split("=", 1) for line in out.stdout.splitlines() if "=" in line[1:])
    ide = os.path.join(VS, "Common7", "IDE", "CommonExtensions", "Microsoft", "CMake")
    first = [LLVM, os.path.join(ide, "CMake", "bin"), os.path.join(ide, "Ninja"), os.path.join(ROOT, ".venv", "Scripts")]
    path = next((k for k in env if k.upper() == "PATH"), "PATH")
    env[path] = os.pathsep.join(first + [env.get(path, "")])
    return env


def which(name, env):
    """A program's full path in `env` (Windows looks up a child's program in the parent's PATH, not the child's)."""
    path = next((v for k, v in env.items() if k.upper() == "PATH"), None)
    found = shutil.which(name, path=path)
    if not found:
        sys.exit("error: %s not found" % name)
    return found


def run(cmd, env, cwd=None, echo=True):
    """Run one command; stops the script with its exit code when it fails."""
    if echo:
        print("+ " + subprocess.list2cmdline(cmd), flush=True)
    code = subprocess.run([which(cmd[0], env)] + list(cmd[1:]), env=env, cwd=cwd).returncode
    if code:
        sys.exit("error: %s failed (%d)" % (os.path.basename(cmd[0]), code))
