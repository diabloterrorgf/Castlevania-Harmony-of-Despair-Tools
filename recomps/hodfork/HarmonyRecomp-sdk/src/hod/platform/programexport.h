// openhod: a function the game program exports, found from inside a module library (the ports in src/hod/chars that ask
// the mod host). nullptr when the program has no such export. A port calls it through chars/portexport.h, which logs that.
//
// Off Windows dlsym finds the program's exports when the program is an executable that exports them: macOS always does,
// Linux only with the linker flag CMakeLists.txt gives it (--export-dynamic-symbol=openhod_*, so an export's name starts
// with openhod_). On Android the program is a library Java loads, with local symbols: dlsym(RTLD_DEFAULT) doesn't find
// them, so each library the process has is asked by its own handle. No library name is needed. Checked on the emulator:
// tests/test_programexport.cpp.
#pragma once

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
namespace openhod {
inline void* ProgramExport(const char* name) {
  return reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(nullptr), name));
}
}  // namespace openhod
#else
#include <dlfcn.h>
#if defined(__linux__)  // (Android too)
#include <link.h>
#include <string>
#include <vector>
#endif
namespace openhod {
inline void* ProgramExport(const char* name) {
  if (void* found = dlsym(RTLD_DEFAULT, name)) return found;
#if defined(__linux__)
  // The names first, the handles after: the list is walked under the loader's lock.
  std::vector<std::string> libraries;
  dl_iterate_phdr(
      [](dl_phdr_info* info, size_t, void* to) {
        if (info->dlpi_name && *info->dlpi_name) static_cast<std::vector<std::string>*>(to)->push_back(info->dlpi_name);
        return 0;
      },
      &libraries);
  for (const std::string& library : libraries) {
    void* handle = dlopen(library.c_str(), RTLD_NOW | RTLD_NOLOAD);  // (never loads one)
    if (!handle) continue;                                          // (Android: a system library this code may not open)
    void* found = dlsym(handle, name);
    dlclose(handle);  // (only the count goes back: the process still holds the library)
    if (found) return found;
  }
#endif
  return nullptr;
}
}  // namespace openhod
#endif
