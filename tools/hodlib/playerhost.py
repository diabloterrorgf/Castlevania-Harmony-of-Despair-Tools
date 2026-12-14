"""A game mod's player module: the host library the Mod Loader builds on this PC for a new player module carried by
one of the mod's own packages (the Nathan port's data/player/dllTest12.dll: docs/research/NATHAN_PORT.md §4.4, Q4).

The manifest. A package of the packages block (hodlib/modpackage.py) asks for it with one more key:

  "packages": [{"id": "nathan", ..., "player_module": {"dll": "data/player/dllTest12.dll",
                                                       "guest": "data/player/dlltest12.dll"}}]

  dll    the module's file in the package (data/player/<name>.dll, as the package carries it: its own file or one a
         make recipe makes); its name, in any case, is the guest path's file name (the game's file names are case
         insensitive);
  guest  the guest path the game loads it from: a seat's, "data/player/dlltest<seat>.dll" for seat 12-15
         (hodlib/playermodule.seat_constants; docs/research/CHARACTER_SLOTS_DESIGN.md §4). Its number is the seat the
         module was built for (its image base, its id function); 12 is Nathan's (Simon's dllSimon.dll rebased to
         0x836C0000). Anything else is refused. The HoD proxy registers seat 12 in every dev build (PROXY_MARK,
         PROXY_MARK_OLD) and seats 13-15 only in builds with PROXY_MARK_SEATS (proxy_ready).
  code   optional: the tools' own module code compiled over the generated functions, by name (CODE). Only "nathan":
         tools/nathanmodule (Nathan's DSS), whose extra() reads the headers generated for this package from
         headers_dir(mod id, package id): whatever makes them (the package's art build) writes them there before the
         package is installed. Its sources and headers go into the cache key (extra_digest), and so do
         playermodule.py, enemymodule.py and the file of its patch function (nathanmodule.py: build_step_files;
         without code, the key still has playermodule.py's and enemymodule.py's).

parse() checks the block (modpackage.parse keeps it as spec["player_module"]: None without one). A player module is
native code built here from the package's guest code, so only the mods that come with the tools may carry one
(hodmods.Mods.scan says why otherwise), and only with a HoD proxy that registers it (proxy_ready).

The build. playermodule.build("wrexxial", ...) picks the development checkout when its build tree is there, else the
clone kit set up for the game in use (enemymodule.profile; hodlib/clonekit.py). The result is cached here
(work/player_modules/built/<key>/: the library, playermodule's description and entry.json), keyed by the SHA-256 of
the module file and the builder (checkout or kit and its release) and the game runtime's build (time stamp and size).
A cached library is used for a module file with the same SHA-256 when every function it imports is exported by the
game's rexruntime.dll (as hodlib/enemyproxy.py checks the enemy modules), also after the kit is gone. place() copies
it into the installed package (<package>/hodmods/wrexxial/, its description naming the module file's SHA-256) and lets
it in (enemyproxy.approve_files); enemyproxy.sync then copies it next to the game and lists it with exactly its
seat's line (playermodule.seat_constants(seat)["modules_line"]). Every name (library, description, cache entry) is
the seat's, so up to four seats' modules live side by side; the cache entry records the seat too.

Character hosts (piece H3 of docs/research/CHARACTER_HOST_DESIGN.md): a markup character's seat runs a clone of the
player's own copy of a template's official module, made by tools/charhost/build.py and built and cached here per
(seat, template): hosts_of_mod, ensure_host, pending_host, status (the "character hosts" section).

Builds take minutes, so ensure() runs them in the background (one per module file at a time) and says "building";
the Mod Loader's start waits for "ready". A build is made at most once per run for the same inputs: one the check
refuses is said, never built again in that run (the loop guard, _again; 0.10.0 built a refused one forever).
Without a usable cached library and without a builder the mod's status is "needs-clone-building" (status()): the
Enemy Maker's Set up clone building… (KIT_URL) makes the kit.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import threading
import time
import uuid

from . import library, playermodule

KEY = "player_module"
PROFILE = "wrexxial"


def profiles():
    """The profiles a player module may be built for here: Wrexxial's."""
    return (PROFILE,)


def profile_for(runtime):
    """The profile whose libraries load with the game's runtime `runtime` (runtime_of): one of profiles(), else
    Wrexxial's."""
    from . import enemyproxy
    prof = enemyproxy.RUNTIMES.get(os.path.basename(runtime or "").lower())
    return prof if prof in profiles() else PROFILE
FIELDS = ("dll", "guest")
OPTIONAL = ("code",)
CODE = {"nathan": ("nathanmodule", "nathanmodule")}   # (name -> (package under tools/, module): its extra(headers))
# (Dana's ported module code is not in a release: hodlib/proxyrelease.DANA_PACKAGES, user 2026-12-01. A mod naming it
#  is refused with this, before anything is built.)
NOT_SHIPPED = ("this mod needs compiled module code (%s) that these tools don't ship: the released tools carry no "
               "compiled mod code (use a version of the mod made without it)")
DLL_RE = re.compile(r"^data/player/[A-Za-z0-9_]{1,40}\.dll\Z")
STORE = os.path.join(library.ROOT, "work", "player_modules")
CACHE = os.path.join(STORE, "built")
WORK = os.path.join(STORE, "loader_work")     # (the build folder; never holds the outputs: playermodule.build)
HEADERS = os.path.join(STORE, "headers")       # (<mod id>/<package id>/: a package's generated headers, for its code)
ENTRY = "entry.json"
GUEST = "guest.dll"   # (a character host's cache entry: the clone its library was built from)
HOST_FIELDS = ("host", "template_sha256", "host_key")
STATUS = "needs-clone-building"
KIT_URL = "http://localhost:8765/enemies#clone-kit"   # (the editor's Enemy Maker; #clone-kit opens its kit dialog)
KIT_HINT = ("in the level editor's Enemy Maker, press Set up clone building… (it gets Wrexxial's release build tools, "
            "with a question before each download), then come back")
PROXY_MARK = b"hodplayermodule dlltest12\0"   # (the explicit mark the HoD proxy's dev (hub) builds carry, whole and
# NUL-terminated in .rdata, matched as hodmods.Mods.REDIRECT_MARK is; release builds have none)
PROXY_MARK_SEATS = b"hodplayermodule dlltest12-15\0"   # (builds that register all four seats' modules,
# data/player/dlltest12.dll .. dlltest15.dll, each with its own PE and library name: CHARACTER_SLOTS §4, piece S5)
PROXY_MARK_OLD = ("modules\\" + playermodule.LIBRARY).encode()   # (older dev builds without the mark: hodproxy.cpp
# read_modules' library path. Not the guest path: the compiler keeps that one in pieces)


class PlayerHostError(ValueError):
    """A player_module block that is not valid, or a host library that can't be made or placed."""


def code_module(pm):
    """The block's module code (its CODE entry, imported). Raises PlayerHostError (NOT_SHIPPED) when these tools don't
    have that package, as a release doesn't; any other import error is raised as it is."""
    import importlib
    pkg, mod = CODE[pm["code"]]
    try:
        return importlib.import_module("%s.%s" % (pkg, mod))
    except ModuleNotFoundError as e:
        if e.name in (pkg, "%s.%s" % (pkg, mod)):
            raise PlayerHostError(NOT_SHIPPED % pm["code"]) from None
        raise


class PackageGone(PlayerHostError):
    """place(): the package was taken out (its 000info is gone), so nothing is put there."""


# ------------------------------------------------------------------------------------------------ the manifest
def parse(block, package_id=""):
    """The player_module block of a package checked -> {"dll", "guest", "code"}, or None when there is none ("code":
    None without one). The guest path names the seat (seat_of). The result parses again as it is (modpackage keeps
    it). Raises PlayerHostError."""
    if block is None:
        return None
    what = "package %s: player_module" % package_id if package_id else "player_module"
    if not isinstance(block, dict) or not set(FIELDS) <= set(block) <= set(FIELDS + OPTIONAL):
        raise PlayerHostError("%s: {dll, guest, code (optional)}" % what)
    code = block.get("code")
    if code is not None and (not isinstance(code, str) or code not in CODE):
        raise PlayerHostError("%s: code is one of %s (the tools' own module code)" % (what, ", ".join(sorted(CODE))))
    dll, guest = block["dll"], block["guest"]
    seat = playermodule.seat_of_guest(guest)
    if seat is None or guest != playermodule.seat_constants(seat)["guest_path"]:
        raise PlayerHostError("%s: guest must be a character seat's, data/player/dlltest12.dll .. dlltest15.dll (the "
                              "player modules the HoD proxy registers)" % what)
    if not isinstance(dll, str) or not DLL_RE.match(dll) or dll.lower() != guest:
        raise PlayerHostError("%s: dll is the module's file in the package, data/player/<file>, the guest path's file "
                              "name in any case (%s)" % (what, guest))
    if code is not None and seat != playermodule.NATHAN_SEAT:   # (Nathan's code names seat 12's addresses: S9)
        raise PlayerHostError("%s: code %s is for seat %d's module only" % (what, code, playermodule.NATHAN_SEAT))
    return {"dll": dll, "guest": guest, "code": code}


def seat_of(pm):
    """The seat of a checked player_module block: its guest path's (12-15)."""
    seat = playermodule.seat_of_guest(pm.get("guest"))
    if seat is None:
        raise PlayerHostError("player_module: %r is not a seat's guest path" % (pm.get("guest"),))
    return seat


def for_seat(pm, seat):
    """The checked block `pm` moved to seat `seat` (this start's seat of its character, when its package is built per
    seat): its guest path and module file name become that seat's. Raises PlayerHostError for a block whose module
    code is for another seat."""
    sc = playermodule.seat_constants(seat)
    if pm.get("code") and seat != playermodule.NATHAN_SEAT:
        raise PlayerHostError("its module code (%s) is for seat %d only" % (pm["code"], playermodule.NATHAN_SEAT))
    return dict(pm, guest=sc["guest_path"], dll="data/player/dllTest%d.dll" % seat)


def of_mod(manifest):
    """[(package spec, its checked player_module)] of a parsed .hodmod manifest (hodmod.Patch.m)."""
    out = []
    for spec in (manifest or {}).get("packages") or []:
        if isinstance(spec, dict) and spec.get(KEY) is not None:
            out.append((spec, parse(spec[KEY], spec.get("id", ""))))
    return out


def check_files(pm, files):
    """The assembled package's files ({path: bytes}) hold the module file. Raises PlayerHostError."""
    if pm["dll"] not in files:
        raise PlayerHostError("its package has no %s (its player module)" % pm["dll"])


# ------------------------------------------------------------------------------------------------ module code
def headers_dir(mod_id, package_id):
    """Where a package's generated headers go for its module code (work/player_modules/headers/<mod>/<package>)."""
    for v in (mod_id, package_id):
        if not isinstance(v, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", v):
            raise PlayerHostError("bad mod or package id %r" % (v,))
    return os.path.join(HEADERS, mod_id, package_id)


def extra_for(pm, mod_id, package_id):
    """playermodule.build's `extra` for the block's code (None without code). Raises PlayerHostError when the code or
    its headers are missing."""
    if not pm.get("code"):
        return None
    try:
        return code_module(pm).extra(headers_dir(mod_id, package_id))
    except PlayerHostError:
        raise
    except Exception as e:  # noqa: BLE001  (missing code or headers: said)
        raise PlayerHostError("its module code (%s) can't be built: %s" % (pm["code"], e)) from None


def code_missing(pm):
    """Why the block's module code is not in these tools ("": it is, or it has none): its C++ sources (the code's
    SOURCES and SRC folder), which clone building compiles on this PC."""
    if not pm.get("code"):
        return ""
    pkg = CODE[pm["code"]][0]
    try:
        m = code_module(pm)
    except PlayerHostError as e:   # (a release: the code is not shipped)
        return str(e)
    except Exception as e:  # noqa: BLE001
        return "its module code (%s) is not in these tools (%s): reinstall the tools" % (pm["code"], e)
    gone = [os.path.basename(s) for s in getattr(m, "SOURCES", ()) if not os.path.isfile(s)]
    src = getattr(m, "SRC", None)
    if src and not os.path.isdir(src):
        gone.append("%s/%s" % (pkg, os.path.basename(src)))
    return ("its module code (%s) is not in these tools (%s is missing): reinstall the tools"
            % (pm["code"], ", ".join(gone))) if gone else ""


def build_step_files(extra):
    """The Python files whose code shapes a build with `extra` (or without: None): hodlib/playermodule.py (the build
    steps), hodlib/enemymodule.py (the machinery they run: profiles, flags, defines) and the file of its patch
    function (nathanmodule.py's patch_stubs: the codegen byte patch), so a change there makes a new cache key
    (extra_digest)."""
    import inspect
    from . import enemymodule
    out = [inspect.getsourcefile(m) or m.__file__ for m in (playermodule, enemymodule)]
    fn = (extra or {}).get("patch")
    if fn is not None:
        try:
            f = inspect.getsourcefile(fn)
        except TypeError:   # (a builtin or C function: no source file)
            f = None
        if f and os.path.normcase(os.path.abspath(f)) not in {os.path.normcase(os.path.abspath(x)) for x in out}:
            out.append(f)
    return out


def _step_file_digest(f):
    """A build step file's part of the key: its contents' SHA-256, or, in the compiled program (its Python is inside
    hodtools.exe: no .py file beside it), the tools' version in its place, which changes with every release. The
    compiled program always uses the version: a .py file left beside it (an old hotfix) is not the code it runs."""
    if "__compiled__" in globals():   # (Nuitka sets it in every compiled module)
        from .version import VERSION
        return hashlib.sha256(b"compiled " + VERSION.encode()).digest()
    try:
        with open(f, "rb") as fh:
            return hashlib.sha256(fh.read()).digest()
    except OSError:
        from .version import VERSION
        return hashlib.sha256(b"compiled " + VERSION.encode()).digest()


def extra_digest(extra):
    """SHA-256 of what an `extra` compiles (its sources, every file in its include folders, its define, function list
    and patch function's name) and of the build steps' own code (build_step_files): part of the cache key, so a change
    in any of them forces a new build. Without extra (a player module with no code of its own): the build steps'
    code alone. A source the build compiles must be there (OSError otherwise); the build steps' own files may be
    missing (the compiled program: _step_file_digest)."""
    h = hashlib.sha256()
    if not extra:
        for f in build_step_files(None):
            h.update(os.path.basename(f).encode() + b"\0")
            h.update(_step_file_digest(f))
        return h.hexdigest()
    files = list(extra.get("sources") or [])
    for d in extra.get("includes") or []:
        for base, _dirs, names in sorted(os.walk(d)):
            files += [os.path.join(base, n) for n in sorted(names) if not n.endswith(".pyc")]
    for f in files:
        h.update(os.path.basename(f).encode() + b"\0")
        with open(f, "rb") as fh:
            h.update(hashlib.sha256(fh.read()).digest())
    for f in build_step_files(extra):
        h.update(os.path.basename(f).encode() + b"\0")
        h.update(_step_file_digest(f))
    fn = extra.get("patch")
    h.update(repr((extra.get("header_define"), [list(x) for x in extra.get("functions") or ()],
                   getattr(fn, "__module__", None), getattr(fn, "__qualname__", None))).encode())
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------ helpers
def _sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def runtime_of(exe):
    """The game's runtime next to its exe, or None: Wrexxial's rexruntime.dll (a runtime of profiles(), the profiles
    a player module builds for: profile_for)."""
    from . import enemyproxy, gamepaths
    try:
        gx = gamepaths.game_exe(exe) if exe else None
    except Exception:  # noqa: BLE001
        gx = exe
    name, prof = enemyproxy.runtime_of(gx)
    return os.path.join(os.path.dirname(gx), name) if prof in profiles() else None


def runtime_key(runtime):
    from . import enemymodule
    ts, size = enemymodule.runtime_stamp(runtime)
    return "%08X%08X" % (ts, size)


def usable_with(lib, runtime):
    """'' when the library `lib` loads with the game's runtime (every function it imports from rexruntime.dll is
    exported there), else why not."""
    from . import enemyproxy
    if not enemyproxy.can_read_pe():
        return ""   # (no pefile in this Python: the library can't be checked, which is no fault of the library)
    rt = os.path.basename(runtime).lower()
    prof = profile_for(runtime)
    prefix = enemyproxy.IMPORT_PREFIX.get(prof)
    imp = enemyproxy._imports(lib, prefix) if prefix else enemyproxy._imports(lib)
    if not imp or (enemyproxy.foreign_runtime(imp, prof) if prefix else any(k.lower() != rt for k in imp)):
        return "it is damaged or built for another recomp"
    lacking = []
    for k, v in imp.items():
        f = runtime if k.lower() == rt else os.path.join(os.path.dirname(runtime), k)
        have = enemyproxy._exports(f) if os.path.isfile(f) else set()
        lacking += [s for s in v if s not in have]
    if lacking:
        return "it was built for another version of the game's runtime (%d functions missing)" % len(lacking)
    return ""


_PROXY = {"key": None, "val": False}


def proxy_ready(proxy=None, seat=12):
    """Whether the tools' HoD proxy registers seat `seat`'s player module: seat 12 in its dev builds (PROXY_MARK, or
    PROXY_MARK_OLD in older ones, or PROXY_MARK_SEATS), seats 13-15 only in those with PROXY_MARK_SEATS."""
    from . import enemyproxy
    proxy = proxy or enemyproxy.PROXY
    try:
        st = os.stat(proxy)
        key = (proxy, st.st_size, st.st_mtime_ns)
        if _PROXY["key"] != key:
            with open(proxy, "rb") as f:
                b = f.read()
            _PROXY.update(key=key, val=(PROXY_MARK in b or PROXY_MARK_OLD in b or PROXY_MARK_SEATS in b,
                                        PROXY_MARK_SEATS in b))
        return _PROXY["val"][0] if seat == playermodule.NATHAN_SEAT else _PROXY["val"][1]
    except OSError:
        return False


_BUILDER = {"t": 0.0, "key": None, "val": None}


def builder(fresh=False, prof=None):
    """(profile, '') when this PC can build the host library for the profile `prof` (default Wrexxial's: the
    development checkout's build tree, or a clone kit that fits the game in use), else
    (None, why). Kept 10 s (the loader's page asks every few seconds)."""
    from . import enemymodule
    prof = prof or PROFILE
    key = (os.environ.get("HOD_CLONEKIT"), prof)
    if not fresh and _BUILDER["key"] == key and time.time() - _BUILDER["t"] < 10:
        return _BUILDER["val"]
    try:
        why = enemymodule.available(prof)
        val = (enemymodule.profile(prof), "") if not why else (None, why)
    except Exception as e:  # noqa: BLE001  (a damaged kit.json, exe...: no builder, and why)
        val = (None, "clone building could not be checked (%s)" % e)
    _BUILDER.update(t=time.time(), key=key, val=val)
    return val


def builder_for(runtime, fresh=False):
    """builder() for the profile of the game's runtime (profile_for): Wrexxial's called as before, another by name."""
    prof = profile_for(runtime)
    return builder(fresh=fresh) if prof == PROFILE else builder(fresh=fresh, prof=prof)


# ------------------------------------------------------------------------------------------------ the cache
def _entries(cache=None):
    cache = cache or CACHE
    out = []
    for d in sorted(os.listdir(cache)) if os.path.isdir(cache) else []:
        if ".tmp-" in d:
            continue
        try:
            with open(os.path.join(cache, d, ENTRY), encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(e, dict) and isinstance(e.get("dll_sha256"), str) and isinstance(e.get("library_sha256"), str):
            out.append((os.path.join(cache, d), e))
    return out


def cache_key(dll_sha, source, tag, runtime, extra_sha=None, seat=12, prof=PROFILE):
    """The cache folder name: the module file's SHA-256 (first 16), its module code's (extra_digest, first 8), the
    seat (13-15 only: seat 12's names are as before seats), the builder (checkout, or the kit's release; another
    profile's: "<profile>-checkout") and the game runtime's build."""
    who = "checkout" if source == "root" else "kit-%s" % (tag or "unknown")
    if prof != PROFILE:
        who = "%s-%s" % (prof, who)
    return "%s%s%s-%s-%s" % (dll_sha[:16], "-x" + extra_sha[:8] if extra_sha else "",
                             "" if seat == playermodule.NATHAN_SEAT else "-s%d" % seat, who, runtime_key(runtime))


ANY = object()


def find(runtime, dll_sha=None, mod=None, cache=None, extra_sha=ANY, seat=12):
    """The cached build of seat `seat` usable with the game's `runtime` -> (folder, entry), or None: for the module
    file `dll_sha` (and module code `extra_sha`, when given: None for none); or, without it (the mod's package not
    installed yet), the newest one recorded for `mod` (its id and version). One whose runtime build is the game's comes
    first. An entry without a seat is seat 12's (Nathan's, built before seats)."""
    now = runtime_key(runtime)
    best = []
    for folder, e in _entries(cache):
        if dll_sha and e["dll_sha256"] != dll_sha:
            continue
        if extra_sha is not ANY and e.get("extra_sha256") != extra_sha:
            continue
        if not dll_sha and (not mod or e.get("mod") != list(mod)):
            continue
        if e.get("seat", playermodule.NATHAN_SEAT) != seat or (e.get("profile") or PROFILE) != profile_for(runtime):
            continue
        lib = os.path.join(folder, playermodule.seat_constants(seat)["library"])
        try:
            if not os.path.isfile(lib) or _sha_file(lib) != e["library_sha256"] or usable_with(lib, runtime):
                continue
        except OSError:
            continue
        best.append((e.get("runtime") == now, e.get("made", 0), folder, e))
    if not best:
        return None
    best.sort(key=lambda x: (x[0], x[1]))
    return best[-1][2], best[-1][3]


def build(dll_path, runtime, mod=None, cache=None, work=None, log=print, profile=None, extra=None, seat=12,
          id_vtable=None, host=None):
    """Build seat `seat`'s host library of the module file `dll_path` for the game's `runtime` into the cache ->
    (folder, entry). `mod`: (mod id, version) recorded with it; `extra`: module code (extra_for); `id_vtable`: the
    RVA of the module's player vtable for its id function (default: Simon's, playermodule.ID_VTABLE_RVA; a clone of
    another official module passes playermodule.find_id_vtable's); `host`: a character host's host_info(t, seat)
    (charhost build: the module file is the clone, kept in the entry as GUEST so ensure_host can put it in a package,
    and the entry records the template and host_key). Raises PlayerHostError (no builder) or the build's error."""
    sc = playermodule.seat_constants(seat)
    prof = profile_for(runtime)
    if profile is None:
        profile, why = builder_for(runtime, fresh=True)
        if not profile:
            raise PlayerHostError("needs clone building: %s" % why)
    cache = cache or CACHE
    with open(dll_path, "rb") as f:
        data = f.read()
    dll_sha = hashlib.sha256(data).hexdigest()
    xs = extra_digest(extra)
    if host is not None and (not isinstance(host, dict) or set(host) != set(HOST_FIELDS)):
        raise PlayerHostError("host: {%s}" % ", ".join(HOST_FIELDS))
    final = os.path.join(cache, cache_key(dll_sha, profile.get("source"), profile.get("tag"), runtime, xs, seat, prof)
                         + ("-h%s" % host["host_key"][:8] if host else ""))
    tmp = "%s.tmp-%s" % (final, uuid.uuid4().hex[:8])
    os.makedirs(tmp)
    try:
        src = os.path.join(tmp, "input.dll")   # (the bytes hashed are the bytes built)
        with open(src, "wb") as f:
            f.write(data)
        info = playermodule.build(prof, src, tmp, runtime=runtime, work=work or os.path.join(WORK, sc["name"]),
                                  log=log,
                                  **dict({"extra": extra} if extra else {},
                                         **({"seat": seat} if seat != playermodule.NATHAN_SEAT else {}),
                                         **({"id_vtable": id_vtable} if id_vtable is not None else {})))
        if host:   # (the clone the library was built from, for the package: ensure_host)
            os.replace(src, os.path.join(tmp, GUEST))
        else:
            os.remove(src)
        lib = os.path.join(tmp, sc["library"])
        entry = {"dll_sha256": dll_sha, "extra_sha256": xs, "library_sha256": _sha_file(lib), "seat": seat,
                 "profile": prof,
                 "source": profile.get("source"),
                 "tag": profile.get("tag"), "runtime": runtime_key(runtime), "mod": list(mod) if mod else None,
                 "made": time.time(), "image_base": info.get("image_base"), "modules_line": info.get("modules_line")}
        if host:
            entry.update(host)
        with open(os.path.join(tmp, ENTRY), "w", encoding="utf-8", newline="\n") as f:
            json.dump(entry, f, indent=1)
        if os.path.isdir(final):
            shutil.rmtree(final, ignore_errors=True)
        os.replace(tmp, final)
    finally:
        if os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)
    return final, entry


# ------------------------------------------------------------------------------------------------ the package
def _info_path(folder, seat=12, prof=PROFILE):
    return os.path.join(folder, "hodmods", prof, "%s.%s.json" % (playermodule.seat_constants(seat)["name"], prof))


def placed(folder, runtime, extra_sha=ANY, seat=12):
    """Whether the installed package `folder` has seat `seat`'s host library for its own module file of that seat (and
    module code `extra_sha`, when given) that loads with `runtime`."""
    from . import enemyproxy
    dll = enemyproxy.package_player_dll(folder, seat)
    prof = profile_for(runtime)
    lib = os.path.join(folder, "hodmods", prof, playermodule.seat_constants(seat)["library"])
    try:
        with open(_info_path(folder, seat, prof), encoding="utf-8") as f:
            info = json.load(f)
        return bool(dll and os.path.isfile(lib) and isinstance(info, dict) and info.get("dll_sha256") == _sha_file(dll)
                    and info.get("seat", playermodule.NATHAN_SEAT) == seat
                    and (extra_sha is ANY or info.get("extra_sha256") == extra_sha)
                    and not usable_with(lib, runtime) and _sha_file(lib) in enemyproxy.approved())
    except (OSError, ValueError):
        return False


def place(folder, cached, dll_sha):
    """Copy the cached build (folder, entry) into the installed package `folder` (hodmods/<the entry's profile>/,
    wrexxial for entries without one: the library and
    its description under the entry's seat's names, naming the module file's SHA-256) and let the library in
    (enemyproxy.approve_files)."""
    from . import enemyproxy
    cdir, entry = cached
    seat = entry.get("seat", playermodule.NATHAN_SEAT)
    sc = playermodule.seat_constants(seat)
    prof = entry.get("profile") or PROFILE
    if prof not in profiles():
        raise PlayerHostError("the cached build is for the recomp profile %s, not built here" % prof)
    if not os.path.isdir(os.path.join(folder, "000info")):   # (taken out meanwhile: never made again here)
        raise PackageGone("the package %s is no longer installed" % os.path.basename(folder))
    d = os.path.join(folder, "hodmods", prof)
    for sub in (os.path.dirname(d), d):   # (one level at a time: never the package folder itself)
        try:
            os.mkdir(sub)
        except FileExistsError:
            pass
        except FileNotFoundError:
            raise PackageGone("the package %s is no longer installed" % os.path.basename(folder)) from None
    with open(os.path.join(cdir, "%s.%s.json" % (sc["name"], prof)), encoding="utf-8") as f:
        info = json.load(f)
    info.update(dll_sha256=dll_sha, extra_sha256=entry.get("extra_sha256"), guest_path=sc["guest_path"],
                pe_name=sc["pe_name"], library=sc["library"], name=sc["name"], seat=seat,
                image_base="0x%08X" % sc["image_base"])
    for k in HOST_FIELDS:   # (a character host's: its template, the template module's sha and the host key)
        if entry.get(k) is not None:
            info[k] = entry[k]
        else:
            info.pop(k, None)
    lib = os.path.join(d, sc["library"])
    jp = _info_path(folder, seat, prof)
    if os.path.exists(jp):   # (the description last: never a new one paired with an old library)
        os.remove(jp)
    enemyproxy._atomic_copy(os.path.join(cdir, sc["library"]), lib)
    if _sha_file(lib) != entry["library_sha256"]:
        os.remove(lib)
        raise PlayerHostError("the cached host library changed while it was copied")
    enemyproxy.approve_files([lib])
    enemyproxy._atomic_text(jp, json.dumps(info, indent=1))
    return lib


# ------------------------------------------------------------------------------------------------ background builds
_JOBS = {}   # module file SHA-256 -> {"state": "running" | "done" | "failed", "msg", "started", "thread"}
_JLOCK = threading.Lock()
_BUILD_LOCK = threading.Lock()   # (background builds run one at a time: several seats' modules may be due at once,
#                                  and each build is minutes of every core anyway)


def _jkey(dll_sha, extra_sha, seat):
    return dll_sha + (extra_sha or "") + ("" if seat == playermodule.NATHAN_SEAT else "-s%d" % seat)


def job(dll_sha, extra_sha=None, seat=12):
    """The background build of seat `seat`'s module file `dll_sha` (with module code `extra_sha`; None: a module
    without code, keyed by the build steps' digest, extra_digest(None)): its state, or None."""
    key = _jkey(dll_sha, extra_sha or extra_digest(None), seat)
    with _JLOCK:
        j = _JOBS.get(key)
        return {k: v for k, v in j.items() if k != "thread"} if j else None


# The loop guard (B-loader-host-rebuild-loop: 0.10.0 read every library as damaged, so each finished build was refused
# and Start built it again every minute, forever): a build is made at most once per run for the same inputs (its job
# key: module file, module code, seat or host key) with the same game runtime build and builder. The build is checked
# as ensure() checks the cache (usable_with) as soon as it ends; one that is refused, or that the next ensure() still
# can't find in the cache, is said instead of built again.
_MADE = {}   # (job key, runtime build, builder source, builder tag) -> (its cache folder, why it was refused or "")
AGAIN = ("%s was built on this PC in this session, but that build can't be used (%s), so it is not built again: "
         "check that clone building is set up for the game in use (the Enemy Maker's Set up clone building…), then "
         "close and start the Mod Loader again")
REFUSED = "the new build does not load with the game in use either (%s)"


def _made(jkey, cached, why=""):
    """Record the build `cached` (folder, entry) of job `jkey` (why: the check's refusal, "" for none)."""
    e = cached[1]
    with _JLOCK:
        _MADE[(jkey, e.get("runtime"), e.get("source"), e.get("tag"))] = (cached[0], why)


def _again(jkey, runtime, prof, library):
    """Why job `jkey` must not be built again in this run with the builder `prof` (a build of the same inputs was
    made in this run and refused: its check's reason, or, its build still in the cache, why that build isn't taken),
    or "" (none made, or its build was taken out of the cache since: a new one may be made). `library`: the cache
    folder's library file name."""
    with _JLOCK:
        hit = _MADE.get((jkey, runtime_key(runtime), (prof or {}).get("source"), (prof or {}).get("tag")))
    if not hit:
        return ""
    folder, why = hit
    if why:
        return why
    if not os.path.isdir(folder):
        return ""
    try:
        return usable_with(os.path.join(folder, library), runtime) or (
            "its build in the cache, %s, is not taken" % os.path.basename(folder))
    except OSError:   # (can't be read now: no sign the build is refused, so a new one may be made)
        return ""
    except Exception as e:  # noqa: BLE001  (a message: whatever else the check raises)
        return "its build in the cache can't be checked: %s" % e


def _check_made(jkey, cached, runtime, library):
    """After a build: record it (_made) and check its library as find() would (usable_with). Raises PlayerHostError
    (REFUSED) when the check refuses it: never put in place, never built again this run (_again)."""
    _made(jkey, cached)
    why = usable_with(os.path.join(cached[0], library), runtime)
    if why:
        _made(jkey, cached, why)
        raise PlayerHostError(REFUSED % why)


def _run(jkey, dll_sha, src, runtime, folder, mod, then, cache, work, extra, seat=12):
    msg, state = "", "done"
    try:
        with _BUILD_LOCK:
            cached = build(src, runtime, mod=mod, cache=cache, work=work, log=lambda s: None, extra=extra, seat=seat)
        _check_made(jkey, cached, runtime, playermodule.seat_constants(seat)["library"])
        if folder and os.path.isdir(os.path.join(folder, "000info")):   # (still installed, checked again right before)
            try:
                place(folder, cached, dll_sha)
            except PackageGone:   # (taken out meanwhile: the build stays cached for the next ensure)
                pass
    except Exception as e:  # noqa: BLE001  (told through job(): the next ensure tries again)
        state, msg = "failed", str(e)
    finally:
        try:
            os.remove(src)
        except OSError:
            pass
    with _JLOCK:
        _JOBS[jkey].update(state=state, msg=msg, ended=time.time())
    if then:
        try:
            then(state, msg)
        except Exception:  # noqa: BLE001
            pass


def ensure(folder, pm, exe, mod=None, then=None, cache=None, work=None, package_id=None):
    """The host library of the installed package `folder`'s player module `pm` in place -> {"state", "text"}
    (mod: (mod id, version); package_id: the package's id in the mod, for its module code's headers):
    "ready" (placed, now or before), "building" (started in the background, or running: then(state, msg) is called
    when it ends), "failed" (the last build failed: the next call tries again; or a build of the same inputs made in
    this run was refused: never built again in this run, _again), "needs-kit" (nothing cached and no way to build it
    here) or "unusable" (no Wrexxial game, no module file)."""
    from . import enemyproxy
    runtime = runtime_of(exe)
    if not runtime:
        return {"state": "unusable", "text": "the game in use is not Wrexxial's HarmonyRecomp (its player modules are "
                                             "built for it)"}
    seat = seat_of(pm)
    dll = enemyproxy.package_player_dll(folder, seat)
    if not dll:
        return {"state": "unusable", "text": "its package has no %s" % pm["dll"]}
    try:
        extra = extra_for(pm, mod[0] if mod else "", package_id or "") if pm.get("code") else None
    except PlayerHostError:
        if placed(folder, runtime, seat=seat):   # (a library already placed for this module file: its headers gone
            return {"state": "ready", "text": ""}   # since, as after a cleanup, can't block Start; a new build needs them)
        raise
    xs = extra_digest(extra)
    if placed(folder, runtime, xs, seat):
        return {"state": "ready", "text": ""}
    dll_sha = _sha_file(dll)
    jkey = _jkey(dll_sha, xs, seat)
    with _JLOCK:
        j = _JOBS.get(jkey)
        if j and j["state"] == "running":
            return {"state": "building", "text": "its player module is being built on this PC (a few minutes, once "
                                                 "per game version)"}
        if j and j["state"] == "failed":
            _JOBS.pop(jkey)
            return {"state": "failed", "text": "its player module could not be built (%s)" % j["msg"]}
    hit = find(runtime, dll_sha, cache=cache, extra_sha=xs, seat=seat)
    if hit:
        place(folder, hit, dll_sha)
        return {"state": "ready", "text": ""}
    prof, why = builder_for(runtime, fresh=True)
    if not prof:
        return {"state": "needs-kit", "text": "needs clone building (%s)%s" % (why, _hint(why))}
    again = _again(jkey, runtime, prof, playermodule.seat_constants(seat)["library"])
    if again:
        return {"state": "failed", "text": AGAIN % ("its player module", again)}
    os.makedirs(cache or CACHE, exist_ok=True)   # (the module file as it was when its build started; a .tmp- name)
    src = os.path.join(cache or CACHE, "input.tmp-%s.dll" % uuid.uuid4().hex[:8])
    shutil.copyfile(dll, src)
    with _JLOCK:
        t = threading.Thread(target=_run, args=(jkey, dll_sha, src, runtime, folder, mod, then, cache, work,
                                                        extra, seat), daemon=True)
        _JOBS[jkey] = {"state": "running", "msg": "", "started": time.time(), "thread": t}
        t.start()
    return {"state": "building", "text": "its player module is being built on this PC (a few minutes, once per game "
                                         "version)"}


def pending(folder, pm, exe, mod=None, package_id=None, cache=None):
    """What the next ensure() of the installed package `folder`'s player module would find, without doing anything
    (the Mod Loader's page, before Start): "placed" (in place), "cached" (a usable build in the cache, by ensure()'s
    rules: same module file, same module code, loads with the game's runtime; Start puts it in place), "building" (its
    build is running), or None (nothing usable and none being built: it can't be played until one is)."""
    from . import enemyproxy
    runtime = runtime_of(exe)
    seat = seat_of(pm)
    dll = enemyproxy.package_player_dll(folder, seat) if runtime and folder else None
    if not dll:
        return None
    try:
        try:
            extra = extra_for(pm, mod[0] if mod else "", package_id or "") if pm.get("code") else None
        except PlayerHostError:   # (as ensure(): headers gone, a library placed)
            return "placed" if placed(folder, runtime, seat=seat) else None
        xs = extra_digest(extra)
        if placed(folder, runtime, xs, seat):
            return "placed"
        dll_sha = _sha_file(dll)
    except (PlayerHostError, OSError):
        return None
    j = job(dll_sha, xs, seat)
    if j and j["state"] == "running":
        return "building"
    return "cached" if find(runtime, dll_sha, cache=cache, extra_sha=xs, seat=seat) else None


# ------------------------------------------------------------------------------------------------ character hosts
# A markup character (docs/research/CHARACTER_HOST_DESIGN.md §2, §6; piece H3) brings no module: its seat runs a
# character host, a clone of the player's own copy of a template's official module (tools/charhost/templates: Simon's
# dllSimon.dll first) with data patches only (tools/charhost/build.py). The mod names it in its behaviour block:
#   "characters": [{"uuid": U, "seat": 13, "package": "ninja", ...}],
#   "behaviour": {..., "characters": [{"character": U, "host": "simon", ...}]}   (a list, or the Mod Loader's object
#                                                                               form keyed by local name)
# hodlib/hodmod.py checks those blocks (H4); here they are only read. One host build per (seat, template) serves every
# markup character (its cache key, charhost build.host_key, holds nothing of the character), cached as any player
# module's (its entry also holds the clone, GUEST, and HOST_FIELDS). ensure_host() puts the clone into the character's
# installed package as data/player/dllTest<seat>.dll and its library and description (with HOST_FIELDS) into
# hodmods/wrexxial/, so hodlib/enemyproxy.py lists it with its seat's modules.txt line like any seat's module: no new
# line form. The engine learns the seat's template from the behaviour.txt `character` line (H4).
_TEMPLATES = {}


def _charhost():
    """(charhost.template, charhost.build): the tools' character host code (tools/charhost)."""
    import importlib
    try:
        return importlib.import_module("charhost.template"), importlib.import_module("charhost.build")
    except ImportError as e:
        raise PlayerHostError("the character host code is not in these tools (%s): reinstall the tools" % e) from None


def host_template(name):
    """The character host template `name`, loaded and checked (kept while its file is unchanged). Raises
    PlayerHostError for an unknown or broken one."""
    T, _ = _charhost()
    try:
        path = os.path.join(T.TEMPLATES, "%s.json" % name) if isinstance(name, str) and T.NAME_RE.match(name) else ""
        st = os.stat(path) if path else None
    except OSError:
        st = None
    key = (name, st.st_size, st.st_mtime_ns) if st else None
    hit = _TEMPLATES.get(name) if key else None
    if hit and hit[0] == key:
        return hit[1]
    try:
        t = T.load(name)
    except T.TemplateError as e:
        raise PlayerHostError("its character host: %s" % e) from None
    if key:
        _TEMPLATES[name] = (key, t)
    return t


def _package_weapon_table(folder):
    """The installed package's one weapon table (data/item/weaponset_dlcNN.dat) as bytes, or None (none, several, not
    a WEPN table with at least one row, or unreadable)."""
    d = os.path.join(folder, "data", "item")
    tables = sorted(f for f in os.listdir(d) if re.match(r"^weaponset_dlc\d\d\.dat\Z", f, re.I)) \
        if os.path.isdir(d) else []
    if len(tables) != 1:
        return None
    try:
        with open(os.path.join(d, tables[0]), "rb") as f:
            data = f.read()
    except OSError:
        return None
    if len(data) < 16 or data[:4] != b"WEPN" or struct.unpack_from(">I", data, 8)[0] < 1:
        return None
    return data


def package_weapon_art(t, folder, seat):
    """The sprite id of the host character's own weapon art in its installed package `folder`, for the template's
    weapon_art patch (Julius's whip art, which the exe's chain and Magnes components draw), or None: the sprite word
    of seat `seat` in the first row of the package's weapon table (+0x54 + 4 x (seat - 1)), its lowest byte other than
    0xFF, whose data/opd/weapon/wp/p_wpXX.opd the package carries with at least the animations and frames the patch's
    "needs" names (the components draw the stock art's clips by index and frames 0/1 as chain links). Anything else
    keeps the stock path: the template character's art from the game's data, as before."""
    T, _ = _charhost()
    p = T.weapon_art_patch(t)
    if p is None or not folder or not isinstance(seat, int) or not 1 <= seat <= 16:
        return None
    data = _package_weapon_table(folder)
    magic, version, size, _mask, spr = T.WEAPON_ROW
    at = 16 + spr + 4 * (seat - 1)
    if data is None or len(data) < 16 + size:
        return None
    word = struct.unpack_from(">I", data, at)[0]
    ids = [(word >> s) & 0xFF for s in (0, 8, 16, 24) if (word >> s) & 0xFF != 0xFF]
    if not ids:
        return None
    sprite = ids[0]
    rel = T.weapon_art_path(p, sprite)
    path = os.path.join(folder, *rel.split("/"))
    try:
        with open(path, "rb") as f:
            art = f.read()
        from . import opd
        anims, frames = len(opd.records(art, "anim")), len(opd.records(art, "frame"))
    except (OSError, ValueError, IndexError, struct.error):
        return None
    if anims < p["needs"]["anims"] or frames < p["needs"]["frames"]:
        return None
    return sprite


def host_values(t, folder, seat=None):
    """{name: int} the template's per-build patch values besides the seat (charhost template.host_values), read from
    the character's installed package `folder`: "package_weapon_index" = the first index of its one weapon table
    (data/item/weaponset_dlcNN.dat, the header's first: the row a host character's package copies from its template,
    design 12g); "package_weapon_art" = its own weapon art's sprite id for seat `seat` (package_weapon_art). A value it
    can't read is left out (the patch keeps its stock bytes)."""
    T, _ = _charhost()
    out = {}
    for name in T.host_values(t):
        if name == "package_weapon_index" and folder:
            data = _package_weapon_table(folder)
            if data is not None:
                out[name] = struct.unpack_from(">I", data, 12)[0]
        elif name == T.WEAPON_ART_VALUE:
            v = package_weapon_art(t, folder, seat)
            if v is not None:
                out[name] = v
    return out


def host_info(t, seat, values=None):
    """What a host build of template `t` on seat `seat` records (HOST_FIELDS): build(host=), the description. `values`:
    host_values' (its key holds them)."""
    _, B = _charhost()
    return {"host": t["template"], "template_sha256": t["module"]["sha256"], "host_key": B.host_key(t, seat, values)}


def hosts_of_mod(manifest, seats=None):
    """[(package spec, {"host", "character", "seat"})] of a parsed manifest's markup characters: each "characters"
    entry whose uuid a behaviour.characters entry gives a host, with its package (the entry's "package") and its seat
    (`seats`: this start's {uuid: seat}, else the entry's "seat"; a uuid `seats` maps to None is benched this start,
    CHARACTER_ROSTER_DESIGN §2: it plays on a seat's host after a swap, so it has no host build of its own and is
    left out). Raises PlayerHostError for a character whose package, seat or template is not there."""
    m = manifest if isinstance(manifest, dict) else {}
    beh = m.get("behaviour") if isinstance(m.get("behaviour"), dict) else {}
    bcs = beh.get("characters") or []
    if isinstance(bcs, dict):
        bcs = list(bcs.values())
    hosts = {}
    for b in bcs if isinstance(bcs, list) else []:
        if isinstance(b, dict) and isinstance(b.get("character"), str) and b.get("host") is not None:
            hosts[b["character"]] = b["host"]
    if not hosts:
        return []
    specs = {sp.get("id"): sp for sp in m.get("packages") or [] if isinstance(sp, dict)}
    out = []
    for c in m.get("characters") or []:
        if not isinstance(c, dict) or c.get("uuid") not in hosts:
            continue
        u = c["uuid"]
        if seats is not None and u in seats and seats[u] is None:   # (benched)
            continue
        spec = specs.get(c.get("package"))
        if spec is None:
            raise PlayerHostError("character %s: its package %r is not one of the mod's" % (u, c.get("package")))
        seat = (seats or {}).get(u, c.get("seat"))
        if not isinstance(seat, int) or isinstance(seat, bool) or seat not in playermodule.SEATS:
            raise PlayerHostError("character %s: no seat 12-15 for its character host" % u)
        name = hosts[u]
        host_template(name)   # (an unknown template: said here)
        out.append((spec, {"host": name, "character": u, "seat": seat}))
    return out


def find_host(runtime, hk, seat, cache=None):
    """The cached host build `hk` (host_info's host_key) of seat `seat` usable with `runtime` -> (folder, entry), or
    None. Its library and its clone (GUEST) must be the ones recorded."""
    now = runtime_key(runtime)
    best = []
    for folder, e in _entries(cache):
        if e.get("host_key") != hk or e.get("seat") != seat or (e.get("profile") or PROFILE) != profile_for(runtime):
            continue
        lib = os.path.join(folder, playermodule.seat_constants(seat)["library"])
        guest = os.path.join(folder, GUEST)
        try:
            if not (os.path.isfile(lib) and os.path.isfile(guest)) or _sha_file(lib) != e["library_sha256"] \
                    or _sha_file(guest) != e["dll_sha256"] or usable_with(lib, runtime):
                continue
        except OSError:
            continue
        best.append((e.get("runtime") == now, e.get("made", 0), folder, e))
    if not best:
        return None
    best.sort(key=lambda x: (x[0], x[1]))
    return best[-1][2], best[-1][3]


def placed_host(folder, runtime, hk, seat):
    """Whether the installed package `folder` has the host build `hk` of seat `seat` in place (placed()'s checks, and
    its description names that host key)."""
    try:
        with open(_info_path(folder, seat, profile_for(runtime)), encoding="utf-8") as f:
            info = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(info, dict) and info.get("host_key") == hk and placed(folder, runtime, seat=seat)


def _drop_hosts(folder, keep_seat):
    """Take the host files of other seats out of the installed package `folder` (a character moved to another seat:
    its old seat's module would be listed too). Only descriptions with a host: never a module the package carries."""
    from . import enemyproxy
    for s in playermodule.SEATS:
        if s == keep_seat:
            continue
        for prof in profiles():
            jp = _info_path(folder, s, prof)
            try:
                with open(jp, encoding="utf-8") as f:
                    info = json.load(f)
            except (OSError, ValueError):
                continue
            if not (isinstance(info, dict) and info.get("host")):
                continue
            os.remove(jp)   # (the description first: never a library listed without it)
            for p in (os.path.join(folder, "hodmods", prof, playermodule.seat_constants(s)["library"]),
                      enemyproxy.package_player_dll(folder, s)):
                if p and os.path.isfile(p):
                    os.remove(p)


def place_host(folder, cached):
    """Put the cached host build (folder, entry) into the installed package `folder`: its clone as the seat's module
    file (data/player/dllTest<seat>.dll), then its library and description (place). Raises PackageGone."""
    from . import enemyproxy
    cdir, entry = cached
    seat = entry["seat"]
    if not os.path.isdir(os.path.join(folder, "000info")):
        raise PackageGone("the package %s is no longer installed" % os.path.basename(folder))
    _drop_hosts(folder, seat)
    d = folder
    for sub in ("data", "player"):   # (one level at a time: never the package folder itself)
        d = os.path.join(d, sub)
        try:
            os.mkdir(d)
        except FileExistsError:
            pass
        except FileNotFoundError:
            raise PackageGone("the package %s is no longer installed" % os.path.basename(folder)) from None
    dst = enemyproxy.package_player_dll(folder, seat) or os.path.join(d, "dllTest%d.dll" % seat)
    jp = _info_path(folder, seat, entry.get("profile") or PROFILE)
    if os.path.exists(jp):   # (no description paired with a module file it wasn't made for, even for a moment)
        os.remove(jp)
    enemyproxy._atomic_copy(os.path.join(cdir, GUEST), dst)
    if _sha_file(dst) != entry["dll_sha256"]:
        os.remove(dst)
        raise PlayerHostError("the cached host module changed while it was copied")
    return place(folder, cached, entry["dll_sha256"])


def host_job(hk):
    """The background build of host key `hk`: its state, or None."""
    with _JLOCK:
        j = _JOBS.get("host-" + hk)
        return {k: v for k, v in j.items() if k != "thread"} if j else None


def _run_host(jkey, t, source, seat, info, runtime, folder, mod, then, cache, work, values=None):
    msg, state = "", "done"
    src = None
    try:
        _, B = _charhost()
        with _BUILD_LOCK:
            xex, _rep = B.clone(t, source, seat, values=values)
            os.makedirs(cache or CACHE, exist_ok=True)
            src = os.path.join(cache or CACHE, "input.tmp-%s.dll" % uuid.uuid4().hex[:8])
            with open(src, "wb") as f:
                f.write(xex)
            cached = build(src, runtime, mod=mod, cache=cache, work=work, log=lambda s: None, seat=seat,
                           id_vtable=int(str(t["module"]["vtable_rva"]), 0), host=info)
        _check_made(jkey, cached, runtime, playermodule.seat_constants(seat)["library"])
        if folder and os.path.isdir(os.path.join(folder, "000info")):
            try:
                place_host(folder, cached)
            except PackageGone:
                pass
    except Exception as e:  # noqa: BLE001  (told through host_job(): the next ensure_host tries again)
        state, msg = "failed", str(e)
    finally:
        if src:
            try:
                os.remove(src)
            except OSError:
                pass
    with _JLOCK:
        _JOBS[jkey].update(state=state, msg=msg, ended=time.time())
    if then:
        try:
            then(state, msg)
        except Exception:  # noqa: BLE001
            pass


def _host_reader(content_dir, exe=None):
    """A reader of a template module's path: "dlc:NN/..." from the official DLC in content_dir, "data/..." (a base-game
    module, Soma's data/player_dll/dllSoma.dll) from the game data next to `exe` (gamepaths.game_data_candidates: the
    first folder that has the file). Returns bytes or None."""
    from . import moduleclone
    dlc = moduleclone.content_reader(content_dir) if content_dir else (lambda src: None)

    def read(src):
        if isinstance(src, str) and re.fullmatch(r"data/[A-Za-z0-9_]+(/[A-Za-z0-9_.]+)+", src) and ".." not in src:
            from . import gamepaths
            for d in gamepaths.game_data_candidates(exe) if exe else []:
                f = os.path.join(d, *src.split("/"))
                if os.path.isfile(f):
                    with open(f, "rb") as fh:
                        return fh.read()
            return None
        return dlc(src)
    return read


def ensure_host(folder, hb, exe, content_dir, mod=None, then=None, cache=None, work=None):
    """The character host of the installed package `folder` (hb: a hosts_of_mod block) in place -> {"state", "text"},
    as ensure(): "ready", "building" (then(state, msg) when it ends), "failed", "needs-kit" or "unusable" (no Wrexxial
    game, the package not installed, or the template's module not on this PC: `content_dir`, the content packages
    folder holding the official DLC). Raises PlayerHostError for an unknown template."""
    runtime = runtime_of(exe)
    if not runtime:
        return {"state": "unusable", "text": "the game in use is not Wrexxial's HarmonyRecomp (its character hosts are "
                                             "built for it)"}
    if not folder or not os.path.isdir(os.path.join(folder, "000info")):
        return {"state": "unusable", "text": "its package is not installed"}
    t = host_template(hb["host"])
    seat = hb["seat"]
    values = host_values(t, folder, seat)
    info = host_info(t, seat, values)
    hk = info["host_key"]
    if placed_host(folder, runtime, hk, seat):
        return {"state": "ready", "text": ""}
    jkey = "host-" + hk
    building = {"state": "building", "text": "its character host is being built on this PC (a few minutes, once per "
                                             "seat and game version)"}
    with _JLOCK:
        j = _JOBS.get(jkey)
        if j and j["state"] == "running":
            return building
        if j and j["state"] == "failed":
            _JOBS.pop(jkey)
            return {"state": "failed", "text": "its character host could not be built (%s)" % j["msg"]}
    hit = find_host(runtime, hk, seat, cache)
    if hit:
        place_host(folder, hit)
        return {"state": "ready", "text": ""}
    _, B = _charhost()
    try:
        source = B.template_module(t, _host_reader(content_dir, exe))
    except B.HostBuildError as e:
        return {"state": "unusable", "text": str(e)}
    prof, why = builder_for(runtime, fresh=True)
    if not prof:
        return {"state": "needs-kit", "text": "needs clone building (%s)%s" % (why, _hint(why))}
    again = _again(jkey, runtime, prof, playermodule.seat_constants(seat)["library"])
    if again:
        return {"state": "failed", "text": AGAIN % ("its character host", again)}
    with _JLOCK:
        if (_JOBS.get(jkey) or {}).get("state") == "running":   # (started by another call meanwhile)
            return building
        th = threading.Thread(target=_run_host, args=(jkey, t, source, seat, info, runtime, folder, mod, then, cache,
                                                      work, values), daemon=True)
        _JOBS[jkey] = {"state": "running", "msg": "", "started": time.time(), "thread": th}
        th.start()
    return building


def pending_host(folder, hb, exe, cache=None):
    """As pending(), for a character host: "placed", "cached", "building" or None."""
    runtime = runtime_of(exe)
    if not runtime:
        return None
    try:
        t = host_template(hb["host"])
        hk = host_info(t, hb["seat"], host_values(t, folder, hb["seat"]))["host_key"]
    except PlayerHostError:
        return None
    if folder and placed_host(folder, runtime, hk, hb["seat"]):
        return "placed"
    j = host_job(hk)
    if j and j["state"] == "running":
        return "building"
    return "cached" if find_host(runtime, hk, hb["seat"], cache) else None


# ------------------------------------------------------------------------------------------------ the mod's status
def seat_clashes(pms):
    """Why the player modules `pms` ([(package spec, checked block)], of one mod or of every mod that is on) can't run
    together: two packages naming one seat (the game registers one module per guest path) -> [(package ids, text)],
    [] when none. Both (all) of a clash are incompatible: neither is picked."""
    by = {}
    for spec, pm in pms:
        by.setdefault(seat_of(pm), []).append(spec.get("id", "?"))
    return [(ids, "the packages %s each bring seat %d's player module (data/player/dlltest%d.dll): one seat, one "
                  "module: turn one off" % (", ".join(ids), seat, seat))
            for seat, ids in sorted(by.items()) if len(ids) > 1]


def expected_seats(manifest, seats):
    """{package id: the seat this start gives the character of that package} from the manifest's "characters" block
    (each entry's "package", S2) and `seats` ({character uuid: seat}: charseats.Seats.at). {} without either."""
    out = {}
    for c in (manifest or {}).get("characters") or [] if seats else []:
        if isinstance(c, dict) and isinstance(c.get("package"), str) and seats.get(c.get("uuid")) is not None:
            out[c["package"]] = seats[c["uuid"]]
    return out


def status(manifest, exe, packages_root, mod_id, version, installed=None, cache=None, seats=None):
    """Whether a mod with player modules or character hosts (hosts_of_mod) can be turned on: None (it can, or it has
    none), or (status, reason):
    ("incompatible", why) or (STATUS, why) when nothing cached fits and nothing here can build it. `seats`: this
    start's {character uuid: seat} (charseats.Seats.at); a package whose installed module is for another seat than its
    character's this start is rebuilt for that seat at install (its files depend on the seat), so it needs a cached
    build of that seat for the mod's version or a builder here."""
    pms = of_mod(manifest)
    try:
        hosts = hosts_of_mod(manifest, seats)   # (character hosts: the checks after the player modules')
    except PlayerHostError as e:
        return ("incompatible", str(e))
    if not pms and not hosts:
        return None
    clash = seat_clashes(pms)
    if clash:
        return ("incompatible", clash[0][1])
    want = expected_seats(manifest, seats)
    taken = {}
    for spec, pm in pms:
        taken[want.get(spec.get("id"), seat_of(pm))] = spec.get("id", "?")
    for spec, hb in hosts:
        if spec.get(KEY) is not None:
            return ("incompatible", "the package %s brings a player module and seats a character on a host: a "
                                    "character on a host has no module of its own" % spec.get("id", "?"))
        if sum(1 for sp, _ in hosts if sp is spec) > 1:   # (place_host keeps one seat's host per package)
            return ("incompatible", "the package %s seats more than one character on a host: one package per "
                                    "character" % spec.get("id", "?"))
        if hb["seat"] in taken:
            return ("incompatible", "seat %d gets two player modules (the packages %s and %s): one seat, one module"
                    % (hb["seat"], taken[hb["seat"]], spec.get("id", "?")))
        taken[hb["seat"]] = spec.get("id", "?")
    for spec, pm in pms:
        seat = want.get(spec.get("id"), seat_of(pm))
        if not proxy_ready(seat=seat):
            if seat == playermodule.NATHAN_SEAT:
                return ("incompatible", "it adds a player character whose module needs a HoD proxy that registers it "
                                        "(0.5.0 or later), and these tools' proxy doesn't: update the tools")
            return ("incompatible", "its character is on seat %d this start, whose player module needs a HoD proxy "
                                    "that registers seats 13-15, and these tools' proxy doesn't: update the tools"
                    % seat)
    for spec, hb in hosts:
        if not proxy_ready(seat=hb["seat"]):
            return ("incompatible", "its character is on seat %d this start, whose character host needs a HoD proxy "
                                    "that registers %s, and these tools' proxy doesn't: update the tools"
                    % (hb["seat"], "seat 12's module" if hb["seat"] == playermodule.NATHAN_SEAT else "seats 13-15"))
    runtime = runtime_of(exe)
    if not runtime:
        return ("incompatible", "its player character's module is built for Wrexxial's HarmonyRecomp, and the game in "
                                "use is another")
    if installed is None:
        from . import modpackage
        try:
            installed = modpackage.installed(packages_root) if packages_root else {}
        except (OSError, ValueError):
            installed = {}
    for spec, pm in pms:
        inst = installed.get((mod_id, spec["id"]))
        folder = inst["folder"] if inst else None
        seat = want.get(spec.get("id"), seat_of(pm))
        why = code_missing(pm)
        if why:   # (a broken install: no build could ever be made here, but a library already placed for this module
            #     file still runs, as ensure() and pending() allow)
            if folder and placed(folder, runtime, seat=seat):
                continue
            return ("incompatible", why)
        if pm.get("code") and seat != playermodule.NATHAN_SEAT:
            return ("incompatible", "its character is on seat %d this start, and its module code (%s) is for seat %d "
                                    "only" % (seat, pm["code"], playermodule.NATHAN_SEAT))
        from . import enemyproxy
        dll = enemyproxy.package_player_dll(folder, seat) if folder else None   # (another seat's file: rebuilt)
        try:   # (ensure()'s key, installed or not: its module code too whenever the headers for this mod's package
            #     are here; only without them any build of the file or mod version)
            xs = extra_digest(extra_for(pm, mod_id, spec["id"]) if pm.get("code") else None)
        except PlayerHostError:
            xs = ANY
        except OSError as e:   # (a file its module code compiles is missing or unreadable: the tools' code, or the
            #   headers made for this mod's package)
            return ("incompatible", "a file its module code (%s) compiles can't be read (%s: %s): turn the mod off "
                    "and on again, or reinstall the tools" % (pm.get("code"), os.path.basename(e.filename or "?"),
                                                              e.strerror or e))
        if folder and placed(folder, runtime, xs, seat):   # (as ensure(): placed for this module code)
            continue
        try:
            hit = find(runtime, _sha_file(dll), cache=cache, extra_sha=xs, seat=seat) if dll else \
                find(runtime, mod=(mod_id, version), cache=cache, extra_sha=xs, seat=seat)
        except OSError:
            hit = None
        if hit:
            continue
        prof, why = builder_for(runtime)
        if not prof:
            return (STATUS, "needs clone building: its player character's module is compiled on this PC, and %s%s"
                    % (why[0].lower() + why[1:] if why else "clone building is not set up", _hint(why)))
    for spec, hb in hosts:   # (as ensure_host: in place, or cached, else the template's module here and a builder)
        try:
            t = host_template(hb["host"])
            inst = installed.get((mod_id, spec["id"]))
            hk = host_info(t, hb["seat"], host_values(t, inst and inst["folder"], hb["seat"]))["host_key"]
        except PlayerHostError as e:
            return ("incompatible", str(e))
        if inst and placed_host(inst["folder"], runtime, hk, hb["seat"]):
            continue
        if find_host(runtime, hk, hb["seat"], cache):
            continue
        _, B = _charhost()
        try:
            B.template_module(t, _host_reader(packages_root, exe))
        except B.HostBuildError as e:
            return ("incompatible", str(e))
        prof, why = builder_for(runtime)
        if not prof:
            return (STATUS, "needs clone building: its character's host module is compiled on this PC, and %s%s"
                    % (why[0].lower() + why[1:] if why else "clone building is not set up", _hint(why)))
    return None


def _hint(why):
    """What to do, unless the reason says it already (clonekit's own reasons name the Enemy Maker's button)."""
    return "" if "Set up clone building" in (why or "") or "Enemy Maker" in (why or "") else "; " + KIT_HINT


def kit_link():
    """What the Mod Loader's page shows with the status: the link and its words."""
    return {"url": KIT_URL, "text": "Set up clone building… in the Enemy Maker", "hint": KIT_HINT}
