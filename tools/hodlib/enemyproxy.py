"""Put the enemy modules of the installed packages next to the game, with the HoD proxy that registers them.

A package whose custom enemies have modules of their own (cloned enemies: hodlib/enemyclone.py) carries them built
for each recomp in <package>/hodmods/<profile>/ (harmonyrecomp_<name>.dll and <name>.<profile>.json, made by
hodlib/enemymodule.py). The game runs them only when the proxy (tools/bin/hodproxy/dxgi.dll, next to the exe)
registers them at start, from <exe folder>/hodmods/modules.txt. sync() makes that folder and list match the installed
packages, and adds or removes the proxy:
  * only modules of the game's recomp (dojutsu: rexruntimerd.dll, wrexxial: rexruntime.dll), and only when the
    game's runtime exports everything they import;
  * a module's guest path, PE name and library name are made from its checked name (DLL_ + 5 letters/digits), never
    taken from the package's files, and its address must be one of the clone slots;
  * the same clone in several installed levels is one module; two different modules may not share a guest path or
    an address (the game would load only one of them);
  * the list names the runtime build it was checked against (the proxy compares it at start: after a game update the
    modules stay off until the editor or the Mod Loader syncs again, which happens when either opens or plays; a
    stage with cloned enemies started before that stops the game, as their code is not registered);
  * a dxgi.dll that is not ours (another mod) is kept as dxgi.chain.dll, which the proxy forwards to, and put back
    when no module is needed any more;
  * Play's fast start (prepare_fastplay) uses the proxy too: once Play has placed it, hodmods/fastplay.keep keeps it
    (best effort: a problem placing it for that alone never blocks anything); hodmods/fastplay.off turns the fast
    start off, and the proxy goes again when no module needs it.
  * the game mod Extended collision (half and quarter blocks, docs/research/COLLISION_SHAPES.md) uses it the same
    way: hodmods/collision-shapes.keep (written by the Mod Loader's start and by Play) keeps it, best effort as for
    the fast start (those callers check it is in place afterwards); fastplay.off does not apply to it, and sync never
    takes the file away.
  * custom enemies made from base-game enemies (hodlib/customenemies.py BASE_GAME) need the proxy too, with no module
    of their own: it adds their names to the exe's class map at each stage start. A package that has them makes sync
    place the proxy (not best effort: a SyncError says why it could not, and that those enemies will not appear).
    Those with an AI or sprites of their own are listed in hodmods/baseclones.txt (base_clone_settings: the AI compiled
    here, so it always fits the proxy these tools ship); the proxy reads it at each stage start and checks every line.
  * a game mod's player modules (the Nathan port, hodlib/playerhost.py; up to four, one per character seat 12-15):
    each host library, built on this PC by the Mod Loader into <package>/hodmods/<profile>/, is copied to
    hodmods/modules and listed with exactly its seat's line, playermodule.seat_constants(seat)["modules_line"]
    (package_player_modules, player_line); enemy clones are listed as before.
Nothing is written while the game runs (its files are in use): sync() says so instead of half-writing.
"""
import json
import os
import re
import shutil
import struct
import uuid

from . import library
from . import safejson  # (JSON from outside: depth-checked)

PROXY = os.path.join(library.ROOT, "tools", "bin", "hodproxy", "dxgi.dll")
PROXY_MARK = b"dxgi.dll proxy for HarmonyRecomp enemy modules"   # (in every version of the proxy)
CHAIN = "dxgi.chain.dll"
FOLDER = "hodmods"
RUNTIMES = {"rexruntimerd.dll": "dojutsu", "rexruntime.dll": "wrexxial"}
IMPORT_PREFIX = {}   # (profile -> which imported dlls count as its runtime, when that is not the runtime dll alone)


def foreign_runtime(imports, prof):
    """Whether a module's runtime imports ({dll: [symbol]}, read with the profile's IMPORT_PREFIX) are not the
    profile's: none at all, or one of them another recomp's runtime (rexruntime.dll, rexruntimerd.dll); without a
    prefix, every import must be the runtime `rt`."""
    if not imports:
        return True
    return any(RUNTIMES.get(k.lower(), prof) != prof for k in imports)
NAME_RE = re.compile(r"^DLL_[A-Za-z0-9]{5}\Z")
OFFICIAL_SHORT = {"dll_fcaxe", "dll_fcbat", "dll_fcskl"}   # (official DLC enemy DLLs with 5-character names)
# dll/shot/ modules (a built-in game mod's kit package: shots, souls and spells, hodlib/moduleclone.py KIT): dllshot and
# 1-13 letters or digits (enemymodule.SHOT_NAME_RE), never an official shot module's name (the runtime would run the
# official module for it). The official ones: every dll/shot/*.dll of the official DLC (Wrexxial v0.6.0, 2026-11-24).
SHOT_NAME_RE = re.compile(r"^dllshot[A-Za-z0-9]{1,13}\Z")
OFFICIAL_SHOTS = frozenset(n.lower() for n in (
    "dllshotFCaxe", "dllshotFCbone", "dllshotFCcurseexpl", "dllshotFcDraFire", "dllshotFcDraMaku", "dllshotFCfireball",
    "dllshotFCgshuriken", "dllshotFChadouken", "dllshotFCmdaiko", "dllshotFCvkshot", "dllshotFumaRyukotsushot",
    "dllshotFumaRyukotsusoul", "dllshotGlyphAcerbatus", "dllshotGlyphDextroCustos", "dllshotGlyphGlobus",
    "dllshotGlyphLuminatio", "dllshotGlyphSinestroCustos", "dllshotLearningFCdeath", "dllshotPSanfsoul",
    "dllshotPsBeelShot", "dllshotPsBeelSoul", "dllshotPSberriganshot", "dllshotPSberrigansoul", "dllshotPSfishhshot",
    "dllshotPSfishhsoul", "dllshotPSgaibonshot", "dllshotPSgaibonsoul", "dllshotPSkillerfsoul", "dllshotPSukobachfire",
    "dllshotRegionFire", "dllshotRegionHuman", "dllshotRegionLaser", "dllshotSoulFCaltair", "dllshotSoulFCbat",
    "dllshotSoulFCbigbat", "dllshotSoulFCbone", "dllshotSoulFCcrow", "dllshotSoulFCdeath", "dllshotSoulFCdracula",
    "dllshotSoulFCfishman", "dllshotSoulFCghost", "dllshotSoulFClance", "dllshotSoulFCmedusa", "dllshotSoulFCmummy",
    "dllshotSoulFCnomi", "dllshotSoulFCpanther", "dllshotSoulFCwhitedra", "dllshotSoulFCzombi", "dllshotSoulFumaDokugan",
    "dllshotSoulFumaFugubara", "dllshotSoulFumaHannya", "dllshotSoulFumaHiguruma", "dllshotSoulFumaHisyouka",
    "dllshotSoulFumaKetsugan", "dllshotSoulFumaKyokotsu", "dllshotSoulFumaRyukibi", "dllshotSoulFumaSimon",
    "dllshotSubFCaxe", "dllshotSubFCcross", "dllshotSubFCholywater", "dllshotSubFCknife", "dllshotSubJavelin"))


OWN_SHOT_RE = re.compile(r"^dllshot[A-Za-z0-9]{5}\Z")


def is_own_shot_name(name):
    """(M5) The shot module of an enemy made from scratch: dllshot + its 5 letters (ownkind.shot_module_name), never
    an official module's or a kit module's name."""
    if not (isinstance(name, str) and OWN_SHOT_RE.match(name) and name.lower() not in OFFICIAL_SHOTS):
        return False
    from .moduleclone import KIT
    return name.lower() not in {n.lower() for n in KIT}


def is_shot_name(name):
    """A dll/shot module name a built-in mod's package may carry: SHOT_NAME_RE, not an official one's, and one of the
    seven kit modules (moduleclone.KIT): the HoD proxy registers only those (hodproxy.cpp's fixed list behind its
    "hodshotmodules cotm" mark) and refuses any other dll/shot line at boot, so no other name is let in here."""
    if not (isinstance(name, str) and SHOT_NAME_RE.match(name) and name.lower() not in OFFICIAL_SHOTS):
        return False
    from .moduleclone import KIT
    return name.lower() in {n.lower() for n in KIT}


def is_pool_shot_name(name):
    """A dll/shot module name the HoD proxy's shot pool can take (hodshotmodules 3, tools/hodproxy modlines.h): SHOT_NAME_RE
    (dllshot + 1-13 letters or digits: the pool holds 1-24 lower-case ones, enemymodule's check_extra 1-13) and not an
    official shot module's (the runtime would run the official one). Whether a package may carry it is
    _kit_package_shots'."""
    return bool(isinstance(name, str) and SHOT_NAME_RE.match(name) and name.lower() not in OFFICIAL_SHOTS)


POOL_MARK = b"hodshotmodules 3\0"   # (the HoD proxy's shot pool: any mod's dll/shot lines, with a clone slot field; the
POOL_SIZE_RE = re.compile(rb"hodshotpool (\d{1,3})\0")   # pool's size mark; both are in hub builds only)
_POOL = {"key": None, "val": 0}


def pool_size(proxy=None):
    """How many shot modules the tools' HoD proxy's pool holds: 0 without both marks (an older proxy: only the CotM
    kit's fixed seven), else the mark's size (at most the clone slot count, 64; a proxy whose mark says 32 knows only
    slots 0-31: slot_field_ok)."""
    proxy = proxy or PROXY
    try:
        st = os.stat(proxy)
        key = (proxy, st.st_size, st.st_mtime_ns)
        if _POOL["key"] != key:
            with open(proxy, "rb") as f:
                b = f.read()
            m = POOL_SIZE_RE.search(b)
            from .enemyclone import SLOT_COUNT
            _POOL.update(key=key, val=min(int(m.group(1)), SLOT_COUNT) if POOL_MARK in b and m else 0)
        return _POOL["val"]
    except OSError:
        return 0


def slot_field_ok(image_base, pool=None):
    """Whether modules.txt may carry this clone's slot field: the proxy has the pool's marks, and a slot 32-63 also
    needs a proxy that knows the 64 slots (pool mark 64; a 32 one refuses such a field, and the line with it). Without
    the field the module still registers at its address: only the proxy's slot-clash check is skipped (the tools
    check clashes themselves)."""
    from .enemyclone import slot_index
    pool = pool_size() if pool is None else pool
    i = slot_index(image_base)
    return pool > 0 and (i is None or i < pool)


class SyncError(OSError):
    pass


_SHA, _EXPORTS = {}, {}


def _stat_key(path):
    st = os.stat(path)
    return (os.path.normcase(os.path.abspath(path)), st.st_size, st.st_mtime_ns)


def _sha(path):
    """SHA-256 of a file, kept while the file is unchanged (the loader asks every few seconds)."""
    import hashlib
    key = _stat_key(path)
    if key not in _SHA:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if len(_SHA) > 256:
            _SHA.clear()
        _SHA[key] = h.hexdigest()
        return h.hexdigest()
    return _SHA.get(key) or _sha(path)


def _exports(path):
    key = _stat_key(path)
    if key not in _EXPORTS:
        from .enemymodule import export_names
        with open(path, "rb") as f:   # (unreadable now: an OSError, not cached, so a later look tries again)
            f.read(1)
        try:
            v = export_names(path)
        except OSError:
            raise
        except Exception as e:  # noqa: BLE001  (pefile: damaged, or "Unable to access file": only a parse fails here)
            if "access" in str(e).lower():
                raise OSError("%s could not be read (%s)" % (path, e))
            v = set()   # (a damaged runtime: nothing it exports, every module "built for another")
        _EXPORTS.clear()
        _EXPORTS[key] = v
        return v
    v = _EXPORTS.get(key)
    return v if v is not None else _exports(path)


_IMPORTS = {}


def can_read_pe():
    """False in a Python without pefile (the packaged tools have it): then a library's import table can't be checked,
    which says nothing about the library (it is never called damaged for that)."""
    try:
        import pefile  # noqa: F401
        return True
    except ImportError:
        return False


def _imports(path, prefix="rexruntime"):
    """{runtime dll: [symbol]} the module DLL itself imports (its import table, not what its JSON says), cached.
    prefix: which dlls count (IMPORT_PREFIX). None: not a PE file (damaged). An error of the call itself is raised,
    never taken for a damaged file: 0.10.0 called a one-argument runtime_imports with two, and every module of every
    package read as damaged (B-loader-host-rebuild-loop)."""
    key = (_stat_key(path), prefix)
    if key not in _IMPORTS:
        from .enemymodule import runtime_imports
        with open(path, "rb") as f:   # (unreadable now: an OSError, not cached)
            f.read(1)
        try:
            v = runtime_imports(path, prefix)
        except OSError:
            raise
        except Exception as e:  # noqa: BLE001  (not a PE file: damaged)
            if e.__traceback__ is not None and e.__traceback__.tb_next is None:
                raise   # (raised in this frame, by the call itself (a wrong signature): a fault of these tools)
            if "access" in str(e).lower():
                raise OSError("%s could not be read (%s)" % (path, e))
            v = None
        if len(_IMPORTS) > 64:
            _IMPORTS.clear()
        _IMPORTS[key] = v
        return v
    return _IMPORTS[key] if key in _IMPORTS else _imports(path, prefix)


def runtime_of(exe):
    """(runtime dll name, profile) of a HarmonyRecomp exe (the rexruntime it imports), or (None, None)."""
    if not exe or not os.path.isfile(exe):
        return None, None
    with open(exe, "rb") as f:
        data = f.read(1 << 20)   # (the import names sit near the start of the file)
    for name, prof in RUNTIMES.items():
        if name.encode() in data and os.path.exists(os.path.join(os.path.dirname(exe), name)):
            return name, prof
    for name, prof in RUNTIMES.items():   # (import table farther in: whichever runtime lies next to the exe)
        if os.path.exists(os.path.join(os.path.dirname(exe), name)):
            return name, prof
    return None, None


def stamp(path):
    with open(path, "rb") as f:
        b = f.read(4096)
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    return struct.unpack_from("<I", b, pe + 8)[0], struct.unpack_from("<I", b, pe + 24 + 56)[0]


def is_ours(dll):
    try:
        with open(dll, "rb") as f:
            return PROXY_MARK in f.read()
    except OSError:
        return False


def module_paths(name):
    """(guest path, PE name, library file name) of the clone `name` (or of a dll/shot module dllshot...): always made
    from the name."""
    low = name.lower()
    folder = "dll/shot" if SHOT_NAME_RE.match(name) else "dll/enemy"
    return "%s/%s.dll" % (folder, low), low + ".dll", "harmonyrecomp_%s.dll" % name


def modules_line(info, slot=False):
    """The hodmods\\modules.txt line of a checked module: module <guest path>|<PE name>|modules\\<library> (for a
    dll/shot one the same as hodlib/moduleclone.modules_line: the P1 line the HoD proxy is asked to accept). slot: also
    the clone slot field |0x8XX00000 (the pool's clash check; a proxy without the pool marks refuses a line that has it)."""
    return "module %s|%s|modules\\%s" % (info["guest_path"], info["pe_name"], info["library"]) + (
        "|0x%08X" % info["image_base"] if slot else "")


def _clean_info(info, name_hint, profile):
    """A module's description from a package, checked (None when it can't be used)."""
    from .enemyclone import is_slot
    if not isinstance(info, dict):
        return None
    name = str(info.get("name", ""))
    shot = is_pool_shot_name(name) or is_own_shot_name(name)
    if not (shot or NAME_RE.match(name)) or name != name_hint or name.lower() in OFFICIAL_SHORT:
        return None
    try:
        ib = int(str(info.get("image_base", "")), 16)
    except ValueError:
        return None
    if not is_slot(ib):
        return None
    from .enemyclone import LAYOUT
    if info.get("layout") != LAYOUT:   # (built for another clone layout: it would not fit the clone in the package)
        return None
    imports = info.get("runtime_imports") or {}
    if not isinstance(imports, dict) or not all(isinstance(v, list) and all(isinstance(s, str) for s in v) for v in imports.values()):
        return None
    gp, pe, lib = module_paths(name)
    if shot and info.get("guest_path") != gp:   # (a shot module's description names its own guest path: dll/shot/)
        return None
    eng = info.get("engine")   # (the AI engine it was built from: enemymodule.engine_version; None before 0.1.1)
    xs = info.get("xex_sha256")
    return {"name": name, "profile": profile, "image_base": ib, "guest_path": gp, "pe_name": pe, "library": lib,
            "imports": sorted({s for v in imports.values() for s in v}), "engine": eng if isinstance(eng, str) else None,
            # (an enemy made from scratch: the SHA-256 of the XEX its host library was built from, hodlib/scratch/ownkind;
            # None for clones and for older builds)
            "xex_sha256": xs if isinstance(xs, str) and re.fullmatch(r"[0-9a-f]{64}", xs) else None,
            "shot": shot}


def _kit_package_shots(folder):
    """{lower-case module name: clone slot} of the dll/shot modules a package may carry: the package `folder` is
    HoDGameMod_NN of a game mod's enemy kit (its mod.json names the mod and the kit's package, and the mod's manifest
    lists the shots: hodlib/customenemies.kit_mods; the built-in CotM mod without a block: cotmkit's constants). Any
    mod may have them: they are generic module-clone clones, never compiled code of ours."""
    from . import customenemies, modpackage
    if not modpackage.FOLDER_RE.match(os.path.basename(folder)):
        return {}
    try:
        with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
            m = safejson.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    if not (isinstance(m, dict) and m.get("kind") == "hodmod" and isinstance(m.get("hodmod"), str)):
        return {}
    k = customenemies.kit_mods().get(m["hodmod"])
    if k and k.get("package") == m.get("package_id"):
        return {n.lower(): s for n, s in (k.get("shots") or {}).items()}
    if m["hodmod"] in customenemies.builtin_mod_ids() and not k:
        from . import cotmkit
        spec = cotmkit.cotm_spec()
        if m["hodmod"] == spec.mod_id:   # (the built-in CotM mod's package, as before: any of its packages)
            return {n.lower(): s for n, s in spec.shots.items()}
    return {}


def _has_file(folder, rel):
    """Whether the package `folder` holds rel (its last part in any case: the game's file names are case-insensitive)."""
    head, _, f = rel.rpartition("/")
    d = os.path.join(folder, *head.split("/"))
    return any(x.lower() == f.lower() and os.path.isfile(os.path.join(d, x)) for x in _listing(d))


def _cotm_shot(info):
    """Whether a shot module's description is one of the CotM kit's fixed seven (the proxy's own list: no pool mark
    needed for them)."""
    from .moduleclone import KIT
    return info["name"].lower() in {n.lower() for n in KIT}


def package_modules(market, profile):
    """[(package folder, checked module info, library path)] of every installed package's modules for `profile`, in
    package folder order (damaged ones left out): enemy clones (DLL_xxxxx, dll/enemy/) and the dll/shot modules of a
    built-in game mod's package (dllshot..., info["shot"]; only with the module's XEX in the package's dll/shot/)."""
    out = []
    if not os.path.isdir(market):
        return out
    for d in sorted(os.listdir(market)):
        mdir = os.path.join(market, d, FOLDER, profile)
        if d.endswith((".old", ".tmp")) or not os.path.isdir(mdir):
            continue
        kit_shots = None
        for f in sorted(os.listdir(mdir)):
            m = re.fullmatch(r"(DLL_[A-Za-z0-9]{5}|dllshot[A-Za-z0-9]{1,13})\.%s\.json" % re.escape(profile), f)
            if not m:
                continue
            if m.group(1).startswith("dllshot"):
                if is_own_shot_name(m.group(1)):   # (M5: an own enemy's shot module, with its XEX in the package)
                    if not _has_file(os.path.join(market, d), "dll/shot/%s.dll" % m.group(1)):
                        continue
                else:
                    if kit_shots is None:
                        kit_shots = _kit_package_shots(os.path.join(market, d))
                    if m.group(1).lower() not in kit_shots or not is_pool_shot_name(m.group(1)) or \
                            not _has_file(os.path.join(market, d), "dll/shot/%s.dll" % m.group(1)):
                        continue
            try:
                with open(os.path.join(mdir, f), encoding="utf-8") as fh:
                    info = _clean_info(safejson.load(fh), m.group(1), profile)
            except (OSError, ValueError, RecursionError):
                continue
            if info and info["shot"] and not is_own_shot_name(info["name"]) and \
                    kit_shots.get(info["name"].lower()) != info["image_base"]:
                info = None   # (a kit's shot module is built for the slot its manifest names)
            if info:
                lib = os.path.join(mdir, info["library"])
                if os.path.isfile(lib):
                    out.append((os.path.join(market, d), info, lib))
    return out


# ------------------------------------------------------------------------------------------------ player modules
# A game mod's package may carry a new player module (the Nathan port: data/player/dllTest12.dll, Simon's dllSimon.dll
# rebased; hodlib/playerhost.py, docs/research/NATHAN_PORT.md §4.4), one per character seat 12-15
# (docs/research/CHARACTER_SLOTS_DESIGN.md §4): data/player/dlltest<seat>.dll. Its host library is built on this PC by
# the Mod Loader (hodlib/playerhost.py, with hodlib/playermodule.py) and put in <package>/hodmods/<profile>/ with its
# description, which names the SHA-256 of the package's module file it was built from and its seat. Its guest path, PE
# name, library name and image base are always its seat's (playermodule.seat_constants), never the package's own;
# modules.txt gets exactly that seat's line for it (the lines the HoD proxy's dev builds accept), nothing else.
# A character host (a third-party markup character's seat, docs/research/CHARACTER_HOST_DESIGN.md §2, piece H3) is the
# same to this file: playerhost.place_host puts its clone (made on this PC from the player's own template module) in
# the package as the seat's module file and its description names "host", "template_sha256" and "host_key"
# (_clean_player_info keeps them); it gets its seat's line. Which template the seat runs reaches the HoD proxy's engine
# through the behaviour.txt `character` line (hodlib/hodmod.py), not through modules.txt.
def _player_seat(info):
    """The seat a player module's description is for: its "seat" (an int 12-15), else its guest path's seat (seat
    12's descriptions from before seats have none); None when neither names one, or they disagree."""
    from . import playermodule as pm
    if not isinstance(info, dict):
        return None
    g = pm.seat_of_guest(info.get("guest_path"))
    s = info.get("seat", g)
    if not isinstance(s, int) or isinstance(s, bool) or s not in pm.SEATS or s != g:
        return None
    return s


def player_line(info):
    """The modules.txt line of a checked player module: exactly its seat's (playermodule.seat_constants(seat)
    ["modules_line"]; seat 12's is playermodule.MODULES_LINE). ValueError for anything that is not a seat's module
    (another guest path, PE name, library or image base than its seat's)."""
    from . import playermodule as pm
    seat = _player_seat(info)
    sc = pm.seat_constants(seat) if seat else None
    if not sc or (info.get("guest_path"), info.get("pe_name"), info.get("library"), info.get("image_base")) != \
            (sc["guest_path"], sc["pe_name"], sc["library"], sc["image_base"]):
        raise ValueError("not a player module the HoD proxy accepts (%s)" % (
            info.get("guest_path") if isinstance(info, dict) else info,))
    return sc["modules_line"]


def package_player_dlls(folder):
    """{seat: the package `folder`'s player module file of that seat} (data/player/<file> whose name, in any case, is
    the seat's guest path's file name)."""
    from . import playermodule as pm
    d = os.path.join(folder, "data", "player")
    out = {}
    for f in sorted(_listing(d)):
        s = pm.seat_of_guest("data/player/" + f)
        if s and s not in out and os.path.isfile(os.path.join(d, f)):
            out[s] = os.path.join(d, f)
    return out


def package_player_dll(folder, seat=None):
    """The player module file of seat `seat` in the package `folder`, or None. Without a seat: the package's only one
    (None when it has none, or files of more than one seat: a damaged package)."""
    have = package_player_dlls(folder)
    if seat is not None:
        return have.get(seat)
    return next(iter(have.values())) if len(have) == 1 else None


def _clean_player_info(info, profile):
    """A player module's description from a package (hodlib/playerhost.place), checked; None when it can't be used."""
    from . import playermodule as pm
    seat = _player_seat(info)
    if not seat:
        return None
    sc = pm.seat_constants(seat)
    try:
        ib = int(str(info.get("image_base", "")), 16)
    except ValueError:
        return None
    if (info.get("name"), info.get("guest_path"), info.get("pe_name"), info.get("library"), ib) != \
            (sc["name"], sc["guest_path"], sc["pe_name"], sc["library"], sc["image_base"]):
        return None
    ds = info.get("dll_sha256")
    if not (isinstance(ds, str) and re.fullmatch(r"[0-9a-f]{64}", ds)):
        return None
    out = {"name": sc["name"], "profile": profile, "image_base": sc["image_base"], "guest_path": sc["guest_path"],
           "pe_name": sc["pe_name"], "library": sc["library"], "dll_sha256": ds, "player": True, "seat": seat}
    if info.get("host") is not None:   # (a character host, playerhost.place_host: a third-party markup character's
        # seat; the module file is the clone the Mod Loader made on this PC, listed with the seat's line as any other)
        h, ts, hk = info.get("host"), info.get("template_sha256"), info.get("host_key")
        if not (isinstance(h, str) and re.fullmatch(r"[a-z][a-z0-9]{0,15}", h)
                and all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in (ts, hk))):
            return None
        out.update(host=h, template_sha256=ts, host_key=hk)
    return out


def package_player_modules(market, profile):
    """[(package folder, checked info, library path)] of the installed packages' player modules for `profile` (their
    host library there, its description naming the SHA-256 of the package's own module file of its seat; a package
    has one, a damaged one with descriptions of several seats gives each), in package folder order. A package whose module file changed since (another build of the mod) is left out: its library was built
    from other guest code. The module code's digest (playerhost.extra_digest, in the description as extra_sha256) is
    not matched here on purpose: that code is the tools' own (tools/nathanmodule and the package's generated headers),
    not the package's, so this listing would need the mod's headers to tell; the Mod Loader's start runs
    playerhost.ensure first, whose placed() does match it and builds and places a new library when the code changed,
    and the editor never builds player modules. A library listed here is always one of the package's own module file."""
    from . import playermodule as pm
    out = []
    for d in sorted(_listing(market)) if os.path.isdir(market) else []:
        if d.endswith((".old", ".tmp")):
            continue
        folder = os.path.join(market, d)
        for seat in pm.SEATS:
            sc = pm.seat_constants(seat)
            jp = os.path.join(folder, FOLDER, profile, "%s.%s.json" % (sc["name"], profile))
            if not os.path.isfile(jp):
                continue
            try:
                with open(jp, encoding="utf-8") as fh:
                    info = _clean_player_info(safejson.load(fh), profile)
            except (OSError, ValueError, RecursionError):
                continue
            if not info or info["seat"] != seat:   # (a description under another seat's name: not used)
                continue
            lib = os.path.join(folder, FOLDER, profile, sc["library"])
            dll = package_player_dll(folder, seat)
            if os.path.isfile(lib) and dll and _sha(dll) == info["dll_sha256"]:
                out.append((folder, info, lib))
    return out


def _approved_path():
    from .customenemies import module_store
    return os.path.join(module_store(), "approved.json")


def approved():
    """{sha256 of a module DLL: its name}: the modules the person let in, by installing a level that brings them in the
    editor (their own builds and imports they agreed to) or through the Mod Loader (after its native-code question).
    A module in a package folder that came any other way (a copied or dumped DLC folder) is never registered."""
    try:
        with open(_approved_path(), encoding="utf-8") as f:
            d = safejson.load(f)
        if not isinstance(d, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in d.items()):
            return {}   # (damaged: as approve_package sees it, nothing is let in until it is fixed)
        return dict(d)
    except (OSError, ValueError, AttributeError, RecursionError):
        return {}


def _approved_damaged():
    """approved.json is there but not an object of names (so nothing it held is let in)."""
    if not os.path.exists(_approved_path()):
        return False
    try:
        with open(_approved_path(), encoding="utf-8") as f:
            d = safejson.load(f)
    except (OSError, ValueError):
        return True
    return not (isinstance(d, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in d.items()))


def approve_package(folder):
    """Record the enemy modules of the installed package `folder` as let in (called by the installs that asked)."""
    paths = []
    mroot = os.path.join(folder, FOLDER)
    for prof in sorted(os.listdir(mroot)) if os.path.isdir(mroot) else []:
        d = os.path.join(mroot, prof)
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if f.lower().endswith(".dll"):
                paths.append(os.path.join(d, f))
    return approve_files(paths)


def approve_files(paths, names=None):
    """Record the module DLLs `paths` as let in (approve_package's step; hodlib/playerhost.py's own builds of a player
    module's host library, made on this PC, go in this way, one file at a time). `names`: the names to record them
    under (a temp copy about to be swapped in: its file's name), else their files' names. -> the names newly added."""
    new = {}
    for i, p in enumerate(paths):
        new[_sha(p)] = names[i] if names else os.path.basename(p)
    if not new:
        return []
    os.makedirs(os.path.dirname(_approved_path()), exist_ok=True)
    with _FileLock(_approved_path() + ".lock"):   # (the editor and the Mod Loader may install at once: none is lost)
        have = {}
        if os.path.exists(_approved_path()):
            try:   # (a damaged list is not rewritten with only the new entries: earlier approvals would be lost)
                with open(_approved_path(), encoding="utf-8") as f:
                    d = safejson.load(f)
                if not isinstance(d, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in d.items()):
                    raise ValueError("not an object of names")
                have = dict(d)
            except (OSError, ValueError, RecursionError) as e:
                raise OSError("projects/enemymods/approved.json is damaged (%s): fix or remove it" % type(e).__name__)
        added = {h: f for h, f in new.items() if h not in have}
        if added:
            have.update(added)
            _atomic_text(_approved_path(), json.dumps(have, indent=1, sort_keys=True))
    return sorted(added.values())


class LockBusy(OSError):
    """The lock stayed held (another program of the tools is at work)."""


class _FileLock:
    """An OS lock on a lock file that stays in place (Windows msvcrt.locking, elsewhere fcntl.flock): only one program
    holds it at a time, and the system lets it go when that program ends, even when it is killed, so no stale lock
    ever needs taking over. Waits up to 40 s (LockBusy), then gives up; a lock file that can't be made raises at once
    (PermissionError: the folder can't be written)."""

    def __init__(self, path, wait=40):
        self.path = path
        self.wait = wait
        self.f = None

    def __enter__(self):
        import time
        self.f = open(self.path, "a+b")   # (PermissionError here: the folder can't be written)
        end = time.monotonic() + self.wait
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    self.f.seek(0)
                    msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError as e:
                import errno
                busy = e.errno in (errno.EACCES, errno.EDEADLK, errno.EAGAIN, getattr(errno, "EWOULDBLOCK", errno.EAGAIN))
                if not busy or time.monotonic() > end:   # (a drive without byte-range locks: no point waiting)
                    self.f.close()
                    self.f = None
                    if not busy:
                        raise
                    raise LockBusy("%s is held by another program of the tools" % os.path.basename(self.path))
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass   # (closing the file lets it go too)
        finally:
            self.f.close()
            self.f = None


def is_play_copy(folder):
    """Whether the package `folder` is the level editor's Play copy: a test, so it loses every clash with an installed
    chapter (its Play is refused then; the chapter keeps working)."""
    from .chapterpack import EDITOR_TEST_ID
    try:
        with open(os.path.join(folder, "editor_project.json"), encoding="utf-8") as f:
            d = safejson.load(f)
        return isinstance(d, dict) and d.get("id") == EDITOR_TEST_ID
    except (OSError, ValueError):
        return False


def _xex_base(path):
    """The guest address the clone XEX at `path` is built for (None when it can't be read)."""
    from .enemyclone import image_base
    try:
        with open(path, "rb") as f:
            return image_base(f.read())
    except Exception:  # noqa: BLE001  (a damaged XEX: no address, so it fits no module)
        return None


BASE_CLONE_NOTE = "enemies made from base-game enemies (%s) will not appear in the game without the HoD proxy"
SETTINGS = "baseclones.txt"   # (in hodmods: base clones' AI and sprites, read by the proxy at each stage start)
EXE_ENGINE = 3                # (tools/enemyai/hodai_exe.h kEngine: the proxy refuses a file for another engine)
MODE_NUM = {"extend": 1, "replace": 2}
MAX_BASE_CLONES = 64           # (hodproxy.cpp kMaxClones: the proxy takes the first 64 lines, refuses the rest)
MAX_BASE_CLONES_BYTES = (8 << 20) - 4096   # (bcx_read_settings refuses a baseclones.txt of 8 MB or more, whole)
MAX_DLC_SPRITES = 256          # (hodproxy/dlcspr.h kMax: "dlcopd" lines past it are refused)


def _cap_bytes(lines, notes, cap=None):
    """lines (base_clone_settings' [[clone line, opd line?, gravity line?], ..]) cut from the end until the file fits under the
    proxy's whole-file limit (bcx_read_settings refuses a baseclones.txt of 8 MB or more); those left out named in a
    note, as for MAX_BASE_CLONES."""
    cap = MAX_BASE_CLONES_BYTES if cap is None else cap
    size = 200 + sum(len(x) + 1 for one in lines for x in one)   # (200: the two head lines, with room)
    lost = []
    while lines and size > cap:
        one = lines.pop()
        size -= sum(len(x) + 1 for x in one)
        lost.append(one[0].split()[1])
    if lost:
        notes.append("the installed custom enemies made from base-game enemies have too much AI for the HoD proxy's "
                     "settings file (%d MB at most): these run as their bases, in the stock colours: %s (uninstall "
                     "some levels to free room)" % (cap >> 20, ", ".join(reversed(lost))))
    return lines


def _sound_line(gn, o, market, d, notes):
    """A base-game copy's own sounds (hodlib/enemysounds.py): ["sound <game name> <tag> <count>"] when its bank is in
    its package's data/sound (both languages), else [] (with a note when it should have one). The proxy loads the bank
    VX_ENEMY_<tag> from the copy's package once a stage and plays `sound "NAME"` as cue VX_<tag>_S<NN>; a proxy from
    before it refuses the line alone (the copy plays no sounds of its own)."""
    from . import enemysounds
    n = o.get("sounds")
    if not (isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= enemysounds.MAX_SOUNDS):
        return []
    tag = enemysounds.copy_tag(gn)
    sd = os.path.join(market, d, "data", "sound")
    if all(os.path.isfile(os.path.join(sd, enemysounds.bank_name(tag, jp) + x)) for jp in (False, True) for x in (".xsb", ".xwb")):
        return ["sound %s %s %d" % (gn, tag, n)]
    notes.append("%s (%s): its own sounds' bank is missing, so it plays none: install its level again" % (gn, d))
    return []


# Base-game classes whose copy gets a clone line even with no setting of its own (base_clone_settings): a Dracula copy
# for its forms' block of net ids; a Gergoth, Menace or Brauner copy so that hodmods/baseclones.txt exists at the game's
# start: the proxy's bcx_boot runs nothing without the file, and only then does its factory run the copy's RoomScope
# (its own room for the stock room words, hodproxy.cpp g_rt_fafni / g_rt_last / g_rt_brau; a proxy since ecff4314
# gives these three our factory without a line and drops the bare line itself, bcxkeep.h). The pre-filter and the line
# test read this one set (B-tools-baseclones-filter: the pre-filter named Dracula alone, so with a plain Gergoth,
# Menace or Brauner copy as the only base copy no file was written and the copy fought in the stock room)
ALWAYS_LINE_BASES = ("x1dr00", "fafni", "last", "brau")


def base_clone_settings(market):
    """(the text of hodmods/baseclones.txt, or None when no installed base clone has an AI or sprites of its own;
    [notes]). One line per such clone: "clone <game name> <mode 0|1|2> <sprites 0|1> <hex of its compiled AI | ->",
    followed by "gravity <game name> <k>" when it has a gravity of its own (customenemies.clean_gravity: the proxy
    writes the clone's gravity scale +232 = the class's own x k; a proxy from before it refuses that line alone, so the
    clone still runs, with the class's gravity), and "opd <game name> <file>" when its sprite folder has names of its
    own (customenemies.rename_copy_sprites: the game keys sprites by bare file name; a proxy from before it refuses that
    line alone), and "poke <game name> <hex offset> <hex byte>" lines for its boss settings (customenemies.
    BASE_GAME_BOSSES: "boss" -> +0xEC = 0/1, 1 only for a class on bossbyte.ALLOW; Gergoth's "floor_break" False ->
    +0xF3C1 = 1; written into the copy at the proxy's factory, before the spawn reads its boss byte; a proxy from before them refuses those lines alone, so
    the copy runs as its base). Every copy of Dracula (x1dr00) gets a clone line, even with nothing else: the proxy gives it
    the block of three net ids for its forms at its factory (a proxy from before it runs the copy without them, solo
    play is the same); so does every copy of Gergoth, Menace and Brauner, so the file exists and the proxy's factory runs
    their RoomScope (ALWAYS_LINE_BASES). The AI is compiled again from the package's recipe (as checked when it was installed); sprites only
    when the package holds the folder its install made (one installed before the renaming: the stock names, and a note
    to install it again). At most MAX_BASE_CLONES clones
    (the proxy's limit): those past it are named in a note. After them, one "dlcopd <game name> <folder> <stock .opd>
    <own .opd>" line per recoloured DLC variant with sprite names of its own (dlc_sprite_variants; not a base clone:
    the file may hold only these); a proxy from before them refuses those lines alone."""
    from . import bossbyte, enemyai
    from .customenemies import (BASE_GAME_BOSS_BYTE, BASE_GAME_FALL_DONE, BASE_GAME_NO_COLLISION, BASE_GAME_SPRITES, RECIPE, CustomEnemyError, basegame_folder, basegame_has_main_opd,
                                basegame_main_opd, basegame_modes, basegame_parts, check_project, copy_main_opd, sprite_code)
    lines, notes, seen = [], [], set()
    for d in sorted(os.listdir(market)) if os.path.isdir(market) else []:
        if d.endswith((".old", ".tmp")):
            continue
        try:
            with open(os.path.join(market, d, *RECIPE.split("/")), encoding="utf-8") as f:
                recipe = safejson.load(f)
            inst = (recipe.get("installed") or {}).get("enemies") or []
        except (OSError, ValueError, AttributeError, RecursionError):
            continue
        wanted = [o for o in inst if isinstance(o, dict) and o.get("basegame")
                  and (o.get("ai") or o.get("sprites") or o.get("gravity") or "boss" in o or "floor_break" in o
                       or (basegame_parts(o.get("game_name")) or ("",))[0] in ALWAYS_LINE_BASES or o.get("sounds"))
                  and isinstance(o.get("game_name"), str) and basegame_parts(o["game_name"])] if isinstance(inst, list) else []
        if not wanted:
            continue
        try:
            enemies, _ = check_project({"custom_enemies": recipe.get("enemies"), "enemy_art": recipe.get("art")})
        except CustomEnemyError as e:
            notes.append("%s: its custom enemies can't be read (%s): those made from base-game enemies run as their bases" % (d, e))
            continue
        by_id = {e["id"]: e for e in enemies}
        for o in wanted:
            gn = o["game_name"]
            base = basegame_parts(gn)[0]
            e = by_id.get(o.get("id"))
            if gn in seen or not e or e.get("base") != base:
                continue
            seen.add(gn)
            mode, code = 0, "-"
            ai = e.get("ai")
            if o.get("ai") and ai and ai.get("mode") in MODE_NUM and ai["mode"] in basegame_modes(base):
                try:
                    _, _, blob = enemyai.check(ai, base, [x["name"] for x in e.get("sounds") or []])
                    if blob:
                        mode, code = MODE_NUM[ai["mode"]], blob.hex()
                except enemyai.ScriptError as ex:
                    notes.append("%s (%s): its AI can't be compiled (%s): it runs as its base" % (gn, d, ex))
            folder = basegame_folder(gn)
            spr, opd = 0, None
            if base in BASE_GAME_SPRITES and o.get("sprites") == folder:   # (the proxy loads its main .opd: without it
                fdir = os.path.join(market, d, "data", "opd", "enemy", folder)   # the copy would be invisible)
                _, pkg, k = basegame_parts(gn)
                want = copy_main_opd(base, sprite_code(pkg, k))   # (its own name, made from its game name: unique)
                if o.get("opd") == want and os.path.isfile(os.path.join(fdir, want)):
                    spr, opd = 1, want
                elif o.get("opd") is None and basegame_has_main_opd(fdir, base):   # (installed before the renaming)
                    spr = 1
                    notes.append("%s (%s): its sprite files have the stock names, so it shares one look with the stock "
                                 "enemy in a stage that has both: install its level again so it keeps its own look "
                                 "beside stock enemies" % (gn, d))
                else:
                    notes.append("%s (%s): its own sprites are missing (%s): it is drawn in the stock colours; install "
                                 "its level again" % (gn, d, want if o.get("opd") is not None else basegame_main_opd(base)))
            grav = e.get("gravity") if o.get("gravity") and base not in BASE_GAME_NO_COLLISION else None
            pokes = []   # (its boss settings, as check_project kept them: only when unlike its base. "boss": true only
            # for a class on the boss-byte list, hodlib/bossbyte.py: any other class as a boss would never lose HP)
            if isinstance(e.get("boss"), bool) and (not e["boss"] or bossbyte.allowed(base)):
                pokes.append("poke %s %X %02X" % (gn, BASE_GAME_BOSS_BYTE, int(e["boss"])))
            if base == "fafni" and e.get("floor_break") is False:
                pokes.append("poke %s %X 01" % (gn, BASE_GAME_FALL_DONE))
            snd = _sound_line(gn, o, market, d, notes)   # (its own sounds' line, when its bank is there)
            if mode or spr or grav or pokes or snd or base in ALWAYS_LINE_BASES:   # (its gravity, opd and poke lines right after its
                # clone line: they go or stay together; a Dracula copy always has one, for its forms' net ids; so has a Gergoth, Menace or Brauner copy, so the proxy runs its RoomScope)
                lines.append(["clone %s %d %d %s" % (gn, mode, spr, code)] +
                             (["gravity %s %.2f" % (gn, grav)] if grav else []) +
                             (["opd %s %s" % (gn, opd)] if opd else []) + pokes + snd)
    if len(lines) > MAX_BASE_CLONES:   # (the proxy would refuse the rest: said, and left out of the file)
        lost = [ln[0].split()[1] for ln in lines[MAX_BASE_CLONES:]]
        notes.append("%d installed custom enemies made from base-game enemies have an AI, colours or gravity of their own; the HoD "
                     "proxy runs at most %d: these run as their bases, in the stock colours: %s (uninstall some levels to "
                     "free places)" % (len(lines), MAX_BASE_CLONES, ", ".join(lost)))
        lines = lines[:MAX_BASE_CLONES]
    dlc = ["dlcopd %s %s %s %s" % v[1:] for v in dlc_sprite_variants(market)]
    if len(dlc) > MAX_DLC_SPRITES:   # (the proxy would refuse the rest)
        notes.append("%d installed recoloured DLC variants have sprite names of their own; the HoD proxy takes at most %d: "
                     "these may draw in another enemy's colours: %s" % (len(dlc), MAX_DLC_SPRITES, ", ".join(
                         x.split()[1] for x in dlc[MAX_DLC_SPRITES:])))
        dlc = dlc[:MAX_DLC_SPRITES]
    lines = _cap_bytes(lines, notes, MAX_BASE_CLONES_BYTES - sum(len(x) + 1 for x in dlc))
    if not lines and not dlc:
        return None, notes
    head = ["# Written by the HoD editor / mod loader: AI and sprites of custom enemies made from base-game enemies.",
            "engine %d" % EXE_ENGINE]
    return "\n".join(head + [ln for one in lines for ln in one] + dlc) + "\n", notes


def base_clones(market):
    """[(package folder name, game name, enemy name)] of the installed custom enemies made from base-game enemies
    (from each package's installed recipe; they need the HoD proxy next to the game)."""
    from .customenemies import RECIPE, basegame_parts
    out = []
    for d in sorted(os.listdir(market)) if os.path.isdir(market) else []:
        if d.endswith((".old", ".tmp")):
            continue
        try:
            with open(os.path.join(market, d, *RECIPE.split("/")), encoding="utf-8") as f:
                inst = (safejson.load(f).get("installed") or {}).get("enemies") or []
        except (OSError, ValueError, AttributeError, RecursionError):
            continue
        for o in inst if isinstance(inst, list) else []:
            gn = o.get("game_name") if isinstance(o, dict) else None
            if isinstance(gn, str) and o.get("basegame") and basegame_parts(gn):
                nm = re.sub(r"[^\w .,'!?&-]", "", o.get("name") if isinstance(o.get("name"), str) else "")[:40].strip()
                out.append((d, gn, nm or gn))
    return out


def dlc_plain_copies(market):
    """[(package folder name, game name, enemy name)] of the installed plain copies of official DLC enemies (a DLC
    base, not a clone, not a base-game copy: they run the official module itself). Each wants the HoD proxy next to the
    game, not as best effort: a stage may place the stock enemy beside its copy (customenemies._stock_beside_variant
    lets that through for a proxy with dlc-module-reuse), and without the proxy Wrexxial v0.6.0 loads the module twice
    and crashes (B-em-dlc-stock-beside-variant); a stock enemy may also spawn that official enemy itself."""
    from .customenemies import BASES, RECIPE
    out = []
    for d in sorted(os.listdir(market)) if os.path.isdir(market) else []:
        if d.endswith((".old", ".tmp")):
            continue
        try:
            with open(os.path.join(market, d, *RECIPE.split("/")), encoding="utf-8") as f:
                inst = (safejson.load(f).get("installed") or {}).get("enemies") or []
        except (OSError, ValueError, AttributeError, RecursionError):
            continue
        for o in inst if isinstance(inst, list) else []:
            if not isinstance(o, dict) or o.get("basegame") or o.get("clone"):
                continue
            gn, base = o.get("game_name"), o.get("base")
            if isinstance(gn, str) and isinstance(base, str) and base in BASES:
                nm = re.sub(r"[^\w .,'!?&-]", "", o.get("name") if isinstance(o.get("name"), str) else "")[:40].strip()
                out.append((d, gn, nm or gn))
    return out


DLC_NAME_RE = re.compile(r"DLL_[A-Za-z0-9_]{1,12}\Z")    # (hodproxy/dlcspr.h parse: the variant's record name,
DLC_FOLDER_RE = re.compile(r"DLL_[A-Za-z0-9_]{1,28}\Z")  # its sprite folder, and word characters then ".opd" of at
DLC_FILE_RE = re.compile(r"[A-Za-z0-9_]{1,36}\.opd\Z")   # most 40, no "_arc", the own name lower-case)


def dlc_sprite_variants(market):
    """[(package folder name, game name, sprite folder, stock main .opd, own main .opd)] of the installed recoloured DLC
    variants whose sprite folder holds their main set under names of its own (customenemies.dlc_sprite_set; the file
    there). The HoD proxy draws them from those names ("dlcopd" lines of hodmods/baseclones.txt); without it they draw
    from the stock-named recoloured files, which a stock enemy or a player's soul loaded first may win."""
    from .customenemies import RECIPE
    out, seen = [], set()
    for d in sorted(os.listdir(market)) if os.path.isdir(market) else []:
        if d.endswith((".old", ".tmp")):
            continue
        try:
            with open(os.path.join(market, d, *RECIPE.split("/")), encoding="utf-8") as f:
                inst = (safejson.load(f).get("installed") or {}).get("enemies") or []
        except (OSError, ValueError, AttributeError, RecursionError):
            continue
        for o in inst if isinstance(inst, list) else []:
            if not isinstance(o, dict) or o.get("basegame") or o.get("clone"):
                continue
            gn, fo, st, own = (o.get(k) for k in ("game_name", "dlc_folder", "dlc_main", "dlc_opd"))
            if not all(isinstance(x, str) for x in (gn, fo, st, own)) or gn in seen:
                continue
            if not (DLC_NAME_RE.match(gn) and DLC_FOLDER_RE.match(fo) and DLC_FILE_RE.match(st)
                    and DLC_FILE_RE.match(own) and len(st) == len(own) and own == own.lower()
                    and "_arc" not in st.lower() + "/" + own and st.lower() != own):
                continue
            if not os.path.isfile(os.path.join(market, d, "data", "enemy", fo, own)):
                continue
            seen.add(gn)
            out.append((d, gn, fo, st, own))
    return out


def _bc_note(bc):
    names = sorted({d for d, _, _ in bc})
    return BASE_CLONE_NOTE % ", ".join(names[:3] + (["..."] if len(names) > 3 else []))


# What plan() tells of a game mod's kit shot module that can't be used, in place of "its author must build it again":
# its host library is built on this PC by the Mod Loader (hodlib/cotmkit.py), which builds it again at Start or Apply.
KIT_BUILT_HERE = ("the Mod Loader builds it again on this PC when you press Start or Apply (a few minutes; clone "
                  "building must be set up: the Enemy Maker's Set up clone building…)")


# A cloned enemy's module built from other AI engine sources than these tools' (enemymodule.engine_version, recorded in
# its JSON; none before 0.1.1; older or newer tools alike: a hash tells no order): it still runs, with the AI rules it
# was built with. Said by Install, Play, the Mod Loader (plan's
# problems) and the chapter / share pack exports (enemylib.old_engine_notes); the Enemy Maker flags it too
OLD_ENGINE_NOTE = ("%s was built with different AI rules than these tools: rebuild it in the Enemy Maker (Build modules) "
                   "and install its level again, or ask its author for a new build (until then it runs with the rules "
                   "it was built with)")


def _own_xex_in(folder, name):
    """The installed XEX of the enemy made from scratch `name` in a package folder (its game name differs from the name
    only in case: customenemies.clone_game_name), or None."""
    d = os.path.join(folder, "dll", "enemy")
    try:
        for f in os.listdir(d):
            if f.lower() == name.lower() + ".dll":
                return os.path.join(d, f)
    except OSError:
        pass
    return None


def own_build_mismatch(market, d, game_name, xex, used):
    """Why the module chosen for an installed enemy made from scratch (hodlib/scratch/ownkind.py) can't run package d's
    XEX `xex` (a text with one %s for its label), or None. used: plan's (info, who, owner folder name, library). The
    module's own record of the XEX it was built from (xex_sha256) decides; a module from before that record is compared
    through its own package's installed XEX instead. Clones are never asked."""
    info, _, owner, _ = used
    try:
        mine = _sha(xex)
    except OSError:
        return None   # (a missing XEX is said elsewhere: its base address can't be read either)
    built = info.get("xex_sha256")
    if built is None:
        theirs = _own_xex_in(os.path.join(market, owner), game_name)
        try:
            built = _sha(theirs) if theirs else None
        except OSError:
            built = None
    if built is None or built == mine:
        return None
    if owner == d:
        return ("%s and its enemy module are from different builds of it, so its stage would run the module against the "
                "wrong code: install the level again, or ask its author to build it again")
    return ("%%s is another build of the same enemy than the one %s brought (same name and guest address, different code), "
            "and only one module can run for that name, so this stage would run %s's module against the wrong code: take "
            "one of the two levels out" % (owner, owner))


def plan(exe, market):
    """What sync() would do: {"profile", "runtime", "modules": [(folder, info, lib)], "problems": [str],
    "unusable": {package folder names whose cloned enemies can't run in this game: their stages would stop it},
    "why": {package folder name: [the problems that are that package's own]},
    "base_clones": base_clones(market) (they need the proxy, no module),
    "dlc_sprites": dlc_sprite_variants(market) (the proxy keeps their colours beside stock copies: best effort),
    "dlc_copies": dlc_plain_copies(market) (the proxy shares their official module with a stock one: needed),
    "player_modules": [(folder, info, lib)]: game mods' player modules, at most one per seat (package_player_modules;
    two packages with one seat's module: neither is used),
    "player_unbuilt": [(folder, the problem's text)]: packages with a player module file but no host library there}.
    Modules go by package folder order, the level editor's Play copy last: where its modules clash with an installed
    chapter's, Play's copy is the one left out (Play refuses), never the chapter."""
    rt, prof = runtime_of(exe)
    res = {"profile": prof, "runtime": rt, "modules": [], "problems": [], "unusable": set(), "why": {}, "base_clones": [],
           "dlc_sprites": [], "dlc_copies": [], "player_modules": [], "player_unbuilt": []}
    if not prof:
        return res
    res["base_clones"] = base_clones(market)
    res["dlc_sprites"] = dlc_sprite_variants(market)   # (the proxy when it can be placed: best effort, as a keep file)
    res["dlc_copies"] = dlc_plain_copies(market)   # (the proxy, no module: as base clones, not best effort)

    def problem(d, text):
        res["problems"].append(text)
        res["why"].setdefault(d, []).append(text)

    cache = {}   # (the runtime's exports and the approvals, read once and only when needed)

    def unusable_why(who, lib):
        """Why the module file `lib` can't be registered (None when it can)."""
        if "ok" not in cache:
            cache["ok"] = approved()
        if _sha(lib) not in cache["ok"]:
            if _approved_damaged():   # (a list that can't be read lets nothing in)
                why = "projects/enemymods/approved.json can't be read: fix or remove it, then install its level again"
            else:
                why = "install its level again with one of them"
            return ("%s was not installed through the editor or the Mod Loader, so it is not used (it is native code) "
                    "and its stage would stop the game: %s" % (who, why))
        if not can_read_pe():
            return None
        prefix = IMPORT_PREFIX.get(prof)
        imp = _imports(lib, prefix) if prefix else _imports(lib)
        if not imp or (foreign_runtime(imp, prof) if prefix else any(k.lower() != rt.lower() for k in imp)):
            return "%s is damaged or built for another recomp, so its stage would stop the game: its author must build it again" % who
        lacking = []
        for k, v in imp.items():   # (each library it imports from, beside the game)
            if ("have", k.lower()) not in cache:
                f = os.path.join(os.path.dirname(exe), k)
                cache[("have", k.lower())] = _exports(f) if os.path.isfile(f) else set()
            lacking += [s for s in v if s not in cache[("have", k.lower())]]
        if lacking:
            return ("%s was built for another version of this game's runtime (%d functions missing), so its stage would "
                    "stop the game: its author must build it again" % (who, len(lacking)))
        return None

    told = {}   # (package folder name, guest path) -> (its address, the message): modules left out, said at the end
    # unless the same clone at the same address from another package stands in for it (then its stage runs)
    seen = {}   # guest path -> (info, who, package folder name, library file)
    slots = {}
    mods = package_modules(market, prof)
    play = {f for f in {m[0] for m in mods} if is_play_copy(f)}
    mods.sort(key=lambda m: m[0] in play)   # (a stable sort: package folder order otherwise)
    for folder, info, lib in mods:
        d = os.path.basename(folder)
        who = "%s (%s)" % (info["name"], d)
        gp, slot = info["guest_path"], info["image_base"]
        if gp in seen:   # (the same clone in another level: one module; a package whose clone needs another address
            # is found below, by its own XEX)
            o = seen[gp]
            if folder in play and o[0]["image_base"] == slot and _sha(lib) != _sha(o[3]):
                why = unusable_why(who, lib)
                if not why:   # (Play's own build of the very same clone, same name and address: the one tested is used)
                    res["modules"] = [m if m[1]["guest_path"] != gp else (folder, info, lib) for m in res["modules"]]
                    seen[gp], slots[slot] = (info, who, d, lib), who
                else:   # (safe, the same clone at the same address, but not the build the person made: a note
                    # for Play only, not one of the game's module problems)
                    res["why"].setdefault(d, []).append(
                        "%s's own build of %s can't be used here (not let in, damaged or built for another runtime "
                        "version): %s's build of the same enemy runs instead" % (d, info["name"], o[2]))
            continue
        if slot in slots:
            told[(d, gp)] = (slot, "%s needs the guest address 0x%08X that %s uses, so %s's stage would stop the game: "
                                   "take one of them out, or ask its author to build it again for another address"
                                   % (who, slot, slots[slot], d))
            continue
        why = unusable_why(who, lib)
        if why and info.get("shot") and not is_own_shot_name(info["name"]):   # (a game mod's kit shot module: its
            # host library is built on this PC by the Mod Loader, hodlib/cotmkit.py, never by the mod's author)
            why = why.replace("install its level again with one of them", "press Start or Apply in the Mod Loader "
                                                                          "(it puts it in place again)") \
                .replace("install its level again", "press Start or Apply in the Mod Loader") \
                .replace("its author must build it again", KIT_BUILT_HERE)
        if why:
            told[(d, gp)] = (slot, why)
            continue
        seen[gp], slots[slot] = (info, who, d, lib), who
        res["modules"].append((folder, info, lib))
    # every installed clone needs a usable module here, built for the address its own XEX sits at, and its XEX must
    # have the current layout: the game would stop at its stage without the module, a module for another address
    # jumps into nothing, and a module of another layout reads past the clone's image
    from .customenemies import RECIPE
    from .enemyclone import layout_ok
    try:   # (a module built from other AI engine sources than these tools': said, never refused; it runs as it was built)
        from .enemymodule import engine_version
        engine_now = engine_version()
    except (OSError, ImportError):   # (no engine sources here: nothing to compare)
        engine_now = None
    old_told = set()
    for d in sorted(os.listdir(market)) if os.path.isdir(market) else []:
        if d.endswith((".old", ".tmp")):
            continue
        try:
            with open(os.path.join(market, d, *RECIPE.split("/")), encoding="utf-8") as f:
                inst = (safejson.load(f).get("installed") or {}).get("enemies") or []
        except (OSError, ValueError, AttributeError, RecursionError):
            continue
        for o in inst if isinstance(inst, list) else []:
            gn = o.get("game_name") if isinstance(o, dict) else None
            own = o.get("own") is True   # (made from scratch, hodlib/scratch/ownkind.py: its module is needed as a clone's)
            if not (isinstance(gn, str) and (o.get("clone") or own) and re.fullmatch(r"DLL_[A-Za-z0-9]{5}", gn)):
                continue
            gp = module_paths(gn)[0]
            nm = re.sub(r"[^\w .,'!?&-]", "", o.get("name") if isinstance(o.get("name"), str) else "")[:40].strip()
            label = "%s (%s)" % (nm or gn, d)
            xex = os.path.join(market, d, "dll", "enemy", gn + ".dll")
            if gp not in seen:
                res["unusable"].add(d)
                if (d, gp) not in told:
                    problem(d, "%s has no usable enemy module for %s (missing, from an older version or damaged): its "
                               "stage would stop the game; install the level again, or ask its author for a new build"
                               % (label, prof))
                continue
            if own:   # (made from scratch: the module used for its name must be built from this very XEX, else one
                # level's host library would run against another build's guest code: S1 review)
                why = own_build_mismatch(market, d, gn, xex, seen[gp])
                if why:
                    res["unusable"].add(d)
                    problem(d, why % label)
                    continue
            if not own and not layout_ok(xex):   # (an own enemy's XEX has no clone AI area)
                res["unusable"].add(d)
                problem(d, "%s was installed by an older version of the tools: install the level again" % label)
                continue
            if not own and not o.get("mod") and engine_now and seen[gp][0].get("engine") != engine_now and \
                    gp not in old_told:   # (a mod enemy's module has no AI engine in it: nothing to compare)
                old_told.add(gp)
                problem(d, OLD_ENGINE_NOTE % label)
            used, at, owner = seen[gp][1], seen[gp][0]["image_base"], seen[gp][2]
            mine = _xex_base(xex)
            if mine != at:
                res["unusable"].add(d)
                if owner == d:   # (its own module: the package is damaged)
                    problem(d, "%s and its enemy module were built for different guest addresses, so its stage would "
                               "stop the game: install the level again" % label)
                else:
                    problem(d, "%s needs its enemy module at %s, but the module used for that name is %s's, at 0x%08X, "
                               "so %s's stage would stop the game: take one of the two levels out"
                               % (label, "0x%08X" % mine if mine is not None else "its own address", used, at, d))
    for (d, gp), (slot, text) in told.items():
        if not (gp in seen and seen[gp][0]["image_base"] == slot):   # (else the same clone elsewhere stands in)
            problem(d, text)
    pooled = [(f, i) for f, i, _ in res["modules"] if i.get("shot") and not is_own_shot_name(i["name"]) and not _cotm_shot(i)]
    if pooled and pool_size() == 0:   # (an added mod's shot modules need the pool's marks: an older proxy registers
        # only the CotM kit's fixed seven and refuses any other line)
        res["modules"] = [m for m in res["modules"] if (m[0], m[1]) not in pooled]
        for f, i in pooled:
            problem(os.path.basename(f), "%s brings the shot module %s, which needs a HoD proxy with the shot-module pool "
                                         "(hodshotmodules 3): update the tools" % (os.path.basename(f), i["name"]))
    elif pooled and len([1 for _f, i, _l in res["modules"] if i.get("shot")]) > pool_size():
        keep, n = [], 0
        for m in res["modules"]:   # (the pool's order: the later shot modules are the ones left out)
            if m[1].get("shot"):
                n += 1
                if n > pool_size():
                    problem(os.path.basename(m[0]), "%s is left out: the shot-module pool holds %d shot modules and is "
                                                    "full" % (m[1]["name"], pool_size()))
                    continue
            keep.append(m)
        res["modules"] = keep
    # game mods' player modules (hodlib/playerhost.py): one per seat at most, each library let in and fitting this
    # runtime; two packages with one seat's module: neither is used (the game registers one module per guest path)
    pms = package_player_modules(market, prof)
    by_seat = {}
    for folder, info, _ in pms:
        by_seat.setdefault(info["seat"], []).append(os.path.basename(folder))
    for folder, info, lib in pms:
        d = os.path.basename(folder)
        who = "the player module %s (%s)" % (info["name"], d)
        others = [x for x in by_seat[info["seat"]] if x != d]
        if others:
            problem(d, "%s can't be used: %s bring%s seat %d's module too (the game registers one module per guest "
                       "path), so neither runs: take one of the mods out"
                    % (who, " and ".join(others), "s" if len(others) == 1 else "", info["seat"]))
            continue
        why = unusable_why(who, lib)
        if why:
            problem(d, why.replace("install its level again", "turn its game mod off and on again in the Mod Loader")
                    .replace("its author must build it again", "turn its game mod off and on again in the Mod Loader "
                                                               "(it builds it again)"))
            continue
        res["player_modules"].append((folder, info, lib))
    have = {f for f, _, _ in pms}
    for d in sorted(_listing(market)) if os.path.isdir(market) else []:
        folder = os.path.join(market, d)
        if not d.endswith((".old", ".tmp")) and folder not in have and package_player_dlls(folder):
            text = ("%s has a player module with no host library built for it on this PC yet (the Mod Loader builds "
                    "it when its game mod is turned on): its character can't be played until then" % d)
            problem(d, text)
            res["player_unbuilt"].append((folder, text))   # (the Mod Loader says it neutrally when a build is cached
            # or being built: playerhost.pending)
    return res


def _atomic_copy(src, dst):
    """Copy through a temp file swapped in: an interrupted copy never leaves half a dxgi.dll or module."""
    tmp = "%s.%s.tmp" % (dst, uuid.uuid4().hex[:8])
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _game_running(exe):
    try:   # (the game's own process: a launcher exe the tools are pointed at is not it)
        from . import gamepaths, procs
        gx = gamepaths.game_exe(exe) if exe else None
        if gx:   # (this install's game only, by its full path: another install's game does not hold these files)
            return procs.exe_running(gx)
        return any(procs.find_pid(n) for n in gamepaths.EXE_NAMES)   # (no exe known: any game, as before)
    except Exception:  # noqa: BLE001  (no way to tell: files in use show up as errors below)
        return False


def _atomic_text(path, text, tries=20):
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:8])   # (the editor and the loader may both write)
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        for i in range(tries):   # (Windows: a reader holding the file open makes the swap fail for a moment)
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if i == tries - 1:
                    raise
                import time
                time.sleep(0.05)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


KEEP, OFF = "fastplay.keep", "fastplay.off"
COLLISION_KEEP = "collision-shapes.keep"   # (the game mod Extended collision: the proxy runs the half and quarter blocks)
REDIRECTS_KEEP = "redirects.keep"   # (game mods' file redirects: the Mod Loader writes it while they are on, the proxy serves them)


def _listing(folder):
    """The folder's names, or none when it can't be read."""
    try:
        return os.listdir(folder)
    except OSError:
        return []


def _kept(hm):
    """Whether a keep file asks for the proxy with no module needing it: Play's fast start (fastplay.keep, unless
    fastplay.off), the game mod Extended collision (collision-shapes.keep) or game mods' file redirects
    (redirects.keep, written and removed by the Mod Loader)."""
    return ((os.path.exists(os.path.join(hm, KEEP)) and not os.path.exists(os.path.join(hm, OFF)))
            or os.path.exists(os.path.join(hm, COLLISION_KEEP))
            or os.path.exists(os.path.join(hm, REDIRECTS_KEEP))
            or any(n.endswith(".keep") and n != KEEP for n in _listing(hm)))   # (a
    # game mod's other proxy feature: <feature>.keep, written and removed by the Mod Loader)


def proxy_md5(path):
    """MD5 (hex) of a proxy file, or None when it can't be read (for the log line saying which proxy the game loads)."""
    import hashlib
    try:
        with open(path, "rb") as f:
            return hashlib.md5(f.read()).hexdigest()
    except OSError:
        return None


def prepare_fastplay(exe, market, proxy=None, keep_proxy=False):
    """Before Play starts the game: the proxy in place (kept from now on: hodmods/fastplay.keep) and a one-start request
    hodmods/fastplay.json. Returns the nonce Play passes as HOD_FASTPLAY, or None (no proxy, or hodmods/fastplay.off:
    Play goes the slow way). The keep file is never left behind when the proxy could not be placed.
    Which proxy: tools/bin/hodproxy/dxgi.dll as always; `proxy` (a file): that one is placed instead (a test build);
    keep_proxy: the game folder's own dxgi.dll stays when it is the HoD proxy, whichever build (a tester's copy), and
    is placed from tools/bin only when there is none. The default is unchanged: a different build next to the game is
    replaced (a tools update reaches the player's game through Play)."""
    global PROXY
    if proxy and not (os.path.isfile(proxy) and is_ours(proxy)):
        raise SyncError("--proxy %s is not a HoD proxy build (no such file, or it lacks the proxy's mark)" % proxy)
    if keep_proxy and not proxy:
        dxgi = os.path.join(os.path.dirname(exe), "dxgi.dll") if exe else None
        if dxgi and os.path.exists(dxgi) and is_ours(dxgi):
            proxy = dxgi   # (sync then finds it "current": nothing is copied over it)
    if not runtime_of(exe)[1] or not os.path.exists(proxy or PROXY):
        return None
    if proxy and os.path.abspath(proxy) != os.path.abspath(PROXY):
        saved = PROXY
        PROXY = proxy   # (sync and its checks read this module's PROXY: this start only, put back below)
        try:
            return prepare_fastplay(exe, market)
        finally:
            PROXY = saved
    hm = os.path.join(os.path.dirname(exe), FOLDER)
    if os.path.exists(os.path.join(hm, OFF)):
        return None
    keep = os.path.join(hm, KEEP)
    new_keep = False
    for attempt in range(3):   # (another program's tidy-up may take an empty hodmods away meanwhile: made again)
        os.makedirs(hm, exist_ok=True)
        new_keep = not os.path.exists(keep)
        try:
            if new_keep:
                _atomic_text(keep, "Play's fast start uses the HoD proxy: it stays next to the game (fastplay.off turns it off).\n")
            break
        except FileNotFoundError:
            if attempt == 2:
                raise
    try:
        sync(exe, market)
    finally:
        dxgi = os.path.join(os.path.dirname(exe), "dxgi.dll")
        placed = os.path.exists(dxgi) and is_ours(dxgi)
        if not placed and new_keep and os.path.exists(keep):   # (not placed: no keep file, Play goes the slow way)
            os.remove(keep)
        if not placed:   # (and nothing of the fast start's is left next to the game)
            _tidy_lock(hm, exe)
    if not placed:
        return None
    for sig in FAST_SIGNALS:   # (Play writes these once the lobby is set: never one left from an earlier start)
        try:
            os.remove(os.path.join(hm, sig))
        except FileNotFoundError:
            pass
    log = os.path.join(hm, "hodproxy.log")   # (Play reads this start's log to know which steps the proxy took on:
    # never the last one's, so it is moved aside as the proxy does (the last 5 starts kept), else removed, else emptied)
    for step in (lambda: rotate_proxy_logs(hm), lambda: os.remove(log), lambda: open(log, "w").close()):
        if not os.path.exists(log):
            break
        try:
            step()
        except OSError:
            pass
    nonce = uuid.uuid4().hex
    _atomic_text(os.path.join(hm, "fastplay.json"), json.dumps({"nonce": nonce}, indent=1) + "\n")
    return nonce


FAST_SIGNALS = ("fastplay.menu", "fastplay.start")   # (the proxy's menu steps wait for them: FAST_PLAY.md section 7)


def sync(exe, market):
    """Make <exe folder>/hodmods and the proxy match the installed packages. Returns plan(); SyncError when files
    can't be read or written (the game running, no proxy built, two dxgi files). What changes is worked out first,
    without writing: nothing is written (not even hodmods/) when nothing has to change, or for an exe that is not a
    recomp. Changes are made under a lock (hodmods/sync.lock: the editor, Play and the Mod Loader never interleave).
    Placing the proxy only for Play's fast start (hodmods/fastplay.keep, no module needs it) is best effort: what
    stands in its way, including a folder or lock it can't have, is skipped quietly; cleaning up modules is not.
    A SyncError while installed packages have enemies made from base-game enemies says that those will not appear."""
    try:
        return _sync_outer(exe, market)
    except SyncError as e:
        try:
            bc = base_clones(market) if runtime_of(exe)[1] else []
        except OSError:
            bc = []
        placed = proxy_current(exe)   # (this build in place already: they appear, whatever else failed)
        if bc and not placed and BASE_CLONE_NOTE.split("(")[0] not in str(e):
            raise SyncError("%s; %s" % (e, _bc_note(bc))) from None
        raise


def proxy_current(exe):
    """Whether this build of the HoD proxy (tools/bin/hodproxy/dxgi.dll) is next to the game (an older proxy may lack
    what installed levels need, such as the base-game names)."""
    if not exe:   # (no game: nothing is next to it)
        return False
    try:
        dxgi = os.path.join(os.path.dirname(exe), "dxgi.dll")
        return os.path.exists(dxgi) and is_ours(dxgi) and _sha(dxgi) == _sha(PROXY)
    except OSError:
        return False


def runtime_listed(exe):
    """Whether hodmods/modules.txt names the rexruntime build next to the game (its time stamp and size), as the proxy
    checks at start before it adds modules or the base-game names: false after a game update until a sync."""
    name = runtime_of(exe)[0] if exe else None
    if not name:
        return False
    try:
        ts, size = stamp(os.path.join(os.path.dirname(exe), name))
        with open(os.path.join(os.path.dirname(exe), FOLDER, "modules.txt"), encoding="utf-8", errors="replace") as f:
            for line in f:
                parts = line.split()
                if len(parts) == 4 and parts[0] == "runtime":
                    return int(parts[2], 16) == ts and int(parts[3], 16) == size
    except (OSError, ValueError, struct.error):
        pass
    return False


def base_clones_ready(exe):
    """Whether custom enemies made from base-game enemies will appear: this build of the proxy next to the game and
    its list naming the running rexruntime build (the proxy adds their names only then)."""
    return proxy_current(exe) and runtime_listed(exe)


def _sync_outer(exe, market):
    try:
        p, todo = _sync(exe, market, dry=True)
    except SyncError:
        raise
    except Exception as e:  # noqa: BLE001  (damaged files: a message, never a crash of the editor or the loader)
        raise SyncError("the files next to the game could not be read (%s)" % e)
    if not p["profile"] or not todo:
        return p
    folder = os.path.dirname(exe)
    hm = os.path.join(folder, FOLDER)
    best_effort = _keep_only(hm, p) and not _needs_cleanup(todo)
    if (best_effort or _removal_only(p, todo)) and _game_running(exe):
        return p   # (only the fast start's proxy, or taking an unused proxy away, waits: next time)
    for attempt in range(3):   # (another program's tidy-up may take an empty hodmods away meanwhile: made again)
        lock = _make_and_lock(hm, best_effort, last=attempt == 2)
        if lock is not _GONE:
            break
    if lock is None:
        return p
    try:
        return _sync(exe, market)[0]
    except SyncError:
        raise
    except Exception as e:  # noqa: BLE001  (a file gone or damaged since the dry run: a message)
        raise SyncError("the files next to the game could not be read or written (%s)" % e)
    finally:
        tidy = _tidy_ready(hm, exe)   # (its own parts go while the lock is held)
        lock.__exit__(None, None, None)
        if tidy:
            _tidy_finish(hm)


_GONE = object()


def _make_and_lock(hm, best_effort, last):
    """hodmods made and checked writable, then its lock taken. None: best effort gives up quietly; _GONE: the folder
    went meanwhile (not on the last try); SyncError otherwise."""
    try:
        os.makedirs(hm, exist_ok=True)
        probe = os.path.join(hm, "write.%s.tmp" % uuid.uuid4().hex[:8])   # (os.access does not see Windows ACLs)
        with open(probe, "w") as f:
            f.write("")
        for i in range(20):   # (a scanner may hold the new file for a moment)
            try:
                os.remove(probe)
                break
            except FileNotFoundError:
                break
            except OSError:
                if i == 19:
                    raise
                import time
                time.sleep(0.05)
    except OSError as e:
        if isinstance(e, FileNotFoundError) and not last:
            return _GONE
        if best_effort:
            return None
        raise SyncError("%s can't be written (%s): the enemy modules and the HoD proxy can't be put next to the game"
                        % (hm, e))
    try:   # (best effort waits a moment only: Play is not kept waiting for another program's sync)
        return _FileLock(os.path.join(hm, "sync.lock"), wait=1 if best_effort else 40).__enter__()
    except LockBusy:
        if best_effort:
            return None
        raise SyncError("another program of the tools is updating the enemy modules next to the game: try again")
    except OSError as e:   # (the lock file could not be made, or the drive can't lock files)
        if isinstance(e, FileNotFoundError) and not last:
            return _GONE
        if best_effort:
            return None
        if isinstance(e, FileNotFoundError):
            raise SyncError("%s kept going away while another program of the tools tidied it: try again" % hm)
        if isinstance(e, PermissionError):
            raise SyncError("%s can't be written (%s): the enemy modules and the HoD proxy can't be put next to the game"
                            % (hm, e))
        raise SyncError("the drive of %s can't lock files (%s): the enemy modules and the HoD proxy can't be kept "
                        "up to date there" % (hm, e))


OLD_LOGS = ("hodproxy.prev.log",) + tuple("hodproxy.%d.log" % k for k in range(1, 5))   # (the proxy keeps 5 starts)
TIDY = {"sync.lock", "modules", "hodproxy.log", "fastplay.used"} | set(OLD_LOGS)   # (what a sync leaves when nothing is needed)


def rotate_proxy_logs(hm):
    """Shifts the HoD proxy's logs as the proxy does at its start (hodproxy.cpp): hodproxy.log becomes hodproxy.1.log,
    1 becomes 2, up to hodproxy.4.log (the oldest goes). The proxy then finds no hodproxy.log and moves nothing."""
    for k in range(3, -1, -1):
        src = os.path.join(hm, "hodproxy.%d.log" % k if k else "hodproxy.log")
        if os.path.exists(src):
            os.replace(src, os.path.join(hm, "hodproxy.%d.log" % (k + 1)))


def _tidy_ready(hm, exe):
    """Called while holding hodmods' lock: when nothing is left in hodmods but the lock file, an empty modules folder
    and the proxy's old logs, and our proxy is not next to the game (every module and Play's fast start gone), the
    logs and modules/ go now and True says the rest may go once the lock is let go (_tidy_finish). Windows only:
    there a lock file another program has open can't be deleted, so no one ever holds a lock on a deleted file while
    a third program makes a new one."""
    if os.name != "nt":
        return False
    try:
        dxgi = os.path.join(os.path.dirname(exe), "dxgi.dll")
        if os.path.exists(dxgi) and is_ours(dxgi):
            return False
        names = set(os.listdir(hm))
        if "sync.lock" not in names or not names <= TIDY:
            return False
        if "modules" in names and os.listdir(os.path.join(hm, "modules")):
            return False
        for f in ("hodproxy.log", "fastplay.used") + OLD_LOGS:
            if f in names:
                os.remove(os.path.join(hm, f))
        if "modules" in names:
            os.rmdir(os.path.join(hm, "modules"))
        return True
    except OSError:
        return False   # (a log the game holds, something new came in: what is left stays)


def _tidy_finish(hm):
    """After the lock is let go: the lock file (fails while another program has it open: then all stays, and that
    program finds its folder as it was) and the empty folder. A program that made hodmods just before makes it again
    (_make_and_lock, prepare_fastplay)."""
    try:
        os.remove(os.path.join(hm, "sync.lock"))
        os.rmdir(hm)
    except OSError:
        pass


def _tidy_lock(hm, exe):
    """The tidy-up outside a sync (Play's fast start that could not place the proxy): an empty hodmods goes; else under
    its lock, when no other program holds it, as a sync does."""
    if os.name != "nt":
        return
    try:
        if not os.listdir(hm):
            os.rmdir(hm)
            return
        lock = _FileLock(os.path.join(hm, "sync.lock"), wait=0).__enter__()
    except (LockBusy, OSError):
        return
    try:
        tidy = _tidy_ready(hm, exe)
    finally:
        lock.__exit__(None, None, None)
    if tidy:
        _tidy_finish(hm)


def _removal_only(p, todo):
    """Only taking the proxy (and its list) away, no module wanted or stale: that can wait while the game runs."""
    return not p["modules"] and not p.get("player_modules") and not p.get("base_clones") and not p.get("dlc_sprites") and not p.get("dlc_copies") and bool(todo) and {t if isinstance(t, str) else "module" for t in todo} <= {"unproxy", "unchain", "unlist", "unsettings"}


def _keep_only(hm, p):
    """Only a keep file wants the proxy (Play's fast start or Extended collision: _kept), or recoloured DLC variants'
    own sprite names (dlc_sprites: they draw without it, as before), no module: best effort. Plain DLC copies
    (dlc_copies) need it, as base clones do."""
    return not p["modules"] and not p.get("player_modules") and not p.get("base_clones") and not p.get("dlc_copies") and bool(_kept(hm) or p.get("dlc_sprites"))


def _needs_cleanup(todo):
    """Steps that are not best effort even for the fast start alone: taking modules or the proxy away."""
    return bool({t for t in todo if isinstance(t, str)} - {"chain", "proxy", "list", "settings"})


def _sync(exe, market, dry=False):
    """(plan, what has to change); with dry=False the changes are made too."""
    p = plan(exe, market)
    if not p["profile"]:
        return p, []
    folder = os.path.dirname(exe)
    hm = os.path.join(folder, FOLDER)
    mdir = os.path.join(hm, "modules")
    mt = os.path.join(hm, "modules.txt")
    dxgi, chain = os.path.join(folder, "dxgi.dll"), os.path.join(folder, CHAIN)
    want = {info["library"]: lib for _, info, lib in p["modules"]}
    want.update((info["library"], lib) for _, info, lib in p.get("player_modules") or [])
    # (Play's fast start uses the proxy too: it stays once Play put it, unless fastplay.off says otherwise; so does the
    # game mod Extended collision while collision-shapes.keep is there; for those alone it is best effort)
    # (recoloured DLC variants' own sprite names too: they draw without the proxy, so they want it only as a keep file does)
    keep = _kept(hm) or bool(p.get("dlc_sprites"))
    bc = p.get("base_clones")   # (enemies made from base-game enemies: the proxy, no module)
    # (plain copies of official DLC enemies: the proxy, no module; its dlc-module-reuse keeps a stock one beside the
    # copy from crashing the game, B-em-dlc-stock-beside-variant)
    bc = bc or p.get("dlc_copies")
    keep_only = keep and not want and not bc
    st = os.path.join(hm, SETTINGS)
    st_text, p["notes"] = base_clone_settings(market) if bc or p.get("dlc_sprites") else (None, [])
    # (an AI that no longer compiles, a damaged recipe: said where problems are said, by Install, Play and the loader)
    p["problems"].extend(n for n in p["notes"] if n not in p["problems"])
    # what has to change
    todo = []
    if want or bc or keep:
        place = True
        if not os.path.exists(PROXY):
            if keep_only:
                place = False
            else:
                raise SyncError("tools/bin/hodproxy/dxgi.dll is missing (build it with tools/hodproxy/build.cmd)")
        if place and os.path.exists(dxgi) and not is_ours(dxgi) and os.path.exists(chain):
            if keep_only:
                place = False
            else:
                raise SyncError("%s and %s are both there and neither is the HoD proxy: move one of them away" % (dxgi, chain))
        if place:
            ts, size = stamp(os.path.join(folder, p["runtime"]))
            lines = ["# Written by the HoD editor / mod loader: enemy modules of the installed packages.",
                     "runtime %s %08X %08X" % (p["runtime"], ts, size)]
            pool = pool_size()   # (the pool's slot field: only with its marks, an older proxy refuses it: slot_field_ok)
            for _, info, _ in p["modules"]:
                lines.append(modules_line(info, slot_field_ok(info.get("image_base"), pool)))
            for _, info, _ in p.get("player_modules") or []:   # (exactly its seat's line the proxy accepts: player_line)
                lines.append(player_line(info))
            text = "\n".join(lines) + "\n"
            if os.path.exists(dxgi) and not is_ours(dxgi):
                todo.append("chain")
            if not os.path.exists(dxgi) or not is_ours(dxgi) or _sha(dxgi) != _sha(PROXY):
                todo.append("proxy")
            for name, src in want.items():
                dst = os.path.join(mdir, name)
                if not os.path.exists(dst) or _sha(dst) != _sha(src):
                    todo.append(("module", name, src))
            try:
                same = open(mt, encoding="utf-8").read() == text
            except (OSError, ValueError):   # (missing, or not UTF-8: written again)
                same = False
            if not same:
                todo.append("list")
            if st_text:
                try:
                    same = open(st, encoding="utf-8").read() == st_text
                except (OSError, ValueError):
                    same = False
                if not same:
                    todo.append("settings")
            elif os.path.exists(st):
                todo.append("unsettings")
    else:
        if os.path.exists(dxgi) and is_ours(dxgi):
            todo.append("unproxy")
        elif not os.path.exists(dxgi) and os.path.exists(chain) and not is_ours(chain):
            todo.append("unchain")   # (the other mod's dxgi.dll back in its place)
        if os.path.exists(mt):
            todo.append("unlist")
        if os.path.exists(st):
            todo.append("unsettings")
    stale = [f for f in os.listdir(mdir) if f.lower().endswith(".dll") and f not in want] if os.path.isdir(mdir) else []
    if stale:
        todo.append("stale")
    if dry or not todo:
        return p, todo
    if _game_running(exe):
        if (keep_only and not _needs_cleanup(todo)) or _removal_only(p, todo):
            return p, []   # (only the fast start's proxy, or taking an unused proxy away, waits: next time)
        what = "the enemy modules" if want or stale else "the HoD proxy"
        raise SyncError("the game is running: close it so %s next to it can be updated" % what)
    try:
        placing = [t for t in todo if t in ("chain", "proxy", "list", "settings") or isinstance(t, tuple)]
        if placing:
            try:
                os.makedirs(mdir, exist_ok=True)
                if "proxy" in todo:
                    new = "%s.%s.tmp" % (dxgi, uuid.uuid4().hex[:8])   # (copied first: the other mod's file moves
                    try:                                               # only once the proxy is ready to take its place)
                        shutil.copyfile(PROXY, new)
                        if "chain" in todo:
                            os.rename(dxgi, chain)   # (never over an existing dxgi.chain.dll: that would lose it)
                        try:
                            os.replace(new, dxgi)
                        except OSError:
                            if "chain" in todo and not os.path.exists(dxgi):
                                os.replace(chain, dxgi)   # (the other mod's dxgi.dll back: never a game without one)
                            raise
                    finally:
                        if os.path.exists(new):
                            os.remove(new)
                for t in todo:
                    if isinstance(t, tuple):
                        _atomic_copy(t[2], os.path.join(mdir, t[1]))
                if "list" in todo:
                    _atomic_text(mt, text, tries=1 if keep_only else 20)
                if "settings" in todo:
                    _atomic_text(st, st_text)
            except OSError:
                if not keep_only:
                    raise
                # (the fast start alone: best effort, Play goes the slow way; the cleanup below still happens)
        if "unproxy" in todo:
            os.remove(dxgi)
            if os.path.exists(chain) and not is_ours(chain):
                os.replace(chain, dxgi)
        if "unchain" in todo:
            os.replace(chain, dxgi)
        if "unlist" in todo:
            os.remove(mt)
        if "unsettings" in todo:
            os.remove(st)
        for f in stale:   # (modules of packages taken out)
            os.remove(os.path.join(mdir, f))
    except OSError as e:
        raise SyncError("the enemy modules next to the game could not be updated (%s): close the game and try again" % e)
    return p, todo
