"""Windows: the translated game as a DLL beside the program (cmake/game_dll.cmake; HoD Tools' docs/research/WINDOWS_BUILD_ON_PC_PLAN.md).

  game_dll.py names --out DIR --program NAME --bin LLVM_BIN --ours FILE --game FILE     what each half takes from the other -> the link files in DIR
  game_dll.py link --out DIR --program NAME --bin LLVM_BIN --game FILE --sdk LIB_DIR --dll DLL     openhod_game.dll

--program: the program's file name, OpenHoD.exe: the DLLs look for its functions under that name.
--ours, --game: text files with an object file in each line. The link files are made of names only, so the ones for a player's PC hold
nothing of the game and nothing of Microsoft's libraries:
  replaced.obj  the game's functions that ours replace: each jumps to the program's
  program.lib   what the program gives (its own functions, and those that replace the game's, as ours_NAME)
  game.def      what the DLL gives;  game.lib: the same for the program's link;  exports.def: the program's own exports
  nobody.lib    names nobody calls, see TAKEN
  runtime.lib, maths.lib   the memory and maths functions of the C++ runtime and of Windows"""
import argparse
import os
import re
import subprocess
import sys

GAME = "openhod_game.dll"
# The translated code's own names: functions, and the ones that save and restore registers
TRANSLATED = re.compile(r"sub_[0-9A-F]{8}$|__(save|rest)(fpr|gprlr|vmx)_\d+$")
MODULES = "?RegisterRecompiledModules@@YAXAEAVIModuleRegistry@kernel@rex@@@Z"
IMAGE = "?kPPCImageConfig@@3UPPCImage@ppc@rex@@B"
REGISTER = "?harmonyrecomp_RegisterFunctions@@YAXPEAVIFunctionRegistrar@kernel@rex@@@Z"
PROGRAMS_OWN = "?GetRecompiledModule@@"   # (each half has one: src/gamedll/program_side.cpp)
RUNTIME = {"runtime": ("VCRUNTIME140.dll", ["memcmp", "memcpy", "memmove", "memset", "__C_specific_handler", "__CxxFrameHandler3"]),
           "maths": ("api-ms-win-crt-math-l1-1-0.dll", ["fma", "fmaf", "sqrt", "sqrtf"])}

# The real C++ headers leave functions in the objects that nothing calls. The linker drops them, but wants a home for every name in them first:
# nobody.lib gives one (what is made on a player's PC has small headers and needs none). link looks that nothing of it stays.
TAKEN = re.compile(r"(rex\w+\.dll|VCRUNTIME140\.dll|api-ms-win-crt-math-l1-1-0\.dll)$", re.I)


def lines(path):
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


def run(*command):
    r = subprocess.run(command, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("%s: %s" % (os.path.basename(command[0]), (r.stderr or r.stdout)[:4000]))
    return r.stdout


def symbols(tools, objects):
    """({name: kind}, {names that are wanted}) of object files."""
    has, wants = {}, set()
    for i in range(0, len(objects), 40):
        for line in run(os.path.join(tools, "llvm-nm.exe"), *objects[i:i + 40]).splitlines():
            m = re.match(r"\s*[0-9a-f]*\s+([A-Za-z]) (\S+)$", line)
            if m and m[1] in "Uw":
                wants.add(m[2])
            elif m:
                has.setdefault(m[2], m[1])
    return has, wants


def between(ours, theirs):
    """-> (replaced, given by the program, given by the game), each a sorted list of names."""
    (our, we_want), (game, it_wants) = ours, theirs
    replaced = sorted(n for n in our if our[n] == "T" and game.get(n) == "W" and TRANSLATED.match(n))
    program = sorted([n for n in it_wants if n in our and n not in game] + [MODULES])
    out = sorted(n for n in we_want if n in game and n not in our and n != MODULES and not n.startswith(PROGRAMS_OWN))
    odd = [n for n in out if not TRANSLATED.match(n.removeprefix("__imp__"))]
    if odd:
        raise SystemExit("the program wants more than functions from the translated code: %s" % ", ".join(odd[:5]))
    return replaced, program, out


def library(tools, folder, name, dll, names):
    path = os.path.join(folder, name)
    with open(path + ".def", "w", encoding="ascii", newline="\n") as f:
        f.write('LIBRARY "%s"\nEXPORTS\n%s' % (dll, "".join("  %s\n" % n for n in names)))
    run(os.path.join(tools, "llvm-lib.exe"), "/nologo", "/machine:x64", "/def:%s.def" % path, "/out:%s.lib" % path)


def names(a):
    os.makedirs(a.out, exist_ok=True)
    ours, theirs = symbols(a.bin, lines(a.ours)), symbols(a.bin, lines(a.game))
    replaced, program, game = between(ours, theirs)
    source = os.path.join(a.out, "replaced.s")
    with open(source, "w", encoding="ascii", newline="\n") as f:
        f.write(".text\n")
        for n in replaced:
            f.write(".globl %s\n.def %s; .scl 2; .type 32; .endef\n%s: jmpq *__imp_ours_%s(%%rip)\n" % (n, n, n, n))
        f.write(".data\n.globl _fltused\n_fltused: .long 0x9875\n")   # (the compiler asks for it wherever there are decimals)
    run(os.path.join(a.bin, "clang.exe"), "--target=x86_64-pc-windows-msvc", "-c", source, "-o", os.path.join(a.out, "replaced.obj"))
    library(a.bin, a.out, "program", a.program, program + ["ours_" + n for n in replaced])
    library(a.bin, a.out, "game", GAME, [IMAGE + " DATA", REGISTER] + game)
    for name, (dll, wanted) in RUNTIME.items():
        library(a.bin, a.out, name, dll, wanted)
    known = {*theirs[0], *program, "__ImageBase", *(n for _, wanted in RUNTIME.values() for n in wanted)}
    library(a.bin, a.out, "nobody", "nobody.dll", sorted({n.removeprefix("__imp_") for n in theirs[1]} - known))
    with open(os.path.join(a.out, "exports.def"), "w", encoding="ascii", newline="\n") as f:
        f.write("EXPORTS\n" + "".join("  %s\n" % n for n in program) + "".join("  ours_%s=%s\n" % (n, n) for n in replaced))
    print("game DLL: %d functions replaced, %d given to it, %d taken from it" % (len(replaced), len(program), len(game)))


def link(a):
    answers = os.path.join(a.out, "link.rsp")
    kit = [os.path.join(a.out, n) for n in ("replaced.obj", "program.lib", "runtime.lib", "maths.lib")]
    sdk = [os.path.join(a.sdk, n + ".lib") for n in ("rexppc", "rexkernel", "rexxam", "rexxbdm", "rexbase")]
    with open(answers, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join('"%s"\n' % p.replace("\\", "/") for p in lines(a.game) + kit + sdk + [os.path.join(a.out, "nobody.lib")]))   # (last: the others go first)
    run(os.path.join(a.bin, "lld-link.exe"), "/nologo", "/dll", "/noentry", "/nodefaultlib", "/machine:x64", "/opt:ref", "/opt:noicf", "/brepro",
        "/map:%s.map" % os.path.splitext(a.dll)[0], "/def:%s" % os.path.join(a.out, "game.def"), "/implib:%s" % os.path.join(a.out, "unused.lib"),
        "/out:%s" % a.dll, "@" + answers)
    taken = re.findall(r"DLL Name: (\S+)\n(.*?)\n\n", run(os.path.join(a.bin, "llvm-objdump.exe"), "-p", a.dll) + "\n\n", re.S)
    odd = ["%s: %s" % (dll, " ".join(names.split()[:80])) for dll, names in taken if dll != a.program and not TAKEN.match(dll)]
    if odd or not taken:
        os.remove(a.dll)
        raise SystemExit("%s takes something that a player's PC has no link file for: %s" % (GAME, "; ".join(odd)))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("names", "link"))
    for n, needed in (("out", True), ("program", True), ("bin", True), ("game", True), ("ours", False), ("sdk", False), ("dll", False)):
        p.add_argument("--" + n, required=needed)
    a = p.parse_args()
    {"names": names, "link": link}[a.what](a)


if __name__ == "__main__":
    sys.exit(main())
