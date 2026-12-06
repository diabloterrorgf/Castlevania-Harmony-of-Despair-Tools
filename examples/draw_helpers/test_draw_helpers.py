#!/usr/bin/env python3
"""Offline test of the drawing helpers (run: py -3 examples/draw_helpers/test_draw_helpers.py).

  1. the copies of hoddraw.lua in selftest/ and crystal_spell/ are the same bytes as hoddraw.lua;
  2. selftest/ (the Lua library's maths, budgets, particle cap, costs) passes hodtools test;
  3. selftest_wasm/: main.c is compiled again when a clang with the wasm32 target is found (CLANG, PATH, or the
     checkout's toolchain folder) and must equal the committed main.wasm; the module passes hodtools test;
  4. make_textures.py draws the same pictures as the committed crystal.png and spark.png;
  5. crystal_spell/ passes hodtools test and, packed as a .hodmod, hodtools check (with the game from paths.json, if
     there is one). It uses behaviour.assets.textures and hod.texture: with tools that don't have them yet, this test
     is skipped with a note. HODDRAW_TOOLS=<a tools folder> runs it with other tools (e.g. a branch's export).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
TOOLS = os.environ.get("HODDRAW_TOOLS") or os.path.join(ROOT, "tools")
HODTOOLS = os.path.join(TOOLS, "hodtools.py")
FLAGS = ["--target=wasm32", "-mcpu=mvp", "-O2", "-nostdlib", "-fno-builtin", "-Wl,--no-entry", "-Wl,--allow-undefined",
         "-Wl,--initial-memory=1048576", "-Wl,--max-memory=16777216"]


def hodtools(*args):
    r = subprocess.run([sys.executable, HODTOOLS] + list(args), capture_output=True, text=True, cwd=ROOT)
    return r.returncode, r.stdout + r.stderr


def find_clang():
    c = os.environ.get("CLANG") or shutil.which("clang")
    if c:
        return c
    c = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang.exe")
    return c if os.path.isfile(c) else None


def tools_have_textures():
    """True when the tools take behaviour.assets.textures (the textures change, after 0.8.1)."""
    src = os.path.join(TOOLS, "hodlib", "behaviourmod.py")
    try:
        with open(src, encoding="utf-8") as f:
            return "a texture is drawn as a sprite" not in f.read()
    except OSError:
        return False


class DrawHelpers(unittest.TestCase):
    def test_library_copies(self):
        with open(os.path.join(HERE, "hoddraw.lua"), "rb") as f:
            lib = f.read()
        for copy in ("selftest/hoddraw.lua", "crystal_spell/files/behaviour/hoddraw.lua"):
            with open(os.path.join(HERE, copy), "rb") as f:
                self.assertEqual(f.read(), lib, copy + " differs from hoddraw.lua: copy it again")

    def test_lua_selftest(self):
        code, out = hodtools("test", os.path.join(HERE, "selftest"))
        self.assertEqual(code, 0, out[-3000:])
        self.assertIn("1 passed, 0 failed", out)

    def test_wasm_selftest(self):
        folder = os.path.join(HERE, "selftest_wasm")
        clang = find_clang()
        if clang:
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "main.wasm")
                r = subprocess.run([clang] + FLAGS + [os.path.join(folder, "main.c"), "-o", out], capture_output=True,
                                   text=True)
                self.assertEqual(r.returncode, 0, r.stderr[-3000:])
                with open(out, "rb") as a, open(os.path.join(folder, "main.wasm"), "rb") as b:
                    self.assertEqual(a.read(), b.read(), "selftest_wasm/main.wasm is stale: run build.cmd there")
        else:
            print("note: no clang with the wasm32 target: selftest_wasm/main.wasm not rebuilt")
        code, out = hodtools("test", folder)
        self.assertEqual(code, 0, out[-3000:])
        self.assertIn("1 passed, 0 failed", out)

    def test_textures_recipe(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        sys.path.insert(0, HERE)
        import make_textures
        with tempfile.TemporaryDirectory() as tmp:
            make_textures.main(tmp)
            for name in ("crystal.png", "spark.png"):
                a = Image.open(os.path.join(tmp, name)).convert("RGBA")
                b = Image.open(os.path.join(HERE, "crystal_spell", "files", "behaviour", name)).convert("RGBA")
                self.assertEqual(a.size, b.size, name)
                self.assertEqual(a.tobytes(), b.tobytes(), name + " differs from make_textures.py's picture")
                w, h = a.size
                self.assertTrue(2 <= w <= 128 and 2 <= h <= 128 and w % 2 == 0 and h % 2 == 0, name + " size")
                raw = a.tobytes()
                colours = {raw[i:i + 4] for i in range(0, len(raw), 4) if raw[i + 3] >= 128}
                self.assertLessEqual(len(colours), 15, name + ": more than 15 colours")

    def test_crystal_spell(self):
        if not tools_have_textures():
            self.skipTest("these tools have no behaviour.assets.textures yet (the textures change, after 0.8.1); "
                          "set HODDRAW_TOOLS to tools that have it")
        folder = os.path.join(HERE, "crystal_spell")
        code, out = hodtools("test", folder)
        self.assertEqual(code, 0, out[-3000:])
        self.assertIn("1 passed, 0 failed", out)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "example-crystal-spell.hodmod")
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(os.path.join(folder, "hodmod.json"), "hodmod.json")
                beh = os.path.join(folder, "files", "behaviour")
                for name in sorted(os.listdir(beh)):
                    z.write(os.path.join(beh, name), "files/behaviour/" + name)
            args = ["check", path]
            try:
                with open(os.path.join(ROOT, "paths.json"), encoding="utf-8") as f:
                    exe = json.load(f).get("exe")
            except (OSError, ValueError):
                exe = None
            if exe and os.path.isfile(exe):
                args += ["--game", exe]
            code, out = hodtools(*args)
            if exe and os.path.isfile(exe):
                self.assertEqual(code, 0, out[-3000:])
                self.assertIn("status: compatible", out)
            else:
                print("note: no game in paths.json: hodtools check ran without one")
                self.assertNotIn("Error", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
