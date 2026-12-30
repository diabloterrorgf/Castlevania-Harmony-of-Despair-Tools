"""Build the host library of a cloned enemy module (hodlib/enemyclone.py) for one HarmonyRecomp build.

A cloned enemy is new guest code as far as HarmonyRecomp is concerned: it runs only once recompiled into a host
library made with the same rexglue SDK as the game's rexruntime.dll (the two recomps use different SDKs, whose module
interface differs: PPCImageInfo changed). So each clone is built once per recomp, by a "profile":

  dojutsu   Dojutsu's Harmony-of-Despair (external/Harmony-of-Despair, SDK external/rexglue-sdk; build tree
            build/runtime made by build-runtime.cmd). Players run the release runtime (runtime/release/...), whose
            rexruntimerd.dll comes from the same SDK baseline.
  hodfork   OpenHoD, in its development checkout (HODFORK below); on a phone with the app's own kit (hodlib/phonekit.py).

Steps: rexglue codegen of the clone (a manifest with the game's default.xex as entrypoint, which codegen requires and
whose output is thrown away), the call table placed after the clone's image and its AI area (slot + 0xA0000), then the compile
and link commands of the profile's own R. Zombie module replayed from its build.ninja with the clone's sources, so
the library is built exactly like the recomp's own enemy modules. Last, its imports from rexruntime are checked against
the exports of the game's rexruntime.dll.

The libraries stay on this PC (no shared file carries one: levelmodules.py), but they once were shared, and a bug report may
hold one, so no path of this machine stays in them: source
paths are mapped to "." (-ffile-prefix-map: __FILE__ in the SDK's asserts and log lines) and the debug directory names
the PDB by its file name alone (/PDBALTPATH:%_PDB%). Each build is scanned for the user folder and the user name
(private_hits) and fails when one is left.
"""
import concurrent.futures
import glob
import json
import os
import re
import shutil
import subprocess
import unicodedata

from . import enemyclone, framesteps, gamepaths, library, modulelib, moduletarget, pckit, relocmodule

ROOT = library.ROOT
VS_DEFAULT = r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools"


def find_vs():
    """The folder of Visual Studio's C++ build tools (the one holding VC\\Auxiliary\\Build\\vcvars64.bat): HOD_VS_DIR
    when it is set and holds them, else what vswhere finds (any edition, any drive; like build_host.vcvars), else the
    Build Tools 2022 default folder (which may not exist: msvc_env says so)."""
    def has_vcvars(d):
        return bool(d) and os.path.isfile(os.path.join(d, "VC", "Auxiliary", "Build", "vcvars64.bat"))
    override = os.environ.get("HOD_VS_DIR", "")
    if has_vcvars(override):
        return override
    for pf in (os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramFiles", "")):
        vswhere = os.path.join(pf, "Microsoft Visual Studio", "Installer", "vswhere.exe") if pf else ""
        if not os.path.isfile(vswhere):
            continue
        for extra in (["-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"], []):
            try:
                out = subprocess.run([vswhere, "-products", "*", "-latest", *extra, "-property", "installationPath"],
                                     capture_output=True, text=True).stdout.splitlines()   # (paths hold spaces)
            except OSError:
                out = []
            for r in out:
                if has_vcvars(r.strip()):
                    return r.strip()
        break
    return override or VS_DEFAULT


REFERENCE = "harmonyrecomp_DLL_FCzombi"
TABLE_OFFSET = enemyclone.TABLE_OFFSET   # (after the image and its AI area)
ENGINE_DIR = os.path.join(ROOT, "tools", "enemyai")   # the module whose build commands are replayed

PROFILES = {
    "dojutsu": {
        "title": "Dojutsu's Harmony of Despair",
        "codegen": os.path.join(ROOT, "external", "rexglue-sdk", "out", "win-amd64", "rexgluerd.exe"),
        "build_dir": os.path.join(ROOT, "build", "runtime"),
        "config": "RelWithDebInfo",
        "entrypoint": os.path.join(ROOT, "game", "game-data", "default.xex"),
        "entry_config": os.path.join(ROOT, "external", "Harmony-of-Despair", "default_tu2_overrides.toml"),
        "sdk_version": "0.10.0",
        "table": "pch",   # codegen packs tables itself: the define in <name>_pch.h is set after codegen
        "runtime_dll": "rexruntimerd.dll",
    },
}
# OpenHoD, our HarmonyRecomp fork on ReXGlue v0.15 (recomps/hodfork/HarmonyRecomp-sdk, branch sdk-newest;
# its prebuilt SDK recomps/hodfork/sdk-gfx, which must be the SDK the fork pins; docs/research/FORK_SDK_NEWEST.md §7 P6). Since v0.14 there is no rexruntime.dll:
# a module links rexkernel, rexppc and rexbase (and the rest of the SDK's libraries the reference names), and
# rexkernel.dll loads it, so its PE stamp names the build in modules.txt. Its development checkout only (no kit).


def fork_root(root=ROOT):
    """The folder holding recomps/hodfork/HarmonyRecomp-sdk: the tools' own root, else (a Game-sense kit's tools,
    work/.../<kit>/ inside the development checkout: hodsense kit_tools) the enclosing git checkout's; None without."""
    d = os.path.abspath(root)
    for i in range(8):
        if os.path.isdir(os.path.join(d, "recomps", "hodfork", "HarmonyRecomp-sdk")) and (
                i == 0 or os.path.exists(os.path.join(d, ".git"))):   # (a worktree's .git is a file)
            return d
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return None


_FORK = fork_root() or ROOT
# (the SDK of this PC's own system, for its rexglue program: tools/recompfork/fork_env.py's folder names)
_SDK, _EXE = ("win-amd64", ".exe") if moduletarget.HOST == moduletarget.DEFAULT else (
    {"linux-x64": "linux-amd64"}.get(moduletarget.HOST, moduletarget.HOST), "")
HODFORK = {
    "title": "OpenHoD (ReXGlue v0.15)",
    "codegen": os.path.join(_FORK, "recomps", "hodfork", "sdk-gfx", _SDK, "bin", "rexglue" + _EXE),
    "build_dir": os.path.join(_FORK, "recomps", "hodfork", "HarmonyRecomp-sdk", "out", "build", "win-amd64-release"),
    "config": "Release",
    "entrypoint": os.path.join(_FORK, "recomps", "hodfork", "HarmonyRecomp-sdk", "assets", "default.xex"),
    "entry_config": os.path.join(_FORK, "recomps", "hodfork", "HarmonyRecomp-sdk", "harmonyrecomp_config_tu2.toml"),
    # Title update 2's patch beside the xex: codegen applies a default.xexp found next to default.xex, as the fork's
    # own build does. Without it codegen reads the base 0.0.1.4 image, and the TU2 config's source hooks
    # (harmonyrecomp_hodhooks/hodcollision/netredirects) land on other code ("Write failed for 'default'").
    "entry_patch": os.path.join(_FORK, "recomps", "hodfork", "HarmonyRecomp-sdk", "assets", "default.xexp"),
    "sdk_version": "0.15.0",
    "table": "manifest",   # the manifest's function_table_base per module (codegen writes it into <name>_pch.h)
    "runtime_dll": "rexkernel.dll",
    "runtime_prefix": "rex",   # (its imports from the SDK: rexkernel.dll, rexppc.dll, rexbase.dll, ...)
    "ref_extra_sources": True,   # (the reference's sources outside generated/: the SDK's host allocation stub)
    "module_exports": ("ReXGetModuleImage", "ReXRegisterModule"),   # (what a v0.14 module library exports)
    "relocatable": True,   # (its SDK can load a module at the slot the fork picks: build's `reloc`)
}
# (registered only where its checkout is: the released tools have no fork, and their profile list stays as it was)
# (or where the compiler HoD Tools brings is: a player's Windows PC, hodlib/pckit.py)
if pckit.folder() and (os.environ.get("HOD_PC_KIT") or not fork_root()):
    PROFILES["hodfork"] = pckit.profile(HODFORK, pckit.folder())
elif fork_root():
    PROFILES["hodfork"] = HODFORK


class ModuleBuildError(RuntimeError):
    pass


def profile(name, target=moduletarget.HOST):
    """PROFILES[name] with its paths for this PC ("source": "root", or "app" on a phone; "missing": why it can't build here, when
    known before looking at the files).
    target: the system the modules are for (buildtarget.PLATFORMS; this PC's own by default); OpenHoD only, but for Windows:
    moduletarget.use. A recomp that has no builds for this PC's own system is "missing", never an error."""
    p = dict(PROFILES[name], source="root")
    if p.get("recipe"):   # (on a phone: hodlib/phonekit.py)
        p.update(source="app", tag=p["recipe"]["stamp"])
    if p.get("pc_kit"):
        p = pckit.with_game(p)
    if target != moduletarget.DEFAULT:
        try:
            return moduletarget.use(p, target)
        except moduletarget.TargetError as e:
            if target == moduletarget.HOST:
                return dict(p, missing=str(e))
            raise ModuleBuildError(str(e)) from None
    return p


# ------------------------------------------------------------------------------------------------ environment
_ENV = None


def msvc_env(p=None):
    """The environment vcvars64.bat sets up (MSVC headers and libraries for clang targeting msvc). It is kept between builds only while Visual Studio's folder and
    default toolset stay the same and its folders still hold the C runtime and kernel32.lib (_vs_key).
    For another target: this process's environment (its compiler finds its own sysroot)."""
    global _ENV
    if p and (p.get("recipe") or moduletarget.of(p) != moduletarget.DEFAULT):
        return dict(os.environ)
    vs = find_vs()
    bat = os.path.join(vs, "VC", "Auxiliary", "Build", "vcvars64.bat")
    key = _vs_key(vs)
    # (kept while the same Visual Studio has the same default toolset and its INCLUDE and LIB still hold the C runtime
    # and the Windows libraries: an update or an uninstall between two builds runs vcvars64.bat again)
    if _ENV is not None and _ENV[0] == key and _has_file(_ENV[1].get("INCLUDE"), "vcruntime.h") \
            and _has_file(_ENV[1].get("LIB"), "kernel32.lib"):
        return _ENV[1]
    _ENV = None
    if not os.path.exists(bat):
        raise ModuleBuildError("Visual Studio's C++ build tools were not found (%s; install Build Tools for Visual "
                               "Studio 2022, \"Desktop development with C++\"), or set HOD_VS_DIR to its folder" % vs)
    out = subprocess.run('cmd /s /c ""%s" >nul 2>&1 && set"' % bat, capture_output=True, text=True, shell=False)
    env = {}
    for line in out.stdout.splitlines():
        k, sep, v = line.partition("=")
        if sep:
            env[k] = v
    if "INCLUDE" not in env:
        raise ModuleBuildError("vcvars64.bat gave no build environment")
    _ENV = (key, env)
    return env


def _has_file(dirs, name):
    return any(os.path.isfile(os.path.join(x, name)) for x in (dirs or "").split(";") if x.strip())


def _vs_key(vs):
    """What msvc_env's environment depends on: the Visual Studio folder, its default C++ toolset version and whether
    that toolset's folder is there."""
    try:
        with open(os.path.join(vs, "VC", "Auxiliary", "Build", "Microsoft.VCToolsVersion.default.txt")) as f:
            ver = f.read().strip()
    except OSError:
        ver = ""
    return os.path.normcase(vs), ver, os.path.isdir(os.path.join(vs, "VC", "Tools", "MSVC", ver)) if ver else False


def available(profile, target=moduletarget.HOST):
    """'' when the profile can build modules (for `target`) here, else what is missing."""
    if profile not in PROFILES:   # (OpenHoD's: only where its development checkout or the kit is)
        return "nothing here builds libraries for this game"
    try:
        p = globals()["profile"](profile, target)
    except ModuleBuildError as e:
        return str(e)
    if p.get("missing"):
        return p["missing"]
    for k in ("codegen", "entrypoint", "entry_config") + (
            ("entry_patch",) if p.get("entry_patch") else ()):
        if not os.path.exists(p[k]):
            return "%s is missing (%s)" % (k, p[k])
    if p.get("recipe"):
        from . import phonekit
        return (pckit if p.get("pc_kit") else phonekit).missing(p)
    if not os.path.exists(os.path.join(p["build_dir"], "build.ninja")):
        return "the build tree %s is missing (build that recomp from source once)" % p["build_dir"]
    return ""


# ------------------------------------------------------------------------------------------------ ninja replay
def _ninja_unescape(s):
    return s.replace("$ ", " ").replace("$:", ":").replace("$$", "$")


def _ninja_blocks(path):
    """[(build line, {var: value})] of a build.ninja (only what the replay needs)."""
    out, cur = [], None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("build "):
                cur = (line.rstrip("\n"), {})
                out.append(cur)
            elif line.startswith("  ") and cur is not None and " = " in line:
                k, _, v = line.strip().partition(" = ")
                cur[1][k] = v
            elif not line.strip():
                cur = None
    return out


def _rule_command(rules_path, rule):
    with open(rules_path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    m = re.search(r"^rule %s\n(?:  .*\n)*?  command = (.*)$" % re.escape(rule), text, re.M)
    if not m:
        raise ModuleBuildError("rule %s not found in %s" % (rule, rules_path))
    return m.group(1)


def reference_commands(profile):
    """The compile variables (DEFINES, INCLUDES, FLAGS) and link variables of the profile's R. Zombie module, and the
    compiler / link command templates."""
    p = globals()["profile"](profile) if isinstance(profile, str) else profile
    if p.get("recipe"):
        from . import phonekit
        return (pckit if p.get("pc_kit") else phonekit).reference(p)
    return reference_commands_in(p["build_dir"], p["config"], moduletarget.of(p))


def reference_commands_in(bd, config, target=moduletarget.DEFAULT):
    """reference_commands of the build tree bd: R. Zombie's module when it is there, else the first other DLL module
    (every DLL module of a recomp gets the same compile and link commands, apart from its name, its generated folder
    and its call table: a tree made without DLC has the base game's modules only). Also "module" and
    "gen_dir" (the reference's folder under generated/). Off Windows "compiler" has the rule's target options too."""
    comps, links = {}, {}
    windows = target == moduletarget.DEFAULT
    obj, lib = (r"\.obj", r"build (harmonyrecomp_\w+)\.dll ") if windows else (
        r"\.o", r"build (?:[^ :]*/)?lib(harmonyrecomp_\w+)\.so: ")
    blocks = _ninja_blocks(os.path.join(bd, "build.ninja"))
    for line, vars_ in blocks:
        m = re.match(r"build CMakeFiles/(harmonyrecomp_\w+)\.dir/generated/([^/ ]+)/[^ ]+_recomp\.0\.cpp%s:" % obj, line)
        if m and m.group(1) not in comps:
            comps[m.group(1)] = (m.group(2), vars_)
        m = re.match(lib, line)
        if m and m.group(1) not in links:
            links[m.group(1)] = vars_
    module = next((n for n in [REFERENCE] + list(comps) if n in comps and n in links), None)
    if not module:
        raise ModuleBuildError("no DLL module is in %s (build that recomp once)" % bd)
    rules = os.path.join(bd, "CMakeFiles", "rules.ninja")
    cc = _rule_command(rules, "CXX_COMPILER__%s_unscanned_%s" % (module, config))
    ld = _rule_command(rules, "CXX_SHARED_LIBRARY_LINKER__%s_%s" % (module, config))
    # (its sources outside generated/: on v0.14 the SDK's host allocation stub, which rexglue_project adds to every
    # module library; used by profiles with "ref_extra_sources". Not a source of the fork's own for just this module, under its
    # src/: R. Zombie's calls his module's code by address (src/hod/ports/fs_fall_fczombi.cpp, train-22) and links nowhere else)
    extra, own = [], os.path.normcase(os.path.realpath(os.path.join(bd, "..", "..", "..", "src"))) + os.sep   # (realpath: the tree may be a link)
    rx = re.compile(r"build CMakeFiles/%s\.dir/(?:\S|\$ )+%s: CXX_COMPILER__\S+ ((?:[^ $]|\$.)+)" % (re.escape(module), obj))
    for line, _ in blocks:
        m = rx.match(line)
        if m:
            src = _ninja_unescape(m.group(1))
            if not re.search(r"[\\/]generated[\\/]", src) and src.lower().endswith((".cpp", ".cc", ".cxx")) \
                    and not os.path.normcase(os.path.realpath(src)).startswith(own):
                extra.append(src)
    return {"compiler": rule_compiler(cc) if windows else moduletarget.compiler(cc),
            "comp": comps[module][1], "link": links[module], "link_rule": ld,
            "module": module, "gen_dir": comps[module][0], "compile_rule": cc, "extra_sources": extra}


def rule_compiler(cc):
    """The compiler at the start of a compile rule's command, as the command names it (None when there is none):
    unquoted when CMake could shorten its path to an 8.3 one without spaces (...\\HODMAP~1\\...\\CLANG_~1.EXE), quoted
    when it could not ("...\\HoD Editor Files\\...\\clang++.exe": a volume without 8.3 names, which is every non-system
    NTFS volume by default, and exFAT)."""
    m = re.match(r'(?:\$\{\w+\})*(?:"([^"]+\.exe)"|(\S+\.exe))(?=\s|$)', cc, re.I)
    if not m:
        return None
    return '"%s"' % m.group(1) if m.group(1) else m.group(2)


def _remap(text, p):
    """A path of build.ninja for where its tree is now: the same (a checkout's tree is built where it lies). A place for every
    path that comes out of a build tree."""
    return text


def replace_gen_include(includes, gen_dir, gen):
    """The reference module's generated include folder (-I"<tree>/generated/<gen_dir>", unquoted when its path has no
    space) swapped for the clone's."""
    g = re.escape(gen_dir)
    return re.sub(r'-I(?:"[^"]*[\\/]generated[\\/]%s"|[^\s"]*[\\/]generated[\\/]%s)(?=\s|$)' % (g, g),
                  lambda m: '-I"%s"' % gen.replace("\\", "/"), includes)


def _strip_pch(flags):
    return re.sub(r'-Xclang -include(?:-pch)? -Xclang (?:"[^"]+"|\S+)', "", flags)


# ------------------------------------------------------------------------------------------------ build
# <module>_overrides.toml per DLC module, from Dojutsu's checkout (external/Harmony-of-Despair). They are not shipped
# with the tools (that repository has no license file), and a package doesn't need them: only Dojutsu's codegen misses
# these functions; the older PC build's codegen finds every one of them by itself (all 66 entries of the 47 enemy modules' lists
# are in its own generated code), and Dojutsu's clones are built from its checkout only.
OVERRIDES = os.path.join(ROOT, "external", "Harmony-of-Despair")


def shifted_overrides(base, base_image, image_base):
    """The base module's hand-listed functions (reached only through data tables, which codegen does not find by
    itself: without them the clone traps on its first call to one), moved to the clone's image. TOML text or ''."""
    path = os.path.join(OVERRIDES, base.lower() + "_overrides.toml")
    if not os.path.exists(path):
        return ""
    out = []
    for m in re.finditer(r"^0x([0-9A-Fa-f]{8})\s*=\s*\{\}", open(path).read(), re.M):
        a = int(m.group(1), 16)
        if base_image <= a < base_image + 0x80000:
            out.append("0x%08X = {}" % (a - base_image + image_base))
    return "[functions]\n" + "\n".join(out) + "\n" if out else ""


def module_defines(ref_defines, ref_module, target, table=None):
    """The reference module's compile definitions for the clone's module: its own export define (cmake's
    -D<target>_EXPORTS: R. Zombie's in a checkout, a base-game module's such as dllAlucard's in a tree without DLC) renamed to the
    clone's, and its call table base swapped for the clone's (`table`, when the profile sets it by a define)."""
    defines = re.sub(r"-D%s_EXPORTS(?=\s|$)" % re.escape(ref_module), lambda m: "-D%s_EXPORTS" % target,
                     _ninja_unescape(ref_defines))
    defines = re.sub(r"\s-DREX_FUNC_TABLE_BASE=\S+", "", defines)
    if table is not None:
        defines += " -DREX_FUNC_TABLE_BASE=0x%Xull" % table
    return defines


def _boss_bases():
    """The DLC bases that are bosses already (customenemies.BOSSES; imported late: customenemies imports this module's
    neighbours)."""
    from .customenemies import BOSSES
    return BOSSES


def own_function_defines(base, base_image, image_base, gen, sources, has=None):
    """The engine's defines for the base's own functions it calls on the clone (enemyclone.TURN, PUSH_EFFECT,
    PART_BREAK) or overrides (WIDE_POINTS), and the partner it looks for by name (PARTNER_LINK: the exe's findNamedAt
    for that partner's clones; no function of its own, so no check of its code below), moved to
    the clone's image: each only when the clone's generated code has that function (else the engine turns it with the
    library's s186, and pushes shots itself: the call table has no entry for a function codegen did not find).
    has: a stand-in for that check (engine_version passes one that says yes to each)."""
    code = None
    out = ""

    def generated(addr):
        nonlocal code
        if has:   # (engine_version: as if the clone's code had it)
            return has(addr)
        if code is None:
            code = "".join(open(os.path.join(gen, s), encoding="utf-8", errors="replace").read() for s in sources)
        return re.search(r"DEFINE_REX_FUNC\(sub_%08X\)" % addr, code) is not None
    t = enemyclone.TURN.get(base)
    if t and generated(t[0] - base_image + image_base):
        out += (" -DHODAI_TURN=0x%08Xu -DHODAI_TURN_KIND=%d -DHODAI_TURN_N=%d -DHODAI_TURN_SIG=0x%016Xull "
                "-DHODAI_TURN_SIDE=%d" % (t[0] - base_image + image_base, t[1], t[2], t[3], t[4]))
        # the parts it writes (checked before the call; its fallback turn follows them: enemyclone.turn_parts)
        out += " -DHODAI_TURN_PARTS=%d -DHODAI_TURN_OPP=%d -DHODAI_TURN_VBIT=%d -DHODAI_TURN_PARTS2=%d" % (
            enemyclone.turn_parts(base))
        # what else it stores (its floor probe, s178, Ryukotsu's flip 0): the fallback turn makes the same
        if base in enemyclone.TURN_PROBE:
            out += " -DHODAI_TURN_PROBE=1 -DHODAI_TURN_PROBE_X=%d -DHODAI_TURN_PROBE_Y=%d" % enemyclone.TURN_PROBE[base]
        if base in enemyclone.TURN_S178:
            out += " -DHODAI_TURN_S178=1"
        if base in enemyclone.TURN_FLIP0:
            out += " -DHODAI_TURN_FLIP0_LO=%d -DHODAI_TURN_FLIP0_HI=%d" % enemyclone.TURN_FLIP0[base]
        if base in enemyclone.EFFECT_PARTS:   # (body parts a reveal leaves as they are: B-em-ai-show-hidden-parts)
            out += " -DHODAI_EFFECT_PARTS=%du" % enemyclone.EFFECT_PARTS[base]
    p = enemyclone.PUSH_EFFECT.get(base)
    if p and generated(p[0] - base_image + image_base):
        out += " -DHODAI_PUSH_FX=0x%08Xu -DHODAI_PUSH_FX_N=%d -DHODAI_PUSH_FX_SIG=0x%016Xull" % (
            p[0] - base_image + image_base, p[1], p[2])
    b = enemyclone.PART_BREAK.get(base)
    if b and generated(b[0] - base_image + image_base):
        out += " -DHODAI_PART_BREAK=0x%08Xu -DHODAI_PART_BREAK_N=%d -DHODAI_PART_BREAK_SIG=0x%016Xull -DHODAI_PARTS=%d" % (
            b[0] - base_image + image_base, b[1], b[2], b[3])
    k = enemyclone.PARTNER_LINK.get(base)   # (a partner its own findNamedAt can't find as a clone: partner_link)
    if k:
        out += (" -DHODAI_PARTNER=%d -DHODAI_PARTNER_IMAGE=0x%08Xu -DHODAI_PARTNER_NAME=0x%08Xu -DHODAI_PARTNER_THINK=0x%08Xu"
                " -DHODAI_PARTNER_N=%d -DHODAI_PARTNER_SIG=0x%016Xull" % (k[0], k[2], k[3], k[4], k[5], k[6]))
    for w in enemyclone.WIDE_POINTS.get(base, ()):   # (its unpacked host points, unwrapped on wide stages)
        fn = w[1] - base_image + image_base
        if not generated(fn):
            continue
        if w[0] == "spot":
            out += " -DHODAI_WIDE_SPOT=sub_%08X -DHODAI_WIDE_SPOT_IMP=__imp__sub_%08X" % (fn, fn)
        else:
            out += " -DHODAI_WIDE_MOVE=sub_%08X -DHODAI_WIDE_MOVE_IMP=__imp__sub_%08X -DHODAI_WIDE_MOVE_AT=%du" % (
                fn, fn, w[2])
    return out


BUSY = "_building"   # in a build's work folder while it runs (a failed build leaves it: spared BUSY_HOURS, then swept)
BUSY_HOURS = 3


GUEST_DIRS = ("dll/enemy", "dll/shot")   # (where a module's guest path may be: enemies, and shots / souls / spells)
EXTRA_FIELDS = ("sources", "includes", "header_define", "functions")
SHOT_NAME_RE = re.compile(r"^dllshot[A-Za-z0-9]{1,13}\Z")   # (dll/shot/ modules: hodlib/moduleclone.py's kit modules)


def check_extra(extra, guest_dir, name, image_base):
    """build()'s checks of its `extra` and `guest_dir` arguments, made before anything is built (ModuleBuildError).
    Returns the extra in a clean form: {"sources": [absolute paths], "includes": [folders], "header_define": name or
    None, "functions": [(address, what)]}."""
    if guest_dir not in GUEST_DIRS:
        raise ModuleBuildError("a module's guest path must be in %s, not %r" % (" or ".join(GUEST_DIRS), guest_dir))
    if guest_dir == "dll/shot" and not SHOT_NAME_RE.match(str(name)):
        raise ModuleBuildError("a dll/shot module's name is dllshot and 1-13 letters or digits, not %r" % (name,))
    extra = extra or {}
    if not isinstance(extra, dict):
        raise ModuleBuildError("the extra sources must be a dict")
    unknown = set(extra) - set(EXTRA_FIELDS)
    if unknown:
        raise ModuleBuildError("unknown extra fields %s" % ", ".join(sorted(unknown)))
    sources = [os.path.abspath(s) for s in extra.get("sources") or ()]
    seen = set()
    for s in sources:
        if not s.lower().endswith(".cpp"):
            raise ModuleBuildError("the extra source %s is not a .cpp file" % s)
        if not os.path.isfile(s):
            raise ModuleBuildError("the extra source %s is not there" % s)
        b = os.path.basename(s).lower()
        if b in seen or b == "hodai_engine.cpp" or b.endswith("_recomp.0.cpp") or re.search(r"_recomp\.\d+\.cpp$", b) \
                or b.startswith(str(name).lower() + "_"):
            raise ModuleBuildError("the extra source %s has the name of another source of the build" % s)
        seen.add(b)
    includes = [os.path.abspath(d) for d in extra.get("includes") or ()]
    for d in includes:
        if not os.path.isdir(d):
            raise ModuleBuildError("the extra include folder %s is not there" % d)
    hd = extra.get("header_define")
    if hd is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", str(hd)):
        raise ModuleBuildError("bad header define %r" % (hd,))
    functions = []
    for f in extra.get("functions") or ():
        try:
            a, what = int(f[0]), str(f[1])
        except (TypeError, ValueError, IndexError):
            raise ModuleBuildError("bad extra function %r (address, what)" % (f,))
        if not (image_base <= a < image_base + enemyclone.MAX_IMAGE) or a & 3:
            raise ModuleBuildError("the extra function 0x%08X (%s) is not code of the module's image at 0x%08X"
                                   % (a & 0xFFFFFFFF, what, image_base))
        functions.append((a, what))
    return {"sources": sources, "includes": includes, "header_define": hd, "functions": functions}


def _config_includes(path, seen=None):
    """The files a codegen config's includes = [...] name, with theirs (beside it; missing ones are left to codegen's
    own message)."""
    seen = {os.path.normcase(os.path.abspath(path))} if seen is None else seen
    out = []
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return out
    for m in re.finditer(r"^includes\s*=\s*\[([^\]]*)\]", text, re.M):
        for name in re.findall(r'"([^"]+)"', m.group(1)):
            f = os.path.join(os.path.dirname(path), name)
            if os.path.basename(name) == name and os.path.isfile(f) and os.path.normcase(os.path.abspath(f)) not in seen:
                seen.add(os.path.normcase(os.path.abspath(f)))
                out += [f] + _config_includes(f, seen)
    return out


def copy_entrypoint(p, work):
    """Copy the profile's default.xex into the codegen folder `work`, with its title update patch (default.xexp,
    the profile's "entry_patch") beside it where the profile names one: the fork's TU2 hooks need the patched image."""
    shutil.copyfile(p["entrypoint"], os.path.join(work, "default.xex"))
    patch = p.get("entry_patch")
    if patch:
        if not os.path.isfile(patch):
            raise ModuleBuildError("%s: the title update patch %s is missing (run the fork's scripts/build.py once)"
                                   % (p["title"], patch))
        shutil.copyfile(patch, os.path.join(work, "default.xexp"))


def box_defines(base, scale=1.0):
    """The engine's built-in body boxes of a clone of `base` as compiler defines: the body box the engine asks for when
    a flyer gets "walls on" (enemyclone.FLY_BOX: HODAI_BOX_*), and a walker's box for when the engine can't read the one
    its base sent (enemyclone.WALK_BOX: HODAI_WALK_*); both at the clone's size `scale` (hodlib/spritescale)."""
    out = " -DHODAI_BOX_L=%d -DHODAI_BOX_T=%d -DHODAI_BOX_R=%d -DHODAI_BOX_B=%d" % enemyclone.fly_box(base, scale)
    if enemyclone.walk_box(base):
        out += " -DHODAI_WALK_L=%d -DHODAI_WALK_T=%d -DHODAI_WALK_R=%d -DHODAI_WALK_B=%d" % enemyclone.walk_box(base, scale)
    return out


def build(profile, xex_path, name, image_base, out_dir, base=None, base_image=None, log=print, extra=None,
          guest_dir="dll/enemy", boss=None, scale=1.0, reloc=None, target=moduletarget.HOST):
    """Build harmonyrecomp_<name>.dll for `profile` from the clone `xex_path` (whose image is at `image_base`) into
    out_dir; `base` / `base_image`: the DLC module it was cloned from and its image base (its function overrides move
    along). Returns the module description (written to out_dir/<name>.<profile>.json too).
    `extra`: module code compiled over the generated functions (as playermodule's: the CotM enemies' overrides,
    docs/research/CATACOMBS_PORT.md §2.3), a dict of "sources" (C++ files, each compiled with the reference module's
    flags), "includes" (folders added for them), "header_define" (the macro naming the module's generated header, as
    -D<name>="<header>") and "functions" ((address in the clone, what) pairs codegen must make too: listed in its
    function list and checked in its output). `guest_dir`: "dll/enemy" (the default) or "dll/shot" (a shot, soul or
    spell module, named dllshot...: hodlib/moduleclone.py). Without both the build is as before. `scale`: a scaled
    clone's size (art.scale, hodlib/spritescale): the engine's built-in body boxes (HODAI_BOX_*, HODAI_WALK_*) are
    scaled with it, as its opd is at install; recorded in the description when not 1.
    `reloc`: the bytes of the same module made at another image base: the library then runs at any clone slot
    (hodlib/relocmodule.py; OpenHoD only: the Enemy Maker's OpenHoD builds all are).
    `target`: the system it is built for (buildtarget.PLATFORMS; OpenHoD only, hodlib/moduletarget.py). Off Windows the
    library is libharmonyrecomp_<name>.so; for another system than this PC's own the description, its file and "profile"
    are named <profile>-<target>."""
    if profile not in PROFILES:
        raise ModuleBuildError("unknown recomp profile %s" % profile)
    ex_ = check_extra(extra, guest_dir, name, image_base)
    missing = available(profile, target)
    if missing:
        raise ModuleBuildError("%s: %s" % (PROFILES[profile]["title"], missing))
    p = globals()["profile"](profile, target)
    key = moduletarget.tag(profile, target)
    sites = None
    if reloc is not None:
        if not p.get("relocatable"):
            raise ModuleBuildError("%s can't run a module at any slot" % p["title"])
        if ex_["sources"] or ex_["functions"]:
            raise ModuleBuildError("a module with extra sources can't be built for any slot yet")
        try:
            with open(xex_path, "rb") as f:
                sites = relocmodule.reloc(f.read(), bytes(reloc))
        except relocmodule.RelocError as ex:
            raise ModuleBuildError("the module can't be built for any slot: %s" % ex)
        if sites.base != image_base:
            raise ModuleBuildError("the module's image is at 0x%08X, not 0x%08X" % (sites.base, image_base))
    lname = name.lower()
    host = "harmonyrecomp_" + name   # (the library's name, without what its system puts around it)
    table = image_base + TABLE_OFFSET
    work = os.path.join(ROOT, "work", "enemy_modules", key, name)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    with open(os.path.join(work, BUSY), "w") as f:   # (enemylib.leftover_work spares a build running in any process)
        f.write("building")
    shutil.copyfile(xex_path, os.path.join(work, name + ".dll"))
    copy_entrypoint(p, work)
    shutil.copyfile(p["entry_config"], os.path.join(work, "entry_config.toml"))
    for inc in _config_includes(p["entry_config"]):   # (OpenHoD's includes its hooks file: codegen needs it beside it)
        shutil.copyfile(inc, os.path.join(work, os.path.basename(inc)))
    region = "function_table_region_base = 0x8A000000\n" if p["table"] == "pch" else ""
    funcs = shifted_overrides(base, base_image, image_base) if base and base_image else ""
    if ex_["functions"]:   # (the extra code's functions, reached only through data tables as the overrides)
        have = set(re.findall(r"^0x([0-9A-F]{8}) = \{\}", funcs, re.M))
        more = ["0x%08X = {}" % a for a, _ in ex_["functions"] if "%08X" % a not in have]
        funcs = (funcs or "[functions]\n") + "".join(m + "\n" for m in dict.fromkeys(more))
    if funcs:
        open(os.path.join(work, "module_functions.toml"), "w").write(funcs)
    with open(os.path.join(work, "manifest.toml"), "w") as f:
        f.write('[project]\nname = "hodmod"\nsdk_version = "%s"\ngame_root = "."\n%s\n'
                '[entrypoint]\nfile_path = "default.xex"\nout_directory_path = "generated/default"\n'
                'includes = ["entry_config.toml"]\n\n'
                '[[modules]]\nguest_path = "%s/%s.dll"\nfile_path = "%s.dll"\nout_directory_path = "generated/%s"\n'
                'includes = [%s]\n%s'
                % (p["sdk_version"], region, guest_dir, name, name, lname, '"module_functions.toml"' if funcs else "",
                   "function_table_base = 0x%08x\n" % table if p["table"] == "manifest" else ""))
    log("codegen (%s)…" % p["title"])
    r = subprocess.run([p["codegen"], "-f", "codegen", "manifest.toml"], cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
    open(os.path.join(work, "codegen.log"), "w").write(r.stdout + r.stderr)
    gen = os.path.join(work, "generated", lname)
    if r.returncode or not os.path.exists(os.path.join(gen, "sources.cmake")):
        raise ModuleBuildError("codegen failed: %s" % (r.stdout + r.stderr).strip().splitlines()[-1:])
    init_h = glob.glob(os.path.join(glob.escape(gen), "*_pch.h")) + glob.glob(os.path.join(glob.escape(gen), "*_init.h"))
    text = "".join(open(h).read() for h in init_h)
    m = re.search(r"#define REX_IMAGE_BASE (0x[0-9A-Fa-f]+)", text)
    if not m or int(m.group(1), 16) != image_base:
        raise ModuleBuildError("codegen placed the image elsewhere (%s)" % (m and m.group(1)))
    code = int(re.search(r"#define REX_CODE_SIZE (0x[0-9A-Fa-f]+)", text).group(1), 16)
    if (code + 0x10000) * 2 > 0x100000 - TABLE_OFFSET:
        raise ModuleBuildError("the module's code is too large for a clone slot")
    if p["table"] == "manifest":   # (codegen put the manifest's base into <name>_pch.h: it must be the clone's)
        m = re.search(r"#define REX_FUNCTION_TABLE_BASE (0x[0-9A-Fa-f]+)", text)
        if not m or int(m.group(1), 16) != table:
            raise ModuleBuildError("codegen placed the call table elsewhere (%s)" % (m and m.group(1)))
    if p["table"] == "pch":
        h = glob.glob(os.path.join(glob.escape(gen), "*_pch.h"))[0]
        t = open(h).read()
        t2 = re.sub(r"#define REX_FUNCTION_TABLE_BASE 0x[0-9A-Fa-f]+ull", "#define REX_FUNCTION_TABLE_BASE 0x%Xull" % table, t)
        if t2 == t:
            raise ModuleBuildError("no REX_FUNCTION_TABLE_BASE in %s" % os.path.basename(h))
        open(h, "w").write(t2)
    sources = re.findall(r"\$\{CMAKE_CURRENT_LIST_DIR\}/(\S+\.cpp)", open(os.path.join(gen, "sources.cmake")).read())
    sdk_image = None   # (OpenHoD: what its SDK asks of a library, fixed ones too: they hold the same PPCImage)
    if profile == "hodfork":
        try:
            sdk_image = relocmodule.headers_sdk_image(p.get("sdk_include") or os.path.join(os.path.dirname(os.path.dirname(p["codegen"])), "include"))
        except relocmodule.RelocError as ex:
            raise ModuleBuildError("the module can't be built: %s" % ex)
    if sites:
        try:
            sources = relocmodule.patch_generated(gen, sources, sites, sdk_image or 1)
        except relocmodule.RelocError as ex:
            raise ModuleBuildError("the module can't be built for any slot: %s" % ex)
    steps = []   # (what a base's own per-call steps need for other frame rates than 60: framesteps.py)
    if base and base_image and profile == "hodfork":
        try:
            steps = framesteps.apply(gen, sources, base, base_image, image_base, ENGINE_DIR)
        except framesteps.StepError as ex:
            raise ModuleBuildError("the clone's own steps can't follow the frame rate: %s" % ex)
    ref = reference_commands(p)
    if p.get("ref_extra_sources"):
        if not ref["extra_sources"]:
            raise ModuleBuildError("the reference module %s has no SDK sources of its own (its host allocation stub)"
                                   % ref["module"])
        sources = sources + ref["extra_sources"]
    sources = sources + steps
    env = dict(msvc_env(p))
    compiler = ref["compiler"]
    if not compiler:
        raise ModuleBuildError("no compiler in the rule %s" % ref["compile_rule"][:120])
    comp = ref["comp"]
    defines = module_defines(comp["DEFINES"], ref["module"], host, table if p["table"] == "define" else None)
    includes = _remap(_ninja_unescape(comp["INCLUDES"]), p)
    includes = replace_gen_include(includes, ref["gen_dir"], gen)
    if gen.replace("\\", "/") not in includes:
        raise ModuleBuildError("the reference module's include folder was not found in its flags")
    flags = _strip_pch(_ninja_unescape(comp["FLAGS"])) + _prefix_maps(p)
    objdir = os.path.join(work, "obj")
    os.makedirs(objdir)
    # The AI engine (tools/enemyai): it takes over the clone's think (a strong definition of the generated weak
    # sub_X) and runs the AI the install writes into the clone's AI area.
    engine_defs = ""
    if base and base_image and base in enemyclone.THINK:
        think = enemyclone.THINK[base] - base_image + image_base
        if not re.search(r"DEFINE_REX_FUNC\(sub_%08X\)" % think, "".join(open(os.path.join(gen, s)).read() for s in sources)):
            raise ModuleBuildError("the clone's think function sub_%08X is not in its generated code" % think)
        header = os.path.basename(glob.glob(os.path.join(glob.escape(gen), "*_init.h"))[0])
        engine_defs = (' -DHODAI_HEADER=\\"%s\\" -DHODAI_THINK=sub_%08X -DHODAI_THINK_IMP=__imp__sub_%08X '
                       '-DHODAI_AI_AREA=0x%08Xu -DHODAI_BASE_BOX=%d -DHODAI_BOX_IN_THINK=%d -I"%s"'
                       % (header, think, think, image_base + enemyclone.AI_OFFSET, enemyclone.COLLISION.get(base, 0),
                          int(base in enemyclone.COLLISION_IN_THINK),
                          ENGINE_DIR.replace("\\", "/")))
        engine_defs += box_defines(base, scale)
        # its AI's times (waits, limits) follow the game's frame time: hodai_fs_frames, framesteps.SOURCE
        engine_defs += " -DHODAI_FRAMES=1"
        if not steps:
            sources = sources + [os.path.join(ENGINE_DIR, framesteps.SOURCE)]
        # its flip convention (enemyclone.FLIP: six bases' art faces right)
        engine_defs += " -DHODAI_FLIP_LEFT=%d -DHODAI_FLIP_RIGHT=%d" % enemyclone.flip_of(base)
        # its own code never turns its body (enemyclone.NO_FLIP): the engine flips nothing, keeps the AI's side
        engine_defs += " -DHODAI_NO_FLIP=%d" % int(base in enemyclone.NO_FLIP)
        # the Fuma trio: the engine finds their partners where their own setup can't (enemyclone.FUMA_TRIO)
        if base in enemyclone.FUMA_TRIO:
            engine_defs += " -DHODAI_FUMA=%d" % enemyclone.FUMA_TRIO[base]
        # fixed stage x in its own AI, mapped to the clone's room for each think (enemyclone.ROOM_X: Ryukotsuki)
        if base in enemyclone.ROOM_X:
            engine_defs += " -DHODAI_ROOM_X=%d -DHODAI_ROOM_X_IMAGE=0x%08Xu" % (enemyclone.ROOM_X[base], image_base)
        # its own code keeps it hidden until the fight starts (enemyclone.START_HIDDEN): so does "Only my AI"
        if base in enemyclone.START_HIDDEN:
            engine_defs += " -DHODAI_START_HIDDEN=1"
        # the AI can start its own states (enemyclone.OWN_STATE: `own state N`, the engine's kind for this base)
        if base in enemyclone.OWN_STATE:
            engine_defs += " -DHODAI_OWN_STATE=%d" % enemyclone.OWN_STATE[base]
        # its states that end only where it gets to: the AI's moves wait there (enemyclone.OWN_TRIPS)
        if base in enemyclone.OWN_TRIPS:
            engine_defs += " -DHODAI_OWN_TRIPS=%d" % enemyclone.OWN_TRIPS[base][0]
        engine_defs += hit_record_defines(base) + touch_flags_define(base)
        engine_defs += own_function_defines(base, base_image, image_base, gen, sources)
        # a clone made a boss (its getter answers 1, enemyclone.clone_fixes): the engine sends the boss events its own
        # code never does (HODAI_MADE_BOSS: boss start, and defeat, which clears the stage)
        if boss is True and base not in _boss_bases():
            engine_defs += " -DHODAI_MADE_BOSS=1"
        if sites:
            engine_defs = relocmodule.patch_defines(engine_defs, image_base)
        sources = sources + [os.path.join(ENGINE_DIR, "hodai_engine.cpp")]
        try:
            engine_defs += moduletarget.engine_flags(p)
        except moduletarget.TargetError as ex:
            raise ModuleBuildError(str(ex)) from None
    extra_flags = ""
    if ex_["functions"]:   # (each must be in the generated code: the extra code's table entries need them)
        code_text = "".join(open(os.path.join(gen, s), encoding="utf-8", errors="replace").read()
                            for s in sources if not os.path.isabs(s))
        lost = ["0x%08X (%s)" % (a, w) for a, w in ex_["functions"]
                if not re.search(r"DEFINE_REX_FUNC\(sub_%08X\)" % a, code_text)]
        del code_text
        if lost:
            raise ModuleBuildError("codegen did not make %s" % ", ".join(lost))
    if ex_["sources"]:
        header = os.path.basename((glob.glob(os.path.join(glob.escape(gen), "*_init.h")) or [""])[0])
        if not header:
            raise ModuleBuildError("codegen made no *_init.h for the extra sources")
        extra_flags = "".join(' -I"%s"' % d.replace("\\", "/") for d in ex_["includes"])
        if ex_["header_define"]:
            extra_flags += ' -D%s=\\"%s\\"' % (ex_["header_define"], header)
        sources = sources + ex_["sources"]
    log("compiling %d sources…" % len(sources))

    def compile_one(src):
        obj = os.path.join(objdir, os.path.basename(src) + ".obj")
        extra = engine_defs if src.endswith("hodai_engine.cpp") else extra_flags if src in ex_["sources"] else ""
        cmd = '%s %s%s %s %s -o "%s" -c "%s"' % (compiler, defines, extra, includes, flags, obj, os.path.join(gen, src))
        rr = moduletarget.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=work)
        if rr.returncode:
            raise ModuleBuildError("compile of %s failed:\n%s" % (src, (rr.stderr or rr.stdout)[-2000:]))
        return obj

    with concurrent.futures.ThreadPoolExecutor(max(2, min(8, (os.cpu_count() or 4) // 2))) as ex:
        objs = list(ex.map(compile_one, sources))
    link = ref["link"]
    library_ = modulelib.library_file(host, target)
    dll = os.path.join(work, library_)
    cmd = moduletarget.link_command(p, compiler, link, dll, objs, work, host, _ninja_unescape, _remap, PDB_NAME_ONLY)
    log("linking…")
    rr = moduletarget.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=moduletarget.link_folder(p, work))
    if rr.returncode or not os.path.exists(dll):
        raise ModuleBuildError("link failed:\n%s" % (rr.stderr or rr.stdout)[-2000:])
    with open(dll, "rb") as f:   # (it is shared with other people: nothing of this machine may be left in it)
        blob = f.read()
    left = private_hits(blob)
    if left:
        raise ModuleBuildError(leak_message(blob, left))
    if target == moduletarget.DEFAULT:
        imports = runtime_imports(dll, p.get("runtime_prefix", "rexruntime"))
    else:
        try:
            imports = moduletarget.imports(dll, p, compiler, link, _ninja_unescape)
        except ValueError as ex:
            raise ModuleBuildError(str(ex)) from None
    os.makedirs(out_dir, exist_ok=True)
    jp = os.path.join(out_dir, name + "." + key + ".json")
    if os.path.exists(jp):   # (the description goes first, so an interrupted rebuild never pairs a new DLL with it)
        os.remove(jp)
    shutil.copyfile(dll, os.path.join(out_dir, library_))
    info = {"name": name, "profile": key, "guest_path": "%s/%s.dll" % (guest_dir, lname), "pe_name": lname + ".dll",
            "library": library_, "image_base": "0x%08X" % image_base, "table_base": "0x%08X" % table,
            "code_size": "0x%X" % code, "runtime_imports": imports,
            "layout": enemyclone.LAYOUT,
            "engine": engine_version(),   # (which AI engine sources it was built from)
            "built_here": True}   # (not out of a shared file: customenemies.module_profiles)
    if base:   # (the enemy it was cloned from: levelmodules.misfit)
        info["base"] = base
    if target != moduletarget.DEFAULT:
        info["target"] = target
    if sites:   # (its image_base is only the base its file is stored at)
        info.update(relocatable=True, layout=relocmodule.LAYOUT)
    if sdk_image is not None:
        info[relocmodule.INFO_KEY] = sdk_image
    if boss is not None:   # (the stage's boss or not, unlike its base: customenemies checks it matches the level's)
        info["boss"] = bool(boss)
    if float(scale) != 1:   # (its body boxes were built scaled: customenemies checks it matches the level's art.scale)
        info["scale"] = float(scale)
    if ex_["sources"] or ex_["functions"]:   # (only then: other modules' descriptions stay as before)
        info["extra_sources"] = [os.path.basename(s) for s in ex_["sources"]]
        info["extra_functions"] = ["0x%08X" % a for a, _ in ex_["functions"]]
        info["ai_engine_built_in"] = bool(engine_defs)
    with open(os.path.join(out_dir, name + "." + key + ".json"), "w") as f:
        json.dump(info, f, indent=1)
    try:
        os.remove(os.path.join(work, BUSY))
    except OSError:
        pass
    return info


# ------------------------------------------------------------------------------------------------ privacy
# (lld-link names the PDB in the debug directory by its full path; %_PDB% is its file name alone. Without /DEBUG
# (the older PC build's flags have no -g) there is no debug directory and the option changes nothing.)
PDB_NAME_ONLY = "-Xlinker /PDBALTPATH:%_PDB% "


def _prefix_maps(p=None):
    """Compile flags that write "." for this machine's folders wherever a path lands in the library (__FILE__ in
    asserts and log lines, debug info): the user folder first, the repository (the tools' folder) after it, so the files inside each use
    the longest one (clang takes the last map that matches). Each folder in its long form, its 8.3 form and as given:
    cmake names the compiler by the 8.3 form, and the compiled program can see its own folder under 8.3 names
    (C:\\Users\\NAME~1\\...\\HODEDI~1\\tools\\cotmmodule\\src: a player's CotM module kept that path whole, 0.5.4)."""
    if p and p.get("recipe") and not p.get("pc_kit"):   # (on a phone, whose files are never shared and name nobody)
        return ""
    dirs = [os.path.expanduser("~"), ROOT]
    out = []
    for d in dirs:
        d = os.path.normpath(d)
        for base in dict.fromkeys((d, gamepaths.long_path(d), _short_path(d) or d)):
            for form in (base, base.replace("\\", "/")):
                out.append(' "-ffile-prefix-map=%s=."' % form)
    return "".join(dict.fromkeys(out))


def _short_path(p):
    """The 8.3 form of a folder ('' when there is none or it can't be asked)."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(p, buf, 1024)
        return buf.value if 0 < n < 1024 else ""
    except (AttributeError, OSError, ValueError):
        return ""


USER_FOLDER = "the path of your user folder"
USER_NAME = "your Windows user name"
# What ends a folder name in a path: the next separator, the end of the string (NUL, a quote, a line break) or what
# follows a path in a list or a message (; , ) >). Not a space: "\April Smith\" is another folder, and paths with spaces
# are cut there anyway.
NAME_END = r"[\\/\x00\"'\r\n;,)>]"


def _case_forms(s):
    """s as written, upper, lower and case-folded (re.I folds É/é, but not ß/SS)."""
    return dict.fromkeys((s, s.upper(), s.lower(), s.casefold()))


def _path_pattern(p):
    """A regex for the folder p written with \\ or / or doubled \\ or a mix of them, in any of its case forms."""
    lead = r"[\\/]+" if p[:1] in "\\/" else ""   # (a network folder, \\server\share\...)
    parts = [x for x in re.split(r"[\\/]+", p) if x]
    return "|".join(lead + r"[\\/]+".join(re.escape(x) for x in re.split(r"[\\/]+", f) if x)
                    for f in _case_forms("\\".join(parts)))


def _alphabetic(c):
    """A letter of the Latin, Greek or Cyrillic alphabets: one of them alone (ö, É, Ж, Ω) is no more distinctive than
    one English letter (in cp1252, a separator, one byte and a NUL already read as a folder named ö)."""
    return unicodedata.name(c, "").split(" ")[0] in ("LATIN", "GREEK", "CYRILLIC")


def _distinctive(n):
    """Whether a user name is distinctive enough to look for as a folder of any path: 3 letters when it is all ASCII
    (Bob, not TD), 2 when it is in the Latin, Greek or Cyrillic alphabets (Jó, Ян; not ö), 1 in other scripts (翔: one
    character is a word there). Combining accents don't count."""
    letters = [c for c in n if not unicodedata.combining(c)]
    if n.isascii():
        return len(letters) >= 3
    return len(letters) >= (2 if all(c.isascii() or _alphabetic(c) for c in letters) else 1)


def user_names():
    """This PC's user name as Windows has it (USERNAME, the profile folder's name, its 8.3 form, getpass)."""
    home = os.path.normpath(os.path.expanduser("~")).rstrip("\\/")
    short = _short_path(home)
    names = {os.environ.get("USERNAME") or "", os.path.basename(home), os.path.basename(short.rstrip("\\/")) if short else ""}
    try:
        import getpass
        names.add(getpass.getuser())
    except Exception:  # noqa: BLE001
        pass
    return sorted(n for n in names if n)


def private_needles():
    """[(what, regex)] to look for in a file that will be shared, in path context only (a program's own text holds
    plenty of words that are someone's user name: April, Watson, Trace, Engine...):
    - the user folder, wherever it is (USERPROFILE: C:\\Users\\<name> in every language of Windows, or another
      drive): written with \\ or / or doubled \\ or a mix, and its 8.3 form;
    - the user name as a whole folder of a path: right after a \\ or / and followed by another one or by the end of
      the string (NUL, quote, line break, ; , ) >), e.g. "D:\\Builds\\April\\x.h" or "...\\April". Never as a free word,
      and not for names too short to be distinctive (TD, HC, ö would hit random bytes; _distinctive): those rely on
      the user folder. ASCII names count from 3 letters, other Latin, Greek and Cyrillic ones from 2, names in other
      scripts from one character (翔, 田中 are distinctive).
    Both in every case form (_case_forms); private_hits looks for them in each encoding a program can keep a path in."""
    out = []
    home = os.path.normpath(os.path.expanduser("~")).rstrip("\\/")
    short = _short_path(home).rstrip("\\/")
    pats = [_path_pattern(h) for h in sorted({home, short} - {""})
            if len(h) > 2]   # (a home folder that is a drive's root would match every path)
    if pats:   # (C:\Users\April, not C:\Users\Aprilia: another folder)
        out.append((USER_FOLDER, r"(?:%s)(?!\w)" % "|".join(pats)))
    forms = [f for n in user_names() if _distinctive(n) for f in _case_forms(n)]
    if forms:
        out.append((USER_NAME, r"[\\/](?:%s)(?=%s|\Z)" % ("|".join(re.escape(f) for f in dict.fromkeys(forms)), NAME_END)))
    return out


# The tools' own paths in a module (no folder of them is ever the user's), blanked before the user name is looked
# for (not before the user folder, which can't be part of them):
# - Konami's build tree, the PDB path every base DLL has and a clone keeps in its guest image
#   (D:\usr10033146\dcHD\Alucard\dllEnemy\dllFCzombi\xenon\Master\DLL_xxxxx.pdb);
# - guest paths: data/enemy/DLL_xxxxx/p_FCzombi.opd (the clone's sprite folder) and dll/enemy/dll_xxxxx.dll (a module's
#   JSON);
# - the build's work folder (work\enemy_modules\<profile>\DLL_xxxxx\generated\dll_xxxxx\hodmod_init.h: __FILE__),
#   the older trees (recomps\<name>\...) and paths the prefix maps made relative to "." (.\work\..., ./tools/...),
#   the last only at the start of a string (not D:\x\.\April\).
# Any number of separators between folders (enemy_modules\\<name> in a JSON or C string). The blanking stops at a "."
# or ".." folder (work\enemy_modules\x\..\..\April, .\..\April, data/enemy/../April): what follows may not be the tools'.
_SEG = r"(?!\.\.?(?![\w.~+-]))[\w.~+-]+"   # (a folder name, not "." or ".."; + for clang+llvm-20.1.8-...)
OWN_PATHS = re.compile(
    (r"(?<![\w.~+-])(?:"
     r"[A-Za-z]:[\\/]+usr\d+[\\/]+dcHD(?:[\\/]+SEG)+"
     r"|data[\\/]+enemy(?:[\\/]+SEG){1,2}"
     r"|dll[\\/]+enemy[\\/]+SEG"
     r"|work[\\/]+enemy_modules(?:[\\/]+SEG)+"
     r"|recomps[\\/]+\w+(?:[\\/]+SEG)*"
     r")"
     r"|(?<![^\x00\"' \r\n=(;,<])\.[\\/]+SEG(?:[\\/]+SEG)*").replace("SEG", _SEG), re.I)


def _code_pages():
    """Encodings besides UTF-8 and UTF-16 that a program built on this PC can keep its paths in: the ANSI code page
    (cp1252 on western Windows, cp932 Shift-JIS on Japanese Windows...), as Python reports it and as Windows ("mbcs")."""
    out = []
    try:
        import locale
        out.append(locale.getpreferredencoding(False))
    except Exception:  # noqa: BLE001
        pass
    if os.name == "nt":
        out.append("mbcs")
    return out


def _views(blob):
    """The file's bytes read as text in each encoding a path can be in: raw bytes (ASCII), UTF-8, UTF-16LE at either
    offset, and this PC's ANSI code page(s)."""
    views = [blob.decode("latin-1"), blob.decode("utf-8", "replace"),
             blob.decode("utf-16-le", "replace"), blob[1:].decode("utf-16-le", "replace")]
    for enc in _code_pages():
        try:
            v = blob.decode(enc, "replace")
        except (LookupError, ValueError):
            continue
        if v not in views:
            views.append(v)
    return views


def private_hits(blob):
    """What of this machine a file's bytes hold, as ASCII / ANSI (this PC's code page) / UTF-8 or UTF-16LE text in any
    case: [] when nothing."""
    if not blob:
        return []
    needles = private_needles()
    if not needles:
        return []
    views = _views(blob)
    hits = []
    for what, pat in needles:
        rx = re.compile(pat, re.I)
        if any(rx.search(OWN_PATHS.sub("\x01", v) if what == USER_NAME else v) for v in views):
            hits.append(what)
    return hits


# (what ends a path around a hit, for private_found: a NUL, a quote, a line break, a control character, or a
# character Windows never has in a path)
_PATH_STOP = r"\x00-\x1f\"'<>|*?"
FOUND_MAX = 160   # (characters of one path shown)


def _redact(s):
    """A path with this PC's user folder written as %USERPROFILE% and its user name as <user name> (the forms
    private_needles looks for), so a player can paste it in a report."""
    for what, pat in private_needles():
        s = re.sub(pat, "%USERPROFILE%" if what == USER_FOLDER else (lambda m: m.group(0)[0] + "<user name>"), s,
                   flags=re.I)
    return s


def private_found(blob, limit=3):
    """The paths in a file's bytes that hold this machine's user folder or user name, each as the whole path around
    the hit (to the next NUL, quote or line break, at most FOUND_MAX characters) with the private part written as
    %USERPROFILE% / <user name> (_redact): what a build error shows so a report says where the leak is. At most
    `limit` paths, each once; [] when nothing."""
    if not blob:
        return []
    needles = private_needles()
    views = _views(blob)
    out = []
    for what, pat in needles:
        rx = re.compile(pat, re.I)
        for v in views:
            hay = OWN_PATHS.sub("\x01", v) if what == USER_NAME else v
            for m in rx.finditer(hay):
                a = m.start()
                while a > 0 and m.start() - a < FOUND_MAX and not re.match("[%s]" % _PATH_STOP, v[a - 1]):
                    a -= 1
                b = m.end()
                while b < len(v) and b - a < FOUND_MAX and not re.match("[%s]" % _PATH_STOP, v[b]):
                    b += 1
                shown = _redact(v[a:b]).strip()
                if shown and shown not in out:
                    out.append(shown)
                if len(out) >= limit:
                    return out
    return out


def leak_message(blob, left):
    """The build error for a module that still holds this machine's paths (left: private_hits), with where."""
    found = private_found(blob)
    return ("the built module still holds %s (a path the build did not map away), so it was not kept%s" % (
        " and ".join(left), ("; found in: %s. Please report this to the tools' makers (it shows %%USERPROFILE%% and "
                             "<user name> in place of yours)" % "; ".join(found)) if found else ""))


# ------------------------------------------------------------------------------------------------ checks
def hit_record_defines(base):
    """The engine's defines for the attack-rectangle record of `hitbox` on base `base` (enemyclone.HIT_RECORD): its
    flags (HODAI_HIT_FLAGS; left out: the engine copies +476) and its point (HODAI_HIT_PT; left out: -1)."""
    rec = enemyclone.HIT_RECORD.get(base)
    if not rec:
        return ""
    flags, pt = rec
    out = " -DHODAI_HIT_FLAGS=0x%08Xu" % flags if flags is not None else ""
    return out + " -DHODAI_HIT_PT=%d" % pt


def touch_flags_define(base):
    """The engine's define for the attack flags "Only my AI" starts base `base` with (enemyclone.TOUCH_FLAGS), or ""."""
    flags = enemyclone.TOUCH_FLAGS.get(base)
    return " -DHODAI_TOUCH_FLAGS=0x%08Xu" % flags if flags else ""


def engine_version():
    """A short hash of the AI engine's sources (hodai_engine.cpp, hodai_game.h, hodai_vm.h, hodai_sound.h), the tables built into
    it (enemyclone.COLLISION, COLLISION_IN_THINK, FLY_BOX, WALK_BOX, TURN, TURN_PROBE, TURN_S178, TURN_FLIP0,
    PUSH_EFFECT, FLIP, NO_FLIP, THINK, PART_BREAK, FUMA_TRIO, ROOM_X, START_HIDDEN, OWN_STATE, HIT_RECORD), its base's
    own steps by the frame time (hodai_steps.h, hodai_steps.cpp, framesteps.STEPS, FALLS) and the code
    that turns TURN / PUSH_EFFECT / WIDE_POINTS / PARTNER_LINK into its defines (own_function_defines): recorded in each
    module's JSON. Modules built from
    another engine are flagged by the Enemy Maker for a rebuild (enemylib: modules_old_engine), and by Install, Play
    and the Mod Loader (enemyproxy.plan) and the chapter and share pack exports (old_engine_notes).
    Line ends count as LF: a copy whose sources came out with CRLF (a zip, a git checkout with autocrlf) hashes alike."""
    import hashlib
    h = hashlib.sha256()
    for f in ("hodai_engine.cpp", "hodai_game.h", "hodai_vm.h", "hodai_sound.h"):
        with open(os.path.join(ENGINE_DIR, f), "rb") as fh:
            h.update(fh.read().replace(b"\r\n", b"\n"))
    for f in (framesteps.HEADER, framesteps.SOURCE):   # (its base's own steps at other frame rates than 60)
        with open(os.path.join(ENGINE_DIR, f), "rb") as fh:
            h.update(fh.read().replace(b"\r\n", b"\n"))
    h.update(repr(sorted(framesteps.STEPS.items())).encode())
    h.update(repr((sorted(framesteps.FALLS.items()), framesteps.FALL_CODE)).encode())   # (the walkers' drop to their first floor)
    h.update(repr((sorted(enemyclone.COLLISION.items()), sorted(enemyclone.COLLISION_IN_THINK),
                   sorted(enemyclone.FLY_BOX.items()), enemyclone.FLY_BOX_DEFAULT)).encode())   # (built in too)
    h.update(repr(sorted(enemyclone.WALK_BOX.items())).encode())
    h.update(repr((sorted(enemyclone.TURN.items()), sorted(enemyclone.PUSH_EFFECT.items()),
                   sorted(enemyclone.FLIP.items()), enemyclone.FLIP_DEFAULT)).encode())
    h.update(repr((sorted(enemyclone.TURN_PROBE.items()), sorted(enemyclone.TURN_S178),
                   sorted(enemyclone.TURN_FLIP0.items()))).encode())
    h.update(repr((sorted(enemyclone.NO_FLIP), sorted(enemyclone.THINK.items()))).encode())
    h.update(repr(sorted(enemyclone.PART_BREAK.items())).encode())   # (Legion's part break, called in "only my AI")
    h.update(repr(sorted(enemyclone.FUMA_TRIO.items())).encode())   # (the Fuma trio's partner link)
    h.update(repr(sorted(enemyclone.ROOM_X.items())).encode())   # (Ryukotsuki's stage x, mapped to its room)
    h.update(repr(sorted(enemyclone.START_HIDDEN)).encode())   # (bases kept hidden until the fight: HODAI_START_HIDDEN)
    h.update(repr(sorted(enemyclone.OWN_STATE.items())).encode())   # (`own state N`: HODAI_OWN_STATE)
    h.update(repr(sorted((b, t[0]) for b, t in enemyclone.OWN_TRIPS.items())).encode())   # (HODAI_OWN_TRIPS)
    h.update(repr(sorted(enemyclone.EFFECT_PARTS.items())).encode())   # (parts a reveal leaves: HODAI_EFFECT_PARTS)
    h.update("".join(hit_record_defines(b) for b in sorted(enemyclone.HIT_RECORD)).encode())   # (`hitbox` records)
    h.update("".join(b + touch_flags_define(b) for b in sorted(enemyclone.TOUCH_FLAGS)).encode())   # (its touch flags at the start)
    # (the defines' logic: what it passes for every base, as if the clone's code had each function: a change in it
    # changes the modules as much as a table does. Its output, not its source: a compiled build has no source)
    h.update("".join(own_function_defines(b, 0, 0, None, None, has=lambda a: True) for b in sorted(enemyclone.THINK))
             .encode())
    return h.hexdigest()[:12]


def runtime_imports(dll, prefix="rexruntime"):
    """{runtime dll name: [imported symbol]} of a built module (what it needs from rexruntime; prefix "rex": from
    every library of the SDK, as a v0.14 module imports rexkernel.dll, rexppc.dll, rexbase.dll, ...)."""
    return modulelib.imports(dll, prefix)


def runtime_stamp(runtime_path):
    """(TimeDateStamp, SizeOfImage) of a rexruntime dll: what the proxy compares at start."""
    return modulelib.pe_stamp(runtime_path)


def export_names(dll_path):
    """Every exported name of a dll, read from its export directory (pefile stops at 8192; rexruntime has more)."""
    return modulelib.exports(dll_path)


def missing_exports(module_info, runtime_path):
    """Symbols the module imports that the given rexruntime dll does not export ([] = it can load there)."""
    have = export_names(runtime_path)
    want = [s for syms in module_info.get("runtime_imports", {}).values() for s in syms]
    return [s for s in want if s not in have]
