#!/usr/bin/env python3
"""Packs an example folder into a .hodmod: pack_hodmod.py <folder> [-o <out.hodmod>]

The folder holds hodmod.json (the manifest) and the files its scripts, data and bins name: in format 2 the top-level
"scripts", "data" and "bins", in format 1 those of its "behaviour" block. A path such as "files/behaviour/main.wasm" in
the manifest is read from the folder as "main.wasm"; every other file (pictures, art folders) lies in the folder's own
files/, under the same path. The zip is
made the same way every time (fixed time stamp, sorted entries), so a rebuild of the same folder gives the same bytes
on one Python.

It runs the checks the Mod Loader runs when it reads a .hodmod: hodlib.hodmod.Patch (the manifest, item_slots, the
behaviour block's limits, Lua/WASM/JSON file checks, no native code in the zip) and tools/hodlib/wasmcheck.py on each
.wasm. If anything fails it prints the reason, writes nothing and exits 1.
"""
import argparse
import io
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))

from hodlib import hodmod, wasmcheck   # noqa: E402

STAMP = (2026, 12, 1, 0, 0, 0)   # (fixed zip time stamp: the same folder packs to the same file)
PREFIX = "files/behaviour/"
# A mod with a behaviour block runs on the builds its manifest names only (the Mod Loader refuses it with "made for
# only" when there is no list): added when the manifest has none, so a new example packs into a mod that turns on
DEFAULT_BUILDS = [{"name": "harmonyrecomp-v0.6.0-2d977c2", "family": "harmonyrecomp", "tested": False},
                  {"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}]


def collect(folder, manifest):
    """{zip path: bytes} for every file the scripts, data and bins name (format 2: the manifest's own keys; format 1: its
    behaviour block's) from the flat folder."""
    b = manifest if manifest.get("format_version") == 2 else manifest.get("behaviour") or {}
    paths = [s.get("wasm") or s.get("lua") for s in b.get("scripts", [])]
    paths += [v for v in (b.get("data") or {}).values() if isinstance(v, str)]
    paths += [v for v in (b.get("bins") or {}).values() if isinstance(v, str)]
    if b is manifest:   # (a character's own motions: format 2)
        paths += [c["motions"] for c in b.get("characters") or [] if isinstance(c, dict) and isinstance(c.get("motions"), str)]
    files = {}
    for d, _, names in os.walk(os.path.join(folder, "files")):   # (pictures and folders of art lie in files/, as in the .hodmod)
        for n in names:
            with open(os.path.join(d, n), "rb") as fh:
                files[os.path.relpath(os.path.join(d, n), folder).replace(os.sep, "/")] = fh.read()
    for p in paths:
        if p in files:
            continue
        if not isinstance(p, str) or not p.startswith(PREFIX) or "/" in p[len(PREFIX):] or ".." in p:
            raise ValueError("script or data file %r: write it as %s<name>" % (p, PREFIX))
        src = os.path.join(folder, p[len(PREFIX):])
        if not os.path.isfile(src):
            raise ValueError("%s is not in the folder (the manifest names %s)" % (p[len(PREFIX):], p))
        with open(src, "rb") as fh:
            files[p] = fh.read()
    return files


def make_zip(manifest, files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("hodmod.json", json.dumps(manifest, indent=1).encode("utf-8"))] + sorted(files.items()):
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return buf.getvalue()


def pack(folder):
    """-> (mod id, .hodmod bytes). Raises ValueError, hodmod.PatchError or wasmcheck.WasmError on any problem."""
    with open(os.path.join(folder, "hodmod.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    if manifest.get("format_version") != 2 and manifest.get("behaviour") and not manifest.get("builds"):   # (format 2: none)
        manifest["builds"] = DEFAULT_BUILDS
        print("pack_hodmod: the manifest has no \"builds\": added harmonyrecomp-v0.6.0 (both builds, untested) so the Mod "
              "Loader can turn the mod on; write your own list to say which you tested", file=sys.stderr)
    files = collect(folder, manifest)
    for name, data in files.items():
        if name.endswith(".wasm"):
            wasmcheck.check(data)
    data = make_zip(manifest, files)
    hodmod.Patch(data)   # (raises PatchError: the Mod Loader's own read of the file)
    return manifest["id"], data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder")
    ap.add_argument("-o", "--out", help="output file (default: <folder>/<id>.hodmod)")
    a = ap.parse_args(argv)
    try:
        mod_id, data = pack(a.folder)
    except (ValueError, OSError, hodmod.PatchError, wasmcheck.WasmError) as e:
        print("pack_hodmod: REFUSED: %s" % e, file=sys.stderr)
        return 1
    out = a.out or os.path.join(a.folder, mod_id + ".hodmod")
    with open(out, "wb") as fh:
        fh.write(data)
    print("pack_hodmod: wrote %s (%d bytes); the Mod Loader's checks passed" % (os.path.basename(out), len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
