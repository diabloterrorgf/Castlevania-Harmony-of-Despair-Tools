"""Keep the fork's ReXGlue SDK on the newest upstream release (T-recomp-fork-sdk-track-latest).

Run by build-sdk.cmd before it builds, inside its compiler environment (cmake, ninja and clang on PATH). It reads the
newest upstream release tag with `git ls-remote` (no API key). When that is newer than the pin in sdk_pin.json, it:

  1. builds the unit tests on the pinned branch and records which fail (the baseline: some tests depend on the PC,
     the [sdl3] tests are left out: they fail or hang while a real or ViGEm pad is plugged in);
  2. fetches the tag and rebases our SDK commits (the older PC build ports, Dojutsu ports, our own) onto it, on a NEW branch
     `sdk-<tag>`; the pinned branch is never changed;
  3. builds the SDK and the unit tests there and runs them; a test that passed on the pin and fails now is a failure;
  4. runs the pin's `game_check_cmd`, if set (sdk_game_check.py: the game build + compare_builds function-set check),
     with SDK_CANDIDATE_DIR naming the candidate install (stamped with the candidate commit);
  5. moves the pin to the new branch only if all of that passed.

On a rebase conflict or a failed check it goes back to the pinned branch, deletes the new branch, writes what failed
to recomps/hodfork/sdk_track_last.txt, and returns so build-sdk.cmd builds the old pin. Offline it warns and returns.
`--allow-old-sdk` skips all of it (bisects only). Exit status is 0 in all of those cases; 1 when a stopped update
could not go back to the pinned branch (the build must not go on); 2 for a broken setup (no SDK repo, no pin file).

  py -3 -I tools/recompfork/sdk_track.py [--allow-old-sdk] [--check-only]

The game fork's sdk-pin.txt (url=hodfork:rexglue-sdk, commit=) names the SDK commit the game is built with. It is
never moved automatically: --check-game-pin stops a build whose SDK checkout is at another commit, and
--sync-game-pin moves commit= to the checkout's HEAD when a session decides the game moves to that SDK.
--write-stamp records in a prebuilt SDK which commit it was built from (scripts/build.py --sdk-dir checks it).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FORK = ROOT / "recomps" / "hodfork"
SDK = Path(os.environ.get("HOD_SDK_TRACK_REPO") or FORK / "rexglue-sdk")   # env overrides: self-test only
PIN = Path(os.environ.get("HOD_SDK_TRACK_PIN") or HERE / "sdk_pin.json")
REPORT = Path(os.environ.get("HOD_SDK_TRACK_REPORT") or FORK / "sdk_track_last.txt")
TESTS_EXE = SDK / "out" / "win-amd64" / "Release" / "unit_tests.exe"
CANDIDATE = FORK / "sdk-gfx-candidate" / "win-amd64"
CANDIDATE_PREFIX = "sdk-"
UPSTREAM_URL = "https://github.com/rexglue/rexglue-sdk"
PRIVATE_URL_PREFIX = "hodfork:"   # sdk-pin.txt url= of our private SDK fork (game fork's scripts/build.py)
STAMP_NAME = "hodfork-sdk-commit.txt"
TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")   # releases only: no -rc / -beta tags


def say(msg):
    print("[sdk-track] " + msg, flush=True)


def git(*args, check=True, timeout=600):
    r = subprocess.run(["git", "-C", str(SDK), *args], capture_output=True, text=True, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), (r.stderr or r.stdout).strip()))
    return r


def version(tag):
    m = TAG_RE.match(tag)
    return tuple(int(x) for x in m.groups()) if m else None


def newest_release():
    """(tag, commit) of the newest upstream release, or None when upstream can't be reached."""
    try:
        r = git("ls-remote", "--tags", "--refs", "upstream", "v*", check=False, timeout=30)
    except subprocess.TimeoutExpired:
        return None
    if r.returncode != 0:
        return None
    best = None
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        tag = parts[1].rsplit("/", 1)[-1]
        v = version(tag)
        if v and (best is None or v > best[0]):
            best = (v, tag, parts[0])
    return (best[1], best[2]) if best else None


def run_logged(cmd, log, cwd=None, env=None, timeout=None):
    with open(log, "a", encoding="utf-8", errors="replace") as f:
        f.write("\n$ %s\n" % " ".join(str(c) for c in cmd))
        f.flush()
        try:
            return subprocess.run(cmd, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT,
                                  timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            f.write("TIMED OUT after %s s\n" % timeout)
            return -1


def build_and_test(log, install_to=None):
    """Builds the SDK and its unit tests in the checkout; returns (ok, failing test names or None)."""
    fake = os.environ.get("HOD_SDK_TRACK_FAKE_BUILD")   # self-test: "ok", or a test name that fails on the candidate
    if fake:
        pinned = json.loads(PIN.read_text(encoding="utf-8"))["branch"]
        on_candidate = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() != pinned
        if fake == "raise" and on_candidate:
            raise OSError("self-test: the build tool went away")
        return True, ({fake} if fake != "ok" and on_candidate else set())
    steps = [["cmake", "--preset", "win-amd64"],
             ["cmake", "--build", "--preset", "win-amd64-release"],
             ["cmake", "--build", "--preset", "win-amd64-release", "--target", "rexglue_tests"]]
    if install_to:
        steps.append(["cmake", "--install", "out/build/win-amd64", "--config", "Release", "--prefix", str(install_to)])
    for cmd in steps:
        if run_logged(cmd, log, cwd=SDK) != 0:
            return False, None
    return True, failing_tests(log)


def failing_tests(log):
    """Names of the unit tests that fail (Catch2 JUnit report), or None when the run itself broke."""
    out = Path(tempfile.gettempdir()) / "hod_sdk_track_junit.xml"
    if out.exists():
        out.unlink()
    # [sdl3] tests attach a virtual pad and expect it to be the only one: with a real or ViGEm pad plugged in they
    # fail and can hang (seen 2026-12-12), so they are left out of this check.
    run_logged([str(TESTS_EXE), "~[sdl3]", "--reporter", "junit", "--out", str(out)], log, cwd=TESTS_EXE.parent,
               timeout=1200)
    if not out.exists():
        return None
    try:
        tree = ET.parse(out)
    except ET.ParseError:
        return None
    bad = set()
    for case in tree.iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            bad.add(case.get("name", "?"))
    return bad


def report(lines):
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        say(line)


def back_to(branch, new_branch=None):
    git("rebase", "--abort", check=False)
    git("checkout", "-q", branch)
    git("submodule", "update", "--init", "--recursive", "-q", check=False, timeout=1800)
    if new_branch:
        git("branch", "-D", new_branch, check=False)


def try_update(pin, tag, commit, log, made):
    """Tries the update; `made` gets the candidate branch's name once it exists, so main can clean it up."""
    branch = pin["branch"]
    head = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if head != branch:
        return ["SDK %s is out: NOT updating, the SDK checkout is on '%s', not the pinned '%s'." % (tag, head, branch)]
    if git("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=dirty").stdout.strip():
        return ["SDK %s is out: NOT updating, the SDK checkout has uncommitted changes." % tag]

    say("baseline: unit tests on the pinned %s (%s)" % (pin["tag"], branch))
    ok, base_fail = build_and_test(log)
    if not ok or base_fail is None:
        return ["SDK %s is out: NOT updating, the pinned branch itself does not build or test (see %s)." % (tag, log)]

    git("fetch", "-q", "--no-tags", "upstream", "refs/tags/%s:refs/tags/%s" % (tag, tag), timeout=900)
    new_branch = CANDIDATE_PREFIX + tag
    n = 2
    while git("rev-parse", "--verify", "-q", "refs/heads/" + new_branch, check=False).returncode == 0:
        new_branch = "sdk-%s-%d" % (tag, n)
        n += 1
    ours = git("rev-list", "--count", "%s..%s" % (pin["upstream_commit"], branch)).stdout.strip()
    say("rebasing our %s SDK commits from %s onto %s, on new branch %s" % (ours, pin["tag"], tag, new_branch))
    git("branch", new_branch, branch)
    made["branch"] = new_branch
    ident = []
    if git("config", "user.email", check=False).returncode != 0:   # rebase writes commits: needs a committer
        ident = ["-c", "user.name=HoD fork build", "-c", "user.email=hodfork-build@localhost"]
    r = git(*ident, "rebase", "-q", "--onto", commit, pin["upstream_commit"], new_branch, check=False, timeout=900)
    if r.returncode != 0:
        conflicts = git("diff", "--name-only", "--diff-filter=U", check=False).stdout.split()
        why = ", ".join(conflicts) or ((r.stderr or r.stdout).strip().splitlines() or ["?"])[-1]
        back_to(branch, new_branch)
        return ["SDK %s is out: the rebase of our SDK commits onto it FAILED (%s). Kept the pin %s. "
                "This rebase needs a session (T-recomp-fork-sdk-track-latest)." % (tag, why, pin["tag"])]
    git("submodule", "update", "--init", "--recursive", "-q", timeout=1800)

    game_cmd = pin.get("game_check_cmd")
    say("candidate: building and testing %s" % new_branch)
    ok, new_fail = build_and_test(log, install_to=CANDIDATE if game_cmd else None)
    if not ok or new_fail is None:
        back_to(branch, new_branch)
        return ["SDK %s is out: the rebased SDK does NOT %s (see %s). Kept the pin %s. Needs a session."
                % (tag, "build" if not ok else "run its unit tests", log, pin["tag"])]
    broke = sorted(new_fail - base_fail)
    if broke:
        back_to(branch, new_branch)
        return ["SDK %s is out: %d unit test(s) that pass on %s FAIL on it: %s. Kept the pin. Needs a session."
                % (tag, len(broke), pin["tag"], "; ".join(broke[:10]))]
    if game_cmd:
        if not os.environ.get("HOD_SDK_TRACK_FAKE_BUILD"):
            write_stamp(CANDIDATE)   # the game build checks a prebuilt SDK's stamp (sdk_game_check.py: --any-sdk)
        env = dict(os.environ, SDK_CANDIDATE_DIR=str(CANDIDATE))
        if run_logged(game_cmd, log, cwd=ROOT, env=env) != 0:
            back_to(branch, new_branch)
            return ["SDK %s is out: the game check (%s) FAILS on it (see %s). Kept the pin %s. Needs a session."
                    % (tag, " ".join(game_cmd), log, pin["tag"])]

    old = pin["tag"]
    pin.update(tag=tag, upstream_commit=commit, branch=new_branch,
               previous={"tag": old, "branch": branch})
    PIN.write_text(json.dumps(pin, indent=2) + "\n", encoding="utf-8")
    made["moved"] = True
    return ["SDK pin MOVED %s -> %s (branch %s). Unit tests: no new failures%s. Commit tools/recompfork/sdk_pin.json."
            % (old, tag, new_branch, "; game check passed" if game_cmd else "; no game check yet (P2/P8)")]


def sdk_head():
    """(HEAD commit, has uncommitted changes to tracked files) of the SDK checkout."""
    head = git("rev-parse", "HEAD").stdout.strip()
    dirty = bool(git("status", "--porcelain", "--untracked-files=no").stdout.strip())
    return head, dirty


def game_pin_commit(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("commit="):
            return line.strip()[len("commit="):].strip()
    return ""


def same_commit(a, b):
    a, b = a.strip().lower(), b.strip().lower()
    n = min(len(a), len(b))
    return n >= 7 and a[:n] == b[:n]


def check_game_pin(path):
    """Exit 1 when the SDK checkout is not at the game fork's pinned commit (build-sdk.cmd would build the wrong
    SDK into sdk-gfx). The pin moves only by hand (--sync-game-pin) when a session decides so."""
    want = game_pin_commit(path)
    if not want:
        say("ERROR: %s has no commit= line" % path)
        return 1
    head, dirty = sdk_head()
    if not same_commit(head, want):
        say("ERROR: the SDK checkout %s is at %s, but %s pins %s. Check the pinned commit out there, or move the "
            "pin with --sync-game-pin when the game should build with this SDK." % (SDK, head[:12], path, want[:12]))
        return 1
    if dirty:
        say("WARNING: the SDK checkout has uncommitted changes on top of the pinned %s." % want[:12])
    return 0


def sync_game_pin(path):
    """Move commit= in a game fork checkout's sdk-pin.txt to the SDK checkout's HEAD (by hand only)."""
    head, dirty = sdk_head()
    if dirty:
        say("ERROR: the SDK checkout has uncommitted changes; commit them before pinning the game to it.")
        return 1
    raw = path.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.splitlines()
    want = "commit=" + head
    new = [want if l.startswith("commit=") else l for l in lines]
    if not any(l.startswith("commit=") for l in lines):
        new.append(want)
    if new != lines:
        path.write_bytes((nl.join(new) + nl).encode("utf-8"))
        say("%s: commit= set to %s (commit it in the game fork)" % (path, head[:12]))
    return 0


def write_stamp(prefix):
    """Record in a prebuilt SDK install the commit it was built from (and 'dirty' with uncommitted changes)."""
    head, dirty = sdk_head()
    prefix.mkdir(parents=True, exist_ok=True)
    (prefix / STAMP_NAME).write_text(head + (" dirty" if dirty else "") + "\n", encoding="utf-8")
    say("%s: built from %s%s" % (prefix / STAMP_NAME, head[:12], " with uncommitted changes" if dirty else ""))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--allow-old-sdk", action="store_true", help="skip the update check (bisects only)")
    ap.add_argument("--check-only", action="store_true", help="say whether a newer release exists; change nothing")
    ap.add_argument("--sync-game-pin", metavar="SDK_PIN_TXT",
                    help="set commit= in a fork checkout's sdk-pin.txt to the SDK checkout's HEAD (by hand only)")
    ap.add_argument("--check-game-pin", metavar="SDK_PIN_TXT",
                    help="exit 1 when the SDK checkout is not at the commit a fork checkout's sdk-pin.txt pins")
    ap.add_argument("--write-stamp", metavar="SDK_INSTALL_DIR",
                    help="write %s (the SDK checkout's HEAD) into a built SDK install" % STAMP_NAME)
    ap.add_argument("--uses-newest", metavar="SDK_PIN_TXT",
                    help="exit 0 when a fork checkout's sdk-pin.txt names our SDK fork or upstream ReXGlue (F7b), "
                         "1 otherwise")
    a = ap.parse_args()
    if a.uses_newest:
        try:
            lines = Path(a.uses_newest).read_text(encoding="utf-8").splitlines()
        except OSError:
            return 1
        urls = [l.strip()[len("url="):] for l in lines if l.strip().startswith("url=")]
        return 0 if any(u == UPSTREAM_URL or u.startswith(PRIVATE_URL_PREFIX) for u in urls) else 1
    if a.sync_game_pin:
        return sync_game_pin(Path(a.sync_game_pin))
    if a.check_game_pin:
        return check_game_pin(Path(a.check_game_pin))
    if a.write_stamp:
        return write_stamp(Path(a.write_stamp))
    if not (SDK / ".git").exists() or not PIN.exists():
        say("ERROR: no SDK repo at %s or no pin file %s" % (SDK, PIN))
        return 2
    pin = json.loads(PIN.read_text(encoding="utf-8"))
    if a.allow_old_sdk:
        say("--allow-old-sdk: building the pinned %s without checking upstream." % pin["tag"])
        return 0
    found = newest_release()
    if found is None:
        say("WARNING: could not reach upstream (offline?): building the pinned %s unchecked." % pin["tag"])
        return 0
    tag, commit = found
    if version(tag) <= version(pin["tag"]):
        say("the pinned %s is the newest upstream release." % pin["tag"])
        return 0
    if a.check_only:
        say("NEWER upstream release %s (pinned %s)." % (tag, pin["tag"]))
        return 0
    log = REPORT.parent / ("sdk_track_%s.log" % tag)
    say("newer upstream release %s (pinned %s): trying the update; log %s" % (tag, pin["tag"], log))
    made = {}
    old_branch = pin["branch"]
    try:
        lines = try_update(dict(pin), tag, commit, log, made)
    except BaseException as e:   # anything, Ctrl-C included: never leave the checkout on an untested branch
        # HEAD only moves once the candidate branch exists, so before that there is nothing to undo.
        if made.get("branch") and not made.get("moved"):
            try:
                back_to(old_branch, made["branch"])
            except Exception as e2:   # noqa: BLE001
                say("ERROR: could not go back to %s (%s): NOT building. Check out %s in %s by hand."
                    % (old_branch, e2, old_branch, SDK))
                return 1
        if not isinstance(e, Exception):
            raise
        lines = ["SDK %s is out: the update STOPPED (%s: %s). Kept the pin %s."
                 % (tag, type(e).__name__, e, pin["tag"])]
    report(lines)
    return 0


if __name__ == "__main__":
    sys.exit(main())
