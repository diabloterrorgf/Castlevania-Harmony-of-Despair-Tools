"""The Mod Loader's side of the compiled WASM tier (WASM_LOADTIME_COMPILE.md §3.1 and §6 Stage C, C3).

At each Start, every behaviour WASM script of the start is prepped and compiled for the HoD proxy's AOT tier:

  1. hodwasmprep (the proxy's own precheck + gas pass, tools/hodproxy/behaviour/wamr/hodwasmprep.cpp) writes the gas
     copy <key>.wasm and prints its key (FNV-1a 64 of the gas copy: the key the proxy computes itself at load);
  2. wamrc (WAMR 2.4.6, the C2 flags) compiles it to <key>.aot within 30 s, and <key>.aot.fnv gets the .aot's FNV-1a 64,
     which the proxy checks before it loads the file (a mismatch, a missing file or a load error: wasm3, one log line).

No work when nothing changed: index.json maps the sha256 of the script's bytes + both tools' sha256 + the AOT runtime
and the flags to the key and .aot hash made last time; that entry is reused while its .aot still hashes the same. A
cached .aot that no longer matches its record is deleted and compiled again; a failed prep or compile leaves that script
on wasm3 (one log line; never a refused start). aotcache.txt (rewritten each Start) lists this start's scripts:
"<mod> <script> <key> <aot fnv64> -" (the last field, a depth cap, is not used: the C2 tier checks its native stack).
Pure functions (§14, C4): a script that behaviour.txt's "pure" lines name is also prepped with hodwasmprep --pure (the
pure pool's copy: its own key, its own index entry) and compiled the same way; its aotcache.txt line names the script
"<script>+pure". The proxy loads that .aot once for the pool's 16 instances (a failure: the whole pool on wasm3).
Entries and files unused for 30 days are pruned.

Targets (PLATFORMS_PLAN.md G3): native code fits one CPU and one object format, so prepare() compiles for one target of
TARGETS. The x86_64 one (Windows, every start on this PC) is the cache folder itself; each other target has its own
folder in it (target_dir: aotcache/aarch64) with its own index.json, aotcache.txt and files, because the key names the
gas copy, not the CPU: the same script has the same <key> for every target. Such a folder is complete: it is what
HOD_WASM_AOT_DIR names in a build for that target. A start compiles for this PC's own (host_target).

The cache lives in the Mod Loader's own data folder (loader_data/aotcache next to the tools: portable, never
%LOCALAPPDATA%, never the game install) and is never packaged. The HoD proxy is pointed at it with HOD_WASM_AOT_DIR;
a proxy built without the AOT tier ignores the variable. The tools: tools/bin/wamr/ (where a release puts them), else
the dev builds (tools/hodproxy/tests/harness/out/hodwasmprep.exe, work/wamr_build_2.4.6/wamrc.exe); none found: no compile.
On Linux both have no .exe and come from tools/build_linux_helpers.sh.

Installs: a .hodmod never carries native code (NATIVE_EXTS: hodmod.Patch refuses such an entry).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

from . import buildtarget

AOT_VAR = "HOD_WASM_AOT_DIR"
RUNTIME = "wamr-2.4.6 aot"   # (the proxy's AOT runtime: a new one is a new index entry; the proxy checks the .aot too)
COMMON_FLAGS = ["--bounds-checks=1", "--stack-bounds-checks=1", "--disable-simd", "--opt-level=3"]
DEFAULT_TARGET = "x86_64"
# What names each target to wamrc. Without --target-abi=gnu, wamrc on Windows writes Windows (COFF) code for any CPU;
# with it, ELF. Windows' x86_64 code must never reach Linux: WAMR checks the CPU there, not the format. x18
# belongs to the system on Android, so compiled code leaves it alone (a CPU feature needs a CPU name: generic, any
# ARMv8-A).
TARGETS = {
    "x86_64": ["--target=x86_64"],
    "x86_64-linux": ["--target=x86_64", "--target-abi=gnu"],
    "aarch64": ["--target=aarch64", "--target-abi=gnu", "--cpu=generic", "--cpu-features=+reserve-x18"],
}
# The target of each OpenHoD platform (hodlib/buildtarget.py's ids). One that isn't here runs every script on wasm3:
# iOS allows no compiled code, macOS has no WAMR platform files here yet.
PLATFORM_TARGETS = {"windows-x64": "x86_64", "linux-x64": "x86_64-linux", "linux-arm64": "aarch64",
                    "android-arm64": "aarch64"}
TIMEOUT = 30          # seconds per tool run
BUDGET = 120          # seconds of compiling per Start: scripts past it run on wasm3 this start (compiled at a later one)
PRUNE_DAYS = 30
NATIVE_EXTS = (".aot", ".o", ".dll", ".so", ".dylib", ".exe", ".xex")   # (anywhere in a package: a mod never carries a game module either;
#   player, enemy and shot modules are made on the player's PC from their own DLC, modpackage "make", user 2026-12-01)

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


_EXE = ".exe" if os.name == "nt" else ""


def host_target():
    """The target of the game this PC runs (TARGETS), or None when its scripts can only run on wasm3."""
    return PLATFORM_TARGETS.get(buildtarget.host())


def native_entry(names):
    """The first package entry that is native code (a .aot, .o, .dll, .exe or .xex; any case), or None."""
    for n in sorted(names):
        if n.lower().endswith(NATIVE_EXTS):
            return n
    return None


def target_dir(cache, target=DEFAULT_TARGET):
    """The folder of `cache` that holds one target's files (the folder HOD_WASM_AOT_DIR names)."""
    if target not in TARGETS:
        raise ValueError("no compiled WASM target %r" % (target,))
    return cache if target == DEFAULT_TARGET else os.path.join(cache, target)


def target_flags(target=DEFAULT_TARGET):
    """wamrc's flags for one target."""
    return TARGETS[target] + COMMON_FLAGS


def _is_key(k):
    return isinstance(k, str) and len(k) == 16 and all(c in "0123456789abcdef" for c in k)


def fnv64(b):
    h = 0xCBF29CE484222325
    for c in b:
        h = ((h ^ c) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def find_tools(root=None):
    """(hodwasmprep command, wamrc command) as argument lists, or None when either is missing."""
    root = root or _ROOT
    pairs = [(os.path.join(root, "tools", "bin", "wamr", "hodwasmprep" + _EXE),
              os.path.join(root, "tools", "bin", "wamr", "wamrc" + _EXE)),
             (os.path.join(root, "tools", "hodproxy", "tests", "harness", "out", "hodwasmprep" + _EXE),
              os.path.join(root, "work", "wamr_build_2.4.6", "wamrc" + _EXE))]
    for prep, wamrc in pairs:
        if os.path.isfile(prep) and os.path.isfile(wamrc):
            return [prep], [wamrc]
    return None


def nocompile_ids(folder):
    """The script ids a mod folder's behaviour.txt names in "nocompile" lines (the manifest's "compile": "never")."""
    try:
        with open(os.path.join(folder, "behaviour.txt"), "rb") as fh:
            text = fh.read().decode("ascii", "replace")
    except OSError:
        return set()
    return {p[1] for p in (ln.split() for ln in text.splitlines()) if len(p) == 2 and p[0] == "nocompile"}


def pure_ids(folder):
    """The script ids a mod folder's behaviour.txt names in "pure" lines (pure <id> <script> <kind> <default> <export>)."""
    try:
        with open(os.path.join(folder, "behaviour.txt"), "rb") as fh:
            text = fh.read().decode("ascii", "replace")
    except OSError:
        return set()
    return {p[2] for p in (ln.split() for ln in text.splitlines()) if len(p) == 6 and p[0] == "pure"}


def start_scripts(feature_root, mod_ids):
    """This start's WASM scripts: [(mod id, script id, path)] from <feature_root>/behaviour/<mod>/<script>.wasm (the
    folders write_behaviour made), in load order. A script its behaviour.txt names in a "nocompile" line (the
    manifest's "compile": "never", WASM_LOADTIME_COMPILE.md §13) is left out: it runs on wasm3, and the proxy keeps it
    there whatever the cache holds. A script named in a "pure" line comes again as (mod, script, path, True): its
    pure pool's copy (§14), unless it is nocompile."""
    out = []
    for mid in mod_ids:
        d = os.path.join(feature_root, "behaviour", mid)
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        never, pure = nocompile_ids(d), pure_ids(d)
        mine = [(mid, n[:-5], os.path.join(d, n)) for n in names if n.endswith(".wasm") and n[:-5] not in never and
                os.path.isfile(os.path.join(d, n))]
        out += mine + [x + (True,) for x in mine if x[1] in pure]
    return out


def _sha(path_or_bytes):
    h = hashlib.sha256()
    if isinstance(path_or_bytes, bytes):
        h.update(path_or_bytes)
    else:
        with open(path_or_bytes, "rb") as f:
            for blk in iter(lambda: f.read(1 << 20), b""):
                h.update(blk)
    return h.hexdigest()


def _tool_id(cmd):
    """A tool's identity: the sha256 of its file (the command's last argument: the exe, or a test's script)."""
    return _sha(cmd[-1])


def index_key(wasm, prep_id, wamrc_id, pure=False, target=DEFAULT_TARGET):
    """The index entry's key: every input of a compile (script bytes, both tools, the runtime, the flags, which name the
    target; pure: the pure pool's copy)."""
    h = hashlib.sha256()
    for part in (_sha(wasm).encode(), prep_id.encode(), wamrc_id.encode(), RUNTIME.encode(), " ".join(target_flags(target)).encode()):
        h.update(part + b"\0")
    if pure:
        h.update(b"pure\0")
    return h.hexdigest()


def _read_index(cache):
    try:
        with open(os.path.join(cache, "index.json"), encoding="utf-8") as f:
            d = json.load(f)
        e = d.get("entries")
    except (OSError, ValueError, AttributeError):
        return {}
    out = {}   # (only well-formed entries: a hand-edited or damaged one is dropped, then compiled again if needed)
    for k, v in (e.items() if isinstance(e, dict) else ()):
        if not isinstance(v, dict) or not isinstance(v.get("used", 0), (int, float)) or isinstance(v.get("used"), bool):
            continue
        used = float(v.get("used", 0))
        if _is_key(v.get("key")) and _is_key(v.get("aot_fnv")):
            out[k] = {"key": v["key"], "aot_fnv": v["aot_fnv"], "used": used}
        elif isinstance(v.get("failed"), str):   # (a compile that failed: not tried again until an input changes)
            out[k] = {"failed": v["failed"][:300], "used": used}
    return out


def _write_atomic(path, text):
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _valid(cache, e):
    """The entry's .aot and .aot.fnv still match what was made: (True, "") or (False, why)."""
    key, want = e.get("key"), e.get("aot_fnv")
    if not (_is_key(key) and _is_key(want)):
        return False, "a damaged index entry"
    aot = os.path.join(cache, key + ".aot")
    try:
        data = open(aot, "rb").read()
        side = open(aot + ".fnv", encoding="ascii", errors="replace").read().strip()
    except OSError:
        return False, "its .aot is gone"
    if "%016x" % fnv64(data) != want or side != want:
        return False, "the cached .aot doesn't match its record"
    return True, ""


def _remove(cache, key):
    if not _is_key(key):
        return
    for ext in (".aot", ".aot.fnv", ".wasm"):
        try:
            os.remove(os.path.join(cache, key + ext))
        except OSError:
            pass


class _Transient(RuntimeError):
    """A failure that may pass (a timeout, a tool that didn't start): not remembered in the index."""


def _compile(cache, wasm, prep, wamrc, pure=False, target=DEFAULT_TARGET):
    """(key, aot fnv hex) or raises RuntimeError(why). pure: hodwasmprep --pure (the pure pool's copy)."""
    work = tempfile.mkdtemp(prefix="prep_", dir=cache)
    try:
        try:
            r = subprocess.run(prep + (["--pure"] if pure else []) + [wasm, work], capture_output=True, text=True, errors="replace", timeout=TIMEOUT,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as e:
            raise _Transient("hodwasmprep did not run (%s)" % e.__class__.__name__)
        key = (r.stdout or "").strip().splitlines()[-1:] or [""]
        key = key[0].strip().lower()
        gas = os.path.join(work, key + ".wasm")
        if r.returncode or not _is_key(key) or not os.path.isfile(gas):
            raise RuntimeError("hodwasmprep refused it: %s" % ((r.stderr or r.stdout or "").strip()[-200:] or "no key"))
        if "%016x" % fnv64(open(gas, "rb").read()) != key:
            raise RuntimeError("hodwasmprep's gas copy doesn't match its key")
        out = os.path.join(work, key + ".aot")
        try:
            r = subprocess.run(wamrc + target_flags(target) + ["-o", out, gas], capture_output=True, text=True, errors="replace", timeout=TIMEOUT,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise _Transient("wamrc took over %d s" % TIMEOUT)
        except OSError as e:
            raise _Transient("wamrc did not run (%s)" % e.__class__.__name__)
        if r.returncode or not os.path.isfile(out) or not os.path.getsize(out):
            raise RuntimeError("wamrc failed: %s" % ((r.stdout or "") + (r.stderr or "")).strip()[-200:])
        fnv = "%016x" % fnv64(open(out, "rb").read())
        _remove(cache, key)   # (the .fnv first gone: a half-replaced pair never matches)
        os.replace(out, os.path.join(cache, key + ".aot"))
        _write_atomic(os.path.join(cache, key + ".aot.fnv"), fnv + "\n")
        return key, fnv
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _prune(cache, entries, used_keys, now):
    """Drops index entries unused for PRUNE_DAYS (and their files unless this start uses the key), then any cache file
    no entry names that is that old (a dev proxy's gas copies, a stray .aot)."""
    old = now - PRUNE_DAYS * 86400
    for ik in [k for k, e in entries.items() if not isinstance(e, dict) or (e.get("used") or 0) < old]:
        e = entries.pop(ik)
        key = e.get("key") if isinstance(e, dict) else None
        if _is_key(key) and key not in used_keys and not any(x.get("key") == key for x in entries.values()):
            _remove(cache, key)
    named = {e.get("key") for e in entries.values()} | set(used_keys)
    for n in os.listdir(cache):
        p = os.path.join(cache, n)
        if os.path.isdir(p):
            try:
                stale = n.startswith("prep_") and os.path.getmtime(p) < now - 3600
            except OSError:
                stale = False
            if stale:
                shutil.rmtree(p, ignore_errors=True)   # (a run that died mid-compile, an hour ago or more)
            continue
        key = n.split(".", 1)[0]
        if (_is_key(key) and n[16:] in (".aot", ".aot.fnv", ".wasm") and key not in named) or n.endswith(".tmp"):
            try:
                if os.path.getmtime(p) < old:
                    os.remove(p)
            except OSError:
                pass


def prepare(cache, scripts, log, tools=None, now=None, target=DEFAULT_TARGET):
    """Preps and compiles this start's scripts [(mod, script, path) or (mod, script, path, pure)] into the folder cache, writes aotcache.txt and
    index.json, prunes. log(text): one line per script that runs on wasm3 or was compiled again. Returns the
    aotcache.txt lines (a script without one runs on wasm3). tools: (prep cmd, wamrc cmd); None: find_tools().
    target: a TARGETS name; its files go to target_dir(cache, target)."""
    cache = target_dir(cache, target)
    now = time.time() if now is None else now
    os.makedirs(cache, exist_ok=True)
    tools = tools or find_tools()
    entries = _read_index(cache)
    lines, used = [], set()
    if scripts and not tools:
        log("compiled WASM tier: hodwasmprep / wamrc not found: every WASM script runs on wasm3")
    if tools:
        prep, wamrc = tools
        pid, wid = _tool_id(prep), _tool_id(wamrc)
        t0 = time.monotonic()
        for item in scripts:
            mid, sid, path = item[:3]
            pure = len(item) > 3 and bool(item[3])
            if pure:
                sid += "+pure"   # (its log and aotcache.txt name: the pure pool's copy)
            try:
                ik = index_key(path, pid, wid, pure, target)
            except OSError as e:
                log("compiled WASM tier: %s/%s: unreadable (%s): runs on wasm3" % (mid, sid, e.__class__.__name__))
                continue
            e = entries.get(ik)
            if isinstance(e, dict) and "failed" in e:
                e["used"] = now
                log("compiled WASM tier: %s/%s: %s (an earlier start's; tried again when the script or a tool "
                    "changes): runs on wasm3" % (mid, sid, e["failed"]))
                continue
            if isinstance(e, dict):
                ok, why = _valid(cache, e)
                if not ok:
                    log("compiled WASM tier: %s/%s: %s: compiled again" % (mid, sid, why))
                    if why != "its .aot is gone" and isinstance(e.get("key"), str) and len(e["key"]) == 16:
                        _remove(cache, e["key"])
                    e = None
            else:
                e = None
            if e is None:
                if time.monotonic() - t0 > BUDGET:
                    log("compiled WASM tier: %s/%s: this start's %d s of compiling is used up: runs on wasm3 (compiled "
                        "at a later start)" % (mid, sid, BUDGET))
                    continue
                try:
                    key, fnv = _compile(cache, path, prep, wamrc, pure, target)
                except OSError as x:   # (the cache's own files: this script only)
                    log("compiled WASM tier: %s/%s: the cache could not be written (%s): runs on wasm3" % (
                        mid, sid, x.__class__.__name__))
                    continue
                except RuntimeError as x:
                    log("compiled WASM tier: %s/%s: %s: runs on wasm3" % (mid, sid, x))
                    if not isinstance(x, _Transient):   # (a refusal or a compile error: the same next time)
                        entries[ik] = {"failed": str(x)[:300], "used": now}
                    continue
                e = entries[ik] = {"key": key, "aot_fnv": fnv}
            e["used"] = now
            used.add(e["key"])
            lines.append("%s %s %s %s -" % (mid, sid, e["key"], e["aot_fnv"]))
    _prune(cache, entries, used, now)
    _write_atomic(os.path.join(cache, "index.json"), json.dumps({"entries": entries}, indent=1, sort_keys=True))
    _write_atomic(os.path.join(cache, "aotcache.txt"), "".join(l + "\n" for l in lines))
    return lines


if __name__ == "__main__":   # (dev: py -3 aotcache.py <cache folder> <file.wasm>...)
    got = prepare(sys.argv[1], [("dev", os.path.basename(p)[:-5], p) for p in sys.argv[2:]], print)
    print("\n".join(got) or "(nothing compiled)")
