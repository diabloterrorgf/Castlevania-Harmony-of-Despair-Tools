"""What OpenHoD's Android app carries so that a device can make the game's program itself (modloader/phone_code.py):

  py -3 -I tools/recompfork/phone_kit.py --tree TREE --out FOLDER --before KIT [--toolchain DIR] [--clang DIR] [--thirdparty DIR] [--jobs N]

TREE: a fork checkout built for arm64 (out/build/android-arm64-release), only read. Its build.ninja is the recipe: the same options, our own
objects joined to one file per library, and the SDK package that build used. FOLDER gets
  headers/   the SDK's, Android's and the compiler's own      link/   what is linked in beside
  ours/      our own part, ready compiled                     config/ the translator's settings
  partition/ which function the translator puts in which file      seen.json  for the next kit, not packed
  recipe.json                                             programs/ the translator, our Clang and hodxex, which go in as the app's libraries
--before: the kit of the app players have now. Without it (--no-before) every device compiles the whole program again after the update;
phone_objects.py says what is kept and why that is safe. It translates the game and compiles what is new (up to 10 minutes).
hodxex (tools/hodxex) unpacks a character's DLL for a mod's new character: hodlib/phonekit.py builds those with the same kit.
Nothing the translator wrote and nothing compiled from it goes in; our own files with copied game functions do (the user's decision,
plan section 3.3). The kit names no folder of this PC."""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import phone_libs   # noqa: E402
import phone_objects   # noqa: E402

API, TARGET = "29", "aarch64-none-linux-android29"
SPACE = 700 << 20   # (generated files 330 MB, objects 130, libraries 130, the rest of a run)


def unescape(path):
    return path.replace("$ ", " ").replace("$:", ":")


def split(text):
    return [unescape(p) for p in re.findall(r"(?:\$ |\S)+", text)]


def number(tree, dlc):
    names = os.listdir(os.path.join(tree, "assets", "dlc", dlc, "000info"))
    return next(int(m[1]) for m in (re.match(r"package(\d\d)\.dat$", n, re.I) for n in names) if m)


def unpacker(out, ndk, thirdparty):
    """hodxex for the device, with the NDK's compiler."""
    packer, crypto = os.path.join(thirdparty, "libmspack", "libmspack", "mspack"), os.path.join(thirdparty, "crypto")
    source = os.path.join(os.path.dirname(HERE), "hodxex", "hodxex.c")
    subprocess.run([os.path.join(ndk, "bin", "clang.exe"), "--target=" + TARGET, "-O2", "-w", "-s", "-fPIE", "-pie", "-D_FILE_OFFSET_BITS=64",
                    "-Wl,-z,max-page-size=16384", "-I" + packer, "-I" + crypto, source, os.path.join(packer, "lzxd.c"),
                    os.path.join(packer, "system.c"), os.path.join(crypto, "rijndael-alg-fst.c"), "-o", out], check=True)


def make(tree, out, toolchain, clang, thirdparty, before=None, jobs=6):
    build = os.path.join(tree, "out", "build", "android-arm64-release")
    with open(os.path.join(build, "build.ninja"), encoding="utf-8") as f:
        ninja = f.read()
    ndk = os.path.join(toolchain, "android-ndk-r30", "toolchains", "llvm", "prebuilt", "windows-x86_64")
    ld, strip = os.path.join(ndk, "bin", "ld.lld.exe"), os.path.join(ndk, "bin", "llvm-strip.exe")
    shutil.rmtree(out, ignore_errors=True)
    for n in ("headers", "link", "ours", "config"):
        os.makedirs(os.path.join(out, n))

    def full(path):
        return path if os.path.isabs(path) else os.path.join(build, path)

    # the options, the same for every file of the game but for one (a DLL's library shows only its two entry points)
    options = {}
    for folder, text in re.findall(r"(?m)^build \S+?generated/(\w+)/\S+\.o: .*\n(?:  .*\n)*?  FLAGS = (.*)$", ninja):
        text = re.sub(r'"-ffile-prefix-map=[^"]*"|-Winvalid-pch.*$', "", text)
        options.setdefault(tuple(sorted(f for f in text.split() if f != "-g")), set()).add(folder)
    defines = {tuple(d for d in text.split() if not d.endswith("_EXPORTS")) for text in re.findall(
        r"(?m)^build \S+?generated/\w+/\S+\.o: .*\n(?:  .*\n)*?  DEFINES = (.*)$", ninja)}
    if defines != {("-DREX_PHYSICAL_OFFSET_IN_CODE=1",)}:
        raise SystemExit("the game's files are compiled with other definitions than this script passes on: %s" % defines)
    if len(options) != 2:
        raise SystemExit("the game's files are compiled in %d ways, not in two" % len(options))
    main_flags = next(o for o, folders in options.items() if folders == {"default"})
    module_flags = [f for f in next(o for o in options if o != main_flags) if f not in main_flags]
    order = [f for f in re.search(r"(?m)^  FLAGS = (.*)$", ninja)[1].split() if f in main_flags]
    if sorted(set(order)) != sorted(set(main_flags)):
        order = list(main_flags)

    # the libraries
    libraries, package = {}, None
    for library, inputs, rest in re.findall(r"(?m)^build (libharmonyrecomp\S*\.so): \w+ (.*)\n((?:  .*\n)*)", ninja):
        paths = split(inputs.split(" | ")[0])
        made = [p for p in paths if "/generated/" in p]
        ours = [full(p) for p in paths if p.endswith(".o") and "/generated/" not in p]
        libs = [a or b for a, b in re.findall(r'"([^"]+)"|(\S+)', re.search(r"(?m)^  LINK_LIBRARIES = (.*)$", rest)[1])]
        libraries[library] = ({re.search(r"/generated/(\w+)/", p)[1] for p in made}, ours, libs)
        package = package or next(os.path.dirname(os.path.dirname(p)) for p in libs if p.endswith("/librexbase.so"))
    if len(libraries) < 100 or any(len(folders) != 1 for folders, _, _ in libraries.values()):
        raise SystemExit("the build doesn't look as this script knows it (%d libraries)" % len(libraries))

    phone_objects.same_translator(os.path.dirname(package))
    # headers
    sys_root = os.path.join(ndk, "sysroot", "usr")
    shutil.copytree(os.path.join(sys_root, "include"), os.path.join(out, "headers", "sys"),
                    ignore=lambda d, names: [n for n in names if re.match(r"(?!aarch64)\w+-linux-android", n)])
    shutil.copytree(os.path.join(clang, "clang", "include"), os.path.join(out, "headers", "clang", "include"))
    shutil.copytree(os.path.join(package, "include"), os.path.join(out, "headers", "rex"))
    # what is linked in
    link, clang_lib = os.path.join(out, "link"), glob.glob(os.path.join(glob.escape(ndk), "lib", "clang", "*", "lib", "linux"))[0]
    system = os.path.join(sys_root, "lib", "aarch64-linux-android", API)
    for n in ("crtbegin_so.o", "crtend_so.o", "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so"):
        shutil.copyfile(os.path.join(system, n), os.path.join(link, n))
    shutil.copyfile(os.path.join(clang_lib, "libclang_rt.builtins-aarch64-android.a"), os.path.join(link, "libbuiltins.a"))
    for n in ("libatomic.a", "libunwind.a"):
        shutil.copyfile(os.path.join(clang_lib, "aarch64", n), os.path.join(link, n))

    def library_arguments(libs):
        args = []
        for p in libs:
            name = os.path.basename(p)
            if p.endswith(".a"):
                if not os.path.exists(os.path.join(link, name)):
                    subprocess.run([strip, "--strip-debug", "-o", os.path.join(link, name), full(p)], check=True)
                args.append("{kit}/link/" + name)
            else:
                args.append("{lib}/" + name if p.endswith(".so") else p)
        return args

    def joined(library, objects):
        """Our objects of one library as one file without debug information."""
        if not objects:
            return []
        name = library[3:-3] + ".o"
        path, listed = os.path.join(out, "ours", name), os.path.join(out, "objects.txt")
        with open(listed, "w", encoding="utf-8") as f:
            f.write("\n".join('"%s"' % p.replace("\\", "/") for p in objects))
        subprocess.run([ld, "-r", "-m", "aarch64linux", "-o", path + ".big", "@" + listed], check=True)
        subprocess.run([strip, "--strip-debug", "-o", path, path + ".big"], check=True)
        os.remove(path + ".big")
        os.remove(listed)
        return [name]

    base = ["-EL", "--fix-cortex-a53-843419", "-z", "now", "-z", "relro", "-z", "max-page-size=16384", "--use-android-relr-tags",
            "--pack-dyn-relocs=relr", "--hash-style=gnu", "--eh-frame-hdr", "-m", "aarch64linux", "-shared", "--build-id=sha1",
            "--no-rosegment", "--no-undefined-version", "--fatal-warnings", "--no-undefined", "--gc-sections", "-L{kit}/link", "-L{lib}",
            "-s", "{kit}/link/crtbegin_so.o", "{ours}", "{objects}"]
    end = ["-lc++_shared", "-lm", "{kit}/link/libbuiltins.a", "-l:libunwind.a", "-ldl", "-lc", "{kit}/link/libbuiltins.a",
           "-l:libunwind.a", "-ldl", "{kit}/link/crtend_so.o"]

    def entry(library):
        (folder,), ours, libs = libraries[library]
        more = ["-Bsymbolic-functions"] if library == "libharmonyrecomp.so" else []
        return {"library": library, "folder": folder, "ours": joined(library, ours),
                "link": more + ["-soname", library] + library_arguments(libs) + end}

    with open(os.path.join(tree, "harmonyrecomp_manifest.toml"), encoding="utf-8") as f:
        head, *blocks = f.read().split("[[modules]]")
    by_folder = {next(iter(v[0])): n for n, v in libraries.items()}
    modules = []
    for block in blocks:
        value = dict(re.findall(r'(?m)^(\w+) = "?([^"\n]+)"?$', block))
        folder, file = value["out_directory_path"].split("/")[-1], value["file_path"]
        dlc = re.match(r"assets/dlc/([0-9A-F]{42})/(.*)", file)
        modules.append(dict(entry(by_folder[folder]), file=file, dlc=number(tree, dlc[1]) if dlc else None,
                            path=dlc[2] if dlc else file[len("assets/"):], manifest="[[modules]]" + block))
    if len(modules) + 1 != len(libraries):
        raise SystemExit("%d modules in the manifest, %d libraries in the build" % (len(modules), len(libraries)))
    for p in glob.glob(os.path.join(glob.escape(tree), "harmonyrecomp*.toml")):
        if "manifest" not in os.path.basename(p):
            shutil.copyfile(p, os.path.join(out, "config", os.path.basename(p)))
    recipe = {
        "space": SPACE, "manifest": head, "main": entry("libharmonyrecomp.so"), "modules": modules, "link": base,
        "module_flags": module_flags,
        "compile": ["--target=" + TARGET, "-resource-dir", "{kit}/headers/clang", "-nostdinc", "-nostdinc++",
                    "-isystem", "{kit}/headers/sys/c++/v1", "-isystem", "{kit}/headers/clang/include",
                    "-isystem", "{kit}/headers/sys/aarch64-linux-android", "-isystem", "{kit}/headers/sys", "-isystem", "{kit}/headers/rex",
                    "-DREX_PHYSICAL_OFFSET_IN_CODE=1"] + order}

    def digest(*folders):
        h = hashlib.sha256()
        for folder in folders:
            for d, dirs, names in os.walk(os.path.join(out, folder)):
                dirs.sort()
                for n in sorted(names):
                    with open(os.path.join(d, n), "rb") as f:
                        h.update(os.path.relpath(os.path.join(d, n), out).replace(os.sep, "/").encode() + b"\0" + hashlib.sha256(f.read()).digest())
        return h
    os.makedirs(os.path.join(out, "programs"))
    for p, name in ((os.path.join(clang, "libtool_llvm.so"), "libtool_llvm.so"),
                    (os.path.join(package, "bin", "rexglue"), "libtool_rexglue.so")):
        shutil.copyfile(p, os.path.join(out, "programs", name))
    unpacker(os.path.join(out, "programs", "libtool_hodxex.so"), ndk, thirdparty)   # (no object depends on it, nor on the translator: its output is the source)
    one = digest("headers")
    one.update(phone_objects.sha(os.path.join(clang, "libtool_llvm.so")).encode() + json.dumps([recipe["compile"], module_flags]).encode())
    recipe["translator"] = phone_objects.sha(os.path.join(package, "bin", "rexglue"))   # (a new one makes a new stamp: it may do better with other game files)
    recipe["compiler"] = one.hexdigest()[:20]   # (all an object can depend on beside its source: for files phone_objects.py doesn't know)
    with open(os.path.join(out, "recipe.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(recipe, f)
    kept = phone_objects.add(out, tree, phone_objects.pc_programs(os.path.dirname(package), toolchain), jobs, before)
    with open(os.path.join(out, "recipe.json"), encoding="utf-8") as f:
        recipe = json.load(f)
    two = digest("link", "ours", "config", "partition")
    two.update(json.dumps(recipe, sort_keys=True).encode())
    recipe["stamp"] = two.hexdigest()[:20]
    with open(os.path.join(out, "recipe.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(recipe, f, indent=1)
    with open(os.path.join(tree, "src", "dlc.cpp"), encoding="utf-8") as f:
        dlc = "OwnLibraryFolder" in f.read()

    def git(*args):
        return subprocess.run(["git", "-C", tree, *args], capture_output=True, text=True, check=True).stdout.strip()
    with open(os.path.join(out, "made_from.json"), "w", encoding="utf-8", newline="\n") as f:   # (android_app.py --release looks; no part of the stamp)
        json.dump({"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain", "--untracked-files=no")), "dlc": dlc}, f)
    if not dlc:
            print("WARNING: this fork checkout looks for DLC libraries only beside the SDK's: a program made on a device plays without DLC")
    named = []
    for d, dirs, names in os.walk(out):
        if d == out:
            dirs.remove("programs")   # (android_app.py strips them and looks itself)
        for n in names:
            with open(os.path.join(d, n), "rb") as f:
                if phone_libs.holds_pc_path(f.read()):
                    named.append(os.path.relpath(os.path.join(d, n), out))
    size = sum(os.path.getsize(os.path.join(d, n)) for d, _, names in os.walk(out) for n in names if os.path.basename(d) != "programs")
    print("%s: %d libraries, %.1f MB, SDK package %s" % (out, len(libraries), size / 1e6, package))
    print("After the update a device compiles %d of %d files again" % (kept[1] - kept[0], kept[1]))
    if named:
        print("WARNING: not to be shared, these name a folder of this PC: %s" % ", ".join(named[:10]))
    return package


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    root = os.path.dirname(os.path.dirname(HERE))
    p.add_argument("--tree", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--toolchain", default=os.path.join(root, "toolchain"))
    p.add_argument("--clang", help="our Clang for Android (default: toolchain/clang-android-own)")
    p.add_argument("--thirdparty", default=os.path.join(root, "external", "rexglue-sdk", "thirdparty"),
                   help="the ReXGlue SDK's folder with libmspack and crypto")
    p.add_argument("--before", help="the kit of the app before this one, with its seen.json (phone_objects.py makes it for an old kit)")
    p.add_argument("--no-before", action="store_true", help="there is none")
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    if bool(a.before) == a.no_before:
        p.error("give --before KIT, or --no-before for the first app")
    if a.before and os.path.normcase(os.path.abspath(a.before)) == os.path.normcase(os.path.abspath(a.out)):
        p.error("--before and --out are the same folder")
    if a.before and not os.path.isfile(os.path.join(a.before, phone_objects.SEEN)):
        p.error("%s has no %s: make it with phone_objects.py" % (a.before, phone_objects.SEEN))
    make(os.path.abspath(a.tree), os.path.abspath(a.out), os.path.abspath(a.toolchain),
         os.path.abspath(a.clang or os.path.join(a.toolchain, "clang-android-own")), os.path.abspath(a.thirdparty),
         a.before and os.path.abspath(a.before), a.jobs)


if __name__ == "__main__":
    main()
