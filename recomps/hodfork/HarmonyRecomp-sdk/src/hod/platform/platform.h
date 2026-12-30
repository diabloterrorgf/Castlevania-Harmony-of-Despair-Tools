// openhod: the operating system's calls the mod host's own files use, in one place (HoD Tools docs/research/
// PLATFORMS_PLAN.md §2 G1). Header-only, no runtime includes: the offline tests build the files that use it alone.
// Every function has a Windows and a POSIX side; a new Windows call in src/hod, src/online or src belongs here or
// behind a platform #if with a branch for the others (src/hod/tests/check_windows_calls.py refuses any other).
//
// Locks, atomics, clocks and threads come from the C++ library (std::shared_mutex is the same slim lock on Windows).
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <string_view>
#include <system_error>

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

#include "guarded.h"

namespace hod::platform {

// ---- the environment

// The variable as UTF-8; "" when it is unset or empty. (Windows: the wide environment. The narrow one is in the ANSI
// code page, which turns a path with letters it has no code for into "?")
inline std::string Env(const char* name) {
#if defined(_WIN32)
  std::wstring wname;
  for (const char* c = name; *c; ++c) wname.push_back(static_cast<wchar_t>(static_cast<unsigned char>(*c)));
  std::wstring wide(256, L'\0');
  for (;;) {
    const DWORD n = GetEnvironmentVariableW(wname.c_str(), wide.data(), static_cast<DWORD>(wide.size()));
    if (n == 0) return {};
    if (n < wide.size()) {
      wide.resize(n);
      break;
    }
    wide.assign(n, L'\0');  // (n: the size needed, with the terminator)
  }
  const int size = static_cast<int>(wide.size());
  const int bytes = WideCharToMultiByte(CP_UTF8, 0, wide.data(), size, nullptr, 0, nullptr, nullptr);
  if (bytes <= 0) return {};
  std::string out(static_cast<size_t>(bytes), '\0');
  WideCharToMultiByte(CP_UTF8, 0, wide.data(), size, out.data(), bytes, nullptr, nullptr);
  return out;
#else
  const char* value = std::getenv(name);
  return value ? std::string(value) : std::string();
#endif
}

// ---- files

// Whether the text is well-formed UTF-8 (no overlong form, no surrogate, nothing past U+10FFFF).
inline bool IsUtf8(std::string_view s) {
  for (size_t i = 0; i < s.size();) {
    const auto c = static_cast<unsigned char>(s[i++]);
    if (c < 0x80) continue;
    const int more = c >= 0xC2 && c <= 0xDF ? 1 : (c & 0xF0) == 0xE0 ? 2 : c >= 0xF0 && c <= 0xF4 ? 3 : 0;
    if (!more || s.size() - i < static_cast<size_t>(more)) return false;
    const auto next = static_cast<unsigned char>(s[i]);
    if ((c == 0xE0 && next < 0xA0) || (c == 0xED && next > 0x9F) || (c == 0xF0 && next < 0x90) || (c == 0xF4 && next > 0x8F))
      return false;
    for (int k = 0; k < more; ++k)
      if ((static_cast<unsigned char>(s[i++]) & 0xC0) != 0x80) return false;
  }
  return true;
}
// Empty for text that isn't UTF-8 (a file saved in the ANSI code page): on Windows the path's own conversion would throw.
inline std::filesystem::path Utf8Path(std::string_view s) {
#if defined(_WIN32)
  if (!IsUtf8(s)) return {};
#endif
  return std::filesystem::path(std::u8string(s.begin(), s.end()));
}
// The other way; "" for a name UTF-8 has no form for (Windows allows half a surrogate pair in one: the same throw).
inline std::string PathUtf8(const std::filesystem::path& p) {
#if defined(_WIN32)
  const std::wstring& w = p.native();
  for (size_t i = 0; i < w.size(); ++i) {
    if (w[i] < 0xD800 || w[i] > 0xDFFF) continue;
    if (w[i] > 0xDBFF || i + 1 == w.size() || w[i + 1] < 0xDC00 || w[i + 1] > 0xDFFF) return {};
    ++i;
  }
#endif
  const std::u8string s = p.u8string();
  return std::string(s.begin(), s.end());
}

// <HOD_FEATURE_DATA>/kinds/<name>, the Mod Loader's file for one kind of mod data; empty when the variable is unset
inline std::filesystem::path KindFile(const char* name) {
  const std::string data = Env("HOD_FEATURE_DATA");
  if (data.empty()) return {};
  return Utf8Path(data) / "kinds" / name;
}

enum class FileRead {
  kOk,
  kMissing,     // no such file
  kUnreadable,  // it can't be opened, or is larger than the limit
  kFailed,      // it was opened, but reading it failed or came up short
};
enum class Share {
  kReaders,  // (Windows) refused while another process has the file open for writing
  kAnyone,
};

// The whole file into *out, when it has at most max_bytes bytes. *out is empty unless the answer is kOk.
inline FileRead ReadWholeFile(const std::filesystem::path& path, uint64_t max_bytes, std::string* out,
                              Share share = Share::kReaders) {
  out->clear();
#if defined(_WIN32)
  if (path.empty() || GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) return FileRead::kMissing;
  const DWORD mode = share == Share::kAnyone ? FILE_SHARE_READ | FILE_SHARE_WRITE : FILE_SHARE_READ;
  HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, mode, nullptr, OPEN_EXISTING, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return FileRead::kUnreadable;
  LARGE_INTEGER size{};
  if (!GetFileSizeEx(h, &size) || static_cast<uint64_t>(size.QuadPart) > max_bytes) {
    CloseHandle(h);
    return FileRead::kUnreadable;
  }
  out->resize(static_cast<size_t>(size.QuadPart));
  DWORD got = 0;
  const bool ok = out->empty() || (::ReadFile(h, out->data(), static_cast<DWORD>(out->size()), &got, nullptr) &&
                                   got == out->size());
  CloseHandle(h);
#else
  (void)share;  // (POSIX has no share modes)
  struct stat st {};
  if (path.empty() || stat(path.c_str(), &st) != 0) return FileRead::kMissing;
  std::FILE* f = S_ISREG(st.st_mode) ? std::fopen(path.c_str(), "rb") : nullptr;
  if (!f) return FileRead::kUnreadable;
  if (static_cast<uint64_t>(st.st_size) > max_bytes) {
    std::fclose(f);
    return FileRead::kUnreadable;
  }
  out->resize(static_cast<size_t>(st.st_size));
  const bool ok = out->empty() || std::fread(out->data(), 1, out->size(), f) == out->size();
  std::fclose(f);
#endif
  if (!ok) out->clear();
  return ok ? FileRead::kOk : FileRead::kFailed;
}

// ---- this process

inline uint32_t ProcessId() {
#if defined(_WIN32)
  return GetCurrentProcessId();
#else
  return static_cast<uint32_t>(getpid());
#endif
}

// ---- memory that may not be there (guest addresses a mod or a stale handle names)

// All n bytes at p are mapped and may be read. Windows also wants them inside one region of one protection, as the
// HoD proxy's check does; elsewhere each 4 KB page is asked.
inline bool Readable(const void* p, size_t n) {
  if (!p) return false;
#if defined(_WIN32)
  MEMORY_BASIC_INFORMATION mbi;
  if (!VirtualQuery(p, &mbi, sizeof mbi) || mbi.State != MEM_COMMIT || (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)))
    return false;
  return static_cast<const uint8_t*>(p) + n <= static_cast<const uint8_t*>(mbi.BaseAddress) + mbi.RegionSize;
#else
  return detail::PagesReadable(p, n);
#endif
}

enum class PageWrite { kOk, kUnmapped, kReadOnly };
// Makes the 4 KB page at `page` writable and leaves it so (a data page of the guest's image mapped read-only).
// kUnmapped: nothing is mapped there; kReadOnly: the system refused.
inline PageWrite MakePageWritable(void* page) {
#if defined(_WIN32)
  MEMORY_BASIC_INFORMATION mbi{};
  if (!VirtualQuery(page, &mbi, sizeof mbi) || mbi.State != MEM_COMMIT) return PageWrite::kUnmapped;
  const DWORD writable = PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
  DWORD old = 0;
  if (!(mbi.Protect & writable) && !VirtualProtect(page, 0x1000, PAGE_READWRITE, &old)) return PageWrite::kReadOnly;
  return PageWrite::kOk;
#else
  if (!detail::ReadableByte(page)) return PageWrite::kUnmapped;
  const uintptr_t size = static_cast<uintptr_t>(sysconf(_SC_PAGESIZE));  // (16 KB on Apple and some Android)
  const uintptr_t at = reinterpret_cast<uintptr_t>(page) & ~(size - 1);
  return mprotect(reinterpret_cast<void*>(at), size, PROT_READ | PROT_WRITE) == 0 ? PageWrite::kOk
                                                                                : PageWrite::kReadOnly;
#endif
}

}  // namespace hod::platform
