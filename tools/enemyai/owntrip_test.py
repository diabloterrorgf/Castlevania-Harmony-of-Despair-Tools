"""Beside its own AI: a script's moves wait while the enemy flies or leaps somewhere by itself (hodai_exe.h OwnTrip,
B-em-preset-stops-own-flight). Builds owntrip_test.cpp with the portable LLVM in toolchain/ and runs it; then the tables
(the proxy's kOwnTrip, enemyai.OWN_TRIPS, and the game's own code words where work/re's image is there) and the two
presets that froze their enemy.

  python tools/enemyai/owntrip_test.py
"""
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import aioriginals, enemyai  # noqa: E402
from hodlib.enemymodule import find_vs  # noqa: E402

CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")


def table():
    """kOwnTrip as it is written: {class: (its numbers as OWN_TRIPS has them, [(address, word)])}"""
    with open(os.path.join(ROOT, "tools", "hodproxy", "bcxclasses.h"), encoding="utf-8") as f:
        text = f.read()
    text = text[text.index("kOwnTrip[] = {"):text.index("static const OwnTripClass* bcx_own_trip")]
    out = {}
    for name, w, sites in re.findall(r'\{"(\w+)", \{(.*?)\},\n     \{(\{.*?\})\}\},', text, re.S):
        t = {k: int(v, 16) for k, v in re.findall(r"\.(state_off|sub_off) = (0x[0-9A-F]+)", w)}
        for k in ("states", "subs"):
            m = re.search(r"\.%s = ([B()0-9 |]+)" % k, w)
            if m:
                t[k] = [int(x) for x in re.findall(r"B\((\d+)\)", m.group(1))]
        if ".vertical = true" in w:
            t["vertical"] = True
        m = re.search(r"\.at = \{(.*?)\}", w)
        if m:
            t["at"] = [int(x, 16) for x in re.findall(r"0x[0-9A-F]{8}", m.group(1))]
        words = [(int(a, 16), int(v, 16)) for a, v in re.findall(r"\{(0x[0-9A-F]{8}), (0x[0-9A-F]{8})u\}", sites)]
        for a, to in re.findall(r"bl_word\((0x[0-9A-F]{8}), (0x[0-9A-F]{8})\)", sites):
            words.append((int(a, 16), 0x48000001 | (int(to, 16) - int(a, 16)) & 0x3FFFFFC))
        out[name] = (t, words)
    return out


def main():
    fails = []
    proxy = table()
    want = {n: {k: v for k, v in t.items() if k != "where"} for n, t in enemyai.OWN_TRIPS.items()}
    if {n: t for n, (t, _) in proxy.items()} != want:
        fails.append("kOwnTrip and enemyai.OWN_TRIPS differ")
    image = os.path.join(ROOT, "work", "re", "default_image.bin")
    if os.path.isfile(image):
        with open(image, "rb") as f:
            data = f.read()
        n = 0
        for name, (_, words) in proxy.items():
            for a, v in words:
                n += 1
                if struct.unpack_from(">I", data, a - 0x82000000)[0] != v:
                    fails.append("%s: the game has another word at %08X" % (name, a))
        print("%d classes, %d code words as the game has them" % (len(proxy), n))
    else:
        print("%d classes (the game's code words not compared: no work/re/default_image.bin)" % len(proxy))
    # the presets: no lasting stand-still in the states their enemy's own code flies out of
    for base, states in (("maze", ("start", "float", "attack_wait")), ("majo", ("start", "float", "float__loop", "floor_spell", "spell_wait"))):
        script = aioriginals._read(os.path.join(aioriginals.FOLDER, "basegame_%s.json" % base))["script"]
        for s in states:
            body = re.search(r"^state %s:.*?(?=^state |\Z)" % s, script, re.S | re.M).group(0)
            if re.search(r"^\s*(velocity|move)\b", body, re.M):
                fails.append("%s's preset moves it in state %s" % (base, s))
    with tempfile.TemporaryDirectory(prefix="hodai_owntrip_") as tmp:
        blob = enemyai.compile_script("state a:\n    velocity 0, 0\n    wait 100\n")[0]
        # the Witch's ready-made AI, today's and (unmended, then as the tools hand it on) the one from before 2026-12-24
        old, new = enemyai.MENDS["majo"]["script"]
        now = aioriginals._read(os.path.join(aioriginals.FOLDER, "basegame_majo.json"))["script"]
        if now.count(new) != 1 or enemyai.mended({"script": now.replace(new, old)}, "majo")["script"] != now:
            fails.append("an old copy of the Witch isn't mended")
        with open(os.path.join(aioriginals.FOLDER, "lua", "basegame_majo.lua"), encoding="utf-8") as f:
            lua = f.read()
        old_lua, new_lua = enemyai.MENDS["majo"]["lua"]
        if lua.count(new_lua) != 1 or enemyai.mended({"lua": lua.replace(new_lua, old_lua)}, "majo")["lua"] != lua:
            fails.append("an old copy of the Witch in Lua isn't mended")
        for name, b in (("blob", blob), ("witch", enemyai.compile_script(now, base="majo")[0]),
                        ("witch_old", enemyai.compile_script(now.replace(new, old), base="majo")[0]),
                        ("walk", enemyai.compile_script("state a:\n    velocity 1, 0\n    wait 100\n")[0])):
            with open(os.path.join(tmp, "owntrip_%s.inc" % name), "w") as f:
                f.write(", ".join(str(x) for x in b) + "\n")
        exe, bat = os.path.join(tmp, "owntrip_test.exe"), os.path.join(tmp, "build.cmd")
        vcvars = os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat")
        with open(bat, "w") as f:
            f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O2 -std=c++20 -D_CRT_SECURE_NO_WARNINGS -I"%s" -I"%s" "%s" -o "%s"\r\n'
                    % (vcvars, CLANG, tmp, HERE, os.path.join(HERE, "owntrip_test.cpp"), exe))
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + r.stdout + r.stderr)
        r = subprocess.run([exe], capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode:
            fails.append("owntrip_test.cpp")
    for x in fails:
        print("FAIL", x)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
