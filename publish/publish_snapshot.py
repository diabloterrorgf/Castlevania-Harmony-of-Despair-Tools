"""Make a cleaned snapshot of the HoD Tools' and OpenHoD's source, and publish it on GitHub when the user says so.

  .venv/Scripts/python.exe -I publish/publish_snapshot.py --fork-ref REF --out work/publish_trial    a trial: a repository of its own that can't be pushed
  .venv/Scripts/python.exe -I publish/publish_snapshot.py --fork-ref REF --tag v1.0.0                the real one, committed and tagged in work/publish
  ... --push                                                                          ... and pushed: ONLY on the user's word
  --ref REF         the commit of this repository (default HEAD)
  --fork-ref REF    the commit of OpenHoD's repository that the release was built from (always needed)
  --generated DIR   codegen's output of that commit; --assets DIR: the unpacked game (default: in the OpenHoD checkout given by --tree)
  --tree DIR        that OpenHoD checkout (default recomps/hodfork/HarmonyRecomp-sdk of the main checkout)
  --archive         also writes OpenHoD-source-<tag>.zip beside the snapshot: everything, with the libraries' own sources (always with --tag:
                    the zip lies beside the programs of every release)

GitHub gets snapshots only, never this checkout's own history (the user's choice, 2026-11-29). Each run:
  1. exports the commits (committed files only) into the snapshot's folder, a separate git repository: the HoD Tools at the top,
     OpenHoD in GAME_DIR, its changed copy of the ReXGlue SDK in SDK_DIR, where the build scripts look for them. The other
     libraries' sources are submodules at the very commits we build with;
  2. drops our own history (HISTORY: docs/start_here, work/, docs/research, and the tools for our own ledgers in OWN_TOOLS), but
     for the docs/research files that published files need (research_needed: worked out from their links and code each time);
     drops the paths in EXCLUDE and the folders in EXCLUDE_PREFIXES (third-party documents and Dana's mods, which must not be
     republished), TEST_RECORDS (big records only our own tests read), and from the SDK SDK_EXCLUDE;
  3. takes the game's code out of OpenHoD's source (scripts/game_copies.py there; a builder's own game puts it back), and refuses
     when a stretch of translated code is left (code_left) or a file holds bytes of the game's files (gamescan.py) that
     game_bytes_known.txt doesn't explain;
  4. replaces the Windows user folder in text files with a placeholder (C:\\Users\\<you>);
  5. refuses to go on if the user name is still in any file, text or binary;
     The same for real Steam account and lobby ids (every form in tools/hodsense/hs_private.py) and the words in publish/private_words.txt (not in git);
     And for the account user names of people we thank (tools/usernames.py), also inside .hodmod files;
     And for keys and passwords (secrets_left), mail addresses and remarks about the user (personal_left).
     All of it also inside zip files (.hodmod and the like), and in the libraries' sources that --archive attaches.
     With --tag it stops at the files written by hand after functions of the game (hand_written.txt) until the user's yes is recorded there;
  6. commits the result as one new commit on top of the last snapshot.
"""
import ast
import base64
import concurrent.futures
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import warnings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "hodsense"))
import hs_private  # noqa: E402
sys.path.append(os.path.join(ROOT, "tools"))
import usernames  # noqa: E402
from hodlib import legaltexts  # noqa: E402

PUB = os.path.join(ROOT, "work", "publish")
REMOTE = "https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools.git"
AUTHOR = ("HoD Map Editor", "editor@localhost")
PLACEHOLDER = "<you>"

# Not ours to republish (checked 2026-11-29).
EXCLUDE = {
    "docs/research/ch1_remake_measured.json",       # the game's own Chapter 1 tile and collision layers
    # our test levels with copied pieces of the game's Chapter 1; what reads them does without
    "projects/test_level.json", "projects/test_level_bosses.json", "projects/zz_test_clear.json",
    ".claude/settings.json",                        # our own Claude Code settings, not for other people
    # The room server's: what we do against misuse, what it costs, and our trials with the relay's key (the Room codes session, 27 Dec 2026).
    "tools/roomserver/BAD_USE.md", "docs/research/OPENHOD_RELAY_PLAN.md", "tools/roomserver/two_places.mjs",
    "tools/recompfork/relay_trial.py", "tools/recompfork/relay_trial_end.cpp", "tools/recompfork/test_relay_newpass.py",
    "tools/recompfork/test_relay_rebuild.py",
    # Hand-over notes of 2026, and the frozen first port of the collision code that a test of ours compares with.
    "docs/OVERNIGHT_TEST_REPORT.md", "docs/FEATURE_PREVIEW.md",
    "tools/hodproxy/test_collshapes_ref.h", "tools/hodproxy/test_collshapes.cpp", "tools/hodproxy/test_collshapes.py",
    "tools/test_usernames.py",
    "docs/research/chapter3_layers.jpg",            # a stage's layers as the game stores them
    "docs/research/charlotte_kick_costumes.png",    # sprite sheets cut from the game's own sprites (not screenshots)
    "docs/research/charlotte_dive_kick_frames.png",
}
# Dana's mods and the compiled code ported from them (the .hodmod files built by tools/make_hodmods.py, the
# nathanmodule and cotmmodule sources): never on the user's GitHub (coordinator 13, 2026-12-03; they no longer ship either).
# Whole folders, so a file added under one later is left out too.
# Also our trials made from Dana's mods: no program we ship holds them (Main coordinator 67, 27 Dec 2026). What the tools do ship and use
# (tools/hodlib/cotm_*.py, sotn_*.py ...) stays, with Dana's name in each file and the MIT text in NOTICE.md.
_PROOF = "tools/hodproxy/behaviour/proof/proof-"
EXCLUDE |= {"tools/hodproxy/nathan.h", "tools/hodlib/test_nathan_dss_data.py", "tools/hodlib/test_familiars_mod.py",
            "tools/hodlib/test_shieldrod_mod.py", "tools/hodproxy/tests/harness/bh_proof.py"}
EXCLUDE_PREFIXES = ("tools/dana_mods/", "tools/nathanmodule/", "tools/cotmmodule/", _PROOF + "arma-custos/", _PROOF + "cotm-enemies/",
                    _PROOF + "familiars/", _PROOF + "nathan-host/", _PROOF + "refectio/", _PROOF + "refectio-wasm/", _PROOF + "shield-rod/",
                    "tilesets/photo_test/")   # (stays here)
# Records only our own tests read, too big for the public history: the frozen traces of the old AI engine, 22 MB
# (hodlib/test_aitraces.py skips itself without them).
TEST_RECORDS = ("tools/enemyrun/traces/",)
# OpenHoD's source and its SDK, where tools/recompfork looks for them.
GAME_DIR = "recomps/hodfork/HarmonyRecomp-sdk"
SDK_DIR = "recomps/hodfork/rexglue-sdk"
SDK_STAMP = "hodfork-sdk-commit.txt"   # (the game's scripts/build.py compares it with sdk-pin.txt)
# Of the SDK: GNU's programs for its instruction tests (GPL programs without their source), those tests (some come from another project,
# with no word on their licence) and three papers about the processor by others.
SDK_EXCLUDE = ("tools/binutils/", "tests/ppc/", "docs/ppc/vmx128.txt", "docs/ppc/altivec_instructions.pdf", "docs/ppc/core_instructions.pdf", ".github/", ".gitmodules")
# Libraries that build_gns.py builds beside the game: folder -> (address, where our copy is).
LIBRARIES = {"recomps/hodfork/gns": "https://github.com/ValveSoftware/GameNetworkingSockets.git",
             "recomps/hodfork/protobuf": "https://github.com/protocolbuffers/protobuf.git"}


# Our own history and hand-over notes (the user's coordinator, 2026-12-26): not published. Of docs/research only what a published
# file needs goes along: research_needed.
RESEARCH = "docs/research/"
HISTORY = ("docs/start_here/", "work/", RESEARCH)
# Tools that only work on those notes, or guard this checkout, and their tests.
OWN_TOOLS = ("tools/guards/", "tools/safe_commit.py", "tools/test_safe_commit.py", "tools/todo_check.py", "tools/test_todo_check.py",
             "tools/make_repo_upload.py", "tools/changelog_release.py", "tools/test_changelog_release.py")


def excluded(name, needed=()):
    """Whether a file of the tree stays out. needed: research_needed's."""
    n = name.replace("\\", "/").rstrip("/") + "/"
    if n.startswith(HISTORY + OWN_TOOLS):   # (a folder on the way to a needed file goes along)
        return not any(x == n[:-1] or x.startswith(n) for x in needed) or name in EXCLUDE
    return name in EXCLUDE or n.startswith(EXCLUDE_PREFIXES + TEST_RECORDS)


# ---------------------------------------------------------------- what published files need of docs/research
_PATH = re.compile(r"docs/research/[A-Za-z0-9_./-]*[A-Za-z0-9_]")
_HISTORY_PATH = re.compile(r"(?:docs/research|docs/start_here|work)/[A-Za-z0-9_./-]*[A-Za-z0-9_]")
_LINK = re.compile(r"""\]\(([^)\s#]+)(?:#[^)\s]*)?(?:\s+"[^"]*")?\)|(?:href|src)="([^"#]+)(?:#[^"]*)?\"""")


def links(path, text):
    """The files in this repository that the links of a .md or .html text lead to: [path]."""
    out = []
    for a, b in _LINK.findall(re.sub(r"(?s)```.*?```|`[^`\n]*`", "", text) if path.endswith(".md") else text):
        t = (a or b).split("?")[0]
        if t and not re.match(r"[a-z][a-z0-9+.-]*:|/|\$|\{", t, re.I):
            out.append(os.path.normpath(os.path.join(os.path.dirname(path), t)).replace("\\", "/"))
    return out


def code_paths(text):
    """The paths in our own history that a Python file names in its code (not in comments or docstrings), as "docs/research/X",
    "research/X" (under docs) or os.path.join(..., "docs", "research", "X")."""
    try:
        with warnings.catch_warnings():   # (a backslash in some file's string: not ours to say here)
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except SyntaxError:
        return []
    said = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr)}
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in said:
            out += _HISTORY_PATH.findall(n.value) + (["docs/" + n.value] if n.value.startswith("research/") else [])
        if isinstance(n, ast.Call):
            a = [x.value if isinstance(x, ast.Constant) and isinstance(x.value, str) else None for x in n.args]
            for i in range(len(a) - 1):
                if a[i] == "work" or a[i] == "docs" and a[i + 1] in ("research", "start_here"):
                    rest = a[i:a.index(None, i)] if None in a[i:] else a[i:]
                    out.append("/".join(rest))
    return out


def research_needed(names, read):
    """The docs/research files that go along: those a published document sends a reader to (by a link; the README, guides and examples also by naming the path), and
    those a published tool or test names in its code; then what the links in them lead to. names: every file of the tree;
    read(name): its text."""
    tree = set(names)
    published = [n for n in names if not excluded(n)]
    need, todo = set(), []

    def want(path):
        path = path.rstrip("/")
        for n in [path] if path in tree else [x for x in tree if x.startswith(path + "/")] if path != RESEARCH[:-1] else []:
            if n.startswith(RESEARCH) and n not in need and n not in EXCLUDE:
                need.add(n)
                todo.append(n)
    for n in published:
        if n.endswith((".md", ".html")) and n != "CHANGELOG.md":   # (the changelog is history too: what it names isn't a way to go)
            text = read(n)
            for p in links(n, text) + ([] if n.startswith("tools/") else _PATH.findall(text)):   # (tools/'s own notes: links only)
                want(p)
        elif n.endswith(".py"):
            for p in code_paths(read(n)):
                want(p)
    while todo:
        n = todo.pop()
        if n.endswith((".md", ".html")):
            for p in links(n, read(n)):
                want(p)
    return need


def dead_links(names, read):
    """[(file, target)] of links in a tree's .md and .html files that lead to no file in it."""
    tree = set(names)
    folders = {n[:i] for n in names for i, c in enumerate(n) if c == "/"}
    return [(n, t) for n in names if n.endswith((".md", ".html")) and not re.search(r"/static/|/templates?/", n)
            for t in links(n, read(n)) if t not in tree and t.rstrip("/") not in folders]


def dana_left(prefixes=EXCLUDE_PREFIXES):
    """Anything of the excluded folders in the exported snapshot: [path]."""
    left = []
    for pre in prefixes:
        folder = os.path.join(PUB, *pre.strip("/").split("/"))
        if os.path.exists(folder):
            for base, _, files in os.walk(folder):
                left.extend(os.path.relpath(os.path.join(base, f), PUB) for f in files)
    return left


def run(args, cwd, **kw):
    return subprocess.run(args, cwd=cwd, check=True, **kw)


def user_names():
    """The Windows user name and the profile folder's name (they can differ)."""
    names = {n for n in (os.environ.get("USERNAME"), os.path.basename(os.path.expanduser("~"))) if n}
    if not names or any(len(n) < 3 for n in names):
        raise SystemExit("can't tell the Windows user name")
    return sorted(names)


def names_in_paths(names):
    hits = []
    for base, dirs, files in os.walk(PUB):
        if base == PUB and ".git" in dirs:
            dirs.remove(".git")
        for entry in dirs + files:
            rel = os.path.relpath(os.path.join(base, entry), PUB)
            if any(n.lower() in rel.lower() for n in names):
                hits.append(rel)
    return hits


TRIAL = "hod-trial"   # (a file in .git of the repositories that this script made for trials)


def prepare_repo(trial=False):
    """An empty folder for the snapshot. Everything in it but .git is deleted: only ever in a repository that this script made."""
    pub = os.path.normcase(os.path.realpath(PUB)) + os.sep
    if any((os.path.normcase(os.path.realpath(p)) + os.sep).startswith(pub) for p in (ROOT, MAIN)):
        raise SystemExit("%s holds this project itself" % PUB)
    if not os.path.isdir(os.path.join(PUB, ".git")):
        if os.path.isdir(PUB) and os.listdir(PUB):   # (what is in it gets deleted below: never a folder of something else)
            raise SystemExit("%s is not empty and not a snapshot" % PUB)
        os.makedirs(PUB, exist_ok=True)
        run(["git", "init", "-q", "-b", "main"], PUB)
        if not trial:   # (a trial has nowhere to push to)
            run(["git", "remote", "add", "origin", REMOTE], PUB)
        else:
            open(os.path.join(PUB, ".git", TRIAL), "w").close()
    remotes = git_out(PUB, "config", "--get-regexp", r"^remote\..*\.url$", missing="").splitlines()
    if trial and (remotes or not os.path.isfile(os.path.join(PUB, ".git", TRIAL))):
        raise SystemExit("%s is a repository, but not one that this script made for a trial" % PUB)
    if not trial and remotes != ["remote.origin.url " + REMOTE]:
        raise SystemExit("%s is not the repository of the published snapshots" % PUB)
    run(["git", "config", "user.name", AUTHOR[0]], PUB)
    run(["git", "config", "user.email", AUTHOR[1]], PUB)
    run(["git", "config", "core.autocrlf", "false"], PUB)
    for entry in os.listdir(PUB):
        if entry == ".git":
            continue
        p = os.path.join(PUB, entry)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p)
        else:
            os.remove(p)


def tar_of(repo, ref):
    """The files of a commit as git has them (no Windows line ends)."""
    data = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", ref], cwd=repo, check=True,
                          stdout=subprocess.PIPE).stdout
    return tarfile.open(fileobj=io.BytesIO(data))


def extract(tar, members, to):
    for m in members:
        if m.issym() or m.islnk():
            raise SystemExit("link in the tree, not exported: " + m.name)
    tar.extractall(to, members=members, filter="data")


def git_out(repo, *args, missing=None):
    """What git says; `missing` when it finds nothing (exit code 1), if given."""
    r = subprocess.run(["git", "-C", repo, *args], stdout=subprocess.PIPE, text=True)
    if r.returncode == 1 and missing is not None:
        return missing
    r.check_returncode()
    return r.stdout.strip()


def set_tag(tag):
    """The release's tag on the snapshot's newest commit. One that is there already stays: a published tag never moves."""
    at = git_out(PUB, "rev-parse", "-q", "--verify", "refs/tags/%s^{commit}" % tag, missing="")
    if not at:
        run(["git", "tag", tag], PUB)
    elif at != git_out(PUB, "rev-parse", "HEAD"):
        raise SystemExit("the tag %s is on another snapshot already: a change after it needs a new version" % tag)


def sdk_modules(repo, commit):
    """{path in the SDK: (address, commit)} of the SDK's submodules."""
    urls, path = {}, None
    for line in git_out(repo, "show", commit + ":.gitmodules").splitlines():
        key, _, value = line.strip().partition(" = ")
        if key == "path":
            path = value
        elif key == "url":
            urls[path] = value
    rows = [x.split(None, 3) for x in git_out(repo, "ls-tree", "-r", commit).splitlines()]
    return {name: (urls[name], sha) for mode, _, sha, name in rows if mode == "160000"}


def export_openhod(fork, ref, sdk, generated):
    """OpenHoD's source and its SDK's into the snapshot -> ({submodule's path: (address, commit)}, the SDK's commit)."""
    game = os.path.join(PUB, *GAME_DIR.split("/"))
    with tar_of(fork, ref) as tar:
        os.makedirs(game)
        extract(tar, tar.getmembers(), game)
    run([sys.executable, "-I", os.path.join(game, "scripts", "game_copies.py"), "strip", game, generated], PUB)
    lock_tools(generated)
    with open(os.path.join(game, "sdk-pin.txt"), encoding="utf-8") as f:
        commit = re.search(r"(?m)^commit=([0-9a-f]{40})$", f.read())[1]
    to = os.path.join(PUB, *SDK_DIR.split("/"))
    with tar_of(sdk, commit) as tar:
        os.makedirs(to)
        extract(tar, [m for m in tar.getmembers() if not (m.name + ("/" if m.isdir() else "")).startswith(SDK_EXCLUDE)], to)
    with open(os.path.join(to, SDK_STAMP), "w", encoding="utf-8", newline="\n") as f:
        f.write(commit + "\n")
    change_sdk(to)
    settle_sdk_notice(to)
    with open(os.path.join(to, "thirdparty", "fonts", "Roboto-LICENSE.txt"), "wb") as f:   # (the font's licence, which the SDK only names)
        f.write(subprocess.run(["git", "-C", os.path.join(sdk, "thirdparty", "Vulkan-Headers"), "show", "HEAD:LICENSES/Apache-2.0.txt"],
                               check=True, stdout=subprocess.PIPE).stdout.replace(b"\r\n", b"\n"))
    modules = {SDK_DIR + "/" + n: v for n, v in sdk_modules(sdk, commit).items()}
    for path, url in LIBRARIES.items():
        modules[path] = (url, git_out(os.path.join(os.path.dirname(sdk), path.rsplit("/", 1)[1]), "rev-parse", "HEAD"))
    with open(os.path.join(PUB, ".gitmodules"), "w", encoding="utf-8", newline="\n") as f:
        for path, (url, _) in sorted(modules.items()):
            f.write('[submodule "%s"]\n\tpath = %s\n\turl = %s\n' % (path, path, url))
            os.makedirs(os.path.join(PUB, *path.split("/")), exist_ok=True)
    return modules, commit


# What only the published copy of the SDK has (OpenHoD 1.0.0 was tested with the SDK as it was before: Main coordinator 68, 27 Dec 2026).
SDK_CHANGES = os.path.join(ROOT, "publish", "sdk_changes")
OLD_PE_HEADER = "e9edba88c845a5082aca7d10d6f0ce8956f1b2ab49ad38e5a5914161b4b370c2"
SDK_CHANGES_TEXT = """What this copy has that the SDK our programs were built with (commit %s) had not

- cmake/rexglue_third_party.cmake, thirdparty/CMakeLists.txt: two checks before a build read this repository's list of submodules, or
  a source archive's folders, which the SDK's own repository doesn't need. Nothing of it gets into a program.
- thirdparty/pe/pe_image.h: written by us from the published description of the PE format, in place of a header of Microsoft's that came without
  a license. Names, places and values are the same; the one source file that uses it, src/filesystem/xex.cpp, gives the same machine code.
- docs/site/pages/appendix/third-party.md says so. The notices of the translator name this repository.
"""


def change_sdk(sdk):
    """Puts sdk_changes/ into the snapshot's copy of the SDK; a change that doesn't fit any more stops everything."""
    def read(*path):
        with open(os.path.join(*path), "rb") as f:
            return f.read().replace(b"\r\n", b"\n")
    header = os.path.join(sdk, "thirdparty", "pe", "pe_image.h")
    if hashlib.sha256(read(header)).hexdigest() != OLD_PE_HEADER:
        raise SystemExit("the SDK's thirdparty/pe/pe_image.h changed: look at publish/sdk_changes and change_sdk")
    patch = read(SDK_CHANGES, "build-from-the-source.patch")
    # (GIT_DIR nowhere: inside a repository git apply passes over what lies outside of the current folder without a word)
    env = dict(os.environ, GIT_DIR=os.path.join(sdk, "no-repository"), GIT_CONFIG_GLOBAL=os.devnull)
    for how in (["--check"], [], ["--reverse", "--check"]):
        r = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", *how, "-"], cwd=sdk, input=patch, env=env, capture_output=True)
        if r.returncode:
            raise SystemExit("publish/sdk_changes/build-from-the-source.patch doesn't fit the SDK (is it in there by now?):\n" + r.stderr.decode("utf-8", "replace"))
    with open(header, "wb") as f:
        f.write(read(SDK_CHANGES, "pe_image.h"))
    with open(os.path.join(sdk, SDK_STAMP), encoding="utf-8") as f, open(os.path.join(sdk, "PUBLISHED_CHANGES.txt"), "w", encoding="utf-8", newline="\n") as g:
        g.write(SDK_CHANGES_TEXT % f.read().strip())


def settle_sdk_notice(sdk):
    """The translator's notice says where the source is: for our changed copy that is here, not the original's repository."""
    p = os.path.join(sdk, "src", "rexglue", "NOTICE")
    with open(p, encoding="utf-8") as f:
        text = f.read()
    new, n = re.subn(r"The corresponding source is the public repository\n\S+ at the release tag\.",
                     "This is a changed copy (HoD Tools, OpenHoD); its corresponding source is the folder\n"
                     "%s of the repository\n%s at the release's tag." % (SDK_DIR, REMOTE[:-4]), text)
    if n != 1:
        raise SystemExit("the SDK's src/rexglue/NOTICE changed: look at settle_sdk_notice")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    p = os.path.join(sdk, "docs", "site", "pages", "appendix", "third-party.md")
    with open(p, encoding="utf-8") as f:
        text = f.read()
    new, n = re.subn(r"(?m)^- The corresponding source is the public repository .*$",
                     "- This is a changed copy: its corresponding source is this folder, at the tag of the release.", text)
    if n != 1:
        raise SystemExit("the SDK's third-party.md changed: look at settle_sdk_notice")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)


def export_head(ref):
    with tar_of(ROOT, ref) as tar:
        def text(name):
            f = tar.extractfile(name)
            return f.read().decode("utf-8", "replace") if f else ""
        names = [m.name for m in tar.getmembers() if m.isfile()]
        needed = research_needed(names, text)
        extract(tar, [m for m in tar.getmembers() if not excluded(m.name, needed)], PUB)
    left = dana_left()
    if left:   # (never published: the check does not trust the filter above)
        raise SystemExit("Dana's mods are in the snapshot, not committed:\n  " + "\n  ".join(left[:20]))
    left = dana_left(TEST_RECORDS)
    if left:
        raise SystemExit("our tests' records are in the snapshot, not committed:\n  " + "\n  ".join(left[:20]))
    lack = missing_texts()
    if lack:
        raise SystemExit("not in the snapshot, not committed: " + ", ".join(lack))
    settle_texts()
    settle_usernames()
    settle_hand_written()
    add_ai_notice()


# What everybody who gets the source gets with it (tools/hodlib/legaltexts.py: the same list as the packages).
def missing_texts():
    return [src for src, _ in legaltexts.PACKAGE_FILES if not os.path.isfile(os.path.join(PUB, src))]


def settle_texts():
    """The Terms and the Privacy Policy as players get them: what they say about room codes only when those are switched on in the
    tools that are published: they may come from another commit than this script."""
    with open(os.path.join(PUB, "tools", "hodlib", "roomserver.py"), encoding="utf-8") as f:
        url = re.search(r'(?m)^URL = "([^"]*)"', f.read())
    if not url:
        raise SystemExit("the snapshot's roomserver.py doesn't say whether room codes are on (URL)")
    for name in legaltexts.SETTLED:
        legaltexts.write_settled(os.path.join(PUB, name), os.path.join(PUB, name), bool(url.group(1)))


# Files left out by name that others mention: the mention goes too. (A link to one is found by the test of the links.)
UNNAMED = re.compile(rb"(?:docs/research/)?OPENHOD_RELAY_PLAN\.md|(?:tools/roomserver/)?BAD_USE\.md")


def unname(files):
    """Takes the mentions out of the snapshot's files -> those changed. (Not out of this script and its test, which name what stays out.)"""
    changed = []
    for name, data in files.items():
        new = UNNAMED.sub(b"our own notes", data) if name not in ("publish/publish_snapshot.py", "tools/test_publish_snapshot.py") else data
        if new != data:
            with open(os.path.join(PUB, *name.split("/")), "wb") as f:
                f.write(new)
            files[name] = new
            changed.append(name)
    return changed


def settle_usernames():
    """The check for account names goes along without its list: a hash still tells whoever tries a name that it is the right one."""
    p = os.path.join(PUB, "tools", "usernames.py")
    with open(p, encoding="utf-8") as f:
        text = f.read()
    text, a = re.subn(r"(?s)HASHES = frozenset\(\(\n.*?\n\)\)", "HASHES = frozenset()   # (ours is not published)", text)
    text, b = re.subn(r"(?m)^SHOWN = frozenset\(.*$", "SHOWN = frozenset()", text)
    if (a, b) != (1, 1):
        raise SystemExit("tools/usernames.py changed: look at settle_usernames")
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def settle_hand_written():
    """The list of what a person decided goes along; the owner's own words and who asked for them stay here."""
    p = os.path.join(PUB, "publish", "hand_written.txt")
    with open(p, encoding="utf-8") as f:
        lines = f.read().split("\n")
    last = max(i for i, x in enumerate(lines) if x[:1].isdigit())
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines[:last + 1]) + "\n\n# (Who decided, and when, stands in our own copy.)\n")


# The license notice for other people's AI assistants, under the names their tools read automatically. Only in the
# published snapshot, never in this checkout, where our own sessions would load it as their instructions.
AI_NOTICE = os.path.join(ROOT, "publish", "ai_notice", "AI_LICENSE_NOTICE.md")
AI_NOTICE_NAMES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules", ".windsurfrules",
                   ".github/copilot-instructions.md")


def add_ai_notice():
    text = open(AI_NOTICE, "rb").read()
    for rel in AI_NOTICE_NAMES:
        p = os.path.join(PUB, *rel.split("/"))
        if os.path.exists(p):
            raise SystemExit("the snapshot already has %s; merge the license notice into it by hand" % rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(text)


def scrub(name):
    pats = [re.compile(re.escape(pre).encode() + re.escape(name).encode(), re.I) for pre in
            ("C:\\Users\\", "C:/Users/", "/c/Users/", "C--Users-", "c:\\\\Users\\\\")]
    changed, left = [], []
    for base, dirs, files in os.walk(PUB):
        if ".git" in dirs and base == PUB:
            dirs.remove(".git")
        for f in files:
            p = os.path.join(base, f)
            data = open(p, "rb").read()
            if name.lower().encode() not in data.lower():
                continue
            new = data
            for pat in pats:
                new = pat.sub(lambda m: m.group(0)[:len(m.group(0)) - len(name)] + PLACEHOLDER.encode(), new)
            if new != data:
                open(p, "wb").write(new)
                changed.append(p)
            if name.lower().encode() in new.lower():
                left.append(os.path.relpath(p, PUB))
    return changed, left


# The made-up ids in our own tests and examples, as they are written there. Every other id refuses the snapshot: a new test
# uses one of these, or puts its id together at run time.
MADE_UP_IDS = {"76561190000000001", "76561197960265728", "109775240000000000", "109775240000000001", "0x0186000000000000"}

# ... and those of OpenHoD's tests (looked at one by one, 27 Dec 2026).
OPENHOD_IDS = {"0110000100ABCDEF", "0186000012345678", "0x0186000000000001", "109775240000005678", "109775241234567890", "76561190000000007",
               "76561190000000008", "76561190000000099", "76561198000000001", "76561198000001234"}


def private_words():
    """The words of publish/private_words.txt; the snapshot is refused without the file, not published unchecked."""
    p = hs_private.words_file(ROOT)
    if not os.path.isfile(p):
        raise SystemExit("publish/private_words.txt is missing: put the account names that must not be published in it")
    return hs_private.private_words(p)


def _private(job):
    """Which of these files hold a private word or a real id (a job of private_left)."""
    folder, words, names = job
    left, find = [], hs_private.Masker(words).found
    for rel in names:
        with open(os.path.join(folder, rel), "rb") as h:
            text = rel + "\n" + h.read().decode("utf-8", "replace")
        known = MADE_UP_IDS | OPENHOD_IDS if rel.replace("\\", "/").startswith((GAME_DIR + "/", "publish/publish_snapshot.py")) else MADE_UP_IDS
        if any(x not in known for x in find(text)):
            left.append(rel)
    return left


def private_left(folder, words):
    """Files (or paths) under folder that hold a private word or a Steam account or lobby id that isn't made up, in any
    form tools/hodsense/hs_private.py knows."""
    names = []
    for base, dirs, files in os.walk(folder):
        if ".git" in dirs and base == folder:
            dirs.remove(".git")
        for f in files:
            names.append(os.path.relpath(os.path.join(base, f), folder))
    if len(names) < 200:
        return _private((folder, words, names))
    jobs = min(JOBS, os.cpu_count() or 1)
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:   # (a minute and a half one after the other)
        return [n for part in pool.map(_private, [(folder, words, names[i::jobs * 4]) for i in range(jobs * 4)]) for n in part]


# ---------------------------------------------------------------- the game's code and data
# Our own code that calls the game's functions by their registers looks translated too. More lines in a row than this only in the
# files named here, which were looked at.
IN_A_ROW = 11
ASM_IN_A_ROW = 12
OURS_IN_A_ROW = {SDK_DIR + "/tests/unit/kernel/call_test.cpp": 15}   # (ReXGlue's own test, made-up functions)
KNOWN_BYTES = os.path.join(ROOT, "publish", "game_bytes_known.txt")


def game_copies_of_openhod():
    """The snapshot's own scripts/game_copies.py."""
    sys.path.insert(0, os.path.join(PUB, *GAME_DIR.split("/"), "scripts"))
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # (a __pycache__ would be published)
    import game_copies
    sys.dont_write_bytecode = keep
    sys.path.pop(0)
    return game_copies


def lock_tools(generated):
    """The tools' own files with words or steps of the game's code (scripts/game_copies_locked.txt) are locked like OpenHoD's."""
    from pathlib import Path
    taken = game_copies_of_openhod().strip(Path(PUB), Path(generated))
    print("locked with the game:", ", ".join(taken))


def opened(generated):
    """What a builder with the game gets: {path: bytes} of the files that name or lock the game's lines, filled in a copy of them. Stops when
    one doesn't come out as it was made (something changed it after it was locked)."""
    from pathlib import Path
    game_copies, out = game_copies_of_openhod(), {}
    for part in ("", GAME_DIR):
        top = Path(PUB, *part.split("/"))
        names = [p.relative_to(top) for p in game_copies.stripped_files(top)]
        with tempfile.TemporaryDirectory() as d:
            for n in [*names, Path(game_copies.LOCKED)]:
                os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True)
                shutil.copyfile(top / n, os.path.join(d, n))
            with open(os.path.join(d, game_copies.LOCKED), encoding="utf-8") as f:   # (all of them are among the names)
                lost = [x.split()[0] for x in f if x.strip() and not x.startswith("#") and Path(x.split()[0]) not in names]
            if lost:
                raise SystemExit("listed as locked, but open in the snapshot: " + ", ".join(lost))
            _, missing = game_copies.fill(Path(d), Path(generated))
            if missing:
                raise SystemExit("the translated game given lacks DLC, so these files can't be checked:\n  " + "\n  ".join(missing))
            out.update({(part + "/" if part else "") + n.as_posix(): Path(d, n).read_bytes() for n in names})
    return out


def code_left():
    """Files of OpenHoD's source with translated code left in them: [text]."""
    game = os.path.join(PUB, *GAME_DIR.split("/"))
    game_copies = game_copies_of_openhod()
    from pathlib import Path
    return ["%s: %d lines in a row" % (n, k) for n, k, _ in game_copies.left(Path(game), IN_A_ROW) if k > OURS_IN_A_ROW.get(n, 0)]


# The same in every other text, whatever it is: a patch, a document, a table in a script or in JSON. What stands before a line (a diff's
# + and -, a quote, a list's dash, a line number, an address, quotation marks) doesn't hide it.
_BEFORE = re.compile(r"^[\s+\-<>|*#/\"'`(\[]*(?:\.\w+:)?(?:(?:0x)?[0-9A-Fa-f]{5,8}[:,]?\s+|\d+[:.|]?\s+)?(?:[0-9A-Fa-f]{8}\s+|(?:[0-9A-Fa-f]{2} ){4}\s*)?[\"'`/\s]*")
_CODEGEN = re.compile(r"ctx\.(?:r|f|v|cr)\d+\.\w+(?:<\w+>)?\s*(?:=[^=]|\()|ctx\.(?:lr|ctr)\S* = |REX_(?:STACK_)?(?:LOAD|STORE)_[UV]\d+\(|goto loc_[0-9A-Fa-f]{4,8}|"
                      r"loc_[0-9A-Fa-f]{4,8}:|sub_[0-9A-Fa-f]{8}\(ctx, base\);|__(?:save|rest)(?:gpr|fpr|vmx)lr_\d+\(ctx")
_ASM = re.compile(r"(?:b(?:l|c|dnz|dz|lr|ctr|ctrl)?|b(?:eq|ne|lt|le|gt|ge|so|ns)(?:lr|ctr)?|l(?:i|is|wz|wzu|wzx|hz|ha|bz|bzx|fs|fd|fsx|vx|vx128|d|mw)|st(?:w|wu|h|b|wx|fs|fd|vx|vx128|d|bx|du)|"
                  r"add(?:i|is|ic|ze)?|subf?(?:ic)?|mul(?:li|lw|hw|hwu)|div(?:w|wu)|and(?:i|c)?|x?ori?s?|nor|neg|srw|slw|sraw|srawi|rlwinm|rlwimi|clrlwi|extsh|extsb|extsw|"
                  r"cmp(?:l)?(?:w|d)i?|m(?:r|flr|tlr|tctr|fctr|fcr|tcrf)|f(?:add|sub|mul|div|madd|nmsub|msub|cmpu|mr|neg|abs|rsp|ctiwz|ctidz|cfid|sel)s?|v\w+128|nop)\.?[+-]?"
                  r"(?:[ \t]+(?:cr\d|[rfv]\d+|-?(?:0x)?[0-9a-fA-F]+(?:\([rR]\w+\))?|loc_\w+|sub_\w+|lbl_\w+)(?:[ \t]*,.*)?)?[\"',;\\)\]\s]*$")
_SHORT = re.compile(r"^[a-z.+-]+$")


def game_lines(text):
    """(most lines in a row that look translated, most that look like the PowerPC's own code) of any text."""
    best, now = [0, 0], [0, 0]
    for line in text.split("\n"):
        s = _BEFORE.sub("", line.rstrip("\r"), count=1)
        if not s.strip():
            continue
        hit = (bool(_CODEGEN.match(s) or re.match(r"if \(!?ctx\.cr", s)), bool(_ASM.match(s)) and not _SHORT.match(s.strip()) or s.strip() in ("blr", "bctrl", "bctr", "nop"))
        for i in (0, 1):
            if hit[i]:
                now[i] += 1
                best[i] = max(best[i], now[i])
            elif not hit[1 - i]:   # (codegen writes the PowerPC's line above each of its own)
                now[i] = 0
    return tuple(best)


def _game_code(job):
    folder, names = job
    out = []
    for n in names:
        with open(os.path.join(folder, *n.split("/")), "rb") as f:
            data = f.read()
        if b"\0" in data[:8192]:
            continue
        code, asm = game_lines(data.decode("utf-8", "replace"))
        if code > max(IN_A_ROW, OURS_IN_A_ROW.get(n.removeprefix(GAME_DIR + "/"), 0)) or asm > ASM_IN_A_ROW:
            out.append("%s: %d translated lines in a row, %d of the PowerPC's code" % (n, code, asm))
    return out


def game_code_anywhere(files):
    """Files of the whole snapshot, of any kind, with a stretch of the game's code: [text]."""
    names = [n for n in files if not n.startswith(SDK_DIR + "/thirdparty/")]
    jobs = min(JOBS, os.cpu_count() or 1)
    with concurrent.futures.ProcessPoolExecutor(jobs) as pool:
        return [x for part in pool.map(_game_code, [(PUB, names[i::jobs * 4]) for i in range(jobs * 4)]) for x in part]


# Single lines count, too: a comment or a script that quotes statements of codegen's output. A few in a file say nothing (a return
# address, a register moved); the most one of our files has is 14.
QUOTES = 14
_QUOTE = re.compile(r"(?:ctx\.|--ctx|REX_|ea = |temp\.|if \(!?ctx)[^;]*;")
_ANYBODYS = re.compile(r"ctx\.r\d+\.[us]64 = (?:ctx\.r\d+\.u64|-?\d+);|ctx\.fpscr\..*")


def quotes_left(files, generated):
    """Files with more than QUOTES statements that are a line of the translated game, wherever they stand: [text]."""
    game = set()
    for p in glob.glob(os.path.join(glob.escape(generated), "*", "*_recomp*.cpp")):
        with open(p, encoding="utf-8", errors="replace") as f:
            game.update(x for x in map(str.strip, f) if len(x) >= 14 and "ctx." in x)
    out = []
    for name, data in files.items():
        if b"ctx" not in data or b"\0" in data[:8192] or name.startswith(SDK_DIR + "/"):
            continue
        text = re.sub(r"\\t|\\(?=[().+*\[\]])", "", data.decode("utf-8", "replace"))   # (as a pattern in a script writes them)
        n = sum(x in game and not _ANYBODYS.fullmatch(x) for x in map(str.strip, _QUOTE.findall(text)))
        if n > QUOTES:
            out.append("%s: %d statements of the game" % (name, n))
    return out


# The words of the program, one by one: an address with what stands there (a list for a test, a check that it is the right game), and words
# of its machine code. The bytes' own check (game_bytes_left) needs 80 in a row, these stand between other text.
WORDS_AT, WORDS_OF_CODE = 2, 11
_WORD = re.compile(r"(?<![0-9A-Za-z_])(?:0[xX])?([0-9A-Fa-f]{8})[uU]?[lL]{0,2}(?![0-9A-Za-z_])")
_OPCODES = (*range(0x28, 0x3C), 0x48, 0x4B, 0x4C, 0x4E, *range(0x54, 0x82), *range(0x84, 0xC0))   # (without those that are numbers like 1.0, too)


def words_left(files, image, at=0x82000000):
    """Files with words of the game's program, in any order: [text]. image: the program unpacked."""
    import struct
    with open(image, "rb") as f:
        data = f.read()
    code = set(struct.unpack(">%dI" % (len(data) // 4), data[:len(data) // 4 * 4]))
    out = []
    for name, text in files.items():
        if b"\0" in text[:8192] or name.startswith(SDK_DIR + "/"):
            continue
        n = [int(m, 16) for m in _WORD.findall(text.decode("utf-8", "replace"))]
        pairs = sum(at <= a < at + len(data) - 4 and a % 4 == 0 and struct.unpack_from(">I", data, a - at)[0] == w for a, w in zip(n, n[1:]))
        words = len({w for w in n if w >> 24 in _OPCODES and w not in (0x7FFFFFFF, 0x7FFFFFFE, 0x80000000, 0x80000001) and w in code})
        if pairs > WORDS_AT or words > WORDS_OF_CODE:
            out.append("%s: %d addresses with the word that stands there, %d words of machine code" % (name, pairs, words))
    return out


def known_bytes(path=KNOWN_BYTES):
    """{file: the longest stretch that was looked at} of game_bytes_known.txt (lines "BYTES FILE   why")."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"(\d+) (.+?)(?:   .*)?$", line.rstrip())
            if m and not line.startswith("#"):
                out[m[2]] = int(m[1])
    return out


def snapshot_files():
    """{path: bytes} of the snapshot."""
    names = []
    for base, dirs, files in os.walk(PUB):
        if ".git" in dirs and base == PUB:
            dirs.remove(".git")
        names += [os.path.relpath(os.path.join(base, f), PUB).replace("\\", "/") for f in files]

    def read(name):
        with open(os.path.join(PUB, name), "rb") as h:
            return h.read()
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        return dict(zip(names, pool.map(read, names)))


def game_bytes_left(files, assets, image, least=0):
    """Files that hold bytes of the game, but for the known ones: [text]. image: the program with title update 2, unpacked."""
    sys.path.append(os.path.join(ROOT, "publish"))
    import gamescan   # (needs NumPy)

    def game():
        with open(image, "rb") as f:
            yield "title update 2", f.read()
        yield from gamescan.game_files(assets, os.path.join(MAIN, "tools", "bin", "hodxex.exe"))
    known = known_bytes()
    return ["%s: %d bytes in a row of %s" % x for x in gamescan.scan(files, game(), known) if x[1] > max(least, known.get(x[0], 0))]


# Never public, whatever it is for: private keys, tokens in the forms their makers give them.
SECRET = re.compile(rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_\w{30,}|\bsk-[A-Za-z0-9_-]{30,}|"
                    rb"\bAKIA[0-9A-Z]{16}\b|\bxox[abpr]-[A-Za-z0-9-]{20,}|(?i:cloudflare|cf)_api_(?i:token|key)\s*[=:]\s*[\"']?[A-Za-z0-9_-]{30,}|"
                    rb"\baccount_id\s*[=:]\s*[\"']?[0-9a-f]{32}")
SECRET_NAMES = re.compile(r"(?:^|/)(?:\.env(?:\..*)?|\.dev\.vars|.*\.(?:keystore|jks|pfx|p12|pem|pass)|id_(?:rsa|ed25519)|private_words\.txt|paths\.json)$", re.I)


def secrets_left(files):
    return [n for n, data in files.items() if SECRET_NAMES.search(n) or SECRET.search(data)]


# Remarks like "the user decided" may go out; what the user was doing, or anyone's mail address, may not.
_REMARK = re.compile(rb"(?i)\b(?:the|our) user(?:'s)?\b(?: (?:is |was |while )?away\b(?! from)|[^.\n]{0,40}\b(?:asleep|sleeps|sleeping|awake|at work|on holiday|on vacation|"
                     rb"birthday|(?:real|full|last) name|family|wife|husband|home address|phone number)\b)")
_MAIL = re.compile(rb"(?<![\w.%+-])[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b")
MAILS = {b"noreply@anthropic.com", b"mark.gillard@outlook.com.au", b"bjoern@hoehrmann.de"}   # (the last two: authors named in code we use)


def personal_left(files):
    """Our own files (the SDK and other people's sources name their authors) that tell something about the user, or a mail address: [text]."""
    out = []
    for n, data in files.items():
        if n.startswith((SDK_DIR + "/", "publish/publish_snapshot.py")) or b"\0" in data[:8192]:
            continue
        m = _REMARK.search(data)
        mail = next((x[0] for x in _MAIL.finditer(data) if x[0].lower() not in MAILS and not re.search(rb"(?i)\.(?:png|json|jpe?g|invalid|test|example|local)$", x[0])), None)
        if m or mail:
            out.append("%s:%d: %s" % (n, data.count(b"\n", 0, m.start() if m else data.find(mail)) + 1, "a mail address" if mail else "a remark about the user"))
    return out


# ---------------------------------------------------------------- what a person decides
HAND_WRITTEN = os.path.join(ROOT, "publish", "hand_written.txt")


def hand_written_yes(files, path=HAND_WRITTEN):
    """(whether the user's yes is recorded for these very files, their sum). The record is the file's line "yes DATE SUM", written only after the
    user's own word; it stands for the entries and what is in them: one more file or a changed line, and it doesn't count any more."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    listed = [x.split()[1] for x in lines if x[:1].isdigit()]
    names = sorted({n for n in files for x in listed if n == x or x.endswith("/") and n.startswith(x)})
    total = hashlib.sha256("\n".join(sorted(listed) + [n + " " + hashlib.sha256(files[n].replace(b"\r\n", b"\n")).hexdigest() for n in names]).encode()).hexdigest()[:16]
    return any(re.fullmatch(r"yes \d{4}-\d\d-\d\d " + total, x.strip()) for x in lines), total


def hand_written(files, path=HAND_WRITTEN):
    """The files and folders/ of hand_written.txt: {file: lines, 0 for a copy of another}. One that isn't there any more must leave the list."""
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"(\d+) (\S+)\s*(copy of)?", line)
            if m:
                out[m[2]] = 0 if m[3] else int(m[1])
    gone = [n for n in out if n not in files and not (n.endswith("/") and any(x.startswith(n) for x in files))]
    if gone:
        raise SystemExit("publish/hand_written.txt names files that aren't in the snapshot:\n  " + "\n  ".join(gone))
    return out


# ---------------------------------------------------------------- the game's levels in ours
def level_copies(files, library):
    """Level files that hold a piece of one of the game's stages as a copy, not by its name (tools/hodlib/gamepieces.py): [text].
    library: the editor's library folder, made from the game."""
    from hodlib import gamepieces
    if not glob.glob(os.path.join(library, "stage00_*", "cells.bin")):
        raise SystemExit("no stages of the game in %s: no level can be compared with them" % library)
    out = []
    for name, data in files.items():
        if data[:64].lstrip(b"\xef\xbb\xbf \t\r\n")[:1] != b"{" or b'"tilesets"' not in data or b'"hit"' not in data:
            continue
        try:
            level = json.loads(data.decode("utf-8-sig"))
        except ValueError:
            continue
        level = level.get("project", level) if isinstance(level, dict) else level   # (a share pack's level.json)
        if not isinstance(level, dict) or not {"tilesets", "width", "height"} <= set(level):
            continue
        if not all(isinstance(level.get(k), str) and level[k] for k in ("fg", "bg")):   # (a layer made of named pieces isn't in the file)
            level = dict(level, **{k: base64.b64encode(bytes(4 * level["width"] * level["height"])).decode()
                                   for k in ("fg", "bg") if not (isinstance(level.get(k), str) and level[k])})
        try:
            found = gamepieces.find(level, library)
        except gamepieces.PieceError as e:   # (a stage of a DLC that the library doesn't have)
            out.append("%s: can't be compared (%s)" % (name, e))
            continue
        if found:
            out.append("%s: %d pieces of %s" % (name, len(found), ", ".join(sorted({p["stage"] for p in found}))))
    return out


# ---------------------------------------------------------------- inside of zip files, and the libraries' sources
def insides(files):
    """{"FILE!/ENTRY": bytes} of every zip among the files, whatever its name (.hodmod, .hodmusic, .hodenemy ...), also of a zip in a zip."""
    import zipfile

    def zipped(data):   # (also with something in front, as a program that unpacks itself has)
        return b"PK\5\6" in data[-66000:] and zipfile.is_zipfile(io.BytesIO(data))
    out, todo = {}, [(n, d) for n, d in files.items() if zipped(d)]
    while todo:
        name, data = todo.pop()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for i in z.infolist():
                if not i.is_dir():
                    key = "%s!/%s" % (name, i.filename)
                    out[key] = z.read(i)
                    if zipped(out[key]):
                        todo.append((key, out[key]))
    return out


# Archives of another kind can't be looked into here: none may be in the snapshot.
CLOSED = (b"\x1f\x8b\x08", b"BZh", b"\xfd7zXZ", b"7z\xbc\xaf\x27\x1c", b"Rar!", b"\x28\xb5\x2f\xfd", b"MSCF", b"LIVE", b"PIRS", b"CON ")


def closed_left(files):
    """(but for a made-up container of the original SDK's own tests)"""
    return [n for n, d in files.items() if d.startswith(CLOSED) and n != SDK_DIR + "/tests/fixtures/filesystem/stfs_con.bin"]


def library_files(modules, sources):
    """{path: bytes} of the libraries' sources that the zip gets."""
    out = {}
    for path, (_, commit) in sorted(modules.items()):
        with tar_of(sources[path], commit) as tar:
            for m in tar.getmembers():
                if m.isfile():
                    out[path + "/" + m.name] = tar.extractfile(m).read()
    return out


# The libraries are other people's public sources at the very commits they were published with. Tables that everybody uses (checksums, the
# Windows Media codecs, colour curves, an empty picture) are in the game as well; the longest, a checksum's, has 1,099 bytes.
LIBRARY_BYTES = 2048


def private_inside(files, names, words, ours=True):
    """The questions about private things for files that lie in no folder: [text]."""
    out = ["%s: a key or secret" % n for n in secrets_left(files)] if ours else \
          ["%s: our own key file" % n for n in files if n.endswith(("private_words.txt", "paths.json", ".dev.vars"))]
    low = [n.lower().encode() for n in names]
    find = hs_private.Masker(words).found
    private = {w.lower() for w in words}
    for n, d in files.items():
        if any(x in n.lower().encode() or x in d.lower() for x in low):
            out.append("%s: the user name" % n)
        if usernames.held(d):
            out.append("%s: an account user name" % n)
        hits = [x for x in find(n + "\n" + d.decode("utf-8", "replace")) if x not in MADE_UP_IDS]
        if any(ours or x.lower() in private and not re.fullmatch("[0-9a-fxA-FX]+", x) for x in hits):   # (a library's tests are full of numbers)
            out.append("%s: a private name or id" % n)
    return out + (personal_left(files) if ours else [])


def look_inside(files, assets, image, names, words, ours):
    """The same questions for files that lie in no folder (insides, library_files): [text]. ours: also what only our own files must not hold."""
    out = private_inside(files, names, words, ours)
    for n, d in files.items():
        if ours and b"\0" not in d[:8192]:
            code, asm = game_lines(d.decode("utf-8", "replace"))
            if code > IN_A_ROW or asm > ASM_IN_A_ROW:
                out.append("%s: the game's code" % n)
    return out + game_bytes_left(files, assets, image, 0 if ours else LIBRARY_BYTES)


# ---------------------------------------------------------------- everything in one file
def archive(modules, sources, out):
    """OpenHoD-source zip: the snapshot with the submodules' files in their places, so that the source of the GPL and LGPL parts lies
    beside the programs even when a library's own repository is gone. sources: {submodule's path: our checkout of it}."""
    import zipfile
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        def put(prefix, tar):
            files = {m.name: m for m in tar.getmembers() if not m.isdir()}
            for name, m in files.items():
                while m.issym():   # (libmspack has links: a zip on Windows can't)
                    m = files[os.path.normpath(os.path.join(os.path.dirname(m.name), m.linkname)).replace("\\", "/")]
                z.writestr(prefix + name, tar.extractfile(m).read())
        with tar_of(PUB, "HEAD") as tar:
            put("", tar)
        for path, (_, commit) in sorted(modules.items()):
            with tar_of(sources[path], commit) as tar:
                put(path + "/", tar)
    return os.path.getsize(out)


def main_checkout():
    """The checkout this worktree belongs to (work/, recomps/ and the private words are there)."""
    return os.path.dirname(git_out(ROOT, "rev-parse", "--path-format=absolute", "--git-common-dir")).replace("/", os.sep)


MAIN = ROOT
JOBS = 8   # (-j)


def arguments(argv):
    import argparse
    ap = argparse.ArgumentParser(description="see the start of this file", allow_abbrev=False)
    ap.add_argument("--out")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--fork-ref", required=True)
    ap.add_argument("--tree")
    ap.add_argument("--sdk")
    ap.add_argument("--generated")
    ap.add_argument("--assets")
    ap.add_argument("--image", help="default.xex with title update 2, unpacked (default work/re/default_image.bin)")
    ap.add_argument("--tag")
    ap.add_argument("--archive", action="store_true")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("-j", dest="jobs", type=int, default=JOBS, help="processes at a time")
    a = ap.parse_args(argv)
    if a.push and a.out:
        ap.error("a trial (--out) is never pushed")
    if a.push and not a.tag:
        ap.error("--push needs the release's --tag: the programs say where their source is by it")
    if not a.out and not a.tag:
        ap.error("either --out (a trial) or --tag (the release)")   # (work/publish's history goes out: nothing gets into it unasked)
    a.archive = a.archive or bool(a.tag)
    return a


def wrong_versions(tag, tools, openhod):
    """What keeps a tag from standing for these commits: tools = the text of tools/hodlib/version.py, openhod = OpenHoD's version.txt."""
    m = re.search(r'(?m)^VERSION = "([^"]+)"', tools)
    out = [] if m and tag == "v" + m[1] else ["the HoD Tools are %s" % (m[1] if m else "without a version")]
    return out + ([] if re.fullmatch(r"\d+\.\d+\.\d+", openhod.strip()) else ["OpenHoD is %s, no release's version" % (openhod.strip() or "without a version")])


def main():
    global PUB, MAIN, JOBS
    a = arguments(sys.argv[1:])
    MAIN, JOBS = main_checkout(), max(1, a.jobs)
    PUB = os.path.abspath(a.out) if a.out else os.path.join(MAIN, "work", "publish")
    beside = os.path.join(MAIN, "recomps", "hodfork")
    tree = os.path.abspath(a.tree or os.path.join(beside, "HarmonyRecomp-sdk"))
    sdk = os.path.abspath(a.sdk or os.path.join(beside, "rexglue-sdk"))
    generated, assets = os.path.abspath(a.generated or os.path.join(tree, "generated")), os.path.abspath(a.assets or os.path.join(tree, "assets"))
    image = os.path.abspath(a.image or os.path.join(MAIN, "work", "re", "default_image.bin"))
    for p in (os.path.join(generated, "default"), os.path.join(assets, "default.xex"), image):
        if not os.path.exists(p):   # (without the game nothing can be compared with it: no snapshot)
            raise SystemExit("not found: " + p)
    names = user_names()
    head, fork_head = git_out(ROOT, "rev-parse", "--short", a.ref + "^{commit}"), git_out(tree, "rev-parse", "--short", a.fork_ref + "^{commit}")
    if a.tag:
        wrong = wrong_versions(a.tag, git_out(ROOT, "show", a.ref + ":tools/hodlib/version.py"), git_out(tree, "show", a.fork_ref + ":version.txt", missing=""))
        if wrong:
            raise SystemExit("%s can't be the tag: %s" % (a.tag, "; ".join(wrong)))
    prepare_repo(trial=bool(a.out))
    export_head(a.ref)
    modules, sdk_commit = export_openhod(tree, a.fork_ref, sdk, generated)
    left = code_left()
    if left:
        raise SystemExit("the game's code is in these files, not committed:\n  " + "\n  ".join(left))
    changed, left = set(), set()
    snapshot_files()   # (all at once: the first look at a new file is the slow one)
    for name in names:
        c, l = scrub(name)
        changed.update(c)
        left.update(l)
    left.update(names_in_paths(names))
    private = private_left(PUB, private_words())
    if private:
        raise SystemExit("private account names or ids are in these files, not committed:\n  " + "\n  ".join(sorted(private)))
    named = [os.path.relpath(p, PUB) for p in usernames.scan([PUB])]
    if named:   # (the people we thank: only the names they go by, tools/usernames.py)
        raise SystemExit("an account user name is in these files, not committed:\n  " + "\n  ".join(sorted(named)))
    print("user folder replaced in %d files" % len(changed))
    if left:
        raise SystemExit("the user name is still in these files, not committed:\n  " + "\n  ".join(sorted(left)))
    files = snapshot_files()   # (the rest looks at what gets committed: nothing changes a file after this but unname)
    unname(files)
    left = game_code_anywhere(files)
    if left:
        raise SystemExit("the game's code is in these files, not committed:\n  " + "\n  ".join(left))
    left = words_left(files, image)
    if left:
        raise SystemExit("words of the game's program are in these files, not committed (scripts/game_copies_locked.txt):\n  " + "\n  ".join(left))
    left = private_inside(opened(generated), names, private_words())
    if left:
        raise SystemExit("inside the files locked with the game, not committed:\n  " + "\n  ".join(left))
    left = quotes_left(files, generated)
    if left:
        raise SystemExit("the game's lines are quoted in these files, not committed:\n  " + "\n  ".join(left))
    left = secrets_left(files)
    if left:
        raise SystemExit("keys or secrets are in these files, not committed:\n  " + "\n  ".join(sorted(left)))
    left = personal_left(files) + ["%s: an archive that can't be looked into" % n for n in closed_left({**files, **insides(files)})]
    if left:
        raise SystemExit("not committed:\n  " + "\n  ".join(left))
    left = level_copies({**files, **insides(files)}, os.path.join(MAIN, "library"))
    if left:
        raise SystemExit("copies of the game's levels, not committed (tools/hodlib/gamepieces.py link names them instead):\n  " + "\n  ".join(left))
    by_hand = hand_written(files)
    yes, total = hand_written_yes(files)
    if by_hand and not yes:
        said = "%d entries, %d lines, that follow the game's code or data closely (publish/hand_written.txt)" % (len(by_hand), sum(by_hand.values()))
        if a.tag:
            raise SystemExit("not committed: %s: only when the user has said yes; then its line is: yes YYYY-MM-DD %s" % (said, total))
        print("a release would stop here:", said)
    sources = {p: os.path.join(sdk, *p[len(SDK_DIR) + 1:].split("/")) if p.startswith(SDK_DIR) else os.path.join(MAIN, *p.split("/"))
               for p in modules}
    left = look_inside(insides(files), assets, image, names, private_words(), True)
    if a.archive:
        left += look_inside(library_files(modules, sources), assets, image, names, private_words(), False)
    if left:
        raise SystemExit("in a zip or a library's source, not committed:\n  " + "\n  ".join(left))
    left = game_bytes_left(files, assets, image)
    if left:
        raise SystemExit("bytes of the game are in these files, not committed (looked at and harmless: publish/game_bytes_known.txt):\n  "
                         + "\n  ".join(left))
    run(["git", "add", "-A", "-f"], PUB)   # (-f: the tools' .gitignore leaves out recomps/, where the exported source lies)
    for path, (_, commit) in modules.items():
        run(["git", "update-index", "--add", "--cacheinfo", "160000,%s,%s" % (commit, path)], PUB)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=PUB).returncode == 0:
        print("nothing changed since the last snapshot")
    else:
        run(["git", "commit", "-q", "-m", "%s: source of the HoD Tools and OpenHoD (local %s, %s, SDK %s)" % (
            a.tag or "Snapshot", head, fork_head, sdk_commit[:8])], PUB)
        print("committed:", git_out(PUB, "log", "--oneline", "-1"))
    if a.tag:
        set_tag(a.tag)
    print("%d files, %.1f MB" % (len(files), sum(map(len, files.values())) / 1e6))
    if a.archive:
        out = PUB.rstrip("\\/") + "-OpenHoD-source-%s.zip" % (a.tag or "trial")
        print("%s: %.1f MB" % (out, archive(modules, sources, out) / 1e6))
    if a.push:
        run(["git", "push", "-u", "origin", "main", a.tag], PUB)


if __name__ == "__main__":
    main()
