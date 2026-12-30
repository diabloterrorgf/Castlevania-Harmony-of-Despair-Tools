"""`hodtools pack <mod folder> [-o out.hodmod]`: a mod folder made by `hodtools new` (or by hand) packed into a .hodmod.

The folder holds hodmod.json and every file under files/ (the manifest names each one by its `files/...` path, which is
also its path in the zip). The zip is made the same way every time (fixed time stamp, sorted entries). Before writing,
the file is read as the Mod Loader reads a mod you add (hodlib.hodmod: the manifest, its enemy_kit / item_slots /
behaviour blocks, Lua and JSON files, WASM through wasmcheck, no native code) and, for an enemy kit, the checks of
examples/mod_enemies/make_example.py (module-clone recipes only, the shot pool). Anything wrong: the reason is printed,
nothing is written, the exit code is 1. Files outside files/ (README.md, .luarc.json, luals/) are never packed.

A manifest with a behaviour block and no "builds" list gets one added (the Mod Loader refuses a behaviour mod without
it), both harmonyrecomp-v0.6.0 builds marked untested; write your own list to say which builds you tested."""
import argparse
import io
import json
import os
import sys
import zipfile

from hodlib import hodmod, wasmcheck

STAMP = (2026, 12, 12, 0, 0, 0)   # (fixed zip time stamp: the same folder packs to the same bytes)
DEFAULT_BUILDS = [{"name": "harmonyrecomp-v0.6.0-2d977c2", "family": "harmonyrecomp", "tested": False},
                  {"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}]
NATIVE_EXTS = (".dll", ".exe", ".so", ".dylib", ".sys", ".msi", ".bat", ".cmd", ".ps1", ".com", ".scr", ".xex")


def collect(folder):
    """(manifest, {zip path: bytes}): hodmod.json and every file under files/. A script, data file or bin that the manifest names
    as files/behaviour/<name> may lie beside hodmod.json instead, as in the examples of examples/script_features."""
    mp = os.path.join(folder, "hodmod.json")
    if not os.path.isfile(mp):
        raise ValueError("%s has no hodmod.json" % folder)
    with open(mp, encoding="utf-8") as f:
        manifest = json.load(f)
    files = {}
    top = os.path.join(folder, "files")
    for d, _, names in os.walk(top):
        for n in names:
            p = os.path.join(d, n)
            rel = "files/" + os.path.relpath(p, top).replace(os.sep, "/")
            with open(p, "rb") as fh:
                files[rel] = fh.read()
    for name in _named(manifest):
        flat = name[len(FLAT):] if name.startswith(FLAT) else ""
        if name not in files and flat and "/" not in flat and "\\" not in flat and os.path.isfile(os.path.join(folder, flat)):
            with open(os.path.join(folder, flat), "rb") as fh:
                files[name] = fh.read()
    return manifest, files


FLAT = "files/behaviour/"


def _named(manifest):
    """The files a manifest names for its scripts, data, bins and characters' motions (format 2: its own keys; format 1: its behaviour
    block's). Whatever is no text is left to the reader's own refusal."""
    if not isinstance(manifest, dict):
        return []
    two = manifest.get("format_version") == 2
    b = manifest if two else manifest.get("behaviour")
    b = b if isinstance(b, dict) else {}
    out = [s.get(k) for s in b.get("scripts") or () if isinstance(s, dict) for k in ("lua", "wasm")]
    for k in ("data", "bins"):
        out += list(b[k].values()) if isinstance(b.get(k), dict) else []
    out += [c.get("motions") for c in b.get("characters") or () if two and isinstance(c, dict)]
    return [n for n in out if isinstance(n, str)]


def make_zip(manifest, files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("hodmod.json", json.dumps(manifest, indent=1, ensure_ascii=False).encode("utf-8"))] + \
                sorted(files.items()):
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return buf.getvalue()


def pack(folder):
    """-> (mod id, .hodmod bytes, notes). Raises ValueError, hodmod.PatchError or wasmcheck.WasmError."""
    manifest, files = collect(folder)
    notes = []
    if manifest.get("behaviour") and not manifest.get("builds"):
        manifest["builds"] = DEFAULT_BUILDS
        notes.append("the manifest has no \"builds\": added harmonyrecomp-v0.6.0 (both builds, untested)")
    bad = [n for n in files if n.lower().endswith(NATIVE_EXTS)]
    if bad:
        raise ValueError("native code is never carried: %s" % ", ".join(bad))
    enemies = manifest.get("enemies")   # (an enemy's own script has other functions than a mod's)
    own = {e.get("script") for e in enemies if isinstance(e, dict) and e.get("body") == "own" and isinstance(e.get("script"), str)} if isinstance(enemies, list) else set()
    for name, data in files.items():
        if name.lower().endswith(".wasm"):
            wasmcheck.check(data, enemy=name in own)
    kit = manifest.get("enemy_kit")
    if kit:
        p = hodmod.parse_manifest(manifest, set(files))
        if any(r["kind"] != "module-clone" for r in p["enemy_kit"]["recipes"]):
            raise ValueError("a mod you add makes its enemy kit with module-clone recipes only")
        from hodlib import cotmkit
        why = cotmkit.added_shots_problem(p)
        if why:
            raise ValueError(why)
    data = make_zip(manifest, files)
    patch = hodmod.Patch(data)   # (raises PatchError: the Mod Loader's own read of the file)
    if patch.m.get("mod2_problem"):   # (a format 2 mod that reads, but that no game could turn on)
        raise ValueError(patch.m["mod2_problem"])
    from hodlib import luacheck, luanames
    scripts = luacheck.lua_scripts(patch)
    bad = luacheck.check(scripts)
    if bad:
        raise ValueError("a Lua script won't load: " + "; ".join(bad))
    notes += ["hod names: " + m for m in luanames.check(scripts)]
    return manifest["id"], data, notes


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hodtools pack", description=__doc__.split("\n")[0])
    ap.add_argument("folder")
    ap.add_argument("-o", "--out", help="output file (default: <folder>/<id>.hodmod)")
    a = ap.parse_args(argv)
    try:
        mod_id, data, notes = pack(a.folder)
    except (ValueError, OSError, json.JSONDecodeError, hodmod.PatchError, wasmcheck.WasmError) as e:
        print("pack: REFUSED: %s" % e, file=sys.stderr)
        return 1
    for n in notes:
        print("pack: note: " + n, file=sys.stderr)
    out = a.out or os.path.join(a.folder, mod_id + ".hodmod")
    with open(out, "wb") as fh:
        fh.write(data)
    print("pack: wrote %s (%d bytes); the Mod Loader's checks passed. Next: hodtools check \"%s\"" %
          (os.path.basename(out), len(data), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
