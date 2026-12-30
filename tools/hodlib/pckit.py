"""Modules built on a player's Windows PC with the compiler HoD Tools brings (openhod_kit beside the tools' folder, made by
recompfork/pc_kit.py; docs/research/WINDOWS_BUILD_ON_PC_PLAN.md 10): characters on a template and enemies with a module. No OpenHoD
checkout, no Visual Studio, no download. modloader/pc_make.py makes the game itself with the same kit.

It is the "hodfork" profile of enemymodule with the kit's recipe where a checkout has a build tree, as hodlib/phonekit.py does it on a
phone. A checkout goes first (enemymodule.fork_root); HOD_PC_KIT names a kit to use instead, for tests."""
import hashlib
import json
import os
import time

from . import gamepaths   # (enemymodule imports this file)

FOLDER = "openhod_kit"   # (modloader/pc_make.py find_kit)
LIST = "files.json"   # (in the kit: {file: [bytes, SHA-256]} of all it brings)
PROGRAMS = (("rexglue", "rexglue.exe"), ("clang", "clang.exe"), ("ld", "lld-link.exe"))
NO_GAME = ("the game's own program is needed for it: its files default.xex and default.xexp (title update 2). They are in the folder "
           "assets of an OpenHoD that HoD Tools made")
UPDATE = "in the Mod Loader: Settings… > Install or update OpenHoD…"
OLD_GAME = "the OpenHoD in use is older than HoD Tools: update it first " + UPDATE
OLD_TOOLS = "the OpenHoD in use is newer than HoD Tools: update HoD Tools first"
BROKEN = "HoD Tools isn't whole (%s is missing or damaged): close it, unzip its download over it again and let it replace the files"


def folder(root=None):
    """The kit's folder, None where there is none (a checkout, Linux, a phone)."""
    if os.name != "nt":
        return None
    named = os.environ.get("HOD_PC_KIT")
    path = named or os.path.join(root or gamepaths.ROOT, FOLDER)
    return os.path.abspath(path) if any(os.path.isfile(os.path.join(path, n)) for n in ("recipe.json", LIST)) else None   # (either: a kit that lost one says so)


def profile(base, kit):
    """enemymodule.HODFORK (base) with the kit in place of a checkout."""
    broken = ""
    try:
        with open(os.path.join(kit, "recipe.json"), encoding="utf-8") as f:
            recipe = json.load(f)
        recipe["stamp"], recipe["modules"], recipe["compile"], recipe["module_flags"], recipe["link"]
    except (OSError, ValueError, KeyError, TypeError):   # (cut off, say: the tools still start, and say it where a module is asked for)
        recipe, broken = {"stamp": "broken", "modules": []}, "recipe.json"
    programs = {n: [os.path.join(kit, "programs", file)] for n, file in PROGRAMS}
    return dict(base, pc_kit=True, broken=broken, recipe=recipe, kit_dir=kit, lib_dir="", programs=programs, codegen=programs["rexglue"][0], build_dir=kit,
                entry_config=os.path.join(kit, "config", "harmonyrecomp_config_tu2.toml"), sdk_include=os.path.join(kit, "headers", "rex"),
                ref_extra_sources=False, entrypoint="", entry_patch="")   # (the game's files: with_game)


def fill(p, args):
    return [a.replace("{kit}", p["kit_dir"]).replace("{lib}", p["lib_dir"]).replace("\\", "/") for a in args]


def line(args):
    return " ".join('"%s"' % a for a in args)


_SHA = {}   # {(path, size, time): SHA-256}


def _sha(path):
    try:
        st = os.stat(path)
        key = (path, st.st_size, st.st_mtime_ns)
        if key not in _SHA:
            with open(path, "rb") as f:
                _SHA[key] = hashlib.file_digest(f, "sha256").hexdigest()
        return _SHA[key]
    except OSError:
        return ""


def program_folders():
    """Where the game's program may lie: the game in use, then what pc_make keeps of the player's files."""
    paths = gamepaths.detect()
    out = [paths.get("game_data")]
    if paths.get("exe"):
        out.append(os.path.join(os.path.dirname(paths["exe"]), "assets"))
    out.append(os.path.join(gamepaths.ROOT, "tools", "modloader", "loader_data", "openhod_make", "assets"))
    return [d for d in dict.fromkeys(out) if d]


def with_game(p):
    """p with the player's own copy of the game's program; "missing" says why nothing can be built."""
    from .gamepackages import GAME, PROGRAM, UPDATE
    from . import msruntime
    why = missing(p) or msruntime.problem() or other_game(p)   # (rexglue.exe needs it)
    if why:
        return dict(p, missing=why)
    for d in program_folders():
        files = [os.path.join(d, PROGRAM[kind][0]) for kind in (GAME, UPDATE)]
        if all(_sha(path) == PROGRAM[kind][1] for path, kind in zip(files, (GAME, UPDATE))):
            return dict(p, entrypoint=files[0], entry_patch=files[1])
    return dict(p, missing=NO_GAME)


def other_game(p):
    """'' when the game in use takes what the kit builds, or nothing can tell, else which of the two to update."""
    from . import enemyproxy, relocmodule
    exe = gamepaths.detect().get("exe")
    if not exe:
        return ""
    enemyproxy._sdk_image_known(os.path.dirname(exe))
    try:
        have, ours = relocmodule.game_sdk_image(os.path.dirname(exe)), relocmodule.headers_sdk_image(p["sdk_include"])
    except relocmodule.RelocError:
        return ""   # (the build says it)
    return "" if have is None or have == ours else OLD_GAME if have < ours else OLD_TOOLS


def missing(p):
    """'' when the kit has what a build needs, else what isn't there."""
    if p["broken"]:
        return BROKEN % p["broken"]
    for path in [p["entry_config"], os.path.join(p["sdk_include"], "rex", "ppc", "image.h")] + [c[0] for c in p["programs"].values()]:
        if not os.path.isfile(path):
            return BROKEN % os.path.relpath(path, p["kit_dir"])
    return _lost(p["kit_dir"])


_WHOLE = {}   # {kit: when all its files were last seen}: a page asks for this many times in a row


def _lost(kit):
    """BROKEN with the first of the kit's own files that isn't there or has another size, else ''. (Their content: pc_make, before it makes a game.)"""
    if time.monotonic() - _WHOLE.get(kit, -60) < 10:
        return ""
    try:
        with open(os.path.join(kit, LIST), encoding="utf-8") as f:
            listed = [(n, v[0]) for n, v in json.load(f).items()]
    except (OSError, ValueError, AttributeError, TypeError, LookupError):
        return BROKEN % LIST
    for name, size in listed:
        try:
            whole = os.path.getsize(os.path.join(kit, name)) == size
        except OSError:
            whole = False
        if not whole:
            return BROKEN % name
    _WHOLE[kit] = time.monotonic()
    return ""


def reference(p):
    """enemymodule.reference_commands of the kit: a DLL without an add-on of ours stands for every module."""
    r = p["recipe"]
    one = next(m for m in r["modules"] if not m["ours"])
    return {"compiler": line(p["programs"]["clang"]), "module": one["library"][:-4], "gen_dir": one["folder"],
            "comp": {"DEFINES": "", "INCLUDES": '-I"./generated/%s"' % one["folder"],
                     "FLAGS": line(fill(p, r["compile"] + r["module_flags"]))},
            "link": one, "link_rule": "", "compile_rule": "", "extra_sources": []}


def link_command(p, one, out, objs, work):
    """The command that links a module's objects, as modloader/pc_code.py links the game's own DLLs: every word in a file."""
    words = fill(p, p["recipe"]["link"] + one["link"] + objs)
    words += ["/implib:" + os.path.join(work, "module.lib"), "/out:" + out]
    listed = os.path.join(work, "link.txt")
    with open(listed, "w", encoding="utf-8") as f:
        f.write("\n".join('"%s"' % w.replace("\\", "/") for w in words))
    return line(p["programs"]["ld"] + ["@" + listed])
