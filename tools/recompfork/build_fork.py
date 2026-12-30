"""Build OpenHoD for one platform (docs/research/PLATFORMS_PLAN.md G6). Normal priority.

usage: py -3 -I tools/recompfork/build_fork.py [--target ID] [--tree DIR] [--install-to DIR] [--dry-run]
                                               [--sdk-dir DIR] [build.py options]

  --target ID       windows-x64 (default on a Windows PC), linux-x64, linux-arm64, macos-arm64, android-arm64, ios-arm64
  --tree DIR        the fork checkout to build (default recomps/hodfork/HarmonyRecomp-sdk)
  --install-to DIR  put the playable game into DIR, with its DLC content, openhod.json and Steam's files
  --sdk-dir DIR     the target's ReXGlue SDK (default recomps/hodfork/sdk-gfx/<target's folder>)
  --dry-run         print what would run, build nothing
Other options go to the checkout's scripts/build.py (--codegen-only, --force-codegen, --jobs N, --debug, ...).

For windows-x64 this is build-sdknewest.cmd plus, with --install-to, build-hodfork.cmd's steps after the build. It does
not build the SDK (build-sdk.cmd) or GameNetworkingSockets (build_gns.py). Another platform's build needs its own SDK
and GameNetworkingSockets, and runs codegen with this PC's SDK.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fork_env as fe  # noqa: E402
import tree_defaults  # noqa: E402

PYTHON = "python" if os.name == "nt" else sys.executable   # (Linux and macOS may have no "python", only python3)


def plan(target, tree, install, sdk_dir, extra, host=None):
    """The commands of one build, in order: [(argv, working folder)]."""
    host = host or fe.buildtarget.host()
    sdk = sdk_dir or os.path.join(fe.FORK, "sdk-gfx", fe.SDK_DIRS[target])
    cmd = [PYTHON, os.path.join("scripts", "build.py"), "--sdk-dir", sdk]
    if target != host:
        cmd += ["--target", target, "--host-sdk-dir", os.path.join(fe.FORK, "sdk-gfx", fe.SDK_DIRS[host])]
    if install:
        cmd += ["--install-to", install]
    cmd += tree_defaults.options(tree, extra) + list(extra)
    out = [(cmd, tree)]
    if install and "--codegen-only" not in extra:
        out.append(([PYTHON, "-I", os.path.join(HERE, "tree_defaults.py"), "install-dlc", install], None))
        out.append(([PYTHON, "-I", os.path.join(HERE, "write_stamp.py"), install, "--repo", tree,
                     "--platform", target] + (["--allow-names"] if "--debug" in extra else []), None))
        if target in ("windows-x64", "linux-x64"):   # (the systems with a Steam build of the fork)
            out.append(([PYTHON, "-I", os.path.join(HERE, "ship_steam.py"), install] +
                        (["--platform", target] if target != "windows-x64" else []), None))
    return out


def missing(target, tree, sdk):
    """What has to be there before a build starts and isn't: a list of lines."""
    out = []
    if not os.path.isfile(os.path.join(tree, "scripts", "build.py")):
        out.append("no fork checkout in %s" % tree)
    why = fe.why_not(target)
    if why:
        out.append(why)
    if not os.path.isfile(os.path.join(sdk, "lib", "cmake", "rexglue", "rexglueConfig.cmake")):
        out.append("no ReXGlue SDK for %s in %s" % (target, sdk))
    gns = os.path.join(fe.FORK, "gns-out", fe.GNS_DIRS[target])
    if not os.path.isdir(os.path.join(gns, "lib")):
        out.append("no GameNetworkingSockets for %s in %s: run tools/recompfork/build_gns.py --target %s"
                   % (target, gns, target))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(usage=__doc__, allow_abbrev=False)
    ap.add_argument("--target", choices=fe.TARGETS, default=fe.buildtarget.host())
    ap.add_argument("--tree", default=os.path.join(fe.FORK, "HarmonyRecomp-sdk"))
    ap.add_argument("--install-to")
    ap.add_argument("--sdk-dir")
    ap.add_argument("--dry-run", action="store_true")
    args, extra = ap.parse_known_args(argv)
    tree = os.path.abspath(args.tree)
    install = os.path.abspath(args.install_to) if args.install_to else None
    sdk = os.path.abspath(args.sdk_dir) if args.sdk_dir else os.path.join(fe.FORK, "sdk-gfx", fe.SDK_DIRS[args.target])
    lacks = missing(args.target, tree, sdk)
    for line in lacks:
        print("missing: " + line, file=sys.stderr)
    if lacks and not args.dry_run:
        return 1
    try:
        steps = plan(args.target, tree, install, sdk, extra)
    except RuntimeError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    if args.dry_run:
        for cmd, _ in steps:
            print(fe.subprocess.list2cmdline(cmd))
        return 1 if lacks else 0
    env = fe.build_env()
    if args.target == "android-arm64":
        env["ANDROID_NDK_HOME"] = fe.ndk_dir()
    for cmd, cwd in steps:
        fe.run(cmd, env, cwd)
    print("FORK BUILD OK (%s)" % args.target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
