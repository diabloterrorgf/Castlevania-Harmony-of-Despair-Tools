r"""Vendors the part of WAMR 2.4.6 (WebAssembly Micro Runtime, Apache-2.0 WITH LLVM-exception) that the proxy's AOT tier
compiles into tools/hodproxy/behaviour/wamr/src, unchanged, from the release tarball (tag WAMR-2.4.6, sha256 below; the
same source C1 built wamrc from). Only the AOT runtime's files and the headers they include are taken (build_wamr.cmd
compiles them; the W2/W3 platform changes live in hod_wamr_platform.c, never in WAMR's files), plus WAMR's LICENSE.
OpenHoD builds off Windows use the same files with a target's own relocation, call and platform files instead
(SOURCES_BY_TARGET; PLATFORMS_PLAN.md G3) and hod_wamr_platform_posix.c instead of hod_wamr_platform.c.

  py -3 tools/hodproxy/behaviour/wamr/vendor_wamr.py [WAMR-2.4.6.tar.gz]   (default: work/wamr_dl_2.4.6/WAMR-2.4.6.tar.gz)

From 2026-12-01 the release build (tools/hodproxy/build.cmd) builds the AOT tier from this copy, so a release worktree
needs nothing outside git. A new WAMR version: change VERSION/SHA256, run this, rebuild wamrc (build_wamrc.cmd) with
the same version (aotcache.py's RUNTIME names it), and run the AOT suites (tools/hodproxy/tests/harness/run_aot_all.sh)."""
import hashlib
import os
import shutil
import sys
import tarfile

VERSION = "2.4.6"
SHA256 = "6a8de3f74671a72698b4bd61a96c1ce8966db077b2adad7b720757cfd9caff62"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
OUT = os.path.join(HERE, "src")

SOURCES = [   # (what build_wamr.cmd compiles; keep both lists in step)
    "core/iwasm/common/wasm_application.c", "core/iwasm/common/wasm_blocking_op.c", "core/iwasm/common/wasm_exec_env.c",
    "core/iwasm/common/wasm_loader_common.c", "core/iwasm/common/wasm_memory.c", "core/iwasm/common/wasm_native.c",
    "core/iwasm/common/wasm_runtime_common.c", "core/iwasm/aot/aot_intrinsic.c", "core/iwasm/aot/aot_loader.c",
    "core/iwasm/aot/aot_runtime.c", "core/iwasm/aot/arch/aot_reloc_x86_64.c", "core/shared/mem-alloc/mem_alloc.c",
    "core/shared/mem-alloc/ems/ems_alloc.c", "core/shared/mem-alloc/ems/ems_gc.c", "core/shared/mem-alloc/ems/ems_hmu.c",
    "core/shared/mem-alloc/ems/ems_kfc.c", "core/shared/utils/bh_assert.c", "core/shared/utils/bh_bitmap.c",
    "core/shared/utils/bh_common.c", "core/shared/utils/bh_hashmap.c", "core/shared/utils/bh_leb128.c",
    "core/shared/utils/bh_list.c", "core/shared/utils/bh_log.c", "core/shared/utils/bh_vector.c",
    "core/shared/platform/common/memory/mremap.c", "core/iwasm/common/arch/invokeNative_em64.asm"]
# What a target off Windows compiles instead of aot_reloc_x86_64.c and invokeNative_em64.asm (the .s files hold #ifdef
# lines: compile them with -x assembler-with-cpp). The targets: hodlib/aotcache.py TARGETS.
WINDOWS_ONLY = ["core/iwasm/common/arch/invokeNative_em64.asm"]
SOURCES_BY_TARGET = {
    "x86_64-linux": ["core/iwasm/aot/arch/aot_reloc_x86_64.c", "core/iwasm/common/arch/invokeNative_em64.s"],
    "aarch64": ["core/iwasm/aot/arch/aot_reloc_aarch64.c", "core/iwasm/common/arch/invokeNative_aarch64.s"]}
# Its CPU defines, instead of build_wamr.cmd's BUILD_TARGET_X86_64 (which the Linux x86-64 build keeps). The rest of
# build_wamr.cmd's defines stay, without the Windows ones: BH_PLATFORM_WINDOWS, HAVE_STRUCT_TIMESPEC, _WINSOCK_*, _CRT_*.
DEFINES_BY_TARGET = {"x86_64-linux": ["BUILD_TARGET_X86_64"],
                     "aarch64": ["BUILD_TARGET_AARCH64", 'BUILD_TARGET="AARCH64"']}
HEADERS = [   # (clang -MM over SOURCES with build_wamr.cmd's flags, plus hod_wamr_platform.c / hod_wamr_glue.c)
    "core/config.h", "core/version.h", "core/iwasm/aot/aot_intrinsic.h", "core/iwasm/aot/aot_reloc.h",
    "core/iwasm/aot/aot_runtime.h", "core/iwasm/common/wasm_c_api_internal.h", "core/iwasm/common/wasm_exec_env.h",
    "core/iwasm/common/wasm_loader_common.h", "core/iwasm/common/wasm_memory.h", "core/iwasm/common/wasm_native.h",
    "core/iwasm/common/wasm_runtime_common.h", "core/iwasm/common/wasm_shared_memory.h",
    "core/iwasm/common/wasm_suspend_flags.h", "core/iwasm/compilation/aot.h", "core/iwasm/compilation/aot_stack_frame.h",
    "core/iwasm/include/lib_export.h", "core/iwasm/include/wasm_c_api.h", "core/iwasm/include/wasm_export.h",
    "core/iwasm/interpreter/wasm.h", "core/iwasm/interpreter/wasm_runtime.h", "core/shared/mem-alloc/ems/ems_gc.h",
    "core/shared/mem-alloc/ems/ems_gc_internal.h", "core/shared/mem-alloc/mem_alloc.h",
    "core/shared/platform/include/platform_api_extension.h", "core/shared/platform/include/platform_api_vmcore.h",
    "core/shared/platform/include/platform_common.h", "core/shared/platform/include/platform_wasi_types.h",
    "core/shared/platform/windows/platform_internal.h", "core/shared/platform/linux/platform_internal.h",
    "core/shared/platform/android/platform_internal.h", "core/shared/utils/bh_assert.h", "core/shared/utils/bh_atomic.h",
    "core/shared/utils/bh_bitmap.h", "core/shared/utils/bh_common.h", "core/shared/utils/bh_hashmap.h",
    "core/shared/utils/bh_leb128.h", "core/shared/utils/bh_list.h", "core/shared/utils/bh_log.h",
    "core/shared/utils/bh_platform.h", "core/shared/utils/bh_queue.h", "core/shared/utils/bh_vector.h",
    "core/shared/utils/gnuc.h", "core/shared/utils/runtime_timer.h"]


def sources_for(target):
    """WAMR's files a build for one target compiles ("x86_64": Windows), without the hod_*.c files beside this script."""
    if target == "x86_64":
        return list(SOURCES)
    own = SOURCES_BY_TARGET[target]
    return [s for s in SOURCES if s not in WINDOWS_ONLY and "/aot/arch/" not in s] + own


def main():
    tgz = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "wamr_dl_" + VERSION, "WAMR-%s.tar.gz" % VERSION)
    with open(tgz, "rb") as f:
        got = hashlib.sha256(f.read()).hexdigest()
    if got != SHA256:
        raise SystemExit("%s: sha256 %s, want %s" % (tgz, got, SHA256))
    top = "wasm-micro-runtime-WAMR-%s/" % VERSION
    want = sorted(set(SOURCES + [s for t in SOURCES_BY_TARGET.values() for s in t] + HEADERS + ["LICENSE"]))
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    with tarfile.open(tgz) as t:
        for rel in want:
            m = t.getmember(top + rel)
            if not m.isfile():
                raise SystemExit("not a file in the tarball: " + rel)
            data = t.extractfile(m).read()
            dst = os.path.join(OUT, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:   # (bytes as released: line endings untouched)
                f.write(data)
    print("vendored %d files of WAMR %s into %s" % (len(want), VERSION, OUT))


if __name__ == "__main__":
    main()
