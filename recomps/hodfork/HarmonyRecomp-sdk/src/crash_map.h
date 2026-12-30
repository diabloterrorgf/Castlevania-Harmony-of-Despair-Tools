// harmonyrecomp - names crash frames from a linker map (T-recomp-fork-crash-names).
//
// The game is linked with /MAP:OpenHoD.map (CMakeLists.txt), installed beside the exe. A crash report
// streams that file once and names every frame: the nearest symbol at or below the frame's address. Recompiled
// guest functions are named sub_XXXXXXXX (or __imp__sub_XXXXXXXX for the recompiled body when a port replaces
// it), so the name also gives the guest function's address.
//
// Pure code (no Windows calls, no heap): it runs inside the crash handler and in src/tests/test_crash_map.cpp.

#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>

namespace harmony::crashmap {

/** The default preferred load address of an x64 exe, used when the map does not give one. */
inline constexpr uint64_t kDefaultPreferredBase = 0x140000000ull;

/** One frame's name, filled by Resolve. */
struct FrameName {
  bool found = false;
  uint64_t symbol_rva = 0;  ///< the symbol's offset from the module base
  char name[256] = {};      ///< the symbol (mangled as the map has it), cut to fit
  char object[96] = {};     ///< the object file the symbol came from ("bh_host.cpp.obj"), cut to fit
};

/**
 * Reads " Timestamp is 6b1f46a1 (Mon Dec 14 10:30:09 2026)": the linker's stamp, the same value as the image's
 * PE TimeDateStamp. True and *stamp when the line is that one (T-recomp-fork-crash-context: a map that does not
 * match the exe names frames wrongly).
 */
bool ParseTimestamp(const char* line, uint32_t* stamp);

/** Reads " Preferred load address is 0000000140000000"; true and *base when the line is that one. */
bool ParsePreferredBase(const char* line, uint64_t* base);

/**
 * Reads one symbol line of an MSVC/lld map:
 *   " 0001:0019f760       sub_823313E0               00000001401a0760     bh_host.cpp.obj"
 * Gives the name, the Rva+Base column and the object (the last word; empty when the line has none).
 * False for any other line.
 */
bool ParseSymbolLine(const char* line, const char** name, size_t* name_len, uint64_t* rva_base,
                     const char** object, size_t* object_len);

/**
 * Streams a map file once and names each offset (an address minus the module's load address) with the nearest
 * symbol at or below it. Symbols below the preferred base (absolute ones) are skipped. Offsets past the module are
 * the caller's to leave out. Returns the number of offsets named; 0 when the file has no symbol lines.
 */
size_t Resolve(std::FILE* map, const uint64_t* offsets, size_t count, FrameName* out);

/**
 * The guest function a symbol names: "sub_XXXXXXXX" or "__imp__sub_XXXXXXXX" (8 hex digits, nothing after).
 * True and *guest_address when it is one.
 */
bool GuestFunctionOf(const char* name, uint32_t* guest_address);

/** True when the object file is one of the recompiler's outputs (harmonyrecomp_recomp.N.cpp.obj). */
bool IsRecompiledObject(const char* object);

}  // namespace harmony::crashmap
