"""OpenHoD's Android app package (.apk, arm64), made without Gradle, and a small test app on the SDK.

    py -3 -I tools/recompfork/android_app.py testapp [--sdk DIR]
    py -3 -I tools/recompfork/android_app.py game    [--sdk DIR] [--tree DIR]
    py -3 -I tools/recompfork/android_app.py game    --release --kit DIR --version 0.6.0 --source ADDRESS [--sdk DIR] [--tree DIR]
    py -3 -I tools/recompfork/android_app.py key
    py -3 -I tools/recompfork/android_app.py push DEVICE testapp|game FOLDER [NAME ...]
    py -3 -I tools/recompfork/android_app.py check DEVICE [--out DIR]
    py -3 -I tools/recompfork/android_app.py zip GAME OUT.zip [--saves DIR]

testapp  builds tools/recompfork/android/testapp against the Android package of the SDK in DIR (sdk_android.py build) and
         packs it: work/android_app/testapp/openhod-testapp.apk. No game code in it.
game     packs the library folder that "android_game.py stage --tree DIR" made: work/android_app/game/openhod.apk.
         That holds the recompiled game code of this PC's own game: a package for the player's own use, never to be shared.
         Files of the game never go in: only libraries are taken, and the script stops at anything else it doesn't know.
         --release packs the app for everybody: only one that makes the game's program itself (--kit), not debuggable, signed with
         the key of "key", with every licence (app_licenses.py) and ADDRESS as the place of its source. It stops at anything of the
         game's, at a name of this PC and at a missing licence text, looks at the finished package once more and writes its SHA-256 beside it.
         Android takes an update only from the same key and with a higher version; from a test app to this one it doesn't (uninstall first).
key      makes the key of the releases once: toolchain/android-keys/release.keystore and release.pass (git-ignored). KEEP A COPY OF BOTH
         elsewhere: without them no player can ever update again without losing the game and the saves in the app. No name is in it.
push     copies the files and folders NAME (default: all) of FOLDER into the app's own folder on a running device of
         tools/android_emu.py. Works for debug packages only, which is what this makes.
check    installs the test app on a running device and looks at it: a frame on the screen, the background and back, sound,
         a pad (a virtual one of the device's uinput tool), its folder, a second start. About a minute. Pictures and the
         log go to --out (default work/android_app/check). Exit code 0 when all passed. It starts and stops no device:
         ask the Game test coordinator for the time first.
zip      packs the player's own extracted game (GAME: its assets folder, the one with default.xex, or the folder above it)
         into OUT.zip as assets/..., and with --saves the PC's save folder (user beside the game, or Documents\\OpenHoD Saves) as
         OpenHoD/.... The Mod Loader's Settings make the same zip (tools/hodlib/androidzip.py). The app's "Choose a zip" button (FilesActivity.java) takes it. For the player's own use.

Needs toolchain/android-sdk/build-tools and platforms (docs/research/PLATFORMS_PLAN.md 2.3), the NDK and a JDK 11 or later.
The Mod Loader's Python is python.org's own arm64 package, in toolchain/python-android-3.15.3 (address and checksum: PLATFORMS_PLAN.md 2.3).
Downloads nothing. The debug key is made once, in toolchain/android-keys (git-ignored); with another key Android refuses to
update an installed app, so keep it.
"""
import argparse
import concurrent.futures
import glob
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "tools")]
import android_emu  # noqa: E402
import app_licenses  # noqa: E402
import fork_env as fe  # noqa: E402
import phone_libs  # noqa: E402
import phone_tools  # noqa: E402
import sdk_android  # noqa: E402
import write_stamp  # noqa: E402

FORK = os.path.join(ROOT, "recomps", "hodfork")
SDK_DIR = os.path.join(FORK, "rexglue-sdk-android-window")
SOURCES = os.path.join(HERE, "android")
OUT = os.path.join(ROOT, "work", "android_app")
KEY = os.path.join(ROOT, "toolchain", "android-keys", "debug.keystore")
KEY_PASS = "android"   # (the usual one of debug keys: such a key protects nothing)
RELEASE_KEY, RELEASE_PASS = (os.path.join(ROOT, "toolchain", "android-keys", "release." + e) for e in ("keystore", "pass"))
RELEASE_NAME = "CN=OpenHoD"   # (all a player's phone can read about who made the app: the user's name stays out)
ABI = "arm64-v8a"
APPS = {"testapp": ("dev.openhod.testapp", "OpenHoD test", "openhodtest", "openhod-testapp.apk"),   # (package, label,
        "game": ("dev.openhod.game", "OpenHoD", "harmonyrecomp", "openhod.apk")}                    # library, file)
NOT_PACKED = {"harmonyrecomp_shell", "librexgpu-xenos-null.so",   # of android_game.py's stage: both for its shell tests only
              "OpenHoD.toml",   # goes to the app's folder by push
              "openhod.json",   # goes in as an asset (loader_files)
              "openhod-files.json"}   # write_stamp.py's list for the PC's Update; a phone gets a whole package
ACTIVITY = "dev.openhod.app.GameActivity"
ICON = "res/mipmap-anydpi-v26/icon.xml"
ICON_SETTINGS = "res/mipmap-anydpi-v26/icon_settings.xml"
FILES = "dev.openhod.app.FilesActivity"   # (the game's icon: its files first, see FilesActivity.java)
COLORS = [(0xE0, 0x50, 0x20), (0x40, 0xB0, 0x30), (0x20, 0x60, 0xC0), (0xA0, 0x30, 0xA0)]   # (testapp/main.cpp)


def newest(pattern, what):
    def version(path):
        return [int(n) for n in re.findall(r"\d+", os.path.basename(path))]
    found = sorted(glob.glob(pattern), key=version)
    if not found:
        raise SystemExit("no %s: %s" % (what, pattern))
    return found[-1]


def tools():
    """(folder of the build tools, android.jar, folder of the JDK's programs)"""
    sdk = glob.escape(android_emu.SDK)
    return (newest(os.path.join(sdk, "build-tools", "*"), "Android build tools"),
            os.path.join(newest(os.path.join(sdk, "platforms", "android-*"), "Android platform"), "android.jar"),
            os.path.join(newest(r"C:\Program Files\Java\jdk-*", "JDK"), "bin"))


def run(cmd):
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("failed with %d: %s\n%s" % (r.returncode, subprocess.list2cmdline(cmd)[:400],
                                                    (r.stdout + r.stderr)[-4000:]))
    return r.stdout


def debug_key(java):
    if not os.path.isfile(KEY):
        os.makedirs(os.path.dirname(KEY), exist_ok=True)
        run([os.path.join(java, "keytool.exe"), "-genkeypair", "-keystore", KEY, "-storepass", KEY_PASS, "-alias", "debug",
             "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=OpenHoD debug"])
    return KEY


def release_key():
    """Makes the key of the releases. Never a second one: with another key no installed app can be updated."""
    if os.path.exists(RELEASE_KEY) or os.path.exists(RELEASE_PASS):
        raise SystemExit("there is a release key already: " + RELEASE_KEY)
    os.makedirs(os.path.dirname(RELEASE_KEY), exist_ok=True)
    with open(RELEASE_PASS, "x", encoding="ascii", newline="\n") as f:
        f.write(secrets.token_urlsafe(24) + "\n")
    try:
        run([os.path.join(tools()[2], "keytool.exe"), "-genkeypair", "-keystore", RELEASE_KEY, "-storetype", "PKCS12", "-storepass:file", RELEASE_PASS,
             "-alias", "openhod", "-keyalg", "RSA", "-keysize", "4096", "-validity", "18250", "-dname", RELEASE_NAME])
    except BaseException:
        os.remove(RELEASE_PASS)
        raise
    print("made %s and release.pass: keep a copy of both in another place" % RELEASE_KEY)


def version_code(version):
    """1.0.0-test.24 -> 10000024, 1.0.0 -> 10000900, 1.0.0-2 -> 10000902, 1.0.1-test.1 -> 10001001: Android's own number, which has to
    grow with every package: a release is above its test builds. (Up to 0.0.24 it was 2400: below all of these.) A word behind a
    release doesn't count."""
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{1,2})(?:-test\.(\d{1,3})|(?:-(\d{1,2}))?(?:-[A-Za-z]+)?)", version)
    if not m or m[4] and not 0 < int(m[4]) < 900:
        raise SystemExit("a version is like 1.0.0, 1.0.0-2 (the second package of it), 1.0.0-ALPHA or 1.0.0-test.24, not " + version)
    code = ((int(m[1]) * 100 + int(m[2])) * 100 + int(m[3])) * 1000
    if not code:
        raise SystemExit("version 0 is none")
    return code + (int(m[4]) if m[4] else 900 + int(m[5] or 0))


def home_icons(path, build_tools):
    """What a package puts among the device's apps: [(component, name under the icon, picture)], sorted. (aapt2's "badging" leaves out
    every activity-alias, and ours are two.)"""
    aapt2 = os.path.join(build_tools, "aapt2.exe")
    pictures = dict(re.findall(r"resource (0x\w+) mipmap/(\w+)", run([aapt2, "dump", "resources", path])))
    parts = re.split(r"(?m)^ *E: (application|activity-alias|activity|service|provider|receiver)\b.*\n",
                     run([aapt2, "dump", "xmltree", path, "--file", "AndroidManifest.xml"]))[1:]
    out, app = [], {}
    for kind, text in zip(parts[::2], parts[1::2]):
        own = text.split("E: ", 1)[0]
        said = {k: quoted or plain for k, quoted, plain in re.findall(r'(?m)android:(\w+)\(0x\w+\)=(?:"([^"]*)"|(\S+))', own)}
        if kind == "application":
            app = said
        elif "android.intent.category.LAUNCHER" in text and said.get("enabled") != "false":
            picture = said.get("icon") or app.get("icon", "")
            out.append((said["name"], said.get("label") or app.get("label", ""), pictures.get(picture.lstrip("@"), picture)))
    return sorted(out)


def check_release(path, version, source):
    """Looks at the finished package as a player's phone gets it. Stops at whatever must not go out."""
    build_tools, _, java = tools()
    bad = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        bad += ["part of the game's program: " + n for n in names if "harmonyrecomp" in n.lower()]
        bad += ["unknown file: " + n for n in names if not re.fullmatch(
            r"AndroidManifest\.xml|resources\.arsc|res/[\w-]+/[$\w]+\.xml|classes\.dex|META-INF/[\w.-]+|lib/%s/lib[\w+.-]+\.so|assets/licenses/[\w-]+\.(txt|json)"
            r"|assets/loader/(python\.zip|tools\.zip|kit\.zip|kit\.txt|version\.txt|openhod\.json)" % ABI, n)]
        bad += ["missing: " + n for n in ("assets/loader/kit.zip", "lib/%s/libtool_llvm.so" % ABI, "lib/%s/libtool_rexglue.so" % ABI,
                                           "lib/%s/libtool_hodxex.so" % ABI,
                                           "assets/licenses/index.json", "assets/licenses/terms.txt", "assets/licenses/privacy.txt") if n not in names]

        def look(archive, where):
            for i in archive.infolist():
                data = archive.read(i)
                if phone_libs.holds_pc_path(data):
                    bad.append("%s%s names this PC's user" % (where, i.filename))
                if re.search(r"\.(xex|dds|opd|fsb|ogg|png|dll)$", i.filename, re.I) or data[:4] in (b"XEX2", b"CON ", b"LIVE", b"PIRS"):
                    bad.append("%s%s looks like a file of the game" % (where, i.filename))
                if i.filename.endswith(".zip"):
                    with zipfile.ZipFile(io.BytesIO(data)) as inner:
                        look(inner, where + i.filename + ": ")
        look(z, "")
        index = json.loads(z.read("assets/licenses/index.json")) if "assets/licenses/index.json" in names else {"parts": []}
        bad += ["no licence text " + p["file"] for p in index["parts"] if "assets/licenses/" + p["file"] not in names]
        if index.get("source") != source or index.get("version") != version:
            bad.append("the licences page has another version or address")
        if not index.get("terms"):
            bad.append("it doesn't know which Terms of Service to ask for")
    said = run([os.path.join(build_tools, "aapt2.exe"), "dump", "badging", path])
    if "application-debuggable" in said:
        bad.append("it is debuggable")
    if not re.search(r"(?m)^application: label='OpenHoD' icon='%s'" % re.escape(ICON), said):
        bad.append("the app isn't called OpenHoD, or it hasn't got OpenHoD's icon")
    icons = home_icons(path, build_tools)
    if icons != [("dev.openhod.app.Files", "OpenHoD Settings", "icon_settings"), ("dev.openhod.app.Start", "OpenHoD Game", "icon")]:
        bad.append("not the two icons OpenHoD Game and OpenHoD Settings: %s" % icons)
    if "versionCode='%d' versionName='%s'" % (version_code(version), version) not in said:
        bad.append("another version: " + said.splitlines()[0])
    said = run([os.path.join(java, "java.exe"), "-jar", os.path.join(build_tools, "lib", "apksigner.jar"), "verify", "--print-certs",
                "--min-sdk-version", str(fe.ANDROID_API), path])
    signers = re.findall(r"certificate DN: (.*)", said)
    if set(s.strip() for s in signers) != {RELEASE_NAME}:
        bad.append("signed by " + ", ".join(signers))
    if bad:
        raise SystemExit("NOT a release:\n  " + "\n  ".join(bad))
    return re.search(r"certificate SHA-256 digest: (\w+)", said)[1]


def build_testapp(sdk):
    """Builds the test app's library. Returns all libraries it needs."""
    package = os.path.join(sdk, "out", "install", "android-" + ABI)
    if not os.path.isfile(os.path.join(package, "lib", "librexapp.so")):
        raise SystemExit("no Android package of the SDK in " + package)
    tree = os.path.join(OUT, "testapp", "build")
    os.makedirs(tree, exist_ok=True)
    log = os.path.join(tree, "android_app.log")
    open(log, "w").close()
    sdk_android.run([sdk_android.CMAKE, "-S", os.path.join(SOURCES, "testapp"), "-B", tree,
                     "-Drexglue_DIR=" + os.path.join(package, "lib", "cmake", "rexglue"),
                     "-DSDL3_DIR=" + os.path.join(package, "lib", "cmake", "SDL3")]
                    + sdk_android.cmake_args(fe.ndk_dir(), ABI), log)
    sdk_android.run([sdk_android.CMAKE, "--build", tree], log)
    return glob.glob(os.path.join(glob.escape(package), "lib", "*.so")) + [
        os.path.join(tree, "libopenhodtest.so"),
        os.path.join(llvm(), "sysroot", "usr", "lib", "aarch64-linux-android", "libc++_shared.so")]


def game_libraries(tree):
    stage = os.path.join(tree, "out", "stage-android")
    if not os.path.isfile(os.path.join(stage, "libharmonyrecomp.so")):
        raise SystemExit("no game library in %s: run android_game.py stage --tree %s first" % (stage, tree))
    names = [n for n in sorted(os.listdir(stage)) if n not in NOT_PACKED]
    strange = [n for n in names if not re.fullmatch(r"lib[\w+-]+\.so", n)]
    if strange:
        raise SystemExit("not packed, these are no libraries: " + ", ".join(strange))
    return [os.path.join(stage, n) for n in names]


def without_program(libraries, kit):
    """The app's libraries when the device makes the game's program: none of the game's, but the translator and the compiler."""
    return [p for p in libraries if not os.path.basename(p).startswith("libharmonyrecomp")] + [
        os.path.join(kit, "programs", n) for n in sorted(os.listdir(os.path.join(kit, "programs")))]


def llvm():
    ndk = fe.ndk_dir()
    if not ndk:
        raise SystemExit("no Android NDK in toolchain")
    return os.path.join(ndk, "toolchains", "llvm", "prebuilt", "windows-x86_64")


def fresh(folder):
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    return folder


def manifest_text(package, label, library, debuggable, version, code, start, own_files):
    """The manifest. own_files: the app has the page for the game's files, and so two icons on the home screen, "<label> Game" and
    "<label> Settings"; the app itself is called label everywhere else."""
    with open(os.path.join(SOURCES, "AndroidManifest.xml"), encoding="utf-8") as f:
        text = f.read()
    for key, value in (("PACKAGE", package), ("LABEL", label), ("GAME_LABEL", label + " Game" if own_files else label), ("LIBRARY", library),
                       ("DEBUGGABLE", str(debuggable).lower()), ("VERSION_NAME", version), ("VERSION_CODE", str(code)), ("START", start),
                       ("FILES", str(own_files).lower())):
        text = text.replace("@%s@" % key, value)
    return text


def base_package(raw, manifest, work, build_tools, jar):
    """The package's first part: the manifest and the icons (android/res, drawings in Android's own form)."""
    aapt2, packed = os.path.join(build_tools, "aapt2.exe"), os.path.join(work, "res.zip")
    run([aapt2, "compile", "--dir", os.path.join(SOURCES, "res"), "-o", packed])
    run([aapt2, "link", "-o", raw, "-I", jar, "--manifest", manifest, packed])


def compile_java(work, sdk, jar, build_tools, java):
    """SDL's own Java files and ours -> classes.dex."""
    sdl = os.path.join(sdk, "thirdparty", "sdl3", "android-project", "app", "src", "main", "java")
    sources = [p for folder in (sdl, os.path.join(SOURCES, "java"))
               for p in glob.glob(os.path.join(glob.escape(folder), "**", "*.java"), recursive=True)]
    if not any(p.endswith("SDLActivity.java") for p in sources):
        raise SystemExit("no SDL Java files in " + sdl)
    classes = fresh(os.path.join(work, "classes"))
    run([os.path.join(java, "javac.exe"), "-nowarn", "-Xlint:-options", "-encoding", "UTF-8", "--release", "11",
         "-classpath", jar, "-d", classes] + sources)
    packed = os.path.join(work, "classes.jar")
    with zipfile.ZipFile(packed, "w") as z:
        for p in glob.glob(os.path.join(glob.escape(classes), "**", "*.class"), recursive=True):
            z.write(p, os.path.relpath(p, classes))
    run([os.path.join(java, "java.exe"), "-cp", os.path.join(build_tools, "lib", "d8.jar"), "com.android.tools.r8.D8",
         "--release", "--min-api", str(fe.ANDROID_API), "--lib", jar, "--output", work, packed])
    return os.path.join(work, "classes.dex")


PYTHON = os.path.join(ROOT, "toolchain", "python-android-3.15.3", "unpacked", "prefix")   # (python.org's arm64 package: PLATFORMS_PLAN.md 2.3)
# Left out: what the Mod Loader doesn't use. That is also OpenSSL, SQLite, bzip2 and zstd, each with a licence of its own.
PYTHON_LEAVE = re.compile(r"^(test|idlelib|tkinter|turtledemo|ensurepip|pydoc_data|venv|profiling|_pyrepl|site-packages|config-.*|lib2to3)/|(^|/)__pycache__/"
                          r"|^(sqlite3|curses|dbm)/|^lib-dynload/(_ssl|_hashlib|_sqlite3|_bz2|_zstd|_test|_remote_debugging|_xx|xx|_ctypes_test)")


def loader_files(work, stamp, strip, kit=None):
    """The Mod Loader in the app (LoaderService.java): its Python, our tools and the build's stamp -> ({name in the package:
    file}, [libraries]). openhod.json is the stamp of the game build in the package (write_stamp.py --platform android-arm64)."""
    if not os.path.isfile(os.path.join(PYTHON, "lib", "libpython3.15.so")):
        raise SystemExit("no Python for Android in %s" % PYTHON)
    folder = fresh(os.path.join(work, "loader"))
    lib = os.path.join(PYTHON, "lib")
    ours = os.path.join(folder, "libopenhodpython.so")
    run([os.path.join(llvm(), "bin", "clang.exe"), "--target=aarch64-linux-android%d" % fe.ANDROID_API, "-shared", "-fPIC", "-O2",
         "-Wall", "-Wextra", "-Werror", "-I", os.path.join(PYTHON, "include", "python3.15"), "-o", ours,
         os.path.join(SOURCES, "python", "openhod_python.c"), "-L", lib, "-lpython3.15", "-Wl,-z,max-page-size=16384"])
    std, seen, names = os.path.join(lib, "python3.15"), hashlib.sha256(), []
    for d, dirs, found in os.walk(std):
        rel = os.path.relpath(d, std).replace(os.sep, "/")
        rel = "" if rel == "." else rel + "/"
        dirs[:] = [n for n in dirs if not PYTHON_LEAVE.search(rel + n + "/")]
        names += [rel + n for n in found if not PYTHON_LEAVE.search(rel + n)]
    names.sort()
    site = os.path.join(os.path.dirname(os.path.dirname(PYTHON)), "site")   # (numpy and Pillow: phone_libs.py)
    for package in ("numpy", "PIL"):
        if not os.path.isfile(os.path.join(site, package, "__init__.py")) or not os.path.isfile(os.path.join(
                os.path.dirname(site), "licenses", {"PIL": "pillow"}.get(package, package) + ".txt")):
            raise SystemExit("no %s for Android in %s: run phone_libs.py all first" % (package, site))
    names += sorted("site-packages/" + os.path.relpath(p, site).replace(os.sep, "/")
                    for p in glob.glob(os.path.join(glob.escape(site), "**"), recursive=True) if os.path.isfile(p))
    stripped = fresh(os.path.join(folder, "so"))

    def read(name):
        source = os.path.join(site, *name.split("/")[1:]) if name.startswith("site-packages/") else os.path.join(std, *name.split("/"))
        with open(strip(source, stripped) if name.endswith(".so") else source, "rb") as f:
            return f.read()
    python = os.path.join(folder, "python.zip")   # (Python's licence is in it: lib/python3.15/LICENSE.txt)
    with zipfile.ZipFile(python, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z, concurrent.futures.ThreadPoolExecutor(8) as pool:
        for n, data in zip(names, pool.map(read, names)):
            if phone_libs.holds_pc_path(data):
                raise SystemExit("%s names a folder of this PC: not packed" % n)
            seen.update(n.encode() + b"\0" + data)
            z.writestr(zipfile.ZipInfo("lib/python3.15/" + n, phone_tools.STAMP), data, zipfile.ZIP_DEFLATED)
    tools = os.path.join(folder, "tools.zip")
    phone_tools.make(tools)
    for path in (tools, stamp):
        with open(path, "rb") as f:
            seen.update(f.read())
    more = {}
    if kit:   # (phone_kit.py: what a device needs to make the game's program itself)
        with open(os.path.join(kit, "recipe.json"), encoding="utf-8") as f:
            recipe = json.load(f)
        packed, about_kit = os.path.join(folder, "kit.zip"), os.path.join(folder, "kit.txt")
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for d, dirs, found in os.walk(kit):
                dirs[:] = sorted(n for n in dirs if d != kit or n != "programs")
                for n in sorted(n for n in found if d != kit or n != "seen.json"):   # (for the next kit: phone_objects.py)
                    with open(os.path.join(d, n), "rb") as f:
                        data = f.read()
                    if phone_libs.holds_pc_path(data):
                        raise SystemExit("%s in the kit names a folder of this PC: not packed" % n)
                    z.writestr(zipfile.ZipInfo(os.path.relpath(os.path.join(d, n), kit).replace(os.sep, "/"), phone_tools.STAMP), data,
                               zipfile.ZIP_DEFLATED)
        with open(about_kit, "w") as f:
            f.write(recipe["stamp"])
        seen.update(recipe["stamp"].encode())
        more = {"assets/loader/kit.zip": packed, "assets/loader/kit.txt": about_kit}
    about = os.path.join(folder, "version.txt")
    with open(about, "w") as f:
        f.write(seen.hexdigest()[:16])
    licenses = {"assets/licenses/python.txt": os.path.join(std, "LICENSE.txt")}
    for path in glob.glob(os.path.join(glob.escape(SOURCES), "python", "licenses", "*.txt")) + glob.glob(
            os.path.join(glob.escape(os.path.dirname(site)), "licenses", "*.txt")):   # (what Python's own modules hold; numpy, Pillow)
        licenses["assets/licenses/" + os.path.basename(path)] = path
    return ({"assets/loader/" + os.path.basename(p): p for p in (python, tools, about)} | {"assets/loader/openhod.json": stamp} | licenses | more,
            [ours, os.path.join(lib, "libpython3.15.so")])


def pack(app, sdk, libraries, version, stamp=None, clean=False, kit=None, tree=None, release=None, code=1):
    """tree: the fork checkout of the game's part, for its licences. release: the address of the source; the package is one for everybody.
    clean: stop at a library or Java class that names this PC's user or folders (a tree that maps its source paths).
    code: Android's own number of a test app; a device refuses a smaller one over a larger. A release's comes from its version."""
    package, label, library, name = APPS[app]
    build_tools, jar, java = tools()
    if release is not None:   # (what can stop it comes first)
        code, clean = version_code(version), True
        if not kit or not stamp or not tree:
            raise SystemExit("a release never brings the game's program: it needs the kit")
        if not re.fullmatch(r"https://[\w.-]+/\S+", release):
            raise SystemExit("a release says where its source is: --source https://...")
        if not os.path.isfile(RELEASE_KEY) or not os.path.isfile(RELEASE_PASS):
            raise SystemExit("no release key: android_app.py key makes it, once")
        with open(stamp, encoding="utf-8") as f:
            made = json.load(f)
        if made.get("dirty") or made.get("platform") != "android-arm64":
            raise SystemExit("the game build is not one of committed source for Android: " + stamp)
        try:
            with open(os.path.join(kit, "made_from.json"), encoding="utf-8") as f:
                kit_from = json.load(f)
        except OSError:
            raise SystemExit("the kit doesn't say what it was made from: make it again with phone_kit.py")
        if kit_from["commit"] != made.get("commit") or kit_from["dirty"]:
            raise SystemExit("the kit is from another source than the game build: make it again with phone_kit.py")
        if not kit_from["dlc"]:
            raise SystemExit("a program made with this kit plays without DLC: the fork needs OwnLibraryFolder (src/dlc.cpp)")
        if subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", "tools", "NOTICE.md", "LICENSE",
                           "TERMS.md", "PRIVACY.md"], capture_output=True, text=True,
                          check=True).stdout.strip():
            raise SystemExit("the tools here have changes that are not committed: a release is made from committed source")
        name = "OpenHoD-%s-android.apk" % version
    work = os.path.join(OUT, app)
    os.makedirs(work, exist_ok=True)

    text = manifest_text(package, label, library, release is None, version, code, ACTIVITY if app == "testapp" else FILES, app != "testapp")
    manifest = os.path.join(work, "AndroidManifest.xml")
    with open(manifest, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    raw = os.path.join(work, "unsigned.apk")
    base_package(raw, manifest, work, build_tools, jar)

    stripped = fresh(os.path.join(work, "lib"))

    def strip(path, to=stripped):
        out = os.path.join(to, os.path.basename(path))
        run([os.path.join(llvm(), "bin", "llvm-strip.exe"), "--strip-debug", "-o", out, path])
        return out
    assets = {}
    if stamp:   # (the game's app: the Mod Loader comes with it)
        assets, more = loader_files(work, stamp, strip, kit)
        libraries = list(libraries) + more
    if tree:
        found = app_licenses.sources(tree, sdk, app_licenses.built_with(tree), fe.ndk_dir(), PYTHON,
                                     os.path.join(os.path.dirname(os.path.dirname(PYTHON)), "licenses"))
        texts, problems = app_licenses.make(fresh(os.path.join(work, "licenses")), found, version, release or "", bool(kit),
                                           rexglue=app_licenses.sdk_version(app_licenses.built_with(tree)))
        for n in list(assets):   # (the page's own list and texts instead)
            if n.startswith("assets/licenses/"):
                del assets[n]
        assets.update(texts)
        if problems and release is not None:
            raise SystemExit("no release without every licence:\n  " + "\n  ".join(problems))
        for p in problems:
            print("WARNING: " + p)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        java_work = pool.submit(compile_java, work, sdk, jar, build_tools, java)
        list(pool.map(strip, libraries))
        dex = java_work.result()
    if not kit and "lib%s.so" % library not in os.listdir(stripped):
        raise SystemExit("lib%s.so is missing" % library)
    for path in [dex] + [os.path.join(stripped, n) for n in sorted(os.listdir(stripped))]:
        with open(path, "rb") as f:
            named = phone_libs.holds_pc_path(f.read())
        if named and clean:
            raise SystemExit("%s names a folder of this PC: not packed" % os.path.basename(path))
        if named:
            print("WARNING: not to be shared, %s names a folder of this PC" % os.path.basename(path))
    with zipfile.ZipFile(raw, "a", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.write(dex, "classes.dex")
        for n in sorted(os.listdir(stripped)):
            z.write(os.path.join(stripped, n), "lib/%s/%s" % (ABI, n))
        for n, source in sorted(assets.items()):
            z.write(source, n)

    aligned = os.path.join(work, "aligned.apk")
    run([os.path.join(build_tools, "zipalign.exe"), "-f", "4", raw, aligned])
    done = os.path.join(work, name)
    signer = [os.path.join(java, "java.exe"), "-jar", os.path.join(build_tools, "lib", "apksigner.jar")]
    key = ["--ks", debug_key(java), "--ks-pass", "pass:" + KEY_PASS] if release is None else [
        "--ks", RELEASE_KEY, "--ks-pass", "file:" + RELEASE_PASS]
    run(signer + ["sign", *key, "--v4-signing-enabled", "false",
                  "--out", done, aligned])
    run(signer + ["verify", "--min-sdk-version", str(fe.ANDROID_API), done])
    os.remove(raw)
    os.remove(aligned)
    print("%s: %.1f MB, %d libraries, %s" % (done, os.path.getsize(done) / 1e6, len(libraries), package))
    if release is not None:
        try:
            signer_sum = check_release(done, version, release)
        except BaseException:
            os.replace(done, done + ".refused")   # (nobody takes it for a release)
            raise
        with open(done, "rb") as f:
            total = hashlib.file_digest(f, "sha256").hexdigest()
        with open(done + ".sha256", "w", encoding="ascii", newline="\n") as f:
            f.write("%s *%s\n" % (total, name))
        print("release %s (%d), sha256 %s, key %s" % (version, code, total, signer_sum))
    return done


def push(device, app, folder, names):
    """Streams the files as a tar archive into the app's folder; only the app itself may write there."""
    package = APPS[app][0]
    proc = subprocess.Popen([android_emu.ADB, "-s", "emulator-%d" % android_emu.DEVICES[device][1], "exec-in",
                             "run-as %s sh -c 'mkdir -p files && tar -x -C files'" % package],
                            env=android_emu.env(), stdin=subprocess.PIPE)
    sizes, broken = {}, None

    def note(entry):
        if entry.isfile():
            sizes[entry.name] = entry.size
        return entry
    try:
        with tarfile.open(fileobj=proc.stdin, mode="w|", dereference=True) as tar:
            for n in names or sorted(os.listdir(folder)):
                tar.add(os.path.join(folder, n), n, filter=note)
    except OSError as e:   # (a file here can't be read, or the other side ended early)
        broken = e
    try:
        proc.stdin.close()   # (the other side waits for this end)
    except OSError as e:
        broken = broken or e
    proc.wait()
    # exec-in tells nothing about how the other side ended, so every file is looked at. adb can end before tar on
    # the device has written the last files (seen on the emulator: the last 14 of 2985 missing), so it looks again.
    end = time.time() + 30
    while True:
        lines = shell(device, "run-as %s sh -c 'cd files && find . -type f -exec stat -c \"%%s %%n\" {} +'" % package, 120)
        there = {name: int(size) for size, name in re.findall(r"^(\d+) \./(.+?)\r?$", lines, re.M)}
        wrong = [n for n, size in sizes.items() if there.get(n) != size]
        if not wrong or broken or time.time() > end:
            break
        time.sleep(2)
    if broken:
        raise SystemExit("the copy broke off: %s\n%s" % (broken, "" if there else lines[-300:]))
    if wrong or not sizes:
        raise SystemExit("%d of %d files are missing or cut short in the app's folder: %s\n%s" % (
            len(wrong), len(sizes), ", ".join(wrong[:5]), "" if there else lines[-300:]))
    print("%d files, %.1f MB in the folder of %s" % (len(sizes), sum(sizes.values()) / 1e6, package))


def shell(device, command, timeout=60):
    r = android_emu.adb(device, "shell", command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                        timeout=timeout)
    return r.stdout + r.stderr


class Check:
    def __init__(self, device, out):
        self.device, self.out, self.failed = device, out, 0
        self.package = APPS["testapp"][0]

    def say(self, good, text):
        self.failed += not good
        print("%s  %s" % ("PASS" if good else "FAIL", text), flush=True)
        return good

    def log(self):
        return shell(self.device, "logcat -d -v raw -s openhodtest:I")

    def states(self):
        return [{k: int(v, 16 if k in ("buttons", "seen") else 10) for k, v in re.findall(r"(\w+)=(-?[0-9a-f]+)", line)}
                for line in self.log().splitlines() if line.startswith("state: ")]

    def wait(self, what, good, seconds):
        """Waits for a state line written from now on."""
        old = len(self.states())
        end = time.time() + seconds
        while time.time() < end:
            for state in self.states()[old:]:
                if good(state):
                    self.say(True, what)
                    return state
            time.sleep(0.5)
        last = self.states()[-1:]
        self.say(False, "%s: not in %d s, last %s" % (what, seconds, last or "no state line"))
        return None

    def picture(self, name):
        """A screenshot as .png, and its pixels: f(x, y) with x and y from 0 to 1 gives (r, g, b)."""
        for flag, path in (("-p", os.path.join(self.out, name + ".png")), ("", None)):
            data = android_emu.adb(self.device, "exec-out", "screencap " + flag, capture_output=True, timeout=30).stdout
            if path:
                with open(path, "wb") as f:
                    f.write(data)
        if len(data) < 16:
            return lambda x, y: (-1, -1, -1)
        w, h, fmt, _ = struct.unpack_from("<4I", data)
        if fmt != 1 or len(data) != 16 + w * h * 4:
            print("unknown screenshot: %d x %d, format %d, %d bytes" % (w, h, fmt, len(data)))
            return lambda x, y: (-1, -1, -1)   # the colour check fails, the rest still runs

        def pixel(x, y):
            at = 16 + (int(y * h) * w + int(x * w)) * 4
            return tuple(data[at:at + 3])
        return pixel

    def shows(self, name, middle=(255, 255, 255)):
        def near(a, b):
            return all(abs(x - y) <= 3 for x, y in zip(a, b))
        pixel = self.picture(name)
        window = self.states()[-1]["windows"]
        want = COLORS[(window - 1) % len(COLORS)]
        got = [pixel(0.1, 0.6), pixel(0.9, 0.3), pixel(0.5, 0.5)]
        self.say(near(got[0], want) and near(got[1], want) and near(got[2], middle),
                 "%s.png: window colour %s, middle %s (read %s)" % (name, want, middle, got))

    def goes_on(self, what):
        """Frames are still drawn two seconds after the last action."""
        time.sleep(2)
        now = self.states()[-1]
        return self.wait(what + ": frames go on", lambda s: s["shown"] and s["frames"] > now["frames"] + 30, 20)

    def start(self):
        shell(self.device, "am start -n %s/%s" % (self.package, ACTIVITY))

    def run(self, apk):
        r = android_emu.adb(self.device, "install", "-r", apk, capture_output=True, text=True)
        if not self.say("Success" in r.stdout, "installed"):
            print((r.stdout + r.stderr)[-600:])
            return
        shell(self.device, "input keyevent WAKEUP; wm dismiss-keyguard; pm clear %s; logcat -c; "
                           "settings put secure immersive_mode_confirmations confirmed" % self.package)
        self.start()
        if not self.wait("a window and frames", lambda s: s["shown"] and s["frames"] > 30, 60):
            return
        self.shows("1_first")
        first = self.states()[-1]
        self.wait("the mixer plays the tone", lambda s: s["played"] > first["played"] + 100, 10)
        # The mixer also runs without a device, so Android is asked for a player of this process.
        pid = shell(self.device, "pidof " + self.package).strip()
        players = [n.strip() for n in shell(self.device, "dumpsys audio").splitlines()
                   if re.search(r"AudioPlaybackConfiguration.*/%s\b" % (pid or "none"), n)]
        self.say(any("state:started" in n for n in players), "Android plays sound of the app (%s)" % (players[-1:] or "no player"))

        for window in (2, 3):
            shell(self.device, "input keyevent HOME")
            away = self.wait("background: the window is gone", lambda s: not s["shown"], 15)
            if away:
                self.wait("background: nothing is drawn, the app goes on",
                          lambda s: s["frames"] == away["frames"] and s["played"] > away["played"], 10)
            self.start()
            self.wait("back: window %d, frames go on" % window,
                      lambda s: s["shown"] and s["windows"] == window and away and s["frames"] > away["frames"] + 30, 20)
            self.shows("%d_back" % window)
        # Away and back before the app has looked: Android may give a new window or keep the old one.
        for i in range(3):
            shell(self.device, "input keyevent HOME; am start -n %s/%s" % (self.package, ACTIVITY))
        # (the last start can come while the app is still on top; then Home wins, which is right)
        time.sleep(2)
        self.start()
        self.goes_on("quick switches away and back")
        self.shows("4_quick")
        shell(self.device, "settings put system accelerometer_rotation 0")
        for turn in (3, 1):
            shell(self.device, "settings put system user_rotation %d" % turn)
            self.goes_on("turned (%d)" % turn)
        self.shows("5_turned")
        self.pad()

        shell(self.device, "am force-stop " + self.package)
        sample = fresh(os.path.join(self.out, "to_push"))
        for name, size in (("one.bin", 3000000), (os.path.join("a folder", "deep", "two.bin"), 1), ("empty", 0)):
            os.makedirs(os.path.dirname(os.path.join(sample, name)), exist_ok=True)
            with open(os.path.join(sample, name), "wb") as f:
                f.write(os.urandom(size))
        try:
            push(self.device, "testapp", sample, [])
            self.say(True, "files pushed into the app's folder")
        except SystemExit as e:
            self.say(False, "push: %s" % e)
        self.start()
        self.wait("a second start draws", lambda s: s["shown"] and s["frames"] > 30, 60)
        starts = re.findall(r"starts: (\d+), written 1", self.log())
        self.say(starts == ["1", "2"], "a file of the first start is there in the second (%s)" % starts)
        files = shell(self.device, "run-as %s find files -type f" % self.package).split("\n")
        self.say("files/starts.txt" in files and any(f.startswith("files/logs/") for f in files),
                 "file and log in the app's own folder (%s)" % ", ".join(f for f in files if f))
        crash = shell(self.device, "logcat -d -b crash")
        self.say(self.package not in crash and "SIG" not in crash, "no crash")
        shell(self.device, "am force-stop " + self.package)

    def pad(self):
        """A virtual pad named and numbered like an Xbox 360 one; it lasts as long as the tool's input stays open."""
        had_one = self.states()[-1]["pad"]   # (the emulator has an input device that counts as a pad)
        keys = [304, 305, 307, 308, 310, 311, 314, 315, 317, 318]   # BTN_SOUTH ... BTN_THUMBR
        axes = {0: 32767, 1: 32767, 3: 32767, 4: 32767, 2: 255, 5: 255, 16: 1, 17: 1}   # sticks, triggers, d-pad
        info = [{"code": a, "info": {"value": 0, "minimum": 0 if m == 255 else -m, "maximum": m, "fuzz": 0, "flat": 0,
                                     "resolution": 0}} for a, m in axes.items()]
        proc = subprocess.Popen([android_emu.ADB, "-s", "emulator-%d" % android_emu.DEVICES[self.device][1], "shell",
                                 "uinput -"], env=android_emu.env(), stdin=subprocess.PIPE,
                                stdout=open(os.path.join(self.out, "uinput.txt"), "wb"), stderr=subprocess.STDOUT)

        def send(**command):
            proc.stdin.write((json.dumps(dict(id=1, **command)) + "\n").encode())
            proc.stdin.flush()
        try:
            send(command="register", name="OpenHoD test pad", vid=0x045E, pid=0x028E, bus="usb", abs_info=info,
                 configuration=[{"type": 100, "data": [1, 3]}, {"type": 101, "data": keys},
                                {"type": 103, "data": list(axes)}])
            if not self.wait("a pad is there", lambda s: s["pad"], 15):
                return
            # A first: SDL finds a new pad only every 3 s and drops stick input of a pad it doesn't know yet, while a
            # held key repeats. A counts once SDL has the pad open; only then the stick (B-fork-android-pad-stick).
            send(command="inject", events=[1, 304, 1, 0, 0, 0])
            if not self.wait("A held (0x1000): the pad is open", lambda s: s["buttons"] == 0x1000, 10):
                return
            send(command="inject", events=[3, 0, 32767, 0, 0, 0])
            self.wait("A held (0x1000), left stick right", lambda s: s["buttons"] == 0x1000 and s["lx"] > 30000, 10)
            self.shows("6_pad", (0, 0, 0))
            send(command="inject", events=[1, 304, 0, 3, 0, 0, 0, 0, 0])
            self.wait("all let go", lambda s: s["buttons"] == 0 and abs(s["lx"]) < 2000, 10)
            # B shows a notice for some seconds: the window goes while it is drawn.
            send(command="inject", events=[1, 305, 1, 0, 0, 0])
            end = time.time() + 10
            while "notice shown" not in self.log() and time.time() < end:
                time.sleep(0.2)
            self.say("notice shown" in self.log(), "the app shows a notice")
            send(command="inject", events=[1, 305, 0, 0, 0, 0])
            self.picture("7_notice")
            shell(self.device, "input keyevent HOME")
            self.wait("background with a notice and a pad: the window is gone", lambda s: not s["shown"], 15)
            self.start()
            self.goes_on("back with a notice and a pad")
        finally:
            proc.stdin.close()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if not had_one:
            self.wait("the pad is gone", lambda s: not s["pad"], 10)


def check(device, out):
    apk = os.path.join(OUT, "testapp", APPS["testapp"][3])
    if not os.path.isfile(apk):
        raise SystemExit("no %s: run testapp first" % apk)
    os.makedirs(out, exist_ok=True)
    c = Check(device, out)
    try:
        c.run(apk)
    finally:
        with open(os.path.join(out, "log.txt"), "w", encoding="utf-8") as f:
            f.write(shell(device, "logcat -d -v threadtime"))
    print("%s, pictures and log in %s" % ("all passed" if not c.failed else "%d failed" % c.failed, out))
    return 1 if c.failed else 0


def game_zip(game, out, saves=None):
    """The zip FilesActivity.java takes (tools/hodlib/androidzip.py, also the Mod Loader's)."""
    sys.path.insert(0, os.path.dirname(HERE))
    from hodlib import androidzip
    try:
        r = androidzip.make(game, out, saves)
    except (ValueError, OSError) as e:
        raise SystemExit(str(e))
    print("%s: %d files, %d MB before packing, %d MB zip" % (r["path"], r["files"], r["mb"], r["zip_mb"]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="op", required=True)
    for op in ("testapp", "game"):
        p = sub.add_parser(op)
        p.add_argument("--sdk", default=SDK_DIR)
        p.add_argument("--version", help="the game: as its tree's version.txt says", **({} if op == "game" else {"default": "0.0.1-test"}))
        if op == "game":
            p.add_argument("--tree", default=os.path.join(FORK, "HarmonyRecomp-x1game"))
            p.add_argument("--kit", help="phone_kit.py's folder, made from the same tree: an app without the game's program, which the "
                           "player's device makes itself")
            p.add_argument("--release", action="store_true")
            p.add_argument("--source", help="https address of this version's source, for the licences page")
    sub.add_parser("key")
    p = sub.add_parser("push")
    p.add_argument("device", choices=android_emu.DEVICES)
    p.add_argument("app", choices=APPS)
    p.add_argument("folder")
    p.add_argument("names", nargs="*")
    p = sub.add_parser("check")
    p.add_argument("device", choices=android_emu.DEVICES)
    p.add_argument("--out", default=os.path.join(OUT, "check"))
    p = sub.add_parser("zip")
    p.add_argument("game")
    p.add_argument("out")
    p.add_argument("--saves")
    a = ap.parse_args(argv)
    if a.op == "testapp":
        pack("testapp", os.path.abspath(a.sdk), build_testapp(os.path.abspath(a.sdk)), a.version)
    elif a.op == "key":
        release_key()
    elif a.op == "game":
        if a.release and not (a.kit and a.source):
            ap.error("--release needs --kit and --source")
        tree = os.path.abspath(a.tree)
        a.version = a.version or write_stamp.version_of(tree) or "0.0.1-test"
        stage = os.path.join(tree, "out", "stage-android")
        libraries = game_libraries(tree)
        run([sys.executable, "-I", os.path.join(HERE, "write_stamp.py"), stage, "--repo", tree, "--platform", "android-arm64",
             "--program", "libharmonyrecomp.so"])
        if a.kit:
            libraries = without_program(libraries, os.path.abspath(a.kit))
        pack("game", os.path.abspath(a.sdk), libraries, a.version, os.path.join(stage, "openhod.json"),
             write_stamp.maps_paths(tree), kit=a.kit and os.path.abspath(a.kit), tree=tree, release=a.source if a.release else None)
    elif a.op == "zip":
        game_zip(a.game, a.out, a.saves)
    elif a.op == "push":
        push(a.device, a.app, a.folder, a.names)
    else:
        return check(a.device, os.path.abspath(a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
