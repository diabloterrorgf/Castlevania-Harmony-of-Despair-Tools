"""Which compiled parts of the game's program a device can keep when the app is updated (phone_kit.py asks; modloader/phone_code.py uses it).

  py -3 -I tools/recompfork/phone_objects.py --kit KIT --tree TREE [--toolchain DIR] [--jobs N]     an app from before this: KIT/seen.json

An object may be used again only when compiling anew would give the same one. Two things show that, both looked at here on the PC with
the same Clang version as the app's:
  - the file after the preprocessor, with every header, macro and line number in it, is the same, or
  - it differs, but both compile to the same bytes: the change (a new function in a header, a comment) reaches nothing of this file.
Such an object keeps the name it had in the kit before. Everything else gets a new name, so the device compiles it. The app's Clang and
the options must be the same too. A file this script didn't see (another edition of the game) is compiled after every change in the kit.

KIT/seen.json holds what the next kit is compared with; it isn't packed into the app. It has hashes only."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "modloader")]
import phone_code as P   # noqa: E402

SEEN = "seen.json"


def pc_programs(sdk, toolchain):
    """The Windows versions of the kit's programs. sdk: the SDK package with win-amd64."""
    clang = os.path.join(toolchain, "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin")
    return {"rexglue": [os.path.join(sdk, "win-amd64", "bin", "rexglue.exe")], "clang": [os.path.join(clang, "clang++.exe")],
            "ld": [os.path.join(clang, "ld.lld.exe")]}


def sdk_of(tree):
    with open(os.path.join(tree, "out", "build", "android-arm64-release", "build.ninja"), encoding="utf-8") as f:
        return re.search(r'"([^"]+)/android-arm64/lib/librexbase\.so"', f.read())[1]


def same_translator(sdk):
    """Stops unless the package's Windows and Android halves are from one commit: the Windows translator speaks for the device's."""
    said = []
    for half in ("win-amd64", "android-arm64"):
        try:
            with open(os.path.join(sdk, half, "hodfork-sdk-commit.txt"), encoding="utf-8") as f:
                said.append(f.read().strip())
        except OSError:
            said.append("")
    if not said[0] or said[0] != said[1]:
        raise SystemExit("%s: its win-amd64 (%s) and android-arm64 (%s) have to be built from the same commit" % (sdk, said[0] or "?", said[1] or "?"))


def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Tree(P.Code):
    """The device's builder for all of a checkout's game files."""
    COMPILER = "libtool_llvm.so"

    def __init__(self, folder, kit, programs, tree, jobs):
        super().__init__(folder, kit, "", programs, jobs=jobs)
        self.tree, self.assets = tree, os.path.join(tree, "assets")

    def modules(self):
        return [(one, os.path.join(self.tree, *one["file"].split("/"))) for one in self.recipe["modules"]]


def _text(code, folder, flags, name, to):
    """The digest of a file after the preprocessor; the kit's own folder doesn't count."""
    subprocess.run(code.command(folder, flags, name, ["-E"], to), cwd=code.work, check=True)
    data = P._read(to)
    os.remove(to)
    for kit in {code.kit, code.kit.replace("\\", "/"), code.kit.replace("\\", "\\\\")}:
        data = data.replace(kit.encode(), b"{kit}")
    return hashlib.sha256(data).hexdigest()


def _object(code, folder, flags, name, to, ready):
    """ready: a device reads the shared headers only once (phone_code._headers). That may change nothing, so both ways are compared."""
    out = set()
    for one in {None, ready.get(tuple(flags))}:
        subprocess.run(code.command(folder, flags, name, ["-c"], to, one), cwd=code.work, check=True)
        out.add(sha(to))
        os.remove(to)
    if len(out) != 1:
        raise SystemExit("%s/%s compiles to something else with the headers read once: phone_code.py's _headers can't stay as it is" % (folder, name))
    return out.pop()


def look(code, folders, before=None):
    """{"with", "pc", "files": {folder: {file: {"what", "text", "object", "key"}}}} of what lies translated in the work folder.
    before: the same of the kit before; without it, or where nothing shows that an object stays the same, the key is new."""
    compiler = os.path.join(code.kit, "programs", code.COMPILER)
    versions = [re.search(rb"clang -cc1 version ([\w.]+)", P._read(p)) for p in (compiler, code.programs["clang"][-1])]
    if None in versions or versions[0][1] != versions[1][1]:
        raise SystemExit("the app's Clang (%s) and this PC's have to be the same version" % compiler)
    out = {"with": P._digest(sha(compiler), json.dumps([code.recipe["compile"], code.recipe["module_flags"]])),
           "pc": sha(code.programs["clang"][-1]), "files": {f: {} for f, _ in folders}}
    if before and before["with"] != out["with"]:
        before = None   # (another compiler or other options: nothing here can show what the app's own one makes of it)

    ready = code._headers(folders)
    if not ready:
        print("WARNING: the shared headers can't be read once, so a device needs twice the time (phone_code.py _shared)")

    def one(task):
        folder, flags, name, what = task
        to = os.path.join(code.work, "look_%s_%s" % (folder, name))
        was = before["files"].get(folder, {}).get(name) if before else None
        text = _text(code, folder, flags, name, to)
        if was and was["text"] == text and before["pc"] == out["pc"]:
            made, key = was["object"], was["key"]
        else:
            made = _object(code, folder, flags, name, to, ready)
            same = was and (was["text"] == text or before["pc"] == out["pc"] and was["object"] == made)
            key = was["key"] if same else P._digest(out["with"], folder, name, text)
        return folder, name, {"what": what, "text": text, "object": made, "key": key}
    tasks = [(folder, flags, n, what) for folder, flags in folders for n, what, _ in code.sources(folder)]
    with ThreadPoolExecutor(code.jobs) as pool:
        for folder, name, entry in pool.map(one, tasks):
            out["files"][folder][name] = entry
    return out


def old_keys(code, folders, seen):
    """Gives the entries the names of an app from before this file, which took every header of the kit and the translator into each name."""
    for folder, _ in folders:
        top = os.path.join(code.work, "generated", folder)
        names = sorted(os.listdir(top))
        headers = P._digest(*(part for n in names if n.endswith(".h") for part in (n, P._read(os.path.join(top, n)))))
        for n, entry in seen["files"][folder].items():
            entry["key"] = P._digest(code.recipe["compiler"], folder, n, headers, P._read(os.path.join(top, n)))


def translate(code):
    """Translates all of the checkout's files; -> {folder: its codegen.partition.json}."""
    os.makedirs(code.work)
    code._translate(code.modules())
    return {f: P._read(os.path.join(code.work, "generated", f, "codegen.partition.json")) for f, _ in code.folders(code.modules())}


def add(kit, tree, programs, jobs, before=None, code=Tree):
    """Writes what a device can keep into the kit's recipe. before: the kit of the app before this one, with its seen.json.
    -> (files that keep their object, all files). phone_kit.py makes the stamp after this."""
    last = None
    if before:
        with open(os.path.join(before, SEEN), encoding="utf-8") as f:
            last = json.load(f)
        shutil.copytree(os.path.join(before, "partition"), os.path.join(kit, "partition"), dirs_exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="phone_objects_") as folder:
        code = code(folder, kit, programs, tree, jobs)
        modules = code.modules()
        kept = translate(code)
        seen = look(code, code.folders(modules), last)
        inputs = {n: P._digest(P._read(path)) for n, path in code._inputs(modules).items()}
        listed = P._read(os.path.join(code.work, "generated", code.recipe["main"]["folder"], P.REGISTRY))
    _partition(kit, kept)
    with open(os.path.join(kit, SEEN), "w", encoding="utf-8", newline="\n") as f:
        json.dump(seen, f, indent=1, sort_keys=True)
    with open(os.path.join(kit, "recipe.json"), encoding="utf-8") as f:
        recipe = json.load(f)
    recipe["inputs"] = inputs
    recipe["registry"] = [P._digest(listed), seen["files"][recipe["main"]["folder"]].get(P.REGISTRY, {}).get("key")]   # (a PC's program has the list itself)
    recipe["objects"] = {folder: {n: [e["what"], e["key"]] for n, e in files.items() if n != P.REGISTRY} for folder, files in seen["files"].items()}
    with open(os.path.join(kit, "recipe.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(recipe, f, indent=1)
    all_of = [(folder, n, e["key"]) for folder, files in seen["files"].items() for n, e in files.items()]
    return sum(bool(last) and last["files"].get(folder, {}).get(n, {}).get("key") == key for folder, n, key in all_of), len(all_of)


def _partition(kit, kept):
    """Which function goes to which file, for the translator: without it one new function would move most of the others."""
    os.makedirs(os.path.join(kit, "partition"), exist_ok=True)
    for folder, data in kept.items():
        with open(os.path.join(kit, "partition", folder + ".json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(json.loads(data), f, separators=(",", ":"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kit", required=True)
    p.add_argument("--tree", required=True, help="the fork checkout the kit was made from")
    p.add_argument("--toolchain", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "toolchain"))
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    kit, tree = os.path.abspath(a.kit), os.path.abspath(a.tree)
    same_translator(sdk_of(tree))
    with tempfile.TemporaryDirectory(prefix="phone_objects_") as folder:
        code = Tree(folder, kit, pc_programs(sdk_of(tree), os.path.abspath(a.toolchain)), tree, a.jobs)
        if "objects" in code.recipe:
            raise SystemExit("phone_kit.py has done this for this kit already")
        kept, folders = translate(code), code.folders(code.modules())
        seen = look(code, folders)
        old_keys(code, folders, seen)
    _partition(kit, kept)
    with open(os.path.join(kit, SEEN), "w", encoding="utf-8", newline="\n") as f:
        json.dump(seen, f, indent=1, sort_keys=True)
    print("%s: %d files" % (os.path.join(kit, SEEN), sum(map(len, seen["files"].values()))))


if __name__ == "__main__":
    main()
