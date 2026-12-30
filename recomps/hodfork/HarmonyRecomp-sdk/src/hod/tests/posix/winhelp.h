// Windows calls that only the tests make, off Windows (temporary folders, environment, their last-chance fault report).
// Not the game's: src/hod/platform/wincompat.h has those. run_tests_linux.py includes this for a test that needs it.
#pragma once

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>

#include "../../platform/compat/windows.h"
#include "process.h"

namespace hod::testhelp {
inline std::string U8(const wchar_t* w) {
  std::wstring s(w ? w : L"");
  for (auto& c : s)
    if (c == L'\\') c = L'/';
  const auto u = std::filesystem::path(s).u8string();
  return std::string(u.begin(), u.end());
}
inline std::string Path(const char* p) {
  std::string s(p ? p : "");
  for (auto& c : s)
    if (c == '\\') c = '/';
  return s;
}
}  // namespace hod::testhelp

inline int SetEnvironmentVariableA(const char* n, const char* v) { return (v ? setenv(n, v, 1) : unsetenv(n)) == 0; }
inline int SetEnvironmentVariableW(const wchar_t* n, const wchar_t* v) {
  const std::u8string name = std::filesystem::path(n).u8string(), value = std::filesystem::path(v ? v : L"").u8string();
  return SetEnvironmentVariableA(reinterpret_cast<const char*>(name.c_str()), v ? reinterpret_cast<const char*>(value.c_str()) : nullptr);
}
inline int SetEnvironmentVariableW(const wchar_t* n, const char* path) {   // (a std::filesystem::path's c_str())
  return SetEnvironmentVariableA(hod::testhelp::U8(n).c_str(), path);
}
inline int _putenv_s(const char* n, const char* v) { return *v ? setenv(n, v, 1) : unsetenv(n); }
inline uint32_t GetTempPathA(uint32_t cap, char* out) {
  const std::string t = std::filesystem::temp_directory_path().string() + "/";
  if (t.size() < cap) std::snprintf(out, cap, "%s", t.c_str());
  return static_cast<uint32_t>(t.size());
}
inline uint32_t GetTempPathW(uint32_t cap, wchar_t* out) {
  const std::wstring t = std::filesystem::temp_directory_path().wstring() + L"/";
  if (t.size() < cap) t.copy(out, t.size()), out[t.size()] = 0;
  return static_cast<uint32_t>(t.size());
}
inline int CreateDirectoryA(const char* p, void*) {
  std::error_code ec;
  return std::filesystem::create_directory(hod::testhelp::Path(p), ec);
}
inline int RemoveDirectoryA(const char* p) {
  std::error_code ec;
  return std::filesystem::remove(hod::testhelp::Path(p), ec);
}
inline int RemoveDirectoryW(const wchar_t* p) { return RemoveDirectoryA(hod::testhelp::U8(p).c_str()); }
inline int DeleteFileA(const char* p) { return RemoveDirectoryA(p); }
inline int fopen_s(FILE** f, const char* p, const char* mode) {
  *f = std::fopen(hod::testhelp::Path(p).c_str(), mode);
  return *f ? 0 : 1;
}
inline int _wfopen_s(FILE** f, const wchar_t* p, const wchar_t* mode) {
  return fopen_s(f, hod::testhelp::U8(p).c_str(), hod::testhelp::U8(mode).c_str());
}

// A fault ends the test with the signal's name here; its own report is Windows' alone.
struct EXCEPTION_RECORD {
  uint32_t ExceptionCode, NumberParameters;
  void* ExceptionAddress;
  uintptr_t ExceptionInformation[15];
};
struct CONTEXT;
struct EXCEPTION_POINTERS {
  EXCEPTION_RECORD* ExceptionRecord;
  CONTEXT* ContextRecord;
};
#ifndef CALLBACK
#define CALLBACK
#endif
#ifndef WINAPI
#define WINAPI
#endif
#ifndef EXCEPTION_ACCESS_VIOLATION
#define EXCEPTION_ACCESS_VIOLATION 0xC0000005u
#endif
#define EXCEPTION_EXECUTE_HANDLER 1
#define EXCEPTION_CONTINUE_SEARCH 0
template <class F>
void* SetUnhandledExceptionFilter(F) {
  return nullptr;
}
template <class F>
void* AddVectoredExceptionHandler(unsigned long, F) {
  return nullptr;
}
