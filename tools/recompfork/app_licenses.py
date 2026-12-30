"""The licences of everything OpenHoD's Android app holds, for its page "About and licences" (AboutActivity.java).

android_app.py puts them into the app: assets/licenses/index.json (the parts, in the page's order; "texts": our Terms of Service and
Privacy Policy) and one text per file. The
texts come from where each part was built from; nothing is typed in here. A part of the SDK package that is not in PARTS, or a text that
isn't there, is a problem: a release is not packed with one, a test app is, with a warning."""
import glob
import json
import os
import re
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))
from hodlib import legaltexts, termsgate  # noqa: E402
GPL2, GPL3, LGPL = "GPL 2 or later", "GPL 3 or later", "LGPL 2.1 or later"
OWN_SOURCE = {GPL2, GPL3, LGPL}   # (the app's page says where the source is that belongs to this very version)

# In the page's order: (key, name, what it does here, licence, address, only in an app that makes the game's program itself)
# key "sdk:X" = the folder X of the SDK package's licences.
PARTS = (
    ("tools", "HoD Tools", "Mod Loader and the app's pages", GPL3, "", False),
    ("fork", "HarmonyRecomp", "what OpenHoD is built on", "BSD 3-Clause", "https://github.com/Wrexxial/HarmonyRecomp", False),
    ("sdk:", "ReXGlue SDK, with parts of Xenia", "runs the game", "BSD 3-Clause", "https://github.com/rexglue/rexglue-sdk", False),
    ("credits", "What our copy of ReXGlue took from others", "among it AMD FidelityFX Super Resolution 1", "BSD 3-Clause, MIT", "", False),
    ("sdk:FFmpeg", "FFmpeg", "sound", LGPL, "https://ffmpeg.org", False),
    ("sdk:libmspack", "libmspack", "unpacks the game's files", LGPL, "https://github.com/kyz/libmspack", False),
    ("sdk:disasm", "GNU binutils, PowerPC disassembler", "in the translator, a program of its own", GPL2, "https://www.gnu.org/software/binutils", True),
    ("llvm", "Clang and LLD (LLVM)", "compile the game's program", "Apache 2.0 with LLVM exceptions", "https://llvm.org", True),
    ("ndk", "Android NDK", "C++ library, headers", "Apache 2.0 and others", "https://developer.android.com/ndk", False),
    ("sdk:SDL3", "SDL 3", "window, sound, pads", "zlib", "https://libsdl.org", False),
    ("sdk:glslang", "glslang", "shaders", "BSD 3-Clause and others", "https://github.com/KhronosGroup/glslang", False),
    ("sdk:Vulkan-Headers", "Vulkan Headers", "graphics", "Apache 2.0 or MIT", "https://github.com/KhronosGroup/Vulkan-Headers", False),
    ("sdk:VulkanMemoryAllocator", "Vulkan Memory Allocator", "graphics", "MIT",
     "https://github.com/GPUOpen-LibrariesAndSDKs/VulkanMemoryAllocator", False),
    ("sdk:renderdoc", "RenderDoc API header", "graphics", "MIT", "https://renderdoc.org", False),
    ("roboto", "Roboto", "a font", "Apache 2.0", "https://fonts.google.com/specimen/Roboto", False),
    ("sdk:ProggyFonts", "Proggy Fonts", "a font", "MIT", "https://github.com/bluescan/proggyfonts", False),
    ("sdk:stb", "stb", "fonts and pictures", "MIT or public domain", "https://github.com/nothings/stb", False),
    ("sdk:excrypt", "ExCrypt", "checks of the game's files", "BSD 3-Clause", "https://github.com/emoose/ExCrypt", False),
    ("sdk:simde", "SIMD Everywhere", "arithmetic", "MIT", "https://github.com/simd-everywhere/simde", False),
    ("sdk:spdlog", "spdlog", "log", "MIT", "https://github.com/gabime/spdlog", False),
    ("sdk:tlsf", "TLSF", "memory", "BSD 3-Clause", "https://github.com/mattconte/tlsf", False),
    ("sdk:tomlplusplus", "toml++", "settings", "MIT", "https://github.com/marzer/tomlplusplus", False),
    ("sdk:xxHash", "xxHash", "checksums", "BSD 2-Clause", "https://github.com/Cyan4973/xxHash", False),
    ("sdk:cli11", "CLI11", "in the translator", "BSD 3-Clause", "https://github.com/CLIUtils/CLI11", True),
    ("sdk:inja", "inja", "in the translator", "MIT", "https://github.com/pantor/inja", True),
    ("sdk:nlohmann-json", "JSON for Modern C++", "in the translator", "MIT", "https://github.com/nlohmann/json", True),
    ("gns", "GameNetworkingSockets", "online play", "BSD 3-Clause", "https://github.com/ValveSoftware/GameNetworkingSockets", False),
    ("monocypher", "Monocypher", "rooms by code", "BSD 2-Clause or CC0", "https://monocypher.org", False),
    ("protobuf", "Protocol Buffers", "online play", "BSD 3-Clause", "https://github.com/protocolbuffers/protobuf", False),
    ("openssl", "OpenSSL", "online play", "Apache 2.0", "https://www.openssl.org", False),
    ("lua", "Lua", "mods", "MIT", "https://www.lua.org", False),
    ("wasm3", "wasm3", "mods", "MIT", "https://github.com/wasm3/wasm3", False),
    ("wamr", "WebAssembly Micro Runtime", "mods", "Apache 2.0 with LLVM exceptions",
     "https://github.com/bytecodealliance/wasm-micro-runtime", False),
    ("python", "Python", "runs the Mod Loader", "PSF License", "https://www.python.org", False),
    ("numpy", "NumPy", "Mod Loader", "BSD 3-Clause and others", "https://numpy.org", False),
    ("pillow", "Pillow", "Mod Loader", "MIT-CMU", "https://python-pillow.org", False),
    ("expat", "Expat", "in Python", "MIT", "https://libexpat.github.io", False),
    ("libffi", "libffi", "in Python", "MIT", "https://sourceware.org/libffi", False),
    ("xz", "liblzma (XZ Utils)", "in Python", "0BSD", "https://tukaani.org/xz", False),
)


def built_with(tree):
    """The SDK package the tree's arm64 build uses, from its build.ninja (the checkout may have moved on since)."""
    with open(os.path.join(tree, "out", "build", "android-arm64-release", "build.ninja"), encoding="utf-8") as f:
        for line in f:
            found = re.search(r'((?:\$ |[^\s"])+)/lib/librexbase\.so', line)
            if found:
                return found[1].replace("$ ", " ").replace("$:", ":")
    raise SystemExit("no SDK package in the build of " + tree)


def lua_text(path):
    """The licence is the last comment of lua.h."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    text = text[text.rindex("/******"):]
    return "\n".join(line.strip("*/ ").rstrip() for line in text[:text.index("******/")].splitlines()).strip()


def sources(tree, sdk, package, ndk, python, site_licenses):
    """{key: [files or ready texts]}. tree: the fork checkout the app's game comes from; its neighbours are the other sources."""
    beside, found = os.path.dirname(tree), {}
    behaviour = os.path.join(ROOT, "tools", "hodproxy", "behaviour")
    found["tools"] = [os.path.join(ROOT, "NOTICE.md"), os.path.join(ROOT, "LICENSE")]
    found["fork"] = [os.path.join(tree, "LICENSE")]
    found["credits"] = [os.path.join(sdk, "CREDITS.md")]
    found["llvm"] = [os.path.join(behaviour, "wamr", "third_party", "LLVM-LICENSE.TXT")]
    found["ndk"] = [os.path.join(ndk, "NOTICE")]
    found["roboto"] = [os.path.join(sdk, "thirdparty", "fonts", "README.md"), os.path.join(package, "licenses", "Vulkan-Headers", "Apache-2.0.txt")]
    found["gns"], found["protobuf"] = [os.path.join(beside, "gns", "LICENSE")], [os.path.join(beside, "protobuf", "LICENSE")]
    if os.path.isdir(os.path.join(tree, "src", "online", "room")):   # (a tree from before rooms by code has none)
        found["monocypher"] = [os.path.join(tree, "src", "online", "room", "monocypher", "LICENCE.md")]
    found["lua"] = [lambda: lua_text(os.path.join(behaviour, "lua", "lua.h"))]
    found["wasm3"] = [os.path.join(behaviour, "wasm3", "LICENSE")]
    found["wamr"] = [os.path.join(behaviour, "wamr", "src", "LICENSE")]
    found["python"] = [os.path.join(python, "lib", "python3.15", "LICENSE.txt")]
    for n in ("numpy", "pillow"):
        found[n] = [os.path.join(site_licenses, n + ".txt")]
    for n in ("expat", "libffi", "xz"):
        found[n] = [os.path.join(HERE, "android", "python", "licenses", n + ".txt")]

    def openssl():
        packed = glob.glob(os.path.join(glob.escape(beside), "downloads", "openssl-*", "openssl-*.tar.gz"))
        if len(packed) != 1:
            raise OSError("one OpenSSL source is needed, %d found" % len(packed))
        with tarfile.open(packed[0]) as t:
            name = next(n for n in t.getnames() if re.fullmatch(r"openssl-[^/]+/LICENSE\.txt", n))
            return t.extractfile(name).read().decode("utf-8")
    found["openssl"] = [openssl]
    top = os.path.join(package, "licenses")
    found["sdk:"] = [os.path.join(top, "LICENSE")]
    for d in sorted(os.listdir(top)) if os.path.isdir(top) else []:
        if os.path.isdir(os.path.join(top, d)):
            found["sdk:" + d] = sorted(glob.glob(os.path.join(glob.escape(top), d, "*")))
    return found


def sdk_version(package):
    """The ReXGlue SDK's own number ("0.15.0") from the installed package a game was built with; "" when it doesn't say."""
    try:
        with open(os.path.join(package, "include", "rex", "version.h"), encoding="utf-8") as f:
            m = re.search(r'^#define REXGLUE_VERSION_FLOOR "([0-9.]+)"', f.read(), re.M)
    except (OSError, TypeError):
        return ""
    return m[1] if m else ""


def make(out, found, version, source, kit, root=ROOT, parts=PARTS, rexglue=""):
    """Writes the texts and index.json to the folder out -> ({name in the package: file}, [problems]). parts: another package's list (pc_kit.py)."""
    os.makedirs(out, exist_ok=True)
    problems, rows, files = [], [], {}
    known = {p[0] for p in parts}
    problems += ["%s of the SDK package is not in app_licenses.py" % k[4:] for k in sorted(found) if k not in known]
    for key, name, what, licence, address, translator in parts:
        if translator and not kit:
            continue
        texts = []
        for item in found.get(key, []):
            try:
                if callable(item):
                    texts.append(item())
                else:
                    with open(item, encoding="utf-8", errors="replace") as f:
                        texts.append(f.read())
            except (OSError, ValueError, StopIteration) as e:
                problems.append("%s: %s" % (name, e))
        if not "".join(texts).strip():
            problems.append("no licence text for " + name)
            continue
        file = re.sub(r"[^a-z0-9]+", "-", (key[4:] or "rexglue" if key.startswith("sdk:") else key).lower()).strip("-") + ".txt"
        path = os.path.join(out, file)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(("\n\n" + "-" * 40 + "\n\n").join(t.replace("\r\n", "\n").strip("\n") for t in texts) + "\n")
        files["assets/licenses/" + file] = path
        rows.append({"name": name, "what": what, "licence": licence, "address": address, "file": file, "source": licence in OWN_SOURCE})
    try:
        number = termsgate.version(root)   # (the app asks for these terms once: FilesActivity.java)
    except (OSError, ValueError) as e:
        number = 0
        problems.append("the version of the Terms of Service: %s" % e)
    ours = []   # (the Terms of Service and the Privacy Policy, above the list)
    for key, (name, _) in legaltexts.SHOWN.items():
        try:
            text = legaltexts.plain(legaltexts.read(key, root)).removeprefix(name + "\n").lstrip("\n")   # (the app's page has the title itself)
        except OSError as e:
            problems.append("%s: %s" % (name, e))
            continue
        path = os.path.join(out, key + ".txt")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        files["assets/licenses/%s.txt" % key] = path
        ours.append({"name": name, "file": key + ".txt"})
    path = os.path.join(out, "index.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"version": version, "rexglue": rexglue, "source": source, "terms": number, "texts": ours, "parts": rows}, f, ensure_ascii=False, indent=1)
    files["assets/licenses/index.json"] = path
    return files, problems
