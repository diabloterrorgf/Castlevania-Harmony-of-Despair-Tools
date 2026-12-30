"""Copy the HoD proxy's behaviour engine sources into an OpenHoD checkout (fork phase F5), identical but for line endings.

The fork builds the proxy's own engine and features (tools/hodproxy: behaviour/, features.h and the headers it
includes; tools/enemyai's hodai headers) into the game, through its own host (src/hod/behaviour/bh_host.cpp) and a
source-hook backend of hub.h (-DHOD_FORK_HOST=1). So there is one engine: a change lands in tools/hodproxy and this
script carries it over. The files come from HoD Tools' git HEAD (never the working tree: another session's
uncommitted edit never reaches the fork) into <fork>/src/hod/behaviour/proxy/{hodproxy,enemyai}/..., with
MANIFEST.txt (the source commit and each file's sha256, of HEAD's bytes). A worktree may check these files out with
CRLF (core.autocrlf) while HEAD has LF: line endings don't count as a difference, and a copy keeps its own.

  py -3 -I tools/recompfork/sync_behaviour.py FORK_CHECKOUT            copy and write the manifest
  py -3 -I tools/recompfork/sync_behaviour.py FORK_CHECKOUT --check    exit 1 when the fork's copy differs from HEAD
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEST = Path("src") / "hod" / "behaviour" / "proxy"

# tools/hodproxy headers that features.h and the engine include (clang -MM over the fork host's includes, 2026-12-13);
# hub.h is the shared one with the fork backend (HOD_FORK_HOST)
HODPROXY_HEADERS = [
    "bcx.h", "bcxclasses.h", "bcxkeep.h",   # (base clones' own AI, sprites, gravity, sounds: plan 9g)
    "bossbyte.h", "bossrules.h", "cardicon.h", "chapters.h", "charhost.h", "charhost_borrow.h", "charhost_cast.h",
    "charhost_groups.h", "charhost_mech.h", "charhost_templates.h", "charhost_tmpl.h", "collshapes.h", "colview.h", "copyopts.h", "ctxlayout.h", "dlcreuse.h",
    "enemypaths.h", "enemystone.h", "enemysync.h", "features.h", "gamecore.h", "gcfacts.h", "hiddenwarp.h", "hub.h", "hubcore.h",
    "hubmasks.h", "lastrects.h", "musicstate.h", "ovl_font.h", "ovl_font_outlined.h", "ovl_list.h", "ovl_raster.h", "padmap.h",
    "roster.h", "roster_core.h", "sehmem.h", "selectgrow.h", "srwwait.h", "widemap.h",
]
# whole folders under tools/hodproxy (every tracked file)
HODPROXY_DIRS = ["behaviour/lua", "behaviour/wasm3", "behaviour/wamr/src"]
HODPROXY_FILES = [
    "behaviour/vendor/flags.txt",
    "behaviour/wamr/hod_wamr_platform.c", "behaviour/wamr/hod_wamr_platform_posix.c",
    "behaviour/wamr/hod_wamr_glue.c", "behaviour/wamr/hod_m3_glue.c",
]
ENEMYAI_HEADERS = ["hodai_dlc.h", "hodai_dlc_bases.inc", "hodai_exe.h", "hodai_game.h", "hodai_sound.h", "hodai_vm.h"]


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True).stdout


def sources() -> list[str]:
    """The repo paths to copy (tools/...), sorted."""
    out = [f"tools/hodproxy/{h}" for h in HODPROXY_HEADERS]
    out += [f"tools/hodproxy/{f}" for f in HODPROXY_FILES]
    out += [f"tools/enemyai/{h}" for h in ENEMYAI_HEADERS]
    tracked = git("ls-tree", "-r", "--name-only", "HEAD", "tools/hodproxy/behaviour").decode().splitlines()
    out += [p for p in tracked if p.endswith(".h") and p.count("/") == 3]   # (behaviour/*.h: the engine)
    for d in HODPROXY_DIRS:
        out += git("ls-tree", "-r", "--name-only", "HEAD", f"tools/hodproxy/{d}").decode().splitlines()
    return sorted(set(out))


def target(fork: Path, repo_path: str) -> Path:
    return fork / DEST / repo_path[len("tools/"):]


def lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def same(old: bytes, data: bytes) -> bool:
    """Equal but for line endings (binary files, with a NUL, byte for byte)."""
    if b"\0" in data:
        return old == data
    return lf(old) == lf(data)


def keeping_endings(old: bytes | None, data: bytes) -> bytes:
    """data in the line endings of the file it replaces (as it is when there is none, or it is binary)."""
    if old is None or b"\0" in data or b"\n" not in old:
        return data
    return lf(data).replace(b"\n", b"\r\n") if b"\r\n" in old else lf(data)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("fork", type=Path)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    fork = a.fork.resolve()
    if not (fork / "src" / "hod" / "host.cpp").exists():
        print(f"sync_behaviour: {fork} is not an OpenHoD checkout (no src/hod/host.cpp)", file=sys.stderr)
        return 2
    head = git("rev-parse", "HEAD").decode().strip()
    files = sources()
    lines, bad = [], []
    for p in files:
        data = git("show", f"HEAD:{p}")
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {p[len('tools/'):]}")
        t = target(fork, p)
        old = t.read_bytes() if t.exists() else None
        if old is not None and same(old, data):
            continue
        if a.check:
            bad.append(p)
            continue
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_bytes(keeping_endings(old, data))
    if a.check:
        if bad:
            print(f"sync_behaviour: {len(bad)} of {len(files)} files differ from HoD Tools HEAD {head[:10]}, e.g. "
                  + ", ".join(bad[:5]), file=sys.stderr)
            return 1
        print(f"sync_behaviour: all {len(files)} files match HoD Tools HEAD {head[:10]}")
        return 0
    # files the manifest listed before and no longer does: gone from the fork too
    man = fork / DEST / "MANIFEST.txt"
    if man.exists():
        now = {target(fork, p) for p in files}
        for ln in man.read_text(encoding="utf-8").splitlines()[1:]:
            old = fork / DEST / ln.split("  ", 1)[-1]
            if old not in now and old.is_file():
                old.unlink()
    text = (f"HoD Tools {head}\n" + "\n".join(lines) + "\n").encode("utf-8")
    man.write_bytes(keeping_endings(man.read_bytes() if man.exists() else None, text))
    print(f"sync_behaviour: {len(files)} files from HoD Tools HEAD {head[:10]} into {fork / DEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
