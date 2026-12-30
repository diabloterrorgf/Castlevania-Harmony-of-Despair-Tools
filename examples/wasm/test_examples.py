#!/usr/bin/env python3
"""Offline test of the WASM examples (run: py -3 examples/wasm/test_examples.py).

For each example folder (refectio, bench):
  1. the committed main.wasm passes tools/hodlib/wasmcheck.py;
  2. main.c is compiled again when a clang with the wasm32 target is found (CLANG, PATH, or the checkout's toolchain
     folder), and the result must equal the committed main.wasm (skipped with a note when there is no clang);
  3. the folder packs (pack_hodmod.pack: the Mod Loader's checks, hodlib.hodmod.Patch);
  4. the committed <id>.hodmod parses with the same checks and holds the same entries as a fresh pack, entry by
     entry (the zip's own bytes may differ with the zlib version, so the entries are compared, not the file);
  5. the .hodmod holds no native code (.dll, .exe, .o, .aot) and no files outside hodmod.json and files/behaviour/;
  6. the manifest is the shape the examples promise (author, a fresh-looking UUID; format 1: version 1, needs
     "behaviour"; refectio is format 2: its glyph by name, the item UUID saves know it by, no slot numbers).
And a bad module (a wrong import) is refused by the packer.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))

import pack_hodmod   # noqa: E402
from hodlib import hodmod, wasmcheck   # noqa: E402

EXAMPLES = ("refectio", "bench")
FLAGS = ["--target=wasm32", "-mcpu=mvp", "-O2", "-nostdlib", "-fno-builtin", "-Wl,--no-entry", "-Wl,--allow-undefined",
         "-Wl,--initial-memory=131072", "-Wl,--max-memory=16777216"]
NATIVE = (".dll", ".exe", ".o", ".aot", ".so", ".dylib", ".obj")


def find_clang():
    c = os.environ.get("CLANG")
    if c and shutil.which(c):
        return shutil.which(c)
    c = shutil.which("clang")
    if c:
        return c
    tc = os.path.join(HERE, "..", "..", "toolchain")
    if os.path.isdir(tc):
        for d in sorted(os.listdir(tc)):
            p = os.path.join(tc, d, "bin", "clang.exe")
            if os.path.isfile(p):
                return p
    return None


def entries(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return {i.filename: z.read(i.filename) for i in z.infolist() if not i.is_dir()}


class Examples(unittest.TestCase):
    def folder(self, name):
        return os.path.join(HERE, name)

    def test_wasm_passes_wasmcheck(self):
        for n in EXAMPLES:
            with open(os.path.join(self.folder(n), "main.wasm"), "rb") as fh:
                wasmcheck.check(fh.read())

    def test_main_c_builds_the_committed_wasm(self):
        clang = find_clang()
        if not clang:
            self.skipTest("no clang with the wasm32 target found: only the committed main.wasm was checked")
        for n in EXAMPLES:
            with tempfile.TemporaryDirectory() as t:
                out = os.path.join(t, "main.wasm")
                r = subprocess.run([clang] + FLAGS + [os.path.join(self.folder(n), "main.c"), "-o", out],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                with open(out, "rb") as a, open(os.path.join(self.folder(n), "main.wasm"), "rb") as b:
                    built = a.read()
                    self.assertEqual(built, b.read(), "%s: main.wasm is not what main.c builds (run build.cmd)" % n)
                wasmcheck.check(built)

    def test_committed_hodmod_matches_a_fresh_pack(self):
        for n in EXAMPLES:
            mod_id, fresh = pack_hodmod.pack(self.folder(n))
            path = os.path.join(self.folder(n), mod_id + ".hodmod")
            self.assertTrue(os.path.isfile(path), "%s is not committed" % path)
            with open(path, "rb") as fh:
                committed = fh.read()
            hodmod.Patch(committed)   # (the Mod Loader's read)
            a, b = entries(committed), entries(fresh)
            self.assertEqual(sorted(a), sorted(b), n)
            for k in a:
                if k == "hodmod.json":
                    self.assertEqual(json.loads(a[k]), json.loads(b[k]), n)
                else:
                    self.assertEqual(a[k], b[k], "%s: %s differs (run build.cmd)" % (n, k))

    def test_no_native_code_and_no_stray_files(self):
        for n in EXAMPLES:
            mod_id, fresh = pack_hodmod.pack(self.folder(n))
            for name in entries(fresh):
                self.assertFalse(name.lower().endswith(NATIVE), name)
                self.assertTrue(name == "hodmod.json" or name.startswith("files/behaviour/"), name)

    def test_manifest_shape(self):
        seen = set()
        for n in EXAMPLES:
            with open(os.path.join(self.folder(n), "hodmod.json"), encoding="utf-8") as fh:
                m = json.load(fh)
            self.assertEqual(m["author"], "HoD Map Editor")
            if m["format_version"] == 1:
                self.assertEqual(m["version"], 1)
                self.assertIn("behaviour", m["needs"])
            self.assertEqual(str(uuid.UUID(m["uuid"])), m["uuid"])
            self.assertNotIn(m["uuid"], seen)
            seen.add(m["uuid"])
            if n == "refectio":   # (format 2 since T-recomp-fork-mod2-own-mods; the UUIDs are format 1's)
                self.assertEqual(m["format_version"], 2)
                self.assertEqual(m["uuid"], "3d3e51a1-d4c0-40c9-9207-007acc4b32a0")
                self.assertEqual([(i["id"], i["kind"], i["uuid"]) for i in m["items"]],
                                 [("refectio", "glyph", "05bc1db2-b513-4296-b7c8-8472b8f7e7ab")])
                for k in ("needs", "item_slots", "behaviour", "builds", "tested_index", "row", "from"):
                    self.assertNotIn('"%s"' % k, json.dumps(m), k)

    def test_packer_refuses_a_bad_module(self):
        with tempfile.TemporaryDirectory() as t:
            shutil.copytree(self.folder("bench"), os.path.join(t, "bad"), ignore=shutil.ignore_patterns("*.hodmod"))
            wasm = os.path.join(t, "bad", "main.wasm")
            with open(wasm, "rb") as fh:
                raw = bytearray(fh.read())
            i = raw.index(b"\x03hod")   # the first import's module name "hod"
            raw[i + 1:i + 4] = b"env"   # (an import from another module: refused)
            with open(wasm, "wb") as fh:
                fh.write(raw)
            self.assertEqual(pack_hodmod.main([os.path.join(t, "bad"), "-o", os.path.join(t, "x.hodmod")]), 1)
            self.assertFalse(os.path.exists(os.path.join(t, "x.hodmod")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
