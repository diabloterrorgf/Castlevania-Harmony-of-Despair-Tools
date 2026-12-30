"""Build GameNetworkingSockets and the protobuf it needs for one platform (docs/research/F7_ONLINE.md,
PLATFORMS_PLAN.md G6). Normal priority.

usage: py -3 -I tools/recompfork/build_gns.py [--target ID] [--out DIR] [--build DIR] [--openssl DIR] [--source DIR] [--dry-run]

Sources (git-ignored, cloned once, both BSD-3): recomps/hodfork/protobuf = v21.12 (the last release without Abseil),
recomps/hodfork/gns = v1.6.1. Every patches/gns-*.patch is applied to gns first (.git/hod_patches.txt there says which).
Output: recomps/hodfork/gns-out/<platform> (static libraries and headers). GNS_OUT_DIR / GNS_BUILD_DIR or --out /
--build override the folders (to build a copy beside the one in use); --source DIR: a copy of gns to patch and build instead.
Crypto: Windows BCrypt on Windows; OpenSSL elsewhere, from --openssl DIR (include/, lib/libcrypto.a; default
recomps/hodfork/openssl-out/<platform>), whose libcrypto.a is copied beside the other libraries. libsodium is no
choice: GameNetworkingSockets uses its AES on x86 only. ICE is on, the library's own (no webrtc): room codes go through a relay with it.
A build for another platform uses this PC's protoc, so this PC's own build comes first.
The libraries go into the game, so they must not name the folders they were built in: cmake/map_source_paths.cmake
shortens the paths of their asserts, and a library that still holds one fails the build.
"""
import argparse
import glob
import hashlib
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import fork_env as fe  # noqa: E402
import leakcheck  # noqa: E402


def compiler_args(target, host, ndk):
    if target == "android-arm64":
        return ["-DCMAKE_TOOLCHAIN_FILE=" + os.path.join(ndk or "<NDK>", "build", "cmake", "android.toolchain.cmake"),
                "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-%d" % fe.ANDROID_API, "-DANDROID_STL=c++_shared",
                "-DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH"]
    args = ["-DCMAKE_C_COMPILER=clang", "-DCMAKE_CXX_COMPILER=clang++"]
    if target == "ios-arm64":
        args += ["-DCMAKE_SYSTEM_NAME=iOS", "-DCMAKE_OSX_ARCHITECTURES=arm64"]
    return args


def plan(target, out, build, openssl, host=None, ndk=None, source=None):
    """CMake's commands for one platform, in order."""
    host = host or fe.buildtarget.host()
    folders = [f.replace("\\", "/") for f in (out, openssl, ndk, ndk and leakcheck._short(ndk)) if f]
    # (the short form too: with a space in its path CMake calls the NDK's compiler by it, and debug information keeps that)
    cc = compiler_args(target, host, ndk) + [
        "-DCMAKE_PROJECT_INCLUDE=" + os.path.join(HERE, "cmake", "map_source_paths.cmake"),
        "-DHOD_MAP_FOLDERS=" + ";".join(folders)]
    pb, gns = os.path.join(build, "protobuf"), os.path.join(build, "gns")
    protobuf = ["cmake", "-S", os.path.join(fe.FORK, "protobuf"), "-B", pb, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
                *cc, "-Dprotobuf_BUILD_TESTS=OFF", "-Dprotobuf_BUILD_SHARED_LIBS=OFF"]
    if target == "windows-x64":
        protobuf += ["-Dprotobuf_MSVC_STATIC_RUNTIME=OFF"]
    protobuf += ["-Dprotobuf_WITH_ZLIB=OFF", "-Dprotobuf_HAVE_BUILTIN_ATOMICS=1"]
    sockets = ["cmake", "-S", source or os.path.join(fe.FORK, "gns"), "-B", gns, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
               *cc, "-DUSE_CRYPTO=" + ("BCrypt" if target == "windows-x64" else "OpenSSL"), "-DUSE_STEAMWEBRTC=OFF",
               "-DENABLE_ICE=ON", "-DBUILD_STATIC_LIB=ON", "-DBUILD_SHARED_LIB=OFF", "-DBUILD_EXAMPLES=OFF",
               "-DBUILD_TESTS=OFF", "-DBUILD_TOOLS=OFF", "-DCMAKE_PREFIX_PATH=" + out, "-DProtobuf_USE_STATIC_LIBS=ON"]
    if target != "windows-x64":
        protobuf += ["-DCMAKE_POSITION_INDEPENDENT_CODE=ON", "-DCMAKE_INSTALL_LIBDIR=lib"]
        sockets += ["-DCMAKE_POSITION_INDEPENDENT_CODE=ON", "-DCMAKE_INSTALL_LIBDIR=lib",
                    "-DOPENSSL_USE_STATIC_LIBS=ON", "-DOPENSSL_INCLUDE_DIR=" + os.path.join(openssl, "include"),
                    "-DOPENSSL_CRYPTO_LIBRARY=" + os.path.join(openssl, "lib", "libcrypto.a")]
    if target != host:
        protoc = os.path.join(fe.FORK, "gns-out", fe.GNS_DIRS[host], "bin",
                              "protoc.exe" if host == "windows-x64" else "protoc")
        protobuf += ["-Dprotobuf_BUILD_PROTOC_BINARIES=OFF"]
        sockets += ["-DProtobuf_PROTOC_EXECUTABLE=" + protoc]
    cmds = []
    for configure, folder in ((protobuf, pb), (sockets, gns)):
        cmds += [configure + ["-DCMAKE_INSTALL_PREFIX=" + out], ["cmake", "--build", folder], ["cmake", "--install", folder]]
    return cmds


def apply_patches(env, gns):
    """Brings the source to v1.6.1 with every patch of ours. Nothing else changes it, so with another set of patches it starts from git's files:
    a patch that a later one builds on can't be told as applied any more."""
    git = fe.which("git", env)
    patches = sorted(glob.glob(os.path.join(HERE, "patches", "gns-*.patch")))
    stamp = ""
    for patch in patches:
        with open(patch, "rb") as f:
            stamp += "%s %s\n" % (os.path.basename(patch), hashlib.sha256(f.read()).hexdigest())
    # Three kinds of source: our clone, a submodule of the published source (.git is a file there), and the source zip (no git at all).
    alone = dict(os.environ, GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.abspath(gns)))   # (never the repository around it)
    r = subprocess.run([git, "-C", gns, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, env=alone)
    noted = os.path.join(r.stdout.strip() if r.returncode == 0 else gns, "hod_patches.txt")
    if os.path.isfile(noted):
        with open(noted, encoding="utf-8") as f:
            if f.read() == stamp:
                return
        if r.returncode:
            sys.exit("%s has other changes of ours in it: unpack that folder of the source zip again" % gns)
        os.remove(noted)
    if r.returncode == 0:
        subprocess.run([git, "-C", gns, "checkout", "-q", "--", "."], check=True, env=alone)
    for patch in patches:
        if subprocess.run([git, "-C", gns, "apply", patch], env=alone).returncode:
            sys.exit("cannot apply " + os.path.basename(patch))
    with open(noted, "w", encoding="utf-8", newline="\n") as f:
        f.write(stamp)


def main(argv=None):
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--target", choices=fe.TARGETS, default=fe.buildtarget.host())
    ap.add_argument("--out")
    ap.add_argument("--build")
    ap.add_argument("--openssl")
    ap.add_argument("--source", default=os.path.join(fe.FORK, "gns"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    folder = fe.GNS_DIRS[a.target]
    out = os.path.abspath(a.out or os.environ.get("GNS_OUT_DIR") or os.path.join(fe.FORK, "gns-out", folder))
    # (the Windows build keeps its old folder, so it isn't built again from nothing)
    build = os.path.abspath(a.build or os.environ.get("GNS_BUILD_DIR") or os.path.join(
        fe.FORK, "gns-build" if a.target == "windows-x64" else "gns-build-" + folder))
    openssl = os.path.abspath(a.openssl or os.path.join(fe.FORK, "openssl-out", folder))
    ndk = fe.ndk_dir() if a.target == "android-arm64" else None
    source = os.path.abspath(a.source)
    cmds = plan(a.target, out, build, openssl, ndk=ndk, source=source)
    if a.dry_run:
        for c in cmds:
            print(subprocess.list2cmdline(c))
        return 0
    lacks = [fe.why_not(a.target)] if fe.why_not(a.target) else []
    lacks += ["no source in " + p for p in (os.path.join(fe.FORK, "protobuf"), source)
              if not os.path.isfile(os.path.join(p, "CMakeLists.txt"))]
    crypto = os.path.join(openssl, "lib", "libcrypto.a")
    if a.target != "windows-x64" and not os.path.isfile(crypto):
        lacks.append("no OpenSSL for %s: %s (Android: build_openssl.py)" % (a.target, crypto))
    if lacks:
        print("\n".join("missing: " + x for x in lacks), file=sys.stderr)
        return 1
    env = fe.build_env()
    apply_patches(env, source)
    for c in cmds:
        fe.run(c, env)
    if a.target != "windows-x64":
        shutil.copy2(crypto, os.path.join(out, "lib", "libcrypto.a"))
    # (the libraries only: lib/pkgconfig names the folder on purpose and goes nowhere)
    libs = [p for ext in ("lib", "a") for p in glob.glob(os.path.join(glob.escape(out), "lib", "*." + ext))]
    named = leakcheck.scan(libs, (fe.ROOT, build, out))
    if named:
        print("GNS BUILD FAILED: these name this PC's user or folders: " + ", ".join(map(os.path.basename, named)), file=sys.stderr)
        return 1
    print("GNS BUILD OK (%s)" % a.target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
