#!/bin/bash
# A small Clang and linker that run on Android (arm64), for OpenHoD's app: it compiles the game's code on the player's device
# (docs/research/ANDROID_BUILD_ON_PHONE_PLAN.md, step B2). Runs in Linux (WSL). One program: "clang ..." and "ld.lld ..." by its first word.
#   build_phone_clang.sh SOURCE NDK_LLVM WORK [JOBS]
# SOURCE: LLVM 22's source (apt-get source llvm-toolchain-22). NDK_LLVM: the NDK's toolchains/llvm/prebuilt/<pc> folder, any PC's: only
# its sysroot and Android's runtime libraries are used. WORK: a folder for the build. Needs clang 22, lld 22, cmake, ninja.
# Out: WORK/out/libtool_llvm.so (a program; an app may start only what is called lib*.so) and WORK/out/clang (its own headers).
set -e
SOURCE=$1 NDK=$2 WORK=$3 JOBS=${4:-4} API=29
[ -f "$SOURCE/llvm/CMakeLists.txt" ] && [ -d "$NDK/sysroot" ] && [ -n "$WORK" ] || { sed -n 2,9p "$0"; exit 2; }
rm -rf "$WORK/phone/CMakeCache.txt" "$WORK/phone/CMakeFiles"
mkdir -p "$WORK/res/lib" "$WORK/out"
[ -d "$WORK/sysroot" ] || cp -r "$NDK/sysroot" "$WORK/sysroot"          # (across WSL's border every header is slow)
[ -d "$WORK/res/lib/linux" ] || cp -r "$NDK"/lib/clang/*/lib/linux "$WORK/res/lib/linux"
[ -d "$WORK/res/include" ] || cp -r "$(clang -print-resource-dir)/include" "$WORK/res/include"
OFF="-DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_INCLUDE_DOCS=OFF -DCLANG_INCLUDE_TESTS=OFF
  -DCLANG_ENABLE_STATIC_ANALYZER=OFF -DCLANG_ENABLE_OBJC_REWRITER=OFF -DLLVM_ENABLE_ZLIB=OFF -DLLVM_ENABLE_ZSTD=OFF
  -DLLVM_ENABLE_LIBXML2=OFF -DLLVM_ENABLE_LIBEDIT=OFF -DLLVM_ENABLE_BINDINGS=OFF -DLLVM_ENABLE_PLUGINS=OFF"
COMMON="-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DLLVM_USE_LINKER=lld
  -DLLVM_ENABLE_PROJECTS=clang;lld -DLLVM_TARGETS_TO_BUILD=AArch64 $OFF"
# 1. the generators, for this PC
cmake -S "$SOURCE/llvm" -B "$WORK/host" $COMMON > "$WORK/host.log"
ninja -C "$WORK/host" -j "$JOBS" llvm-min-tblgen llvm-tblgen clang-tblgen
# 2. the program, for Android
NOT=$(cd "$SOURCE/llvm/tools" && grep -l GENERATE_DRIVER */CMakeLists.txt | cut -d/ -f1 | tr 'a-z-' 'A-Z_' | sed 's/.*/-DLLVM_TOOL_&_BUILD=OFF/')   # (ar, objdump and so on)
FLAGS="--target=aarch64-linux-android$API --sysroot=$WORK/sysroot -resource-dir=$WORK/res -ffunction-sections -fdata-sections -ffile-prefix-map=$SOURCE=llvm -ffile-prefix-map=$WORK=work"
cmake -S "$SOURCE/llvm" -B "$WORK/phone" $COMMON -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 \
  "-DCMAKE_C_FLAGS=$FLAGS" "-DCMAKE_CXX_FLAGS=$FLAGS" \
  "-DCMAKE_EXE_LINKER_FLAGS=--rtlib=compiler-rt --unwindlib=libunwind -L$WORK/res/lib/linux/aarch64 -static-libstdc++ -Wl,--gc-sections -Wl,--icf=safe -Wl,-z,max-page-size=16384" \
  -DLLVM_NATIVE_TOOL_DIR="$WORK/host/bin" -DLLVM_TABLEGEN="$WORK/host/bin/llvm-tblgen" -DCLANG_TABLEGEN="$WORK/host/bin/clang-tblgen" \
  -DLLVM_HOST_TRIPLE=aarch64-unknown-linux-android$API -DLLVM_DEFAULT_TARGET_TRIPLE=aarch64-unknown-linux-android$API \
  -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY -DCMAKE_FIND_ROOT_PATH="$WORK/sysroot" \
  $NOT -DLLVM_TOOL_LLVM_DRIVER_BUILD=ON -DLLVM_BUILD_TOOLS=OFF -DCLANG_BUILD_TOOLS=ON -DLLVM_ENABLE_PIC=ON > "$WORK/phone.log"
ninja -C "$WORK/phone" -j "$JOBS" clang lld llvm-driver
llvm-strip-22 -o "$WORK/out/libtool_llvm.so" "$WORK/phone/bin/llvm" 2>/dev/null || llvm-strip -o "$WORK/out/libtool_llvm.so" "$WORK/phone/bin/llvm"
rm -rf "$WORK/out/clang"; mkdir -p "$WORK/out/clang"
cp -r "$WORK/phone/lib/clang/"*/include "$WORK/out/clang/include"
ls -la "$WORK/out"; du -sh "$WORK/out/clang"
