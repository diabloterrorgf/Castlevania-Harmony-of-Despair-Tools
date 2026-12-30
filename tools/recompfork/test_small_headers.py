"""The comparison of small_headers.py finds what differs: a changed number, another function called, a missing function.

  py -3 -I tools/recompfork/test_small_headers.py [--toolchain DIR]
"""
import argparse
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import coff   # noqa: E402

FILE = """
#include <atomic>
#include <cmath>
#include <optional>
#include <rex/ppc/hook.h>
#include <rex/ppc/image.h>
#include <rex/ppc/vmx.h>
extern "C" void first(int*); extern "C" void second(int*);
extern "C" __attribute__((section("rexguest"))) int one(int* p) { %(call)s(p); return *p + %(number)s; }
extern "C" __attribute__((section("rexguest"))) double two(double a) { return std::fma(a, a, %(real)s) + (std::isnan(a) ? 1 : 0); }
extern "C" __attribute__((section("rexguest"))) unsigned three(std::atomic<unsigned>* a) {
  std::atomic_thread_fence(std::memory_order_seq_cst);
  unsigned was = 5;
  return a->compare_exchange_strong(was, 7) ? 1 : was;
}
extern "C" const int table[] = {1, 2, %(entry)s};
%(more)s
static_assert(std::numeric_limits<int>::max() == 2147483647 && std::numeric_limits<int>::min() == -2147483647 - 1);
static_assert(std::numeric_limits<unsigned char>::max() == 255 && std::numeric_limits<long long>::max() == 9223372036854775807ll);
static_assert(std::bit_cast<unsigned>(1.0f) == 0x3F800000 && std::byteswap(0x01020304u) == 0x04030201u && std::rotl(0x80000001u, 1) == 3);
static_assert(std::countl_zero(1u) == 31 && std::countl_zero(0u) == 32 && std::countr_zero(8u) == 3 && std::bit_width(5u) == 3);
static_assert(!std::optional<int>().has_value() && *std::optional<int>(4) == 4);
static_assert(sizeof(std::atomic<unsigned long long>) == 8 && alignof(std::atomic<unsigned long long>) == 8 && sizeof(std::string_view) == 16);
static_assert(sizeof(jmp_buf) == 256 && alignof(jmp_buf) == 16);
"""
CLANG = "clang+llvm-22.1.8-x86_64-pc-windows-msvc"
SAME = {"call": "first", "number": "3", "real": "0.5", "entry": "3", "more": ""}
FAILED = []


def check(good, what):
    print(("ok    " if good else "FAIL  ") + what)
    if not good:
        FAILED.append(what)


def main():
    p = argparse.ArgumentParser()
    top = os.path.dirname(os.path.dirname(HERE))
    p.add_argument("--toolchain", default=next((d for d in (os.path.join(top, "toolchain"), os.path.join(top, "..", "..", "..", "toolchain"))
                                                         if os.path.isdir(os.path.join(d, CLANG))), "toolchain"))
    p.add_argument("--sdk", default=os.path.join(top, "..", "sdk-train19p"))
    a = p.parse_args()
    clang = os.path.join(a.toolchain, CLANG)
    kit = os.path.join(HERE, "windows_kit")
    with tempfile.TemporaryDirectory(prefix="small_headers_") as folder:
        def made(**other):
            source, out = os.path.join(folder, "a.cpp"), os.path.join(folder, "a.obj")
            with open(source, "w", encoding="utf-8") as f:
                f.write("#include <csetjmp>\n#include <string_view>\n#include <limits>\n#include <bit>\n" + FILE % dict(SAME, **other))
            subprocess.run([os.path.join(clang, "bin", "clang++.exe"), "-c", "-O3", "-std=gnu++23", "-msse4.1", "-fasync-exceptions", "-Wall", "-Werror", "-Wno-unused-function",
                            "-DREX_PHYSICAL_OFFSET_IN_CODE=0", "-DNDEBUG", "-nostdinc", "-I" + os.path.join(kit, "std"), "-I" + kit, "-isystem", os.path.join(a.sdk, "win-amd64", "include"),
                            "-isystem", os.path.join(clang, "lib", "clang", "22", "include"), source, "-o", out], check=True)
            return coff.content(out)
        first = made()

        def differs(**other):
            now = made(**other)
            return sorted(n for n in set(first) | set(now) if first.get(n) != now.get(n) and not n.startswith("__real@"))
        check({"one", "two", "three", "table"} <= set(first), "every function and table is read")
        check(differs() == [], "the same file twice: no difference")
        check(differs(number="4") == ["one"], "another number in one function")
        check(differs(call="second") == ["one"], "another function called, the bytes alike")
        check(differs(real="0.25") == ["two"], "another constant outside the function")
        check(differs(entry="4") == ["table"], "another entry in a table")
        check(differs(more='extern "C" int four() { return 4; }') == ["four"], "a function that only one has")
    print("%d failed" % len(FAILED) if FAILED else "all passed")
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main())
