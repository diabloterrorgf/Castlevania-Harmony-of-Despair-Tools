"""The release build of OpenHoD's Android app (android_app.py game --release), without a device: what it refuses, that every licence is
there, and that the finished package is looked at. A stand-in kit and game build are enough; the key is a throwaway one.

  py -3 -I tools/recompfork/test_android_release.py --toolchain DIR --tree TREE --sdk SDK [--kit KIT]

TREE: a fork checkout built for arm64, only read. With --kit it also packs a whole release from the real kit (some minutes, 100 MB), in
the temp folder, and takes it apart. Nothing of it is to be shared: its key is thrown away."""
import argparse
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import android_app as A   # noqa: E402
import app_licenses as L   # noqa: E402

FAILED = []
SOURCE = "https://example.org/openhod/source"


def check(good, what):
    print(("ok    " if good else "FAIL  ") + what, flush=True)
    if not good:
        FAILED.append(what)


def refused(call, words, what):
    said = "nothing"
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            call()
    except SystemExit as e:
        said = str(e)
    check(words in said, "refused: %s%s" % (what, "" if words in said else " (it said: %s)" % said[:300]))


def licences(a, tmp):
    package = L.built_with(a.tree)
    found = L.sources(a.tree, a.sdk, package, A.fe.ndk_dir(), A.PYTHON, os.path.join(A.phone_libs.PYTHON, "licenses"))
    files, problems = L.make(os.path.join(tmp, "l1"), found, "1.2.3", SOURCE, True, rexglue=L.sdk_version(package))
    check(not problems, "a licence text for everything in the app %s" % problems)
    index = json.load(open(files["assets/licenses/index.json"], encoding="utf-8"))
    check(re.fullmatch(r"\d+\.\d+\.\d+", index["rexglue"]) and L.sdk_version(tmp) == "", "the app names the ReXGlue SDK it was built with: %s" % index["rexglue"])
    check(len(index["parts"]) == len(L.PARTS) and {"assets/licenses/" + p["file"] for p in index["parts"]} | {"assets/licenses/" + t["file"] for t in index["texts"]}
          | {"assets/licenses/index.json"} == set(files),
          "each part of the list has a text of its own")
    ours = {t["name"]: open(files["assets/licenses/" + t["file"]], encoding="utf-8").read() for t in index["texts"]}
    check(list(ours) == ["Terms of Service", "Privacy Policy"] and all(t.startswith(("In force", "This covers")) and "**" not in t for t in ours.values()),
          "the Terms of Service and the Privacy Policy are in the app, as plain text, without the title the page has already")
    _, problems = L.make(os.path.join(tmp, "l5"), found, "1", "", True, root=tmp)
    check(len(problems) == 3 and "Terms" in problems[1] and "Privacy" in problems[2], "no release without them")
    check(index["terms"] >= 1, "the app knows which terms to ask for")
    text = {p["name"]: open(files["assets/licenses/" + p["file"]], encoding="utf-8").read() for p in index["parts"]}
    marks = {"HoD Tools": "GNU GENERAL PUBLIC LICENSE", "FFmpeg": "GNU LESSER GENERAL PUBLIC LICENSE", "Lua": "PUC-Rio", "OpenSSL": "Apache License",
             "GNU binutils, PowerPC disassembler": "GNU GENERAL PUBLIC LICENSE", "Clang and LLD (LLVM)": "LLVM Exceptions", "Roboto": "Apache License"}
    check(all(m in text[n] for n, m in marks.items()), "the texts are the right ones: %s" % [n for n, m in marks.items() if m not in text[n]])
    check({p["name"] for p in index["parts"] if p["source"]} == {"HoD Tools", "FFmpeg", "libmspack", "GNU binutils, PowerPC disassembler"},
          "the page promises the source of what is under the GPL and LGPL")
    fewer = json.load(open(L.make(os.path.join(tmp, "l2"), found, "1", "", False)[0]["assets/licenses/index.json"], encoding="utf-8"))
    check(len(fewer["parts"]) == len(L.PARTS) - sum(p[5] for p in L.PARTS), "an app that brings the program lists no translator and no compiler")
    _, problems = L.make(os.path.join(tmp, "l3"), dict(found, **{"sdk:brandnew": []}), "1", "", True)
    check(problems == ["brandnew of the SDK package is not in app_licenses.py"], "a new part of the SDK is noticed")
    _, problems = L.make(os.path.join(tmp, "l4"), dict(found, lua=[os.path.join(tmp, "nowhere")]), "1", "", True)
    check(len(problems) == 2 and "Lua" in problems[-1], "a text that is gone is noticed")


def versions():
    codes = [A.version_code(v) for v in ("0.6.0", "0.6.0-2", "0.6.1-ALPHA", "0.10.0", "1.0.0-test.2", "1.0.0-test.24", "1.0.0", "1.0.0-2", "1.0.1-test.1")]
    check(codes == sorted(set(codes)) and codes[0] > 2400, "a later version has a higher number %s" % codes)
    for v in ("0.6", "v0.6.0", "0.6.0.1", "0.0.0", "0.6.0-", "0.100.0"):
        refused(lambda v=v: A.version_code(v), "version", "version " + v)


def key(tmp):
    A.RELEASE_KEY, A.RELEASE_PASS = (os.path.join(tmp, "keys", "release." + e) for e in ("keystore", "pass"))
    with contextlib.redirect_stdout(io.StringIO()):
        A.release_key()
    said = A.run([os.path.join(A.tools()[2], "keytool.exe"), "-list", "-v", "-keystore", A.RELEASE_KEY, "-storepass:file", A.RELEASE_PASS])
    check("CN=OpenHoD" in said and "4096" in said and not A.phone_libs.holds_pc_path(said.split("\n\n", 1)[1].encode()),
          "the key names OpenHoD and nobody else")
    refused(A.release_key, "already", "a second key")


def gates(a, tmp):
    """What stops a release before anything is built."""
    kit, stamp = os.path.join(tmp, "kit"), os.path.join(tmp, "openhod.json")
    os.makedirs(kit)

    def put(path, value):
        with open(path, "w") as f:
            json.dump(value, f)

    def go(**more):
        args = dict(version="0.6.0", stamp=stamp, kit=kit, tree=a.tree, release=SOURCE)
        args.update(more)
        A.pack("game", a.sdk, [], args.pop("version"), **args)
    good = {"commit": "c1", "dirty": False, "platform": "android-arm64"}
    put(stamp, good)
    refused(lambda: go(kit=None), "never brings the game's program", "an app with the game's program in it")
    refused(lambda: go(release="http://example.org/x"), "source", "an address that isn't https")
    refused(lambda: go(version="test"), "version", "no real version")
    refused(go, "doesn't say", "a kit of unknown origin")
    put(os.path.join(kit, "made_from.json"), {"commit": "c2", "dirty": False, "dlc": True})
    refused(go, "another source", "a kit of another build")
    put(os.path.join(kit, "made_from.json"), {"commit": "c1", "dirty": False, "dlc": False})
    refused(go, "without DLC", "a kit whose program plays without DLC")
    put(stamp, dict(good, dirty=True))
    refused(go, "committed source", "a game build with changes that are not committed")
    kept, A.RELEASE_KEY = A.RELEASE_KEY, os.path.join(tmp, "none")
    refused(go, "no release key", "no key")
    A.RELEASE_KEY = kept


def icons(package, build_tools):
    """The launcher's icon has its three layers, the notices have theirs, and none of it is a picture file."""
    aapt2 = os.path.join(build_tools, "aapt2.exe")
    for icon in (A.ICON, A.ICON_SETTINGS):
        layers = A.run([aapt2, "dump", "xmltree", package, "--file", icon])
        check(all(w in layers for w in ("adaptive-icon", "background", "foreground", "monochrome")), "a back, a front and a one-colour layer: " + icon)
    table = A.run([aapt2, "dump", "resources", package])
    check(all(n in table for n in ("mipmap/icon", "drawable/icon_back", "drawable/icon_front", "drawable/icon_single", "drawable/icon_front_settings",
                                "drawable/icon_single_settings", "drawable/icon_gear", "drawable/notice")),
          "the icon's layers and the notices' icon are in the package")
    with zipfile.ZipFile(package) as z:
        held = [i for i in z.infolist() if i.filename.startswith("res/")]
        check(held and all(i.filename.endswith(".xml") for i in held), "drawings only, no picture files")
        check(z.getinfo("resources.arsc").compress_type == zipfile.ZIP_STORED, "Android 11 and later can read the table where it lies")


def finished(a, tmp):
    """A small package with the right names, signed as a release is; then the same with one thing wrong each."""
    build_tools, jar, java = A.tools()
    def package(name, version="0.6.0", debug=False, files=(), leave=(), key=None, change=("", "")):
        text = A.manifest_text(A.APPS["game"][0], A.APPS["game"][1], "x", debug, version, A.version_code(version), A.FILES, True)
        if change[0]:
            if text.count(change[0]) != 1:
                raise SystemExit("the manifest has no %s, or more than one" % change[0])
            text = text.replace(*change)
        path, raw, out = (os.path.join(tmp, name + e) for e in (".xml", ".raw", ".apk"))
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        A.base_package(raw, path, tmp, build_tools, jar)
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as z:
            z.writestr("recipe.json", "{}")
        held = {"classes.dex": b"dex", "assets/loader/kit.zip": inner.getvalue(), "lib/arm64-v8a/libtool_llvm.so": b"\x7fELF",
                "lib/arm64-v8a/libtool_rexglue.so": b"\x7fELF", "lib/arm64-v8a/libtool_hodxex.so": b"\x7fELF", "lib/arm64-v8a/libpython3.15.so": b"\x7fELF", "assets/licenses/a.txt": b"text",
                "assets/licenses/terms.txt": b"text", "assets/licenses/privacy.txt": b"text",
                "assets/licenses/index.json": json.dumps({"version": "0.6.0", "source": SOURCE, "terms": 1, "parts": [{"file": "a.txt"}]}).encode()}
        held.update(files)
        with zipfile.ZipFile(raw, "a") as z:
            for n, data in held.items():
                if n not in leave:
                    z.writestr(n, data)
        A.run([os.path.join(java, "java.exe"), "-jar", os.path.join(build_tools, "lib", "apksigner.jar"), "sign", *(key or [
            "--ks", A.RELEASE_KEY, "--ks-pass", "file:" + A.RELEASE_PASS]), "--v4-signing-enabled", "false", "--out", out, raw])
        return out

    def zipped(name, data):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr(name, data)
        return out.getvalue()
    check(len(A.check_release(package("good"), "0.6.0", SOURCE)) == 64, "a clean package passes")
    icons(os.path.join(tmp, "good.apk"), build_tools)
    home = os.path.expanduser("~").encode()
    for n, words, more in (
            ("program", "part of the game's program", dict(files={"lib/arm64-v8a/libharmonyrecomp.so": b"x"})),
            ("strange", "unknown file", dict(files={"assets/notes.txt": b"x"})),
            ("inside", "looks like a file of the game", dict(files={"assets/loader/kit.zip": zipped("default.bin", b"XEX2....")})),
            ("named", "names this PC's user", dict(files={"assets/loader/tools.zip": zipped("a.py", b"# " + home + b"\\x")})),
            ("nokit", "missing: assets/loader/kit.zip", dict(leave=("assets/loader/kit.zip",))),
            ("nohodxex", "missing: lib/arm64-v8a/libtool_hodxex.so", dict(leave=("lib/arm64-v8a/libtool_hodxex.so",))),
            ("notext", "no licence text a.txt", dict(leave=("assets/licenses/a.txt",))),
            ("debug", "debuggable", dict(debug=True)),
            ("noicon", "OpenHoD's icon", dict(change=('android:icon="@mipmap/icon"', ""))),
            ("name", "called OpenHoD", dict(change=('<application android:label="OpenHoD"', '<application android:label="OpenHoD files"'))),
            ("gamename", "the two icons", dict(change=('"OpenHoD Game"', '"OpenHoD"'))),
            ("oldname", "the two icons", dict(change=('"OpenHoD Settings"', '"OpenHoD files"'))),
            ("sameicon", "the two icons", dict(change=("@mipmap/icon_settings", "@mipmap/icon"))),
            ("oneicon", "the two icons", dict(change=('android:enabled="true"', 'android:enabled="false"'))),
            ("older", "another version", dict(version="0.5.0")),
            ("debugkey", "signed by", dict(key=["--ks", A.debug_key(java), "--ks-pass", "pass:" + A.KEY_PASS]))):
        refused(lambda n=n, more=more: A.check_release(package(n, **more), "0.6.0", SOURCE), words, "a package that is wrong: " + n)
    refused(lambda: A.check_release(os.path.join(tmp, "good.apk"), "0.6.0", SOURCE + "/other"), "address", "the page names another address")


def whole(a, tmp):
    """The real thing with the real kit; the game build's stamp stands in where the kit is older than made_from.json."""
    kit = os.path.join(tmp, "realkit")
    shutil.copytree(a.kit, kit)
    stamp = os.path.join(tmp, "stamp.json")
    with open(os.path.join(a.tree, "out", "stage-android", "openhod.json"), encoding="utf-8") as f:
        made = json.load(f)
    made["dirty"] = False
    with open(stamp, "w") as f:
        json.dump(made, f)
    with open(os.path.join(kit, "made_from.json"), "w") as f:
        json.dump({"commit": made["commit"], "dirty": False, "dlc": True}, f)
    A.OUT = os.path.join(tmp, "out")
    done = A.pack("game", a.sdk, A.without_program(A.game_libraries(a.tree), kit), "0.6.0-1-TEST", stamp, kit=kit, tree=a.tree, release=SOURCE)
    check(os.path.basename(done) == "OpenHoD-0.6.0-1-TEST-android.apk" and os.path.isfile(done + ".sha256"), "a whole release was packed and passed its own look")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("toolchain", "tree", "sdk"):
        p.add_argument("--" + n, required=True)
    p.add_argument("--kit")
    a = p.parse_args()
    a.tree, a.sdk, t = os.path.abspath(a.tree), os.path.abspath(a.sdk), os.path.abspath(a.toolchain)
    A.android_emu.SDK = os.path.join(t, "android-sdk")
    A.PYTHON = os.path.join(t, "python-android-3.15.3", "unpacked", "prefix")
    A.fe.ndk_dir = lambda: os.path.join(t, "android-ndk-r30")
    A.phone_libs.TOOLCHAIN, A.phone_libs.PYTHON = t, os.path.join(t, "python-android-3.15.3")
    A.phone_libs.SITE = os.path.join(A.phone_libs.PYTHON, "site")
    with tempfile.TemporaryDirectory() as tmp:
        A.KEY = os.path.join(tmp, "keys", "debug.keystore")
        versions()
        licences(a, tmp)
        key(tmp)
        gates(a, tmp)
        finished(a, tmp)
        if a.kit:
            whole(a, tmp)
    print("%d failed" % len(FAILED) if FAILED else "all passed")
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main())
