#!/bin/bash
# The tools' own helper programs for Linux (x64), into tools/bin, where the Mod Loader and the Enemy Maker look for them:
#   hodxex                    unpacks a .xex (tools/hodxex)
#   luacheck/hodluac          the Lua check at Add (tools/luacheck)
#   wamr/hodwasmprep, wamrc   compile WebAssembly mods ahead of the start (hodlib/aotcache.py)
# On Windows the .cmd files beside those sources and tools/build_exe.py do this.
#
# usage: bash tools/build_linux_helpers.sh [hodxex|hodluac|wamr ...]       (default: all)
# Needs clang (tools/recompfork/linux_build.sh packages) and for wamrc cmake, ninja and LLVM 20's libraries (llvm-20-dev, libpolly-20-dev, zlib1g-dev,
# libzstd-dev; as on Windows, LLVM is linked into the program). Downloads nothing.
# Environment: THIRDPARTY (the ReXGlue SDK's thirdparty folder with libmspack and crypto/rijndael, default
#   external/rexglue-sdk/thirdparty), WAMR (the WAMR 2.4.6 source, default work/wamr_src_2.4.6/wasm-micro-runtime-WAMR-2.4.6),
#   LLVM_CMAKE (default /usr/lib/llvm-20/lib/cmake/llvm), JOBS (default 4)
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
THIRDPARTY=${THIRDPARTY:-$ROOT/external/rexglue-sdk/thirdparty}
WAMR=${WAMR:-$ROOT/work/wamr_src_2.4.6/wasm-micro-runtime-WAMR-2.4.6}
LLVM_CMAKE=${LLVM_CMAKE:-/usr/lib/llvm-20/lib/cmake/llvm}
JOBS=${JOBS:-4}
BIN="$ROOT/tools/bin"
[ ! -L "$BIN" ] || { echo "tools/bin is a link into another checkout: python3 -I tools/worktree_data.py on gives this worktree its own" >&2; exit 1; }
PLAIN=(-O2 -w -s "-ffile-prefix-map=$ROOT=." "-ffile-prefix-map=$THIRDPARTY=.")

hodxex() {
  local m="$THIRDPARTY/libmspack/libmspack/mspack" c="$THIRDPARTY/crypto"
  mkdir -p "$BIN"
  # (a program without any library beside it: it runs on every distribution)
  clang "${PLAIN[@]}" -static -D_FILE_OFFSET_BITS=64 -I"$m" -I"$c" "$ROOT/tools/hodxex/hodxex.c" "$m/lzxd.c" "$m/system.c" "$c/rijndael-alg-fst.c" \
    -o "$BIN/hodxex"
}

hodluac() {
  local lua="$ROOT/tools/hodproxy/behaviour/lua"
  mkdir -p "$BIN/luacheck"
  clang "${PLAIN[@]}" -std=c99 -static -I"$lua" "$ROOT/tools/luacheck/hodluac.c" "$lua"/*.c -lm -o "$BIN/luacheck/hodluac"
}

wamr() {
  [ -f "$WAMR/wamr-compiler/CMakeLists.txt" ] || { echo "no WAMR source at $WAMR" >&2; exit 1; }
  [ -f "$LLVM_CMAKE/LLVMConfig.cmake" ] || { echo "no LLVM 20 at $LLVM_CMAKE (apt packages llvm-20-dev and libpolly-20-dev)" >&2; exit 1; }
  mkdir -p "$BIN/wamr"
  clang++ "${PLAIN[@]}" -std=c++20 -static "$ROOT/tools/hodproxy/behaviour/wamr/hodwasmprep.cpp" -o "$BIN/wamr/hodwasmprep"
  local b; b=$(mktemp -d)
  cp -r "$WAMR" "$b/src"
  # Ubuntu's LLVM asks for its one big shared library: link the parts instead, so that a player needs no LLVM
  python3 -I - "$b/src/wamr-compiler/CMakeLists.txt" <<'PY'
import sys
p = sys.argv[1]
t = open(p, encoding="utf-8").read()
old = "if (LLVM_LINK_LLVM_DYLIB)"
if t.count(old) != 1:
    sys.exit("%s: another WAMR than 2.4.6" % p)
t = t.replace(old, "llvm_map_components_to_libnames(HOD_LLVM ${LLVM_TARGETS_TO_BUILD} passes orcjit lto analysis bitwriter irreader "
                   "debuginfodwarf perfjitevents)\n"
                   "set(LLVM_AVAILABLE_LIBS ${HOD_LLVM})\nif (FALSE)")
open(p, "w", encoding="utf-8").write(t)
PY
  local map="-ffile-prefix-map=$b/src=. -ffile-prefix-map=$b=."
  cmake -S "$b/src/wamr-compiler" -B "$b/out" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
    -DWAMR_BUILD_WITH_CUSTOM_LLVM=1 "-DLLVM_DIR=$LLVM_CMAKE" "-DCMAKE_C_FLAGS=$map" "-DCMAKE_CXX_FLAGS=$map" \
    "-DCMAKE_EXE_LINKER_FLAGS=-static-libstdc++ -static-libgcc -Wl,--gc-sections -Wl,-z,noexecstack -s"
  cmake --build "$b/out" --target wamrc -j "$JOBS"
  cp "$b/out/wamrc" "$BIN/wamr/wamrc"
  cp "$WAMR/LICENSE" "$BIN/wamr/WAMR-LICENSE.txt"
  rm -rf "$b"
  "$BIN/wamr/wamrc" --version
}

[ $# -gt 0 ] || set -- hodxex hodluac wamr
for what in "$@"; do
  case $what in hodxex|hodluac|wamr) ;; *) echo "no helper $what" >&2; exit 2;; esac
  echo "== $what"; "$what"
done
