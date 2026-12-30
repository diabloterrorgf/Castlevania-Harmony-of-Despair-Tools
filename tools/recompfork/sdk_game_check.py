r"""The game check of an SDK auto-update (T-recomp-fork-sdk-game-check, F7b P8; docs/research/FORK_SDK_NEWEST.md §2, §7).

sdk_track.py runs this (sdk_pin.json "game_check_cmd") after a candidate ReXGlue SDK built, passed its unit tests and
was installed into SDK_CANDIDATE_DIR. It runs inside build-sdk.cmd's compiler environment (Clang 22, CMake, Ninja on
PATH). Steps, in the check worktree recomps\hodfork\HarmonyRecomp-sdkcheck (made on first use, detached at the fork's
sdk-newest each run, so no session's branch or build folder is touched):

  1. codegen with the pinned SDK (the install under recomps\hodfork\sdk-*\win-amd64 whose hodfork-sdk-commit.txt
     names the tree's sdk-pin.txt commit): the reference function set;
  2. codegen with the candidate SDK, then the full game build against it (no install);
  3. compare_builds.py --funcset: the recompiled function set and boundaries must match the reference (the explained
     classes aside: one-instruction fragments, gap-filled code, A overlapping the next function).

Exit status 0 only when both the build and the compare pass; the pin then may move. Normal priority.

  py -3 -I tools/recompfork/sdk_game_check.py [--candidate DIR] [--tree DIR] [--ref-sdk DIR] [--skip-build]
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FORK = ROOT / "recomps" / "hodfork"
REPO = FORK / "HarmonyRecomp"            # the fork's own repository (worktrees share it)
TREE = FORK / "HarmonyRecomp-sdkcheck"
BRANCH = "sdk-newest"
STAMP = "hodfork-sdk-commit.txt"
WORK = FORK / "sdk_game_check"


def say(msg):
    print("sdk_game_check: " + msg, flush=True)


def run(cmd, cwd=None):
    say("$ " + " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], cwd=cwd).returncode


def pin_commit(tree):
    for line in (tree / "sdk-pin.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("commit="):
            return line.split("=", 1)[1].strip()
    return None


def find_ref_sdk(commit, candidate):
    """The install stamped with the pinned commit; sdk-gfx (build-sdk.cmd's own install) first."""
    dirs = [FORK / "sdk-gfx" / "win-amd64"] + sorted(FORK.glob("sdk-*/win-amd64"))
    for d in dirs:
        try:
            if candidate and d.resolve() == candidate.resolve():
                continue
            words = (d / STAMP).read_text(encoding="utf-8").split()
            a, b = words[0].lower(), commit.lower()
            if min(len(a), len(b)) >= 7 and (a.startswith(b) or b.startswith(a)) and "dirty" not in words[1:]:
                return d
        except (OSError, IndexError):
            continue
    return None


def prepare_tree(tree):
    if not (tree / ".git").exists():
        if run(["git", "-C", REPO, "worktree", "add", "--detach", tree, BRANCH]) != 0:
            return False
    elif run(["git", "-C", tree, "checkout", "-q", "-f", "--detach", BRANCH]) != 0:
        return False
    return True


def tree_options(tree):
    r = subprocess.run([sys.executable, "-I", str(HERE / "tree_defaults.py"), "options", str(tree)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    out = r.stdout.strip()
    # "--game "X" --dlc-dir "Y"": split on the quotes
    parts, opts = out.split('"'), []
    for i, p in enumerate(parts):
        if i % 2:
            opts.append(p)
        else:
            opts.extend(p.split())
    return opts


def build(tree, sdk, opts, codegen_only, any_sdk):
    """build.py exits 0 even when a DLC module fails codegen: it skips that package and records it in
    generated/dlc_skipped.txt, which later runs keep using. Start clean and fail when a package was skipped."""
    # Each codegen starts from an empty generated/: no module folder or part file of an earlier run (the other SDK's)
    # can be read as this run's. That also drops dlc_skipped.txt.
    gen = tree / "generated"
    shutil.rmtree(gen, ignore_errors=True)
    if gen.exists():
        say("could not empty %s (a file in use?)" % gen)
        return False
    skipped = gen / "dlc_skipped.txt"
    cmd = ["py", "-3", "-I", "scripts/build.py", "--force-codegen", "--sdk-dir", sdk] + opts
    if codegen_only:
        cmd.append("--codegen-only")
    if any_sdk:
        cmd.append("--any-sdk")
    if run(cmd, cwd=tree) != 0:
        return False
    if skipped.exists():
        say("a DLC package was left out after a codegen failure (%s): %s"
            % (skipped, " ".join(skipped.read_text(encoding="utf-8", errors="replace").split())[:300]))
        return False
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--candidate", type=Path, default=os.environ.get("SDK_CANDIDATE_DIR"),
                    help="candidate SDK install (default: %%SDK_CANDIDATE_DIR%%)")
    ap.add_argument("--tree", type=Path, default=TREE)
    ap.add_argument("--ref-sdk", type=Path, help="reference SDK install (default: the one stamped with the pin)")
    ap.add_argument("--skip-build", action="store_true", help="codegen + compare only (a quick self-check)")
    args = ap.parse_args()
    if not args.candidate or not (Path(args.candidate) / STAMP).is_file():
        say("no candidate SDK install (SDK_CANDIDATE_DIR / --candidate with %s)" % STAMP)
        return 2
    cand = Path(args.candidate)
    tree = args.tree.resolve()
    if not prepare_tree(tree):
        say("FAIL: could not prepare the check worktree %s at %s" % (tree, BRANCH))
        return 1
    commit = pin_commit(tree)
    ref = args.ref_sdk or (find_ref_sdk(commit, cand) if commit else None)
    if not ref:
        say("FAIL: no SDK install stamped with the pinned commit %s (build-sdk.cmd on the pin makes one)" % commit)
        return 1
    opts = tree_options(tree)
    if opts is None:
        say("FAIL: tree_defaults.py options failed for %s" % tree)
        return 1
    WORK.mkdir(parents=True, exist_ok=True)
    ref_json = WORK / "funcset_ref.json"
    say("reference: codegen with the pinned SDK %s (%s)" % (ref, commit[:8]))
    if not build(tree, ref, opts, codegen_only=True, any_sdk=False):
        say("FAIL: codegen with the pinned SDK failed (the check itself is broken: fix it before trusting it)")
        return 1
    if run(["py", "-3", "-I", HERE / "compare_builds.py", "--funcset-dump", tree / "generated", ref_json]) != 0:
        return 1
    say("candidate: codegen%s with %s" % ("" if args.skip_build else " + game build", cand))
    if not build(tree, cand, opts, codegen_only=args.skip_build, any_sdk=True):
        say("FAIL: the game does not %s against the candidate SDK" % ("codegen" if args.skip_build else "build"))
        return 1
    rc = run(["py", "-3", "-I", HERE / "compare_builds.py", "--funcset", ref_json, tree / "generated",
              "--list", WORK / "funcset_last.txt"])
    if rc != 0:
        say("FAIL: the candidate SDK's codegen changes the game's function set or boundaries (%s)"
            % (WORK / "funcset_last.txt"))
        return 1
    say("PASS: game %s and function set unchanged" % ("codegen" if args.skip_build else "builds"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
