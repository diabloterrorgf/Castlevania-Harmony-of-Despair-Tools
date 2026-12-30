# What differs per platform in this build: HoD Tools' target ids (tools/hodlib/buildtarget.py PLATFORMS there), one
# place for system libraries, GameNetworkingSockets' files, its crypto library and WAMR's platform files.
# WAMR's lists are HoD Tools' tools/hodproxy/behaviour/wamr/vendor_wamr.py SOURCES_BY_TARGET and DEFINES_BY_TARGET.
# tools/recompfork/test_fork_targets.py (HoD Tools) configures CMakeLists.txt for every target and checks the result.
#
# HOD_TARGET is found from the system CMake builds for. Set it by hand only for that test.
include_guard(GLOBAL)

set(HOD_TARGETS windows-x64 linux-x64 linux-arm64 macos-arm64 android-arm64 ios-arm64)

# hod_detect_target(<out_var>): the target id of this configure run
function (hod_detect_target out_var)
  string(TOLOWER "${CMAKE_SYSTEM_PROCESSOR}" cpu)
  if (cpu MATCHES "^(x86_64|amd64|x64)$")
    set(cpu x64)
  elseif (cpu MATCHES "^(aarch64|arm64|armv8-a|arm64-v8a)$")
    set(cpu arm64)
  endif ()
  string(TOLOWER "${CMAKE_SYSTEM_NAME}" os)
  if (os STREQUAL "darwin")
    set(os macos)
  endif ()
  set(${out_var} "${os}-${cpu}" PARENT_SCOPE)
endfunction ()

# hod_load_target(<target>): sets in the caller
#   HOD_OS HOD_CPU          the two halves of the id
#   HOD_SYSTEM_LIBS         system libraries the game links, in link order
#   HOD_GNS_PLATFORM        the folder of ../gns-out that holds this target's GameNetworkingSockets
#   HOD_GNS_LIBS            its library files, relative to that folder (OpenSSL's included off Windows)
#   HOD_WAMR_BUILD          ON when WAMR's AOT runtime is built (OFF on iOS, where no generated code may run, and on
#                           macOS, which our POSIX platform layer doesn't cover; wasm3 runs the mods there)
#   HOD_WAMR_RELOC          WAMR's relocation source, relative to wamr/src/core
#   HOD_WAMR_CALL           its native call code (assembly), relative to wamr/src/core
#   HOD_WAMR_PLATFORM       our WAMR platform layer, relative to behaviour/wamr
#   HOD_WAMR_PLATFORM_DIR   the folder of WAMR's platform_internal.h, relative to wamr/src/core
#   HOD_WAMR_DEFS           the platform and CPU defines WAMR needs
macro (hod_load_target target)
  if (NOT "${target}" IN_LIST HOD_TARGETS)
    string(REPLACE ";" ", " _hod_known "${HOD_TARGETS}")
    message(FATAL_ERROR "OpenHoD has no build target \"${target}\" (known: ${_hod_known})")
  endif ()
  string(REGEX MATCH "^[a-z]+" HOD_OS "${target}")
  string(REGEX REPLACE "^[a-z]+-" "" HOD_CPU "${target}")

  set(HOD_WAMR_BUILD ON)
  if (HOD_CPU STREQUAL "x64")
    set(HOD_WAMR_RELOC iwasm/aot/arch/aot_reloc_x86_64.c)
    set(HOD_WAMR_CALL iwasm/common/arch/invokeNative_em64.s)
    set(_hod_wamr_cpu BUILD_TARGET_X86_64)
  else ()
    set(HOD_WAMR_RELOC iwasm/aot/arch/aot_reloc_aarch64.c)
    set(HOD_WAMR_CALL iwasm/common/arch/invokeNative_aarch64.s)
    set(_hod_wamr_cpu BUILD_TARGET_AARCH64 BUILD_TARGET="AARCH64")
  endif ()
  set(HOD_WAMR_PLATFORM hod_wamr_platform_posix.c)

  # GameNetworkingSockets: BCrypt on Windows, OpenSSL elsewhere (libsodium's AES needs an x86 CPU)
  set(HOD_GNS_LIBS lib/libGameNetworkingSockets_s.a lib/libprotobuf.a lib/libcrypto.a)

  if (HOD_OS STREQUAL "windows")
    set(HOD_GNS_PLATFORM win-amd64)
    set(HOD_GNS_LIBS lib/GameNetworkingSockets_s.lib lib/protobuf.lib)
    set(HOD_SYSTEM_LIBS ws2_32 iphlpapi bcrypt winmm crypt32)
    set(HOD_WAMR_CALL iwasm/common/arch/invokeNative_em64.asm)
    set(HOD_WAMR_PLATFORM hod_wamr_platform.c)
    set(HOD_WAMR_PLATFORM_DIR shared/platform/windows)
    set(HOD_WAMR_DEFS BH_PLATFORM_WINDOWS ${_hod_wamr_cpu} HAVE_STRUCT_TIMESPEC _WINSOCK_DEPRECATED_NO_WARNINGS
        _CRT_SECURE_NO_WARNINGS)
  elseif (HOD_OS STREQUAL "linux")
    set(HOD_GNS_PLATFORM linux-${HOD_CPU})
    set(HOD_SYSTEM_LIBS pthread dl m)
    set(HOD_WAMR_PLATFORM_DIR shared/platform/linux)
    set(HOD_WAMR_DEFS BH_PLATFORM_LINUX ${_hod_wamr_cpu})
  elseif (HOD_OS STREQUAL "android")
    set(HOD_GNS_PLATFORM android-${HOD_CPU})
    set(HOD_SYSTEM_LIBS log android dl m)   # (bionic's libc holds the threads)
    set(HOD_WAMR_PLATFORM_DIR shared/platform/android)
    set(HOD_WAMR_DEFS BH_PLATFORM_ANDROID ${_hod_wamr_cpu})
  else ()   # macos, ios (the system library holds threads, dl and m)
    set(HOD_GNS_PLATFORM ${HOD_OS}-${HOD_CPU})
    set(HOD_SYSTEM_LIBS "-framework CoreFoundation")
    set(HOD_WAMR_BUILD OFF)
  endif ()
endmacro ()
