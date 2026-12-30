// hodai_fs_frames (hodai_steps.h): the game program's openhod_fs_frames, looked up once. Off Windows as OpenHoD's
// src/hod/platform/programexport.h does it (on Android the program is a library with local symbols, so each library is
// asked by its own handle).
#include <atomic>

#if defined(_WIN32)
extern "C" __declspec(dllimport) void* __stdcall GetModuleHandleW(const wchar_t*);
extern "C" __declspec(dllimport) void* __stdcall GetProcAddress(void*, const char*);
#else
#include <dlfcn.h>
#if defined(__linux__)
#include <link.h>
#include <string>
#include <vector>
#endif
#endif

namespace {
constexpr char kName[] = "openhod_fs_frames";
using Fn = float (*)(float dt);

void* find() {
#if defined(_WIN32)
  return GetProcAddress(GetModuleHandleW(nullptr), kName);
#else
  if (void* found = dlsym(RTLD_DEFAULT, kName)) return found;
#if defined(__linux__)
  std::vector<std::string> libraries;   // (the names first: the list is walked under the loader's lock)
  dl_iterate_phdr(
      [](dl_phdr_info* info, size_t, void* to) {
        if (info->dlpi_name && *info->dlpi_name) static_cast<std::vector<std::string>*>(to)->push_back(info->dlpi_name);
        return 0;
      },
      &libraries);
  for (const std::string& library : libraries) {
    void* handle = dlopen(library.c_str(), RTLD_NOW | RTLD_NOLOAD);   // (never loads one)
    if (!handle) continue;
    void* found = dlsym(handle, kName);
    dlclose(handle);
    if (found) return found;
  }
#endif
  return nullptr;
#endif
}

float one(float) { return 1.0f; }   // a game without the function: the enemy's own step a call
std::atomic<Fn> g_fn{nullptr};      // (two threads that ask at once find the same)
}  // namespace

extern "C" float hodai_fs_frames(float dt) {
  Fn fn = g_fn.load(std::memory_order_relaxed);
  if (!fn) {
    fn = reinterpret_cast<Fn>(find());
    if (!fn) fn = one;
    g_fn.store(fn, std::memory_order_relaxed);
  }
  return fn(dt);
}
