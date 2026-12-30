"""New characters made from templates in the phone's Mod Loader (modloader/phone.py, hodlib/phonekit.py) on this PC: the archive the
app carries is unpacked into a made-up app folder and told that it is on Android, and the template modules are compiled for arm64
with the app's kit and the Windows versions of its programs. What the game then does with them only a device can show.

  py -3 -u -I tools/recompfork/test_phone_characters.py --tree TREE --kit KIT [--toolchain DIR] [--game DIR] [--dlc DIR]

TREE: a fork checkout built for arm64. KIT: from phone_kit.py, made from TREE. --dlc: the folder that holds 0000000000000000, with
DLC 15 (Simon). Everything is copied to %TEMP%; the player's files are only read. About 2 minutes."""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [HERE, TOOLS, os.path.join(TOOLS, "modloader")]
import phone_tools   # noqa: E402
import test_phone as T   # noqa: E402
from hodlib import modnew, modpack   # noqa: E402

check = T.check
# The app's loader process, told that it is on a phone (buildtarget.host: the libraries' names and format), one on an emulator, whose
# processor is the PC's: the characters' parts were never compiled there (2026-12-24).
T.LOOP = """import json, os, sys
sys.path[:0] = [os.path.dirname(sys.argv[1]), sys.argv[1]]
from hodlib import buildtarget
_host = buildtarget.host
buildtarget.host = lambda *a: _host("android", "x86_64")
import phone
for line in sys.stdin:
    print("ANSWER " + phone.run(*json.loads(line)), flush=True)
"""


def character(tmp, mid, template, weapon):
    """A mod of `hodtools new character`, made on `template` -> its .hodmod."""
    folder = os.path.join(tmp, mid)
    modnew.main(["character", mid, "--out", folder])
    path = os.path.join(folder, "hodmod.json")
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    m["characters"][0].update(host=template, start={"main_hand": weapon})
    with open(path, "w", encoding="utf-8") as f:
        json.dump(m, f)
    out = os.path.join(tmp, mid + ".hodmod")
    modpack.main([folder, "--out", out])
    return out, m["characters"][0]["uuid"]


def content(app):
    return os.path.join(app, "OpenHoD", T.DLC, "00000002")


def packages(app):
    return glob.glob(os.path.join(glob.escape(content(app)), "HoDGameMod_*"))


def in_packages(app, name):
    return [p for d in packages(app) for p in glob.glob(os.path.join(glob.escape(d), "data", "player", "*.dll")) if os.path.basename(p) == name]


def listed(app):
    """modules.txt: (its runtime line, {template: its line's words after the guest path})."""
    try:
        with open(os.path.join(app, "hodmods", "modules.txt"), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return None, {}
    return next((n for n in lines if n.startswith("runtime ")), None), {
        m[1]: m[2].split("|") for m in (re.match(r"module data/player/dllh(\w+)\.dll\|(.*)$", n) for n in lines) if m}


def add_dlc(app, dlc, number):
    top = os.path.join(dlc, T.DLC)
    info = glob.glob(os.path.join(glob.escape(os.path.join(top, "00000002")), "*", "000info", "package%02d.dat" % number))
    if not info:
        raise SystemExit("DLC %d is not in %s" % (number, dlc))
    folder = os.path.dirname(os.path.dirname(info[0]))
    name = os.path.basename(folder)
    if not os.path.isdir(os.path.join(content(app), name)):
        shutil.copytree(folder, os.path.join(content(app), name))
        shutil.copy(os.path.join(top, "Headers", "00000002", name + ".header"),
                    os.path.join(os.path.dirname(content(app)), "Headers", "00000002"))


def main():
    top = T.main_checkout()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tree", required=True)
    p.add_argument("--kit", required=True)
    p.add_argument("--toolchain", default=os.path.join(top, "toolchain"))
    p.add_argument("--game", default=os.path.join(top, "game", "game-data"))
    p.add_argument("--dlc", default=os.path.join(top, "recomps", "gamefiles", "user"))
    p.add_argument("--stamp", default=os.path.join(top, "recomps", "hodfork", "game_train13", "openhod.json"))
    a = p.parse_args()
    with open(os.path.join(a.tree, "out", "build", "android-arm64-release", "build.ninja"), encoding="utf-8") as f:
        sdk = re.search(r'"([^"]+)/android-arm64/lib/librexbase\.so"', f.read())[1]
    clang = os.path.join(a.toolchain, "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin")
    ndk = os.path.join(a.toolchain, "android-ndk-r30", "toolchains", "llvm", "prebuilt", "windows-x86_64")
    with tempfile.TemporaryDirectory(prefix="phonechar_") as tmp:
        T.tell_letters_apart(tmp)
        lib = os.path.join(tmp, "lib")   # (the app's libraries: the SDK's and the C++ library)
        os.makedirs(lib)
        for path in glob.glob(os.path.join(glob.escape(os.path.join(sdk, "android-arm64", "lib")), "*.so")) + [
                os.path.join(ndk, "sysroot", "usr", "lib", "aarch64-linux-android", "libc++_shared.so")]:
            shutil.copy2(path, lib)
        about = {"lib": lib, "programs": {
            "rexglue": [os.path.join(sdk, "win-amd64", "bin", "rexglue.exe")], "clang": [os.path.join(clang, "clang++.exe")],
            "ld": [os.path.join(clang, "ld.lld.exe")], "hodxex": [os.path.join(top, "tools", "bin", "hodxex.exe")]}}
        phone_tools.make(os.path.join(tmp, "tools.zip"))

        def install(version, kit=True):
            """The tools as the app unpacks them for one of its versions."""
            home = os.path.join(tmp, version)
            with zipfile.ZipFile(os.path.join(tmp, "tools.zip")) as z:
                z.extractall(home)
            if kit:
                shutil.copytree(a.kit, os.path.join(home, "kit"), ignore=shutil.ignore_patterns("programs"))
            with open(os.path.join(home, "app.json"), "w", encoding="utf-8") as f:
                json.dump(about, f)
            return home
        app = os.path.join(tmp, "app")
        T.BIG = ()   # (the whole game: a character's pictures go into its menu folder's files)
        T.app_folder(app, a.game, None, a.stamp)
        add_dlc(app, a.dlc, 15)
        mods = [character(tmp, "new-soma", "soma", "game:weapon/short-sword"),
                character(tmp, "new-simon", "simon", "game:weapon/vampire-killer-2")]
        steps(tmp, app, install, mods)
    print("\n%s" % ("%d FAILED: %s" % (len(T.FAILS), T.FAILS) if T.FAILS else "all passed"))
    return 1 if T.FAILS else 0


def steps(tmp, app, install, mods):
    start = os.path.join(app, "modloader", "start.json")

    def on():
        with open(start, encoding="utf-8") as f:
            return json.load(f)["mods"]

    def show_log(phone):
        with open(phone.log, encoding="utf-8") as f:
            print(f.read()[-4000:])

    # an app that brings the game's program has no kit
    phone = T.Phone(app, install("no_kit", kit=False), python=("-I",))
    r = phone("add", mods[0][0])
    check(r["ok"] and "built on a PC" in r["text"], "an app without a compiler refuses a new character in words")
    phone.close()

    phone = T.Phone(app, install("v1"), python=("-I",))
    r = phone("add", mods[1][0])
    check(r["ok"] and all(not m["on"] and not m["problem"] for m in r["mods"]) and len(r["mods"]) == 2, "with the kit both characters can be turned on")
    r = phone("prepare")
    check(r["ok"] and on() == [] and not packages(app) and not listed(app)[1], "both off: prepared, and nothing of them is in the game")

    # stopped while it compiles
    phone.turn(new_soma=True)
    told = []

    def stop():
        progress = os.path.join(app, "modloader", "progress.json")
        until = time.time() + 120
        while time.time() < until:   # (until something is built)
            try:
                with open(progress, encoding="utf-8") as f:
                    if "parts" in json.load(f):
                        break
            except (OSError, ValueError):
                pass
            time.sleep(0.1)
        time.sleep(4)
        try:
            with open(progress, encoding="utf-8") as f:
                told.append(json.load(f))
        except (OSError, ValueError):
            pass
        open(os.path.join(app, "modloader", "stop"), "w").close()
    t = threading.Thread(target=stop)
    t.start()
    began = time.time()
    r = phone("prepare")
    t.join()
    check(not r["ok"] and r["text"].startswith("stopped") and time.time() - began < 60, "stopped while it builds: said at once")
    check(told and told[0]["done"] == 2 and told[0]["parts"] == 1000 and "character 1 of 1" in told[0]["what"], "the page can say what it does meanwhile: %s" % told)
    check(not os.path.exists(start) and os.path.exists(os.path.join(app, "modloader", "changed"))
          and not os.path.exists(os.path.join(app, "modloader", "stop")), "the game's start asks for it again")

    seen, over = [], threading.Event()

    def watch():
        while not over.wait(0.05):
            try:
                with open(os.path.join(app, "modloader", "progress.json"), encoding="utf-8") as f:
                    p = json.load(f)
            except (OSError, ValueError):   # (just being replaced, or not there)
                continue
            if (p["done"] + p.get("part", 0) / p.get("parts", 1), p["what"]) not in seen[-1:]:
                seen.append((p["done"] + p.get("part", 0) / p.get("parts", 1), p["what"]))
    t = threading.Thread(target=watch)
    t.start()
    r = phone("prepare")
    over.set()
    t.join()
    check(r["ok"] and on() == ["new-soma"], "the character on Soma is built and prepared")
    files = [w for _, w in seen if " files)" in w]
    check([s for s, _ in seen] == sorted(s for s, _ in seen) and len(files) > 3
          and max(int(re.search(r"\((\d+) of", w)[1]) for w in files) >= int(re.search(r"of (\d+) files", files[-1])[1]) - 2, "the bar only goes forward, file by file: %s" % seen)
    if not r["ok"]:
        show_log(phone)
        return phone.close()
    runtime, lines = listed(app)
    check(bool(re.match(r"runtime librexkernel\.so id:[0-9a-f]{16,}$", runtime or "")), "modules.txt names the app's SDK library: %s" % runtime)
    check(lines == {"soma": ["dllhsoma.dll", "modules/libharmonyrecomp_dllhsoma.so", "any"]}, "and the template's module: %s" % lines)
    built = os.path.join(app, "hodmods", "modules", "libharmonyrecomp_dllhsoma.so")
    with open(built, "rb") as f:
        head = f.read(20)
    from hodlib import modulelib
    elf = modulelib.Elf(built)
    check(head[:4] == b"\x7fELF" and head[18] == 183 and {"ReXGetModuleImage", "ReXRegisterModule"} <= elf.exports,
          "it is an arm64 library the game's SDK can load")
    check(os.path.getsize(built) > 500000, "with the template's code in it: %.1f MB" % (os.path.getsize(built) / 1e6))
    check(len(in_packages(app, "dllHsoma.dll")) == 1, "its module file is in the installed package")
    check(any(mods[0][1] in open(p, encoding="utf-8").read() for d in packages(app)
              for p in [os.path.join(d, "openhod_ids.json")] if os.path.exists(p)), "the game finds the character by its UUID")
    from charhost import build as B, template as C
    from hodlib import charmodules
    soma = C.load("soma")
    with open(os.path.join(app, "assets", *soma["module"]["path"].split("/")), "rb") as f:
        want = B.image_clone(soma, f.read(), charmodules.ANY_STORED, unpack=unpack, values={})[0]
    with open(in_packages(app, "dllHsoma.dll")[0], "rb") as f:
        check(hashlib.sha256(f.read()).digest() == hashlib.sha256(want).digest(), "the same module file as this PC's tools make")

    first_build = made(app)
    r = phone("prepare")
    check(r["ok"] and len(first_build) == 1 and made(app) == first_build, "prepared again: nothing is built (%s)" % first_build)

    phone.turn(new_simon=True)
    r = phone("prepare")
    check(r["ok"] and set(listed(app)[1]) == {"soma", "simon"}, "with the second character on both modules are there")
    first = on()
    state = json.load(open(phone.state, encoding="utf-8"))
    for i, mid in enumerate(reversed(first)):   # (what the page's arrows write)
        state[mid]["order"] = i
    with open(phone.state, "w", encoding="utf-8") as f:
        json.dump(state, f)
    r = phone("prepare")
    check(r["ok"] and sorted(first) == ["new-simon", "new-soma"] and on() == first[::-1], "the other order counts: %s, then %s" % (first, on()))
    with open(start, encoding="utf-8") as f:
        lists = json.load(f)["env"].get("HOD_FEATURE_DATA") or ""
    check(os.path.isdir(lists) and not os.path.exists(os.path.join(lists, "kinds", "mod_match.txt")), "online nobody else needs them: characters are free on a phone too")

    phone.turn(new_soma=False)
    r = phone("prepare")
    check(r["ok"] and on() == ["new-simon"] and set(listed(app)[1]) == {"simon"} and not in_packages(app, "dllHsoma.dll")
          and len(in_packages(app, "dllHsimon.dll")) == 1 and not os.path.exists(built), "one off again: its module and its files are gone")
    phone.close()

    # an update of the app: its tools are new, what was built stays
    phone = T.Phone(app, install("v2"), python=("-I",))
    phone.turn(new_soma=True)
    both = made(app)
    r = phone("prepare")
    check(r["ok"] and set(listed(app)[1]) == {"soma", "simon"} and len(both) == 2 and made(app) == both,
          "after an update of the app nothing is built again (%s)" % both)
    shutil.move(next(os.path.dirname(os.path.dirname(p)) for p in glob.glob(os.path.join(glob.escape(content(app)), "*", "000info", "package15.dat"))),
                os.path.join(tmp, "dlc15"))
    r = phone("prepare")
    check(not r["ok"] and "15" in r["text"] and not os.path.exists(start), "without Simon's DLC his character is refused in words")
    phone.turn(new_soma=False, new_simon=False)
    r = phone("prepare")
    check(r["ok"] and not packages(app) and not listed(app)[1], "both off: everything of them is gone")
    phone.close()


def made(app):
    """{a built module's folder: when it was made}: the same as before means nothing was built."""
    out = {}
    for path in glob.glob(os.path.join(glob.escape(os.path.join(app, "modloader", "player_modules", "built")), "**", "*.json"), recursive=True):
        with open(path, encoding="utf-8") as f:
            entry = json.load(f)
        if isinstance(entry, dict) and "made" in entry:
            out[os.path.basename(os.path.dirname(path))] = entry["made"]
    return out


def unpack(xex, name=""):
    """xexclone.unpack_bytes with the main checkout's hodxex (this worktree may have none)."""
    from hodlib import enemyclone, xexclone
    enemyclone.HODXEX = os.path.join(T.main_checkout(), "tools", "bin", "hodxex.exe")
    return xexclone.unpack_bytes(xex, name) if name else xexclone.unpack_bytes(xex)


if __name__ == "__main__":
    sys.exit(main())
