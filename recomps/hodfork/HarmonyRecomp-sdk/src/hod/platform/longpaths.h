// openhod: files whose full path has 260 characters or more (B-fork-long-paths-not-opened).
//
// Windows' file functions refuse such a path ("path not found") unless the process is marked for long paths. The
// manifest entry longPathAware marks it only on PCs where the system setting LongPathsEnabled is on, and most have it
// off. The mark itself is one bit of this process's own environment block (PEB.IsLongPathAwareProcess, Windows 10 1607
// and later), which ntdll's RtlAreLongPathsEnabled reads and every file function asks; EnableLongPaths sets it, as the Go
// runtime does at the start of every program. So one call covers the files our code, the SDK and the C++ library open.
// It does not cover loading a DLL that has an embedded manifest, as every module DLL has: Windows refuses those from 251
// characters on, mark or not. The SDK's DynamicLibrary gives such paths the prefix that lifts it (src/base/dynlib_win.cpp,
// its own test); LoadLibraryW with a long path of a module DLL needs that prefix too.
// No system setting is read or changed, and no other process is affected.
//
// Not covered: Windows starts no program whose own path is that long (HoD Tools says so: hodlib/gamepaths.py).
#pragma once

#include <cstddef>
#include <filesystem>
#include <string>

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

namespace hod::platform {

inline constexpr size_t kShortPathChars = 260;  // the first length that needs the mark

// Whether this process can open such paths now.
inline bool LongPathsOn() {
#if defined(_WIN32)
  using Asked = unsigned char(NTAPI*)();
  static const Asked asked = [] {
    const HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    return ntdll ? reinterpret_cast<Asked>(reinterpret_cast<void*>(GetProcAddress(ntdll, "RtlAreLongPathsEnabled"))) : nullptr;
  }();
  return asked && asked() != 0;
#else
  return true;  // (POSIX: no such limit)
#endif
}

// Marks this process. True when long paths work from here on; false on a Windows that has no such mark (nothing changed).
inline bool EnableLongPaths() {
#if defined(_WIN32)
  if (LongPathsOn()) return true;
  const HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
  if (!ntdll || !GetProcAddress(ntdll, "RtlAreLongPathsEnabled")) return false;  // (older than 1607)
  using CurrentPeb = unsigned char*(NTAPI*)();
  const auto peb = reinterpret_cast<CurrentPeb>(reinterpret_cast<void*>(GetProcAddress(ntdll, "RtlGetCurrentPeb")));
  if (!peb) return false;
  constexpr size_t kBitField = 3;
  constexpr unsigned char kLongPathAware = 0x80;
  unsigned char* const bits = peb() + kBitField;
  const unsigned char before = *bits;
  *bits = static_cast<unsigned char>(before | kLongPathAware);
  if (LongPathsOn()) return true;
  *bits = before;  // (the bit means something else there)
  return false;
#else
  return true;
#endif
}

// For the log line of a file that could not be opened: why, when its path is too long for this Windows; else "".
inline std::string LongPathNote(const std::filesystem::path& path) {
  const size_t n = path.native().size();
  if (n < kShortPathChars || LongPathsOn()) return {};
  return " (its full path has " + std::to_string(n) + " characters and this Windows opens at most " +
         std::to_string(kShortPathChars - 1) + ": move the game or HoD Tools to a shorter folder)";
}

}  // namespace hod::platform
