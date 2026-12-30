#!/usr/bin/env python3
"""Build HarmonyRecomp from scratch.

Runs every step in order and skips the ones that are already done:

  1. Extract the XBLA package in game/ into assets/   (needs assets/default.xex),
     any DLC packages in dlc/ into assets/dlc/, and a title update in dlc/
     (if present) over assets/
  2. Clone the ReXGlue SDK at the pinned commit      (../rexglue-sdk, next to the project), or check that
     the checkout there is at that commit (sdk-pin.txt)
  3. Build and install the SDK, including the rexglue codegen tool
  4. Run codegen: PowerPC -> C++ for default.xex, the six player DLLs and the
     modules of your DLC
  5. Build the game executable

Usage:
  python scripts/build.py                 # release build
  python scripts/build.py --debug         # debug build
  python scripts/build.py --relwithdebinfo  # optimised with debug info: the SDK's perf counters (perf.counters_csv) work
  python scripts/build.py --codegen-only  # stop after step 4
  python scripts/build.py --force-codegen # rerun codegen even if output exists

Used by the HoD Tools launcher:
  --game FILE        game package to use instead of the file in game/
  --dlc-dir DIR      DLC packages (and title update) to use instead of dlc/
  --sdk-dir DIR      prebuilt SDK (install folder from a release) instead of
                     cloning and building ../rexglue-sdk; its hodfork-sdk-commit.txt,
                     when present, must name the pinned commit
  --sdk-only         clone, build and install the SDK, then stop
  --install-to DIR   after building, put the playable game into DIR
  --jobs N           parallel compile jobs (default: all CPU cores)

Other platforms (HoD Tools: tools/recompfork/build_fork.py --target):
  --target ID        windows-x64, linux-x64, linux-arm64, macos-arm64, android-arm64 or ios-arm64 (default: this PC)
  --host-sdk-dir DIR SDK install for THIS PC, whose rexglue tool runs the codegen; needed when --target is not this PC,
                     and with a --sdk-dir in RelWithDebInfo or Debug (the SDK installs the tool in Release only)
                     (--sdk-dir is then the target's own SDK)

Requirements (Windows): scoop install llvm cmake ninja git python
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The SDK must live OUTSIDE the project folder: before codegen, rexglue scans
# the whole project (everything except generated/) for legacy identifiers and
# asks to rewrite them. With the SDK inside, it finds hits in the SDK's own
# sources and tests and waits for a [y/N] answer, which must not be "yes".
SDK_DIR = ROOT.parent / "rexglue-sdk"
SDK_PIN_FILE = ROOT / "sdk-pin.txt"
# url=hodfork:<name> in sdk-pin.txt: our SDK fork (upstream ReXGlue plus the game's SDK changes). It has
# no repository of its own to clone from: its files must already be in ../rexglue-sdk.
PRIVATE_URL_PREFIX = "hodfork:"
# Written into a prebuilt SDK install by tools/recompfork/build-sdk.cmd: the SDK commit it was built from.
PREBUILT_STAMP = "hodfork-sdk-commit.txt"
# The program and its settings file (src/names.h; CMakeLists.txt OUTPUT_NAME).
PROGRAM, SETTINGS, OLD_SETTINGS = "OpenHoD", "OpenHoD.toml", "harmonyrecomp.toml"
# The committed manifest: default.xex and the six character modules. build.py
# writes harmonyrecomp_manifest.toml from it (title update, DLC modules and each
# module's function table address); codegen and the CMake build read that one.
MANIFEST_BASE = ROOT / "harmonyrecomp_manifest.base.toml"
MANIFEST = ROOT / "harmonyrecomp_manifest.toml"
# Your own DLC packages (the files from 58410A7A/00000002/) and what they unpack
# to. Like game/ and assets/ these hold game content and are never committed.
# Codegen only reads modules inside the game root, hence assets/dlc/.
DLC_DIR = ROOT / "dlc"
DLC_ASSETS = ROOT / "assets" / "dlc"
# The game installs every DLC package it finds and turns off the ones whose
# code modules have no recompiled library (src/dlc.cpp); no list of built
# packages is written. Builds before that wrote this file next to the exe.
OLD_DLC_LIST_NAME = "dlc_packages.txt"
# DLC packages left out of the build because codegen failed on one of their
# modules (filled in by step_codegen, read by step_dlc).
DLC_SKIPPED = ROOT / "generated" / "dlc_skipped.txt"
# Which title update is applied over assets/ ("none" or size:mtime:name).
TU_STATE = ROOT / "assets" / ".title-update"
CONTENT_TYPE_TITLE_UPDATE = 0x000B0000
# Title update 2 is used when present (HARMONYRECOMP_TITLE_UPDATE=0 ignores it).
TITLE_UPDATE_SUPPORTED = os.environ.get("HARMONYRECOMP_TITLE_UPDATE", "1") != "0"
# Codegen config for the executable with title update 2 (version 2.04).
TU_CONFIG = "harmonyrecomp_config_tu2.toml"
TITLE_ID = 0x58410A7A


def run(args, cwd=None):
    print("+ " + " ".join(str(a) for a in args), flush=True)
    result = subprocess.run([str(a) for a in args], cwd=cwd)
    if result.returncode != 0:
        sys.exit(f"error: command failed with exit code {result.returncode}")


def progress(stage: str) -> None:
    """Machine-readable stage marker for the launcher (one line, flushed)."""
    print(f"##stage {stage}", flush=True)


def git(*args) -> list:
    """git command that works on drives without file ownership (exFAT/FAT32).

    safe.directory given with -c counts as protected configuration and is
    passed on to the git processes spawned for submodules.
    """
    return ["git", "-c", "safe.directory=*", *args]


def platform_id() -> str:
    os_name = platform.system()
    arch = platform.machine().lower()
    os_id = {"Windows": "win", "Linux": "linux", "Darwin": "mac"}.get(os_name)
    if os_id is None:
        sys.exit(f"error: unsupported OS {os_name}")
    if arch in ("x86_64", "amd64"):
        return f"{os_id}-amd64"
    if arch in ("aarch64", "arm64"):
        return f"{os_id}-arm64"
    sys.exit(f"error: unsupported architecture {arch}")


# Build target -> the name in CMakePresets.json and in the SDK's install folders.
TARGET_PRESETS = {
    "windows-x64": "win-amd64", "linux-x64": "linux-amd64", "linux-arm64": "linux-arm64",
    "macos-arm64": "mac-arm64", "android-arm64": "android-arm64", "ios-arm64": "ios-arm64",
}


def target_presets(target: str | None, sdk_dir: Path | None, host_sdk_dir: Path | None, install: bool) -> tuple[str, bool]:
    """(preset prefix, is it another platform than this PC's); stops on a target that can't be built as asked."""
    if target is None:
        return platform_id(), False
    pid = TARGET_PRESETS[target]
    if pid == platform_id():
        return pid, False
    if sdk_dir is None or host_sdk_dir is None:
        sys.exit(f"error: a build for {target} needs --sdk-dir (the SDK built for it) and --host-sdk-dir (this PC's SDK)")
    if install and target in ("android-arm64", "ios-arm64"):
        sys.exit(f"error: --install-to has no {target} form yet (a phone gets a package, not a folder)")
    return pid, True


def check_tools(need_git: bool = True) -> None:
    tools = ["cmake", "ninja", "clang++"] + (["git"] if need_git else [])
    missing = [t for t in tools if shutil.which(t) is None]
    if missing:
        sys.exit(
            "error: missing tool(s): " + ", ".join(missing) +
            "\n  Windows: scoop install llvm cmake ninja git"
        )


def read_pin() -> tuple[str, str]:
    url, commit = "", ""
    for line in SDK_PIN_FILE.read_text().splitlines():
        line = line.strip()
        if line.startswith("url="):
            url = line[4:]
        elif line.startswith("commit="):
            commit = line[7:]
    if not url or not commit:
        sys.exit(f"error: {SDK_PIN_FILE.name} needs url= and commit= lines")
    return url, commit


def step_extract(game: Path | None = None) -> None:
    if (ROOT / "assets" / "default.xex").exists():
        print("[1/5] assets/default.xex present, skipping extraction")
        return
    print("[1/5] Extracting game package")
    progress("extract")
    if game is None:
        packages = [p for p in (ROOT / "game").glob("*") if p.is_file()]
        if len(packages) != 1:
            sys.exit("error: put exactly one XBLA package file (the 'LIVE' file) into game/")
        game = packages[0]
    sys.path.insert(0, str(ROOT / "scripts"))
    import extract_game  # noqa: E402  (scripts/ is not a package)
    try:
        package = extract_game.Package(game)
    except (OSError, RuntimeError) as err:
        sys.exit(f"error: {game} is not a usable game package: {err}")
    if package.title_id != TITLE_ID or package.content_type != extract_game.CONTENT_TYPE_ARCADE:
        sys.exit(f"error: {game.name} is not Castlevania: Harmony of Despair "
                 f"(title {package.title_id:08X}, content type {package.content_type:08X}); "
                 f"use the file from 58410A7A/000D0000/")
    extract_game.extract(game, ROOT / "assets", require_xex=True)


def base_guest_paths() -> set[str]:
    paths = set()
    for line in MANIFEST_BASE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("guest_path"):
            paths.add(line.split('"')[1].lower())
    return paths


def package_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.glob("*")
                  if p.is_file() and not p.name.startswith(".") and p.suffix.lower() != ".txt")


STFS_MAGICS = (b"LIVE", b"PIRS", b"CON ")


def setup_warning(text: str) -> None:
    """Shown by the setup on its last page (and in the log)."""
    print(f"##warning {text}")


def is_stfs_package(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            return f.read(4) in STFS_MAGICS
    except OSError:
        return False


def find_packages(folder: Path, max_depth: int = 5) -> list[Path]:
    """Xbox 360 packages (DLC, title update) anywhere below `folder`.

    Players select all kinds of folders: 00000002 itself, 58410A7A (with
    00000002 and 000B0000 inside), a Content folder of a console dump or a
    folder of their own. Same file name twice: the first one wins.
    """
    if not folder.is_dir():
        return []
    found: dict[str, Path] = {}
    base_depth = len(folder.resolve().parts)
    for root, dirs, files in os.walk(folder):
        depth = len(Path(root).resolve().parts) - base_depth
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")) if depth < max_depth else []
        for name in sorted(files):
            path = Path(root) / name
            if name.startswith(".") or name in found or not is_stfs_package(path):
                continue
            found[name] = path
    return sorted(found.values(), key=lambda p: p.name)


def explain_missing_packages(folder: Path) -> None:
    """No package found: say what the folder holds instead."""
    archives = [p for p in folder.rglob("*")
                if p.is_file() and p.suffix.lower() in (".zip", ".rar", ".7z")][:3]
    if archives:
        print("      the DLC folder holds archives (" + ", ".join(a.name for a in archives) +
              "): unpack them into the folder first")
    extracted = [d for d in folder.rglob("*") if d.is_dir() and (d / "data").is_dir()][:3]
    if extracted:
        print("      the DLC folder holds already unpacked DLC (e.g. " + extracted[0].name +
              ", as Xenia stores installed content). The setup needs the original package "
              "files: the files in 58410A7A\\00000002 (DLC) and 58410A7A\\000B0000 (title "
              "update) from your console or the downloads, not their unpacked contents")
    if not archives and not extracted:
        print(f"      no Xbox 360 DLC or title update packages found in {folder}")
    if archives:
        setup_warning("No DLC was found: the DLC folder holds archives (.zip/.rar/.7z). "
                      "Unpack them into the folder and run the setup again.")
    elif extracted:
        setup_warning("No DLC was found: the DLC folder holds DLC that was already unpacked (as "
                      "Xenia stores it). The setup needs the original package files.")
    else:
        setup_warning("No DLC or title update packages were found in the DLC folder.")


def file_stamp(path: Path) -> str:
    return f"{path.stat().st_size}:{int(path.stat().st_mtime)}:{path.name}"


def step_title_update(update: Path | None, game: Path | None) -> None:
    """Apply a title update over assets/, or remove one that is no longer wanted.

    A title update package (content type 000B0000) holds default.xexp and
    data/player_dll/*.dllp (binary patches, applied by the SDK when it loads
    default.xex and the player DLLs, at codegen time and in the game) plus
    replacement data files. Everything is copied over assets/; the base files
    are restored by extracting the game package again.
    """
    want = file_stamp(update) if update else "none"
    have = TU_STATE.read_text().strip() if TU_STATE.exists() else "none"
    if want == have:
        if update:
            print(f"      title update {update.name} already applied")
        return
    import extract_game  # noqa: E402
    if have != "none":
        print("      removing the old title update: extracting the game package again")
        assets = ROOT / "assets"
        for entry in assets.iterdir():
            if entry.name == "dlc":
                continue
            shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
        step_extract(game)
    if update:
        staging = ROOT / "generated" / "title-update"
        if staging.exists():
            shutil.rmtree(staging)
        package = extract_game.extract(update, staging, require_xex=False)
        if not (staging / "default.xexp").exists():
            shutil.rmtree(staging)
            sys.exit(f"error: {update.name} contains no default.xexp")
        for src in staging.rglob("*"):
            if src.is_file() and src.name != "ArcadeInfo.xml":
                dst = ROOT / "assets" / src.relative_to(staging)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        shutil.rmtree(staging)
        print(f"      applied {package.display_name or update.name}")
    TU_STATE.write_text(want + "\n")


def sdk_stamp() -> str:
    """The SDK commit this project is pinned to (sdk-pin.txt)."""
    return read_pin()[1][:16]


def read_skipped() -> set[str]:
    """DLC packages left out by an earlier codegen run with the same SDK
    (a newer SDK may handle them, so they are retried then)."""
    if not DLC_SKIPPED.exists():
        return set()
    lines = [l.strip() for l in DLC_SKIPPED.read_text().splitlines() if l.strip()]
    if not lines or lines[0] != f"#sdk {sdk_stamp()}":
        return set()
    return set(lines[1:])


def write_skipped(names: set[str]) -> None:
    DLC_SKIPPED.parent.mkdir(parents=True, exist_ok=True)
    DLC_SKIPPED.write_text(f"#sdk {sdk_stamp()}\n" + "".join(n + "\n" for n in sorted(names)))


def dlc_packages(folder: Path) -> list[Path]:
    """The Harmony of Despair DLC packages (marketplace content) below folder."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import extract_game  # noqa: E402  (scripts/ is not a package)

    found = []
    for path in find_packages(folder):
        try:
            package = extract_game.Package(path)
        except (OSError, RuntimeError):
            continue
        if package.title_id == TITLE_ID and package.content_type == extract_game.CONTENT_TYPE_MARKETPLACE:
            found.append(path)
    return found


def step_dlc(dlc_dir: Path | None = None, game: Path | None = None) -> None:
    """Unpack DLC packages from dlc/ and add their modules to codegen.

    The game loads DLC code with XexLoadImage from the mounted package
    ("<device>:\\data\\player\\dllXyz.dll", "<device>:\\dll\\enemy\\..."); the
    runtime matches the path without the device prefix, so a DLC module only
    needs a manifest entry with the path inside its package. The packages
    themselves are installed into the runtime's content folder when the game
    starts (see src/dlc.cpp). A title update in the same folder is applied
    over assets/ (step_title_update).
    """
    dlc_dir = dlc_dir or DLC_DIR
    sys.path.insert(0, str(ROOT / "scripts"))
    import extract_game  # noqa: E402  (scripts/ is not a package)

    skipped = read_skipped()

    updates: list[tuple[int, Path]] = []
    known = base_guest_paths()
    modules: list[tuple[str, str, str]] = []  # (guest path, file path, name)
    included: list[str] = []
    packages = find_packages(dlc_dir)
    if dlc_dir.is_dir():
        print(f"      {len(packages)} package(s) found in {dlc_dir}")
        if not packages:
            explain_missing_packages(dlc_dir)
    for package_path in packages:
        try:
            package = extract_game.Package(package_path)
        except (OSError, RuntimeError) as err:
            print(f"      skipping {package_path.name}: {err}")
            continue
        if package.title_id != TITLE_ID:
            print(f"      skipping {package_path.name}: belongs to title {package.title_id:08X}")
            continue
        if package.content_type == CONTENT_TYPE_TITLE_UPDATE:
            updates.append((package_path.stat().st_size, package_path))
            continue
        if package.content_type == 0x000D0000:
            continue  # the game package itself, selected along with the DLC folder
        if package.content_type != extract_game.CONTENT_TYPE_MARKETPLACE:
            print(f"      skipping {package_path.name}: not a DLC package "
                  f"(content type {package.content_type:08X})")
            continue
        label = package.display_name or package_path.name
        if package_path.name in skipped:
            print(f"      DLC: {label} - LEFT OUT, its code could not be recompiled "
                  f"(see {DLC_SKIPPED.relative_to(ROOT)})")
            continue
        out_dir = DLC_ASSETS / package_path.name
        marker = out_dir / ".extracted"
        stamp = f"{package_path.stat().st_size}:{int(package_path.stat().st_mtime)}"
        if not marker.exists() or marker.read_text().strip() != stamp:
            if out_dir.exists():
                shutil.rmtree(out_dir)
            extract_game.extract(package_path, out_dir, require_xex=False)
            marker.write_text(stamp + "\n")
        count = 0
        for dll in sorted(out_dir.rglob("*")):
            if not dll.is_file() or dll.suffix.lower() != ".dll":
                continue
            guest = dll.relative_to(out_dir).as_posix().lower()
            if guest in known:
                continue
            known.add(guest)
            modules.append((guest, dll.relative_to(ROOT).as_posix(), dll.stem))
            count += 1
        print(f"      DLC: {label} ({count} code modules)")
        included.append(package_path.name)

    # A console dump keeps the title update next to the DLC and the game, in
    # 58410A7A/000B0000/: look there too, so the DLC folder (00000002) can be
    # selected as it is (GitHub issue #17).
    if not updates and included:
        near = [dlc_dir.parent / "000B0000"]
        if game:
            near.append(Path(game).parent.parent / "000B0000")
        for folder in dict.fromkeys(f.resolve() for f in near if f.is_dir()):
            for path in package_files(folder):
                try:
                    package = extract_game.Package(path)
                except (OSError, RuntimeError):
                    continue
                if package.title_id == TITLE_ID and package.content_type == CONTENT_TYPE_TITLE_UPDATE:
                    print(f"      title update found next to the DLC: {path}")
                    updates.append((path.stat().st_size, path))
    # Several title updates: the newest is the biggest one (they are cumulative).
    update = max(updates)[1] if updates else None
    if update and not TITLE_UPDATE_SUPPORTED:
        print(f"      note: ignoring title update {update.name} (HARMONYRECOMP_TITLE_UPDATE=0)")
        update = None
    step_title_update(update, game)
    # The DLC needs the updated executable: its modules use interfaces that
    # version 1.04 calls differently (crash at the title screen without it).
    if included and not update:
        # Built anyway, the game would crash at the title screen; without the
        # DLC it works, so leave it out and say why.
        print("      warning: the DLC needs the title update (the 000B0000 package from your "
              "console). It is not in the DLC folder, so the DLC is left out of this build.")
        setup_warning(f"Your {len(included)} DLC package(s) were found but LEFT OUT: the DLC only "
                      "works with title update 2 (the file from 58410A7A\\000B0000 of your console), "
                      "and it was not found. Put it into the DLC folder (or next to it in 000B0000) "
                      "and run the setup again.")
        included, modules = [], []

    (ROOT / "generated" / OLD_DLC_LIST_NAME).unlink(missing_ok=True)  # an older build's list
    if not included:
        print("      no DLC packages in dlc/")
    text = MANIFEST_BASE.read_text(encoding="utf-8").rstrip() + "\n"
    if update:
        # Version 2.04: its own codegen config. The base characters' configs
        # list 1.04 addresses; their patched modules rely on the pointer scan
        # (SDK change 8) instead.
        text = text.replace('includes = ["harmonyrecomp_config.toml"]',
                            f'includes = ["{TU_CONFIG}"]')
        text = re.sub(r'includes = \["harmonyrecomp_dll[a-z]+\.toml"\]\n', "", text)
    text = ("# Generated by scripts/build.py from harmonyrecomp_manifest.base.toml, the\n"
            "# title update and the DLC packages in dlc/. Do not edit or commit.\n\n") + text
    for guest, file_path, name in modules:
        key = name.lower()
        text += (f"\n[[modules]]\n"
                 f'guest_path = "{guest}"\n'
                 f'file_path = "{file_path}"\n'
                 f'out_directory_path = "generated/{key}"\n')
        if key in MOVABLE:
            text += "movable = true\n"
        # A committed config with functions only reachable through pointers,
        # like the ones for the base characters, is used when present.
        if not update and (ROOT / f"harmonyrecomp_{key}.toml").exists():
            text += f'includes = ["harmonyrecomp_{key}.toml"]\n'
    write_manifest(with_table_bases(text))


# Indirect-call tables (ReXGlue manifest key function_table_base). By default a
# module's table sits right after its image: the main module's (~13 MB) would
# cover 0x83000000-0x835F0000, where the game loads dllAlucard.dll and the other
# characters, and a DLL's table would cover the next module's fixed load address
# (Alucard 0x83000000, Soma 0x83090000, ...). The main module's table goes to
# 0x8C000000; the DLLs' tables are packed one after another from 0x8D000000,
# each (code size + thunk reserve) * 2 bytes rounded up to 64 KB, the size the
# runtime allocates. Everything stays below 0x90000000, the end of the guest
# heap the tables live in (all DLC, ~110 modules, needs about 10 MB).
ENTRY_TABLE_BASE = 0x8C000000
DLL_TABLE_START = 0x8D000000
TABLE_LIMIT = 0x90000000
THUNK_RESERVE = 0x10000  # FunctionDispatcher::kThunkReserveSize


def table_size(code_size: int) -> int:
    return ((code_size + THUNK_RESERVE) * 2 + 0xFFFF) // 0x10000 * 0x10000


# The four big DLC bosses are all built for one image base, 0x8BF00000. Their libraries can run elsewhere too, so
# two of them can be in one stage (the SDK's codegen key `movable`): the second one loaded is moved.
MOVABLE = {"dll_fcdracula", "dll_psbeel", "dll_region", "dll_ryukotsu"}


def code_size_of(out_dir: str) -> int | None:
    """REX_CODE_SIZE of a module's last codegen output, None before the first."""
    pch = ROOT / out_dir / "harmonyrecomp_pch.h"
    if not pch.exists():
        return None
    m = re.search(r"#define REX_CODE_SIZE (0x[0-9A-Fa-f]+|[0-9]+)ull",
                  pch.read_text(encoding="utf-8", errors="replace"))
    return int(m.group(1), 0) if m else None


def manifest_out_dirs(text: str) -> list[str]:
    """out_directory_path of every binary, the entrypoint first."""
    return [line.split('"')[1] for line in text.splitlines()
            if line.strip().startswith("out_directory_path = ")]


def table_bases(text: str) -> dict[str, int]:
    """Function table address of each binary of the manifest text. The DLLs get
    theirs only when every DLL's code size is known (after a codegen run)."""
    dirs = manifest_out_dirs(text)
    if not dirs:
        sys.exit("error: the manifest names no binaries")
    entry, dlls = dirs[0], dirs[1:]
    bases = {entry: ENTRY_TABLE_BASE}
    entry_size = code_size_of(entry)
    if entry_size is not None and ENTRY_TABLE_BASE + table_size(entry_size) > DLL_TABLE_START:
        sys.exit(f"error: the main module's function table ({table_size(entry_size):#x} bytes) "
                 f"does not fit below {DLL_TABLE_START:#x}")
    sizes = [code_size_of(d) for d in dlls]
    if None in sizes:
        return bases
    next_base = DLL_TABLE_START
    for out_dir, size in zip(dlls, sizes):
        bases[out_dir] = next_base
        next_base += table_size(size)
    if next_base > TABLE_LIMIT:
        sys.exit(f"error: the DLL function tables end at {next_base:#x}, past {TABLE_LIMIT:#x}")
    return bases


def with_table_bases(text: str) -> str:
    """The manifest text with function_table_base set after each binary's
    out_directory_path (an old value is replaced, an unknown one left out)."""
    bases = table_bases(text)
    out = []
    for line in text.splitlines():
        if line.strip().startswith("function_table_base"):
            continue
        out.append(line)
        if line.strip().startswith("out_directory_path = "):
            base = bases.get(line.split('"')[1])
            if base is not None:
                out.append(f"function_table_base = {base:#010x}")
    return "\n".join(out) + "\n"


def write_manifest(text: str) -> bool:
    """Writes harmonyrecomp_manifest.toml when its text changed; True if so.
    Codegen keeps its own sdk_version stamp in the file, so that line is not
    compared."""
    def strip(s: str) -> str:
        return re.sub(r'(?m)^sdk_version = .*\n', "", s)
    if MANIFEST.exists() and strip(MANIFEST.read_text(encoding="utf-8")) == strip(text):
        return False
    MANIFEST.write_text(text, encoding="utf-8")
    return True


def resolve_symlink_placeholders(repo: Path) -> int:
    """Replace git symlink placeholders with copies of their targets.

    On file systems without symlink support (exFAT/FAT32, or NTFS without
    Developer Mode) git checks out a symlink as a small text file holding the
    link target, e.g. "../../libmspack/mspack/lzxd.c". The compiler then
    tries to parse that path as source code. libmspack and o1heap in the SDK
    contain such links, so turn every placeholder into a real copy.
    """
    proc = subprocess.run(
        git("ls-files", "-s", "-z", "--recurse-submodules"),
        cwd=repo, capture_output=True,
    )
    if proc.returncode != 0:
        print("warning: could not list SDK files for the symlink check:")
        print("  " + proc.stderr.decode("utf-8", "replace").strip())
        return 0
    out = proc.stdout.decode("utf-8", "replace")
    links = []
    for record in out.split("\0"):
        if record.startswith("120000 "):
            links.append(repo / record.split("\t", 1)[1])

    pending = {link.resolve() for link in links
               if not link.is_symlink() and link.is_file() and link.stat().st_size <= 1024}
    fixed = 0
    # Repeat so links that point at other links resolve too.
    for _ in range(5):
        changed = False
        for link in links:
            if link.resolve() not in pending:
                continue
            target_rel = link.read_text(encoding="utf-8", errors="replace").strip()
            target = (link.parent / target_rel).resolve()
            if target in pending or not target.exists():
                continue  # target not real yet (or missing); try next round
            link.unlink()
            if target.is_dir():
                shutil.copytree(target, link)
            else:
                shutil.copy2(target, link)
            pending.discard(link.resolve())
            fixed += 1
            changed = True
        if not changed:
            break
    if pending:
        print(f"warning: {len(pending)} symlink placeholder(s) could not be resolved:")
        for path in sorted(pending):
            print(f"  {path}")
    return fixed


def git_out(*args) -> str | None:
    """Output of a git command in the SDK folder, None when it fails."""
    result = subprocess.run(git(*args), cwd=SDK_DIR, capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def same_commit(a: str, b: str) -> bool:
    """Equal commit ids, either one possibly abbreviated (at least 7 characters)."""
    a, b = a.strip().lower(), b.strip().lower()
    n = min(len(a), len(b))
    return n >= 7 and a[:n] == b[:n]


def check_sdk_checkout(checkout: bool) -> None:
    """The SDK in ../rexglue-sdk must be the pinned commit: a different SDK builds a game that behaves
    differently (plain upstream v0.14 stretched a maximised window's picture). Stops on a mismatch; with
    --sdk-checkout it checks the pinned commit out instead, when the checkout has no uncommitted changes."""
    url, commit = read_pin()
    # Without its own .git, git -C would answer for an enclosing repository.
    head = git_out("rev-parse", "HEAD") if (SDK_DIR / ".git").exists() else None
    if head is None:
        stamp = SDK_DIR / PREBUILT_STAMP   # (the public source: the SDK's files lie here without a repository of their own)
        if stamp.is_file():
            if not same_commit((stamp.read_text(encoding="utf-8").split() or [""])[0], commit):
                sys.exit(f"error: the SDK source in {SDK_DIR} is not the one sdk-pin.txt pins ({commit[:12]}): "
                         f"both have to come from the same download")
            return
        print(f"      warning: {SDK_DIR} is not a git checkout; cannot check it is the pinned "
              f"SDK {commit[:12]}")
        return
    if same_commit(head, commit):
        if git_out("status", "--porcelain", "--untracked-files=no"):
            print(f"      warning: the SDK checkout has uncommitted changes on top of the pinned {commit[:12]}")
        return
    if not checkout:
        sys.exit(f"error: the SDK in {SDK_DIR} is at {head[:12]}, but sdk-pin.txt pins {commit[:12]}.\n"
                 f"  Check the pinned commit out there (git checkout {commit}), or run build.py with\n"
                 f"  --sdk-checkout to do that, or move commit= in sdk-pin.txt if this SDK is the one to use.")
    if git_out("status", "--porcelain", "--untracked-files=no"):
        sys.exit(f"error: the SDK in {SDK_DIR} has uncommitted changes; not switching it to the pinned "
                 f"{commit[:12]}. Commit or put them aside first.")
    if git_out("cat-file", "-e", f"{commit}^{{commit}}") is None:
        if url.startswith(PRIVATE_URL_PREFIX):
            sys.exit(f"error: the pinned SDK commit {commit[:12]} is not in {SDK_DIR}, and our SDK "
                     f"fork ({url}) has no URL to fetch it from. Update that checkout first.")
        run(git("fetch", "--depth", "1", url, commit), cwd=SDK_DIR)
    print(f"      switching the SDK checkout from {head[:12]} to the pinned {commit[:12]}")
    run(git("checkout", "-q", commit), cwd=SDK_DIR)
    run(git("submodule", "update", "--init", "--depth", "1", "--jobs", "8"), cwd=SDK_DIR)


def check_prebuilt_sdk(prefix: Path) -> None:
    """A prebuilt SDK (--sdk-dir) built by build-sdk.cmd names its commit; it must be the pinned one. With
    our SDK fork pinned, an SDK that names no commit is refused too (--any-sdk builds anyway)."""
    url, commit = read_pin()
    stamp = prefix / PREBUILT_STAMP
    if not stamp.is_file():
        if url.startswith(PRIVATE_URL_PREFIX):
            sys.exit(f"error: the prebuilt SDK {prefix} has no {PREBUILT_STAMP}, so it cannot be checked "
                     f"against the pinned {commit[:12]}.\n  Build it with tools\\recompfork\\build-sdk.cmd "
                     f"(which writes it), or pass --any-sdk to build against it anyway.")
        print(f"      warning: {prefix} has no {PREBUILT_STAMP}; cannot check it is the pinned "
              f"SDK {commit[:12]}")
        return
    words = stamp.read_text(encoding="utf-8", errors="replace").split()
    built = words[0] if words else ""
    if not same_commit(built, commit):
        sys.exit(f"error: the prebuilt SDK {prefix} was built from {built[:12] or 'an unknown commit'}, but "
                 f"sdk-pin.txt pins {commit[:12]}.\n  Rebuild it from the pinned commit "
                 f"(tools\\recompfork\\build-sdk.cmd), or pass --any-sdk to build against it anyway.")
    if "dirty" in words[1:]:
        print(f"      warning: the prebuilt SDK was built with uncommitted changes on top of {commit[:12]}")


def step_clone_sdk(checkout: bool = False) -> None:
    url, commit = read_pin()
    if (SDK_DIR / "CMakeLists.txt").exists():
        print(f"[2/5] SDK already at {SDK_DIR}, skipping clone")
        n = resolve_symlink_placeholders(SDK_DIR)
        if n:
            print(f"      replaced {n} symlink placeholder file(s) with real copies")
        check_sdk_checkout(checkout)
        return
    if url.startswith(PRIVATE_URL_PREFIX):
        sys.exit(f"error: no SDK in {SDK_DIR}. sdk-pin.txt names our SDK fork ({url}), which cannot be "
                 f"cloned: put its checkout at {SDK_DIR} (commit {commit[:12]}), or build with --sdk-dir and a "
                 f"prebuilt SDK.")
    print(f"[2/5] Cloning ReXGlue SDK {commit[:12]}")
    SDK_DIR.mkdir(parents=True, exist_ok=True)
    run(git("init", "-q"), cwd=SDK_DIR)
    run(git("remote", "add", "origin", url), cwd=SDK_DIR)
    run(git("fetch", "--depth", "1", "origin", commit), cwd=SDK_DIR)
    run(git("checkout", "-q", "FETCH_HEAD"), cwd=SDK_DIR)
    run(git("submodule", "update", "--init", "--depth", "1", "--jobs", "8"), cwd=SDK_DIR)
    n = resolve_symlink_placeholders(SDK_DIR)
    if n:
        print(f"      replaced {n} symlink placeholder file(s) with real copies")


def sdk_install_dir(pid: str) -> Path:
    return SDK_DIR / "out" / "install" / pid


def find_rexglue(pid: str) -> Path | None:
    exe = "rexglue.exe" if platform.system() == "Windows" else "rexglue"
    for base in (sdk_install_dir(pid), SDK_DIR / "out" / pid):
        for candidate in base.rglob(exe):
            if candidate.is_file():
                return candidate
    return None


def stale_cmake_cache(build_dir: Path) -> bool:
    """True if build_dir was configured for a different SDK source folder."""
    cache = build_dir / "CMakeCache.txt"
    if not cache.exists():
        return False
    for line in cache.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("CMAKE_HOME_DIRECTORY:"):
            recorded = line.split("=", 1)[1].strip()

            def norm(p) -> str:
                return os.path.normcase(os.path.normpath(str(p)))

            return norm(recorded) != norm(SDK_DIR.resolve())
    return False


def reembed_codegen_templates(build_dir: Path) -> None:
    """Regenerate the codegen templates compiled into the rexglue tool.

    The SDK embeds resources/templates/**/*.inja into C++ headers through a
    custom command that Ninja Multi-Config attaches to a single configuration,
    so an incremental build of another configuration can keep stale templates.
    Running the embed script directly refreshes them; the compiler's header
    dependencies then rebuild the code that includes them.
    """
    out_dir = build_dir / "src" / "codegen" / "generated" / "templates"
    if not out_dir.is_dir():
        return  # fresh build: the custom command generates them
    run(["cmake",
         f"-DTEMPLATE_SOURCE_DIR={SDK_DIR / 'resources' / 'templates'}",
         f"-DTEMPLATE_OUTPUT_DIR={out_dir}",
         "-P", SDK_DIR / "cmake" / "embed_templates.cmake"], cwd=SDK_DIR)


# The pinned commit the SDK in ../rexglue-sdk was last built from.
SDK_STAMP = SDK_DIR / ".harmonyrecomp-sdk-pin"


def step_build_sdk(pid: str, config: str) -> Path:
    tool = find_rexglue(pid)
    stamp_ok = SDK_STAMP.exists() and SDK_STAMP.read_text().strip() == sdk_stamp()
    if tool and (sdk_install_dir(pid) / "lib").exists() and stamp_ok:
        print(f"[3/5] SDK already built ({tool}), skipping")
        return tool
    build_dir = SDK_DIR / "out" / "build" / pid
    if stale_cmake_cache(build_dir):
        # CMake remembers the absolute source path; after the SDK folder was
        # moved, the old build tree cannot be reused and must be rebuilt.
        print(f"[3/5] SDK build folder belongs to an old location, removing {build_dir}")
        shutil.rmtree(build_dir)
        tool = None
    if tool:
        print("[3/5] SDK pin changed, rebuilding (incremental, only the changed parts)")
    else:
        print("[3/5] Building and installing the ReXGlue SDK (this takes a while)")
    # The SDK uses one multi-config configure preset per platform (e.g.
    # "win-amd64") plus build presets "<platform>-<config>".
    # (the public source has no tools/binutils, programs that only the SDK's own instruction tests use)
    run(["cmake", "--preset", pid] + ([] if (SDK_DIR / "tools" / "binutils").is_dir() else ["-DREXGLUE_BUILD_TESTS=OFF"]), cwd=SDK_DIR)
    reembed_codegen_templates(build_dir)
    run(["cmake", "--build", "--preset", f"{pid}-{config.lower()}"], cwd=SDK_DIR)
    run(["cmake", "--install", f"out/build/{pid}", "--config", config], cwd=SDK_DIR)
    SDK_STAMP.write_text(sdk_stamp() + "\n")
    tool = find_rexglue(pid)
    if tool is None:
        sys.exit("error: SDK built, but the rexglue tool was not found")
    return tool


CODEGEN_STAMP = ROOT / "generated" / ".harmonyrecomp-codegen"


def fill_game_copies() -> None:
    """The public source names the game's lines instead of holding them (game_copies.py): they are written back from codegen's
    output. A checkout that has them already is left alone."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import game_copies  # noqa: E402  (scripts/ is not a package)
    many, missing = 0, []
    for top in (ROOT, *ROOT.parents[2:3]):   # (the second: the HoD Tools around it, which have a few such files, too)
        if (top / game_copies.LOCKED).is_file() and game_copies.stripped_files(top):
            m, lack = game_copies.fill(top, ROOT / "generated")
            many, missing = many + m, missing + lack
    if many or missing:
        print(f"      {many} source files completed from your game" +
              (f", {len(missing)} wait for DLC this game doesn't have" if missing else ""))


def codegen_inputs_hash() -> str:
    """Hash of everything codegen output depends on besides the game binary:
    the manifests, every config file they include, the SDK pin and the title
    update."""
    h = hashlib.sha256(sdk_stamp().encode())
    files = sorted(ROOT.glob("harmonyrecomp_*.toml"))  # the base and the written manifest
    for path in dict.fromkeys(files):
        h.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    h.update((TU_STATE.read_text() if TU_STATE.exists() else "none").encode())
    return h.hexdigest()[:16]


def check_codegen_output() -> None:
    """Every binary's generated code must use the function table address the
    manifest gives it: the loader allocates the table there, and a table at
    the default place overlaps the next module (P0: dllAlucard's table sat on
    Soma's image)."""
    text = MANIFEST.read_text(encoding="utf-8")
    bases = table_bases(text)
    for out_dir in manifest_out_dirs(text):
        pch = ROOT / out_dir / "harmonyrecomp_pch.h"
        m = re.search(r"#define REX_FUNCTION_TABLE_BASE(?:_BUILT)? (0x[0-9A-Fa-f]+)ull",
                      pch.read_text(encoding="utf-8", errors="replace") if pch.exists() else "")
        want = bases.get(out_dir)
        if not m or want is None or int(m.group(1), 16) != want:
            got = m.group(1) if m else "none"
            sys.exit(f"error: {out_dir} uses function table {got}, the manifest says "
                     f"{want:#010x}" if want is not None else
                     f"error: no function table address for {out_dir}; run with --force-codegen")


def run_codegen(tool: Path, force: bool) -> tuple[int, str]:
    """Run codegen, show its output live and return (exit code, output).
    Title update patches (default.xexp, *.dllp next to the binaries) are
    always applied when codegen loads the modules, as the game does at
    runtime. Codegen skips binaries whose inputs did not change."""
    args = [str(tool), "codegen", str(MANIFEST)] + (["--ignore-stamp"] if force else [])
    print("+ " + " ".join(args), flush=True)
    proc = subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace")
    lines = []
    for line in proc.stdout:
        sys.stdout.write(line)
        sys.stdout.flush()
        lines.append(line)
    return proc.wait(), "".join(lines)


# Windows status codes of a program that could not start at all.
START_FAILURES = {
    0xC0000135: "a DLL it needs was not found",
    0xC0000142: "a DLL it needs failed to initialize",
    0xC000007B: "a DLL it needs is for the wrong architecture",
}


def codegen_failed(code: int) -> None:
    status = code & 0xFFFFFFFF
    if status in START_FAILURES:
        sys.exit(f"error: the rexglue tool could not start ({START_FAILURES[status]}, "
                 f"0x{status:08X}). Usually the Microsoft Visual C++ Redistributable is missing "
                 "or old: install the latest x64 version from "
                 "https://aka.ms/vs/17/release/vc_redist.x64.exe and run the build again.")
    sys.exit(f"error: codegen failed with exit code {code}")


def dlc_package_of_module(name: str) -> str | None:
    """DLC package (file name) a failed module belongs to, from the manifest."""
    text = MANIFEST.read_text(encoding="utf-8") if MANIFEST.exists() else ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('file_path = "assets/dlc/'):
            path = line.split('"')[1]
            if Path(path).stem.lower() == name.lower():
                return path.split("/")[2]
    return None


def step_codegen(tool: Path, force: bool, dlc_dir: Path | None, game: Path | None) -> None:
    done = (ROOT / "generated" / "default" / "sources.cmake").exists() and MANIFEST.exists()
    current = codegen_inputs_hash()
    up_to_date = (done and CODEGEN_STAMP.exists()
                  and CODEGEN_STAMP.read_text().strip() == current)
    if up_to_date and not force:
        print("[4/5] Codegen output up to date, skipping (use --force-codegen to redo)")
        check_codegen_output()
        return
    if done and not force:
        print("[4/5] Codegen config or SDK changed, running codegen again")
    else:
        print("[4/5] Running codegen (2 to 10 minutes, longer with all DLC)")
    progress("codegen")
    while True:
        code, output = run_codegen(tool, force)
        if code == 0:
            break
        # A DLC module the recompiler cannot handle must not stop the whole
        # build: leave its package out (the game then does not install it)
        # and try again. Failures in the base game still stop here.
        failed = re.findall(r"Analysis failed for '([^']+)'", output)
        packages = {dlc_package_of_module(name) for name in failed}
        if not failed or None in packages:
            codegen_failed(code)
        skipped = read_skipped()
        if packages <= skipped:
            codegen_failed(code)
        skipped |= packages
        write_skipped(skipped)
        for package in sorted(packages):
            print(f"\nwarning: codegen failed for module(s) {', '.join(failed)} of DLC package "
                  f"{package}; building without that package", flush=True)
        step_dlc(dlc_dir, game)
    # The DLLs' table addresses follow from their code sizes, known now: write
    # them and run codegen again. Codegen's per-binary stamp covers the whole
    # manifest, so this second run regenerates every binary, not only those
    # whose address changed (a few minutes more on a fresh build). The sizes do
    # not depend on the addresses, so one more run settles it.
    if write_manifest(with_table_bases(MANIFEST.read_text(encoding="utf-8"))):
        print("      function table addresses set, running codegen again for those modules")
        code, _ = run_codegen(tool, False)
        if code != 0:
            codegen_failed(code)
    check_codegen_output()
    CODEGEN_STAMP.write_text(codegen_inputs_hash() + "\n")


def fix_future_mtimes(*folders: Path) -> None:
    """Set file times that lie in the future to now.

    CMake re-runs whenever an input is newer than its build files; an input
    dated in the future (unpacked from an archive made in another time zone,
    or a wrong clock) makes it re-run forever: "build.ninja still dirty after
    100 tries"."""
    now = time.time()
    fixed = 0
    for folder in folders:
        if not folder.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(folder):
            dirnames[:] = [d for d in dirnames if d not in (".git", "out", "generated", "assets")]
            for name in filenames:
                path = os.path.join(dirpath, name)
                try:
                    if os.stat(path).st_mtime > now + 60:
                        os.utime(path, (now, now))
                        fixed += 1
                except OSError:
                    pass
    if fixed:
        print(f"      reset {fixed} file time(s) that were in the future")


def stale_package_dirs(cache: Path, prefix: Path) -> list[str]:
    """The cache's <package>_DIR entries that point outside the SDK install `prefix` into another SDK install (a
    folder with hodfork-sdk-commit.txt or lib/cmake/rexglue above the path): the names to unset."""
    if not cache.is_file():
        return []
    try:
        want = prefix.resolve()
    except OSError:
        return []
    names = []
    for line in cache.read_text(errors="replace").splitlines():
        m = re.fullmatch(r"([A-Za-z0-9_]+_DIR):PATH=(.+)", line.strip())
        if not m:
            continue
        try:
            path = Path(m.group(2)).resolve()
        except OSError:
            continue
        if path == want or want in path.parents:
            continue
        if any((d / "hodfork-sdk-commit.txt").is_file() or (d / "lib" / "cmake" / "rexglue").is_dir()
               for d in [path, *path.parents]):
            names.append(m.group(1))
    return names


def step_build_game(pid: str, config: str, prefix: Path, jobs: int | None, host_tool: Path | None = None) -> Path:
    preset = f"{pid}-{config.lower()}"
    print(f"[5/5] Building the game ({preset})")
    progress("compile")
    fix_future_mtimes(ROOT, prefix)
    configure = ["cmake", "--preset", preset, f"-DCMAKE_PREFIX_PATH={prefix}",
                 f"-DCMAKE_BUILD_TYPE={config}"]
    if host_tool:   # another platform's build: its codegen step runs this PC's rexglue
        configure.append(f"-DHOD_HOST_REXGLUE={host_tool.as_posix()}")
    else:           # a folder once configured with a host tool keeps it in the cache: forget it
        configure.append("-UHOD_HOST_REXGLUE")
    # find_package keeps what it found in the cache (rexglue_DIR, SDL3_DIR): a build folder configured once against
    # another SDK install went on using that install's headers and libraries whatever CMAKE_PREFIX_PATH said (only
    # codegen used the new one). Forget every package location that is not inside this SDK, so it is found again here.
    cache = ROOT / "out" / "build" / preset / "CMakeCache.txt"
    stale = stale_package_dirs(cache, prefix)
    if stale:
        print(f"      the cache names another SDK for {', '.join(stale)}: finding them again in {prefix}")
    run(configure + [f"-U{name}" for name in stale], cwd=ROOT)
    # When the compiler found on PATH changes (e.g. another LLVM installed or
    # PATH reordered), CMake throws the cache away and configures again without
    # the preset's settings, which left a Debug build in the release folder
    # that cannot link against the release SDK. Configure once more if so.
    cache = ROOT / "out" / "build" / preset / "CMakeCache.txt"
    if cache.exists() and f"CMAKE_BUILD_TYPE:STRING={config}\n" not in cache.read_text(errors="replace"):
        print(f"      build type was reset (compiler change?), configuring again as {config}")
        cache.unlink()
        run(configure, cwd=ROOT)
    build = ["cmake", "--build", f"out/build/{preset}"]
    if jobs:
        build += ["--parallel", str(jobs)]
    run(build, cwd=ROOT)
    out_dir = ROOT / "out" / "build" / preset
    runtime_cfg = out_dir / SETTINGS
    if not runtime_cfg.exists():
        # Runtime settings read at startup (e.g. license_mask). Copied only
        # once, so your own edits next to the exe are kept.
        shutil.copy2(ROOT / SETTINGS, runtime_cfg)
        print(f"      wrote {runtime_cfg}")
    # No longer read (src/dlc.cpp checks each package's modules itself).
    (out_dir / OLD_DLC_LIST_NAME).unlink(missing_ok=True)
    copy_shader_seed(out_dir, prefix)
    print(f"\nDone. Output is in {out_dir}")
    return out_dir


# The shader pre-compile's seed (HoD Tools tools/recompfork/shader_seed.py): pipeline descriptions (hashes and render
# state) and the list of where the player's own game files hold the shaders they name (no game data), read by
# src/hod/shader_arc_game.cpp beside the exe.
SHADER_SEED = ROOT / "shader_seed"


# The second magic of a pipeline description file, by the graphics API whose driver reads it.
SHADER_SEED_APIS = {"D3D12": (b"DXRT", b"DXRO"), "Vulkan": (b"\0\0\0\0", b"\1\0\0\0")}


def shader_seed_api(seed: Path) -> str:
    return "Vulkan" if seed.name.endswith(".vk.xpso") else "D3D12"


def shader_seed_format(sdk_prefix: Path, api: str = "D3D12") -> tuple[int, int]:
    """(version, record size) of the pipeline description files (.xpso, .vk.xpso) the SDK at sdk_prefix reads for the
    graphics API: k<API>PipelineSeedVersion and k<API>PipelineSeedRecordSize of its rex/gpu/shader_precompile.h."""
    header = sdk_prefix / "include" / "rex" / "gpu" / "shader_precompile.h"
    text = header.read_text(encoding="utf-8", errors="replace") if header.is_file() else ""
    version = re.search(rf"\bk{api}PipelineSeedVersion\s*=\s*0x([0-9A-Fa-f]{{1,8}})\b", text)
    record = re.search(rf"\bk{api}PipelineSeedRecordSize\s*=\s*(\d+)\b", text)
    if not version or not record:
        sys.exit(f"error: {header} does not name the shader seed format (k{api}PipelineSeedVersion,\n"
                 f"k{api}PipelineSeedRecordSize): an SDK older than the OpenHoD SDK fork on ReXGlue 0.15. Build with\n"
                 "that SDK, or remove the shader_seed files of that graphics API.")
    return int(version.group(1), 16), int(record.group(1))


def check_shader_seed(seed: Path, version: int, record: int, sdk_prefix: Path) -> None:
    """Stops the build when a seed's header or size is not the format the SDK reads: the game would skip it."""
    data = seed.read_bytes()
    if len(data) < 12 or data[:4] != b"XEPS" or data[4:8] not in SHADER_SEED_APIS[shader_seed_api(seed)]:
        sys.exit(f"error: {seed} is not a {shader_seed_api(seed)} pipeline description file.")
    found = int.from_bytes(data[8:12], "big")
    if found != version or (len(data) - 12) % record:
        sys.exit(f"error: {seed} is storage version {found:08X} ({len(data) - 12} bytes of records), but the SDK in\n"
                 f"{sdk_prefix} reads version {version:08X} with {record}-byte records: the game would skip this seed\n"
                 "and pre-compile nothing from it. Record the seed again with a build on this SDK (HoD Tools\n"
                 "tools/recompfork/shader_seed.py), or remove shader_seed/*.xpso until then.")


def copy_shader_seed(target: Path, sdk_prefix: Path) -> None:
    """Put shader_seed/ beside the exe when the project has a seed, after checking that each .xpso is the format the
    SDK reads. Seed files of an earlier install that the project no longer has are removed."""
    seeds = sorted([*SHADER_SEED.glob("*.xpso"), *SHADER_SEED.glob("*.shaders.txt")]) if SHADER_SEED.is_dir() else []
    for seed in seeds:
        if seed.suffix == ".xpso":
            check_shader_seed(seed, *shader_seed_format(sdk_prefix, shader_seed_api(seed)), sdk_prefix)
    installed = target / "shader_seed"
    if installed.is_dir():
        names = {seed.name for seed in seeds}
        for old in [*installed.glob("*.xpso"), *installed.glob("*.shaders.txt")]:
            if old.name not in names:
                old.unlink()
                print(f"      removed the old shader seed file {old.name}")
    if not seeds:
        return
    installed.mkdir(parents=True, exist_ok=True)
    for seed in seeds:
        install_copy(seed, installed / seed.name)
    print(f"      shader seed: {', '.join(s.name for s in seeds)}")


RUNTIME_FILES = ("*.exe", "*.dll", "*.map", PROGRAM, "*.so")
# The program's names up to 2026-12: a folder built before holds them still, and they are not this build's.
OLD_FILES = ("harmonyrecomp", "harmonyrecomp.exe", "harmonyrecomp.map")


# Microsoft's C++ runtime, shipped in the prebuilt SDK's bin/.
VC_RUNTIME = ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_atomic_wait.dll",
              "msvcp140_codecvt_ids.dll", "vcruntime140.dll", "vcruntime140_1.dll",
              "concrt140.dll")


def install_copy(src: Path, dst: Path) -> None:
    """copy2 that explains the usual cause when the target is locked: the game
    (or an OpenHoD.exe that did not exit) still has the file open."""
    for attempt in range(5):
        try:
            shutil.copy2(src, dst)
            return
        except PermissionError:
            if attempt == 4:
                sys.exit(f"error: cannot replace {dst}: the file is in use.\n"
                         "Close the game; if it is already closed, end OpenHoD.exe in the "
                         "Task Manager (Details tab), then run the setup again.")
            time.sleep(2)


def step_install(out_dir: Path, target: Path, dlc_dir: Path | None,
                 runtime_dir: Path | None = None, sdk_prefix: Path | None = None, pid: str | None = None) -> None:
    """Put the playable game into target: executable, modules, settings, the
    extracted game data and the DLC packages (installed at first start)."""
    print(f"[6/6] Installing into {target}")
    progress("install")
    pid = pid or platform_id()
    target.mkdir(parents=True, exist_ok=True)
    for pattern in RUNTIME_FILES:
        for src in out_dir.glob(pattern):
            if src.is_file() and src.name not in OLD_FILES:
                install_copy(src, target / src.name)
    for name in OLD_FILES:
        (target / name).unlink(missing_ok=True)
    if pid.startswith("linux-") and sdk_prefix:
        # The executable looks for the SDK's shared libraries next to itself
        # (RUNPATH $ORIGIN); on Windows CMake puts the DLLs into out_dir.
        for lib in sorted((sdk_prefix / "lib").glob("*.so*")):
            install_copy(lib, target / lib.name)
    if runtime_dir:
        # Built with the portable Microsoft components: the PC may have no (or
        # an old) Visual C++ Redistributable, so the runtime goes next to the exe.
        copied = [n for n in VC_RUNTIME if (runtime_dir / n).is_file()]
        for name in copied:
            install_copy(runtime_dir / name, target / name)
        if copied:
            print(f"      C++ runtime next to the exe: {', '.join(copied)}")
    copy_shader_seed(target, sdk_prefix or out_dir)
    settings = target / SETTINGS
    if not settings.exists() and not (target / OLD_SETTINGS).exists():  # keep the player's settings (the game takes the old name's over)
        install_copy(out_dir / SETTINGS, settings)
    assets = ROOT / "assets"
    target_assets = target / "assets"
    if assets.resolve() != target_assets.resolve():
        if target_assets.exists():
            shutil.rmtree(target_assets)
        shutil.copytree(assets, target_assets, ignore=shutil.ignore_patterns("dlc"))
    # Every DLC package goes along: the game installs them all and turns off
    # any whose code this build did not recompile (src/dlc.cpp).
    (target / OLD_DLC_LIST_NAME).unlink(missing_ok=True)
    packages = dlc_packages(dlc_dir or DLC_DIR)
    if packages:
        (target / "dlc").mkdir(exist_ok=True)
        for package in packages:
            install_copy(package, target / "dlc" / package.name)
    exe = PROGRAM + ".exe" if pid.startswith("win-") else PROGRAM
    print(f"      done: start {target / exe}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--debug", action="store_true", help="debug instead of release build")
    kind.add_argument("--relwithdebinfo", action="store_true",
                      help="optimised build with debug info, for measuring: the SDK's perf counters work only in "
                           "Debug and RelWithDebInfo (needs an SDK installed in RelWithDebInfo)")
    parser.add_argument("--codegen-only", action="store_true", help="stop after codegen")
    parser.add_argument("--force-codegen", action="store_true", help="rerun codegen")
    parser.add_argument("--game", type=Path, help="game package (default: the file in game/)")
    parser.add_argument("--dlc-dir", type=Path, help="folder with DLC packages (default: dlc/)")
    parser.add_argument("--sdk-dir", type=Path,
                        help="prebuilt SDK install folder instead of building ../rexglue-sdk")
    parser.add_argument("--sdk-only", action="store_true", help="build the SDK, then stop")
    parser.add_argument("--sdk-checkout", action="store_true",
                        help="check the pinned SDK commit out in ../rexglue-sdk when it is at another one")
    parser.add_argument("--any-sdk", action="store_true",
                        help="build against a prebuilt SDK (--sdk-dir) whose stamp names another commit")
    parser.add_argument("--install-to", type=Path, help="put the playable game into this folder")
    parser.add_argument("--jobs", type=int, help="parallel compile jobs")
    parser.add_argument("--app-local-runtime", action="store_true",
                        help="copy the C++ runtime from the SDK's bin/ next to the installed exe")
    parser.add_argument("--target", choices=sorted(TARGET_PRESETS), help="platform to build for (default: this PC)")
    parser.add_argument("--host-sdk-dir", type=Path, help="this PC's Release SDK, for codegen, when --target is another platform "
                             "or --sdk-dir is a RelWithDebInfo or Debug SDK")
    args = parser.parse_args()

    pid, cross = target_presets(args.target, args.sdk_dir, args.host_sdk_dir, args.install_to is not None)
    config = "Debug" if args.debug else "RelWithDebInfo" if args.relwithdebinfo else "Release"

    if args.sdk_only:
        check_tools(need_git=True)
        progress("sdk")
        step_clone_sdk(args.sdk_checkout)
        step_build_sdk(pid, config)
        return 0

    step_extract(args.game)  # checks the game file first: the clearest error for a wrong file
    step_dlc(args.dlc_dir, args.game)
    check_tools(need_git=args.sdk_dir is None)
    if args.sdk_dir:
        prefix = args.sdk_dir.resolve()
        # --host-sdk-dir on this PC's own platform: the SDK installs its codegen tool in Release only, so a
        # RelWithDebInfo or Debug SDK (--sdk-dir) takes the tool from a Release install of the same commit
        tool_dir = args.host_sdk_dir.resolve() if args.host_sdk_dir else prefix
        tool = next((p for p in tool_dir.rglob("rexglue.exe" if platform.system() == "Windows"
                                             else "rexglue") if p.is_file()), None)
        if tool is None:
            sys.exit(f"error: no rexglue tool in {tool_dir}")
        print(f"[2/5] Using prebuilt SDK {prefix}")
        if args.any_sdk:
            print("      --any-sdk: not checking which commit it was built from")
        else:
            check_prebuilt_sdk(prefix)
            if tool_dir != prefix:
                check_prebuilt_sdk(tool_dir)
        # The game's own codegen step runs that tool too (HOD_HOST_REXGLUE), not the --sdk-dir's rex::rexglue
        host_tool = tool if cross or tool_dir != prefix else None
        print("[3/5] (prebuilt SDK, nothing to build)")
    else:
        step_clone_sdk(args.sdk_checkout)
        tool = step_build_sdk(pid, config)
        host_tool = None
        prefix = sdk_install_dir(pid)
    # OpenHoD: the mod host's generated hook files must match src/hod/hooks.toml.
    if subprocess.run([sys.executable, str(ROOT / "src" / "hod" / "gen_hooks.py"), "--check"]).returncode:
        sys.exit("error: the OpenHoD hook files are stale: run python src/hod/gen_hooks.py")
    step_codegen(tool, args.force_codegen, args.dlc_dir, args.game)
    fill_game_copies()
    if subprocess.run([sys.executable, str(ROOT / "src" / "hod" / "behaviour" / "gen_bh_hooks.py"), "--check"]).returncode:
        sys.exit("error: the behaviour host's source hooks are stale: run python src/hod/behaviour/gen_bh_hooks.py")
    # OpenHoD: the game API model must match fields.toml, and its code facts must hold in the code just generated
    if subprocess.run([sys.executable, str(ROOT / "src" / "hod" / "api" / "model" / "gen_model.py"), "--check"]).returncode:
        sys.exit("error: the game API model (model_gen.h) is stale or a fact fails against the generated code: run "
                 "python src/hod/api/model/gen_model.py")
    if subprocess.run([sys.executable, str(ROOT / "src" / "hod" / "api" / "gen_api.py"), "--check"]).returncode:
        sys.exit("error: the game API's dispatch table or schema (api_gen.h, api_gen.cpp, api_schema.json) is stale or "
                 "api.toml is wrong: run python src/hod/api/gen_api.py")
    # OpenHoD: the item-id ports (src/hod/items) are copies of generated functions; a codegen change (a new call
    # redirect, another SDK) makes them stale, so they must match the code just generated
    gendir = str(ROOT / "generated" / "default")
    for gen in ("gen_items_ports.py", "gen_items_walks.py"):
        if subprocess.run([sys.executable, str(ROOT / "src" / "hod" / "items" / gen), "--check", gendir]).returncode:
            sys.exit(f"error: the item-id ports are stale against the generated code: run python src/hod/items/{gen} "
                     f"{gendir} (then gen_bh_hooks.py)")
    # OpenHoD: the player modules' TryJumpKick ports (can_kick) are copies of their generated code too
    genroot = str(ROOT / "generated")
    if subprocess.run([sys.executable, str(ROOT / "src" / "hod" / "chars" / "gen_cankick_ports.py"), "check",
                       genroot]).returncode:
        sys.exit(f"error: the can_kick ports are stale against the generated code: run python "
                 f"src/hod/chars/gen_cankick_ports.py write {genroot}")
    if subprocess.run([sys.executable, str(ROOT / "src" / "hod" / "chars" / "gen_mech_ports.py"), "check",
                       genroot]).returncode:
        sys.exit(f"error: the mechanic-group port is stale against the generated code: run python "
                 f"src/hod/chars/gen_mech_ports.py write {genroot}")
    if subprocess.run([sys.executable, str(ROOT / "src" / "hod" / "chars" / "gen_shanoa_ports.py"), "check",
                       genroot]).returncode:
        sys.exit(f"error: the Shanoa module's ports are stale against the generated code: run python "
                 f"src/hod/chars/gen_shanoa_ports.py write {genroot}")
    if args.codegen_only:
        return 0
    out_dir = step_build_game(pid, config, prefix, args.jobs, host_tool)
    if args.install_to:
        runtime_dir = tool.parent if args.app_local_runtime else None
        step_install(out_dir, args.install_to.resolve(), args.dlc_dir, runtime_dir, prefix, pid)
    progress("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
