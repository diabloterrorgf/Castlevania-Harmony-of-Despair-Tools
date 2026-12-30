// openhod: the part of the Windows API that the behaviour engine uses, for the systems that don't have it (HoD Tools
// docs/research/PLATFORMS_PLAN.md G1 step b). The engine's headers are shared with the HoD proxy, which is Windows
// only, so they keep their Windows calls; off Windows `#include <windows.h>` finds compat/windows.h, which makes the
// names below global. A Windows build compiles this file in src/hod/tests/test_wincompat.cpp only, which runs it
// beside the real functions (include it before the real windows.h: that one's macros would rename things here).
//
// What differs from Windows, on purpose:
//   - LONG is 32 bits (the C++ long is 64 there), wchar_t is whatever the system has: a path is wchar_t text with
//     either separator, and becomes UTF-8 with '/' at the system's door. File names may be case-sensitive.
//   - Share modes: only a file opened for writing with no sharing at all is held, by an flock. That is what a lock file
//     needs (bh_store.h's store.lock).
//   - No DLL is ever found (LoadLibraryW, GetModuleHandleW, GetProcAddress): the callers already handle that.
// Only what the engine calls is here. Add a function when the engine needs it, with a line in the test.
#pragma once

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cinttypes>
#include <chrono>
#include <cstdarg>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <cwctype>
#include <filesystem>
#include <string>
#include <system_error>
#include <thread>

#if defined(_WIN32)
#include <io.h>
#else
#include <fcntl.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <pthread.h>
#include <unistd.h>
#if defined(__linux__)
#include <sys/syscall.h>
#elif defined(__APPLE__)
#include <mach-o/dyld.h>
#endif
#include "guarded.h"
#endif

namespace hod::wincompat {

// ---- types

using BYTE = unsigned char;
using WORD = uint16_t;
using SHORT = int16_t;
using DWORD = uint32_t;
using UINT = unsigned int;
using BOOL = int;
using LONG = int32_t;
using ULONG = uint32_t;
using LONGLONG = int64_t;  // (and not long long: the engine mixes these names with the standard ones, one type there)
using ULONGLONG = uint64_t;
using LONG64 = int64_t;
using ULONG64 = uint64_t;
using SIZE_T = size_t;
using ULONG_PTR = uintptr_t;
using HRESULT = int32_t;
using PVOID = void*;
using LPVOID = void*;
using LPCVOID = const void*;
using LPDWORD = DWORD*;
using LPCSTR = const char*;
using LPCWSTR = const wchar_t*;
using LPWSTR = wchar_t*;
using PWSTR = wchar_t*;
using HANDLE = void*;
using HMODULE = struct HMODULE__*;
using HWND = struct HWND__*;
using FARPROC = intptr_t (*)();

union LARGE_INTEGER {
  struct {
    DWORD LowPart;
    LONG HighPart;
  } u;
  LONGLONG QuadPart;
};
struct FILETIME {
  DWORD dwLowDateTime;
  DWORD dwHighDateTime;
};
struct SYSTEMTIME {
  WORD wYear, wMonth, wDayOfWeek, wDay, wHour, wMinute, wSecond, wMilliseconds;
};
struct GUID {
  uint32_t Data1;
  uint16_t Data2, Data3;
  uint8_t Data4[8];
};

// ---- the last error, per thread (Windows' numbers; compat/windows.h has the ERROR_ names)

constexpr DWORD kErrSuccess = 0, kErrFileNotFound = 2, kErrPathNotFound = 3, kErrTooManyOpenFiles = 4,
                kErrAccessDenied = 5, kErrInvalidHandle = 6, kErrNotEnoughMemory = 8, kErrNoMoreFiles = 18,
                kErrGenFailure = 31, kErrSharingViolation = 32, kErrFileExists = 80, kErrInvalidParameter = 87,
                kErrDiskFull = 112, kErrInsufficientBuffer = 122, kErrInvalidName = 123, kErrModNotFound = 126,
                kErrProcNotFound = 127, kErrDirNotEmpty = 145, kErrAlreadyExists = 183, kErrEnvVarNotFound = 203,
                kErrNoUnicodeTranslation = 1113;

inline thread_local DWORD t_last_error = 0;
inline DWORD GetLastError() { return t_last_error; }
inline void SetLastError(DWORD e) { t_last_error = e; }

namespace detail {
inline DWORD FromErrno(int e) {
  switch (e) {
    case 0: return kErrSuccess;
    case ENOENT: return kErrFileNotFound;
    case ENOTDIR: return kErrPathNotFound;
    case EMFILE:
    case ENFILE: return kErrTooManyOpenFiles;
    case EACCES:
    case EPERM:
    case EBADF:  // (a write through a handle opened for reading)
    case EROFS:
    case EISDIR: return kErrAccessDenied;
    case ENOMEM: return kErrNotEnoughMemory;
    case EBUSY:
    case EAGAIN: return kErrSharingViolation;
    case EEXIST: return kErrAlreadyExists;
    case EINVAL: return kErrInvalidParameter;
    case ENOSPC: return kErrDiskFull;
    case ENAMETOOLONG: return kErrInvalidName;
    case ENOTEMPTY: return kErrDirNotEmpty;
    default: return kErrGenFailure;
  }
}
inline BOOL Fail(DWORD e) {
  SetLastError(e);
  return 0;
}
// (the error as an errno: on Windows, in the test, a filesystem error holds a Windows code)
inline BOOL FailFs(const std::error_code& ec) { return Fail(FromErrno(ec.default_error_condition().value())); }
}  // namespace detail

// ---- atomics (all sequentially consistent, as the full barriers of the Windows ones)

inline LONG InterlockedExchange(volatile LONG* p, LONG v) { return __atomic_exchange_n(p, v, __ATOMIC_SEQ_CST); }
inline LONG InterlockedIncrement(volatile LONG* p) { return __atomic_add_fetch(p, 1, __ATOMIC_SEQ_CST); }
inline LONG InterlockedOr(volatile LONG* p, LONG v) { return __atomic_fetch_or(p, v, __ATOMIC_SEQ_CST); }
// (the value that was there: `want` itself when the exchange happened)
inline LONG InterlockedCompareExchange(volatile LONG* p, LONG v, LONG want) {
  __atomic_compare_exchange_n(p, &want, v, false, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
  return want;
}
inline LONG64 InterlockedExchange64(volatile LONG64* p, LONG64 v) { return __atomic_exchange_n(p, v, __ATOMIC_SEQ_CST); }
inline LONG64 InterlockedCompareExchange64(volatile LONG64* p, LONG64 v, LONG64 want) {
  __atomic_compare_exchange_n(p, &want, v, false, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
  return want;
}
inline PVOID InterlockedCompareExchangePointer(PVOID volatile* p, PVOID v, PVOID want) {
  __atomic_compare_exchange_n(p, &want, v, false, __ATOMIC_SEQ_CST, __ATOMIC_SEQ_CST);
  return want;
}

// ---- slim reader/writer locks: constant-initialised, no owner, not recursive (as on Windows)

struct SRWLOCK {   // (plain data, as there: the engine assigns whole structs that hold one)
  uint32_t state;  // the readers' count, or kWriter; kWaiting: a writer waits, new readers stay out
};
namespace detail {
constexpr uint32_t kWriter = 0x80000000u, kWaiting = 0x40000000u;
inline std::atomic_ref<uint32_t> State(SRWLOCK* l) { return std::atomic_ref<uint32_t>(l->state); }
}  // namespace detail

inline void InitializeSRWLock(SRWLOCK* l) { detail::State(l).store(0); }
inline BOOL TryAcquireSRWLockExclusive(SRWLOCK* l) {
  uint32_t s = detail::State(l).load(std::memory_order_relaxed);
  while (!(s & ~detail::kWaiting))
    if (detail::State(l).compare_exchange_weak(s, s | detail::kWriter, std::memory_order_acquire, std::memory_order_relaxed))
      return 1;
  return 0;
}
inline BOOL TryAcquireSRWLockShared(SRWLOCK* l) {
  uint32_t s = detail::State(l).load(std::memory_order_relaxed);
  while (!(s & (detail::kWriter | detail::kWaiting)))
    if (detail::State(l).compare_exchange_weak(s, s + 1, std::memory_order_acquire, std::memory_order_relaxed)) return 1;
  return 0;
}
inline void AcquireSRWLockExclusive(SRWLOCK* l) {
  uint32_t s = detail::State(l).load(std::memory_order_relaxed);
  for (;;) {
    if (!(s & ~detail::kWaiting)) {
      // (the waiting mark goes: another writer that still waits sets it again when it wakes)
      if (detail::State(l).compare_exchange_weak(s, detail::kWriter, std::memory_order_acquire, std::memory_order_relaxed)) return;
      continue;
    }
    if (!(s & detail::kWaiting)) {
      if (!detail::State(l).compare_exchange_weak(s, s | detail::kWaiting, std::memory_order_relaxed)) continue;
      s |= detail::kWaiting;
    }
    detail::State(l).wait(s, std::memory_order_relaxed);
    s = detail::State(l).load(std::memory_order_relaxed);
  }
}
inline void AcquireSRWLockShared(SRWLOCK* l) {
  while (!TryAcquireSRWLockShared(l)) {
    const uint32_t s = detail::State(l).load(std::memory_order_relaxed);
    if (s & (detail::kWriter | detail::kWaiting)) detail::State(l).wait(s, std::memory_order_relaxed);
  }
}
inline void ReleaseSRWLockExclusive(SRWLOCK* l) {
  detail::State(l).fetch_and(~detail::kWriter, std::memory_order_release);
  detail::State(l).notify_all();
}
inline void ReleaseSRWLockShared(SRWLOCK* l) {
  if ((detail::State(l).fetch_sub(1, std::memory_order_release) & ~detail::kWaiting) == 1) detail::State(l).notify_all();
}

// ---- once

struct INIT_ONCE {
  std::atomic<uint32_t> state;  // 0 not yet, 1 running, 2 done
};
using PINIT_ONCE = INIT_ONCE*;
using PINIT_ONCE_FN = BOOL (*)(PINIT_ONCE, PVOID, PVOID*);
// Runs fn once over all threads; the others wait for it. fn's FALSE: not done, the next caller tries again.
inline BOOL InitOnceExecuteOnce(PINIT_ONCE o, PINIT_ONCE_FN fn, PVOID param, PVOID* context) {
  for (;;) {
    uint32_t s = 0;
    if (o->state.load(std::memory_order_acquire) == 2) return 1;
    if (o->state.compare_exchange_strong(s, 1, std::memory_order_acquire)) {
      const BOOL ok = fn(o, param, context);
      o->state.store(ok ? 2 : 0, std::memory_order_release);
      o->state.notify_all();
      return ok;
    }
    if (s == 1) o->state.wait(1, std::memory_order_acquire);
  }
}

// ---- clocks and threads

inline ULONGLONG GetTickCount64() {
  return static_cast<ULONGLONG>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                    std::chrono::steady_clock::now().time_since_epoch()).count());
}
// 10 MHz, as Windows: the engine multiplies ticks, and nanoseconds would overflow 64 bits 100 times sooner
inline BOOL QueryPerformanceFrequency(LARGE_INTEGER* f) {
  f->QuadPart = 10'000'000;
  return 1;
}
inline BOOL QueryPerformanceCounter(LARGE_INTEGER* t) {
  t->QuadPart = std::chrono::duration_cast<std::chrono::nanoseconds>(
                    std::chrono::steady_clock::now().time_since_epoch()).count() / 100;
  return 1;
}
inline void Sleep(DWORD ms) {
  if (ms) std::this_thread::sleep_for(std::chrono::milliseconds(ms));
  else std::this_thread::yield();
}
inline BOOL SwitchToThread() {
  std::this_thread::yield();
  return 1;
}
namespace detail {
inline void CpuPause() {
#if defined(__x86_64__) || defined(__i386__)
  __builtin_ia32_pause();
#elif defined(__aarch64__)
  __asm__ volatile("yield");
#endif
}
}  // namespace detail

inline DWORD GetCurrentThreadId() {
#if defined(__linux__)
  static thread_local const DWORD id = static_cast<DWORD>(syscall(SYS_gettid));
#elif defined(__APPLE__)
  static thread_local const DWORD id = [] {
    uint64_t t = 0;
    pthread_threadid_np(nullptr, &t);
    return static_cast<DWORD>(t);
  }();
#else
  static std::atomic<DWORD> next{1};
  static thread_local const DWORD id = next.fetch_add(1);
#endif
  return id;
}
#if !defined(_WIN32)
inline DWORD GetCurrentProcessId() { return static_cast<DWORD>(getpid()); }
inline HANDLE GetCurrentThread() { return reinterpret_cast<HANDLE>(intptr_t{-2}); }
// [*low, *high): this thread's stack, asked of the system once per thread (Linux reads the process's map for the first
// thread's). Both 0: not known, which the engine takes as no room.
inline void GetCurrentThreadStackLimits(ULONG_PTR* low, ULONG_PTR* high) {
  struct Limits {
    ULONG_PTR lo = 0, hi = 0;
  };
  static thread_local const Limits own = [] {
    Limits l;
#if defined(__APPLE__)
    l.hi = reinterpret_cast<ULONG_PTR>(pthread_get_stackaddr_np(pthread_self()));  // (the top: the stack grows down)
    l.lo = l.hi - pthread_get_stacksize_np(pthread_self());
#else
    pthread_attr_t a;
    if (pthread_getattr_np(pthread_self(), &a) == 0) {
      void* at = nullptr;
      size_t n = 0;
      if (pthread_attr_getstack(&a, &at, &n) == 0) l.lo = reinterpret_cast<ULONG_PTR>(at), l.hi = l.lo + n;
      pthread_attr_destroy(&a);
    }
#endif
    return l;
  }();
  *low = own.lo;
  *high = own.hi;
}
// This thread's own CPU time in nanoseconds (the caller measures how many there are in a millisecond: bh_clock.h)
inline BOOL QueryThreadCycleTime(HANDLE, ULONG64* out) {
  timespec t{};
  if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t) != 0) return 0;
  *out = static_cast<ULONG64>(t.tv_sec) * 1'000'000'000u + static_cast<ULONG64>(t.tv_nsec);
  return 1;
}
// A slot per thread, which no thread's end empties (as there). A pthread key is a small number, or has its top bit set.
constexpr DWORD kNoSlot = 0xFFFFFFFFu;
inline DWORD TlsAlloc() {
  pthread_key_t k;
  if (const int e = pthread_key_create(&k, nullptr)) {
    SetLastError(detail::FromErrno(e));
    return kNoSlot;
  }
  return static_cast<DWORD>(k);
}
inline void* TlsGetValue(DWORD slot) {
  SetLastError(kErrSuccess);  // (as there: null can be the value)
  return pthread_getspecific(static_cast<pthread_key_t>(slot));
}
inline BOOL TlsSetValue(DWORD slot, void* v) {
  const int e = pthread_setspecific(static_cast<pthread_key_t>(slot), v);
  return e ? detail::Fail(detail::FromErrno(e)) : 1;
}
inline BOOL TlsFree(DWORD slot) {
  const int e = pthread_key_delete(static_cast<pthread_key_t>(slot));
  return e ? detail::Fail(detail::FromErrno(e)) : 1;
}
#endif

namespace detail {
inline void FillTime(SYSTEMTIME* out, bool local) {
  const auto now = std::chrono::system_clock::now();
  const std::time_t t = std::chrono::system_clock::to_time_t(now);
  std::tm tm{};
#if defined(_WIN32)
  if (local) localtime_s(&tm, &t);
  else gmtime_s(&tm, &t);
#else
  if (local) localtime_r(&t, &tm);
  else gmtime_r(&t, &tm);
#endif
  const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()).count() % 1000;
  *out = {static_cast<WORD>(tm.tm_year + 1900), static_cast<WORD>(tm.tm_mon + 1), static_cast<WORD>(tm.tm_wday),
          static_cast<WORD>(tm.tm_mday), static_cast<WORD>(tm.tm_hour), static_cast<WORD>(tm.tm_min),
          static_cast<WORD>(tm.tm_sec), static_cast<WORD>(ms)};
}
}  // namespace detail
inline void GetSystemTime(SYSTEMTIME* t) { detail::FillTime(t, false); }
inline void GetLocalTime(SYSTEMTIME* t) { detail::FillTime(t, true); }

// ---- text

namespace detail {
inline void PutUtf8(std::string* out, uint32_t c) {
  const auto tail = [&](int shift) { out->push_back(static_cast<char>(0x80 | (c >> shift & 0x3F))); };
  if (c < 0x80) {
    out->push_back(static_cast<char>(c));
  } else if (c < 0x800) {
    out->push_back(static_cast<char>(0xC0 | c >> 6));
    tail(0);
  } else if (c < 0x10000) {
    out->push_back(static_cast<char>(0xE0 | c >> 12));
    tail(6), tail(0);
  } else {
    out->push_back(static_cast<char>(0xF0 | c >> 18));
    tail(12), tail(6), tail(0);
  }
}
// wchar_t text (UTF-16 or UTF-32) to UTF-8; a lone surrogate or no character at all: U+FFFD
inline std::string Utf8(const wchar_t* w, size_t n) {
  std::string out;
  for (size_t i = 0; i < n; i++) {
    uint32_t c = static_cast<uint32_t>(w[i]);
    if (c >= 0xD800 && c < 0xDC00 && i + 1 < n) {
      const uint32_t d = static_cast<uint32_t>(w[i + 1]);
      if (d >= 0xDC00 && d < 0xE000) c = 0x10000 + ((c - 0xD800) << 10) + (d - 0xDC00), i++;
    }
    PutUtf8(&out, c > 0x10FFFF || (c >= 0xD800 && c < 0xE000) ? 0xFFFD : c);
  }
  return out;
}
// UTF-8 to wchar_t text; *bad: a byte that is no UTF-8 (U+FFFD in its place)
inline std::wstring Wide(const char* s, size_t n, bool* bad) {
  std::wstring out;
  *bad = false;
  for (size_t i = 0; i < n;) {
    const auto b = static_cast<uint8_t>(s[i]);
    const int more = b < 0x80 ? 0 : b >= 0xC2 && b < 0xE0 ? 1 : b >= 0xE0 && b < 0xF0 ? 2 : b >= 0xF0 && b < 0xF5 ? 3 : -1;
    uint32_t c = more <= 0 ? b : b & (0x3Fu >> more);
    bool ok = more >= 0 && i + static_cast<size_t>(more) < n;
    for (int k = 1; ok && k <= more; k++) {
      const auto d = static_cast<uint8_t>(s[i + static_cast<size_t>(k)]);
      ok = (d & 0xC0) == 0x80;
      c = c << 6 | (d & 0x3Fu);
    }
    ok = ok && !(more == 2 && c < 0x800) && !(more == 3 && (c < 0x10000 || c > 0x10FFFF)) && !(c >= 0xD800 && c < 0xE000);
    if (!ok) *bad = true, c = 0xFFFD;
    i += ok ? static_cast<size_t>(more) + 1 : 1;
    if (sizeof(wchar_t) == 2 && c >= 0x10000) {
      out.push_back(static_cast<wchar_t>(0xD800 + ((c - 0x10000) >> 10)));
      out.push_back(static_cast<wchar_t>(0xDC00 + ((c - 0x10000) & 0x3FF)));
    } else {
      out.push_back(static_cast<wchar_t>(c));
    }
  }
  return out;
}
inline std::wstring Wide(const std::string& s) {
  bool bad;
  return Wide(s.data(), s.size(), &bad);
}
}  // namespace detail

constexpr DWORD kStrictText = 0x8;  // MB_ERR_INVALID_CHARS
// (UTF-8 only: the code page argument is not looked at)
inline int MultiByteToWideChar(UINT, DWORD flags, const char* s, int n, wchar_t* out, int cap) {
  if (!s || n == 0 || n < -1 || cap < 0) return detail::Fail(kErrInvalidParameter);
  bool bad = false;
  const std::wstring w = detail::Wide(s, n < 0 ? std::strlen(s) + 1 : static_cast<size_t>(n), &bad);
  if (bad && (flags & kStrictText)) return detail::Fail(kErrNoUnicodeTranslation);
  if (!cap) return static_cast<int>(w.size());
  if (!out || w.size() > static_cast<size_t>(cap)) return detail::Fail(kErrInsufficientBuffer);
  std::copy(w.begin(), w.end(), out);
  return static_cast<int>(w.size());
}
inline int WideCharToMultiByte(UINT, DWORD, const wchar_t* w, int n, char* out, int cap, const char*, BOOL*) {
  if (!w || n == 0 || n < -1 || cap < 0) return detail::Fail(kErrInvalidParameter);
  const std::string s = detail::Utf8(w, n < 0 ? std::wcslen(w) + 1 : static_cast<size_t>(n));
  if (!cap) return static_cast<int>(s.size());
  if (!out || s.size() > static_cast<size_t>(cap)) return detail::Fail(kErrInsufficientBuffer);
  std::copy(s.begin(), s.end(), out);
  return static_cast<int>(s.size());
}

constexpr int kCompareLess = 1, kCompareEqual = 2, kCompareGreater = 3;
inline int CompareStringOrdinal(const wchar_t* a, int an, const wchar_t* b, int bn, BOOL ignore_case) {
  const size_t na = an < 0 ? std::wcslen(a) : static_cast<size_t>(an), nb = bn < 0 ? std::wcslen(b) : static_cast<size_t>(bn);
  for (size_t i = 0; i < na && i < nb; i++) {
    const auto x = ignore_case ? std::towupper(static_cast<std::wint_t>(a[i])) : static_cast<std::wint_t>(a[i]);
    const auto y = ignore_case ? std::towupper(static_cast<std::wint_t>(b[i])) : static_cast<std::wint_t>(b[i]);
    if (x != y) return x < y ? kCompareLess : kCompareGreater;
  }
  return na == nb ? kCompareEqual : na < nb ? kCompareLess : kCompareGreater;
}

// The Microsoft C library's wide format: %s is wide text and %S narrow (the standard one has them the other way
// round), and a plain l is 32 bits, as LONG and DWORD are here. Known: d i u x X c s S %, the flags, width and
// precision (numbers or *), h l ll I64 z.
inline std::wstring FormatWide(const wchar_t* f, va_list args) {
  std::wstring out;
  va_list ap;
  va_copy(ap, args);
  for (; *f; f++) {
    if (*f != L'%') {
      out.push_back(*f);
      continue;
    }
    std::string spec = "%";
    for (f++; *f == L'-' || *f == L'+' || *f == L' ' || *f == L'#' || *f == L'0'; f++) spec.push_back(static_cast<char>(*f));
    int width = 0, precision = -1;
    if (*f == L'*') {
      width = va_arg(ap, int), f++;
      if (width < 0) width = -width, spec.push_back('-');
    } else {
      while (*f >= L'0' && *f <= L'9') width = width * 10 + static_cast<int>(*f++ - L'0');
    }
    if (*f == L'.') {
      precision = 0, f++;
      if (*f == L'*') precision = va_arg(ap, int), f++;
      else while (*f >= L'0' && *f <= L'9') precision = precision * 10 + static_cast<int>(*f++ - L'0');
    }
    const bool left = spec.find('-') != std::string::npos;
    size_t size = 4;
    bool h = false, l = false;
    if (f[0] == L'I' && f[1] == L'6' && f[2] == L'4') size = 8, f += 3;
    else if (f[0] == L'l' && f[1] == L'l') size = 8, f += 2;
    else if (*f == L'z') size = sizeof(size_t), f++;
    else if (*f == L'l') l = true, f++;
    else if (*f == L'h') h = true, f++;
    if (!*f) break;
    const auto until = [&](auto* s) {
      size_t n = 0;
      while ((precision < 0 || n < static_cast<size_t>(precision)) && s[n]) n++;
      return n;
    };
    std::wstring text;
    if (*f == L'%') {
      out.push_back(L'%');
      continue;
    }
    if (*f == L'd' || *f == L'i' || *f == L'u' || *f == L'x' || *f == L'X') {
      const bool is_signed = *f == L'd' || *f == L'i';
      long long v = size == 8 ? va_arg(ap, long long) : is_signed ? va_arg(ap, int) : static_cast<long long>(va_arg(ap, unsigned));
      if (h) v = is_signed ? static_cast<short>(v) : static_cast<unsigned short>(v);
      spec += "*.*ll";
      spec.push_back(static_cast<char>(*f));
      char num[256];
      const int n = std::snprintf(num, sizeof num, spec.c_str(), std::min(width, 200), std::min(precision, 200), v);
      for (int i = 0; i < n && i < static_cast<int>(sizeof num) - 1; i++) out.push_back(static_cast<wchar_t>(num[i]));
      continue;
    }
    if (*f == L'c') {
      text.push_back(static_cast<wchar_t>(va_arg(ap, int)));
    } else if ((*f == L's' && !h) || (*f == L'S' && l)) {
      const wchar_t* s = va_arg(ap, const wchar_t*);
      if (!s) s = L"(null)";
      text.assign(s, until(s));
    } else if (*f == L's' || *f == L'S') {
      const char* s = va_arg(ap, const char*);
      if (!s) s = "(null)";
      text = detail::Wide(std::string(s, until(s)));
    } else {
      out += L"%?";  // (a conversion that isn't here: seen at once)
      continue;
    }
    const size_t pad = text.size() < static_cast<size_t>(width) ? static_cast<size_t>(width) - text.size() : 0;
    if (!left) out.append(pad, L' ');
    out += text;
    if (left) out.append(pad, L' ');
  }
  va_end(ap);
  return out;
}

// ---- the C library's _s functions. A text too long for its buffer ends the process, as with the real ones; with
// _TRUNCATE (kTruncate) it is cut instead.

constexpr size_t kTruncate = static_cast<size_t>(-1);
namespace detail {
constexpr size_t kAll = static_cast<size_t>(-2);
template <class C>
inline int CopyS(C* out, size_t cap, size_t at, const C* s, size_t count) {
  size_t n = 0;
  while ((count == kTruncate || n < count) && s[n]) n++;
  const bool cut = at + n >= cap;
  if (at >= cap || (cut && count != kTruncate)) std::abort();
  if (cut) n = cap - at - 1;
  std::copy(s, s + n, out + at);
  out[at + n] = 0;
  return cut ? 80 /* STRUNCATE */ : 0;
}
}  // namespace detail
inline int strcpy_s(char* out, size_t cap, const char* s) { return detail::CopyS(out, cap, 0, s, detail::kAll); }
inline int wcscpy_s(wchar_t* out, size_t cap, const wchar_t* s) { return detail::CopyS(out, cap, 0, s, detail::kAll); }
inline int strncpy_s(char* out, size_t cap, const char* s, size_t n) { return detail::CopyS(out, cap, 0, s, n); }
inline int wcsncpy_s(wchar_t* out, size_t cap, const wchar_t* s, size_t n) { return detail::CopyS(out, cap, 0, s, n); }
inline int wcscat_s(wchar_t* out, size_t cap, const wchar_t* s) {
  size_t at = 0;
  while (at < cap && out[at]) at++;
  return detail::CopyS(out, cap, at, s, detail::kAll);
}
template <size_t N> inline int strcpy_s(char (&out)[N], const char* s) { return strcpy_s(out, N, s); }
template <size_t N> inline int wcscpy_s(wchar_t (&out)[N], const wchar_t* s) { return wcscpy_s(out, N, s); }
template <size_t N> inline int strncpy_s(char (&out)[N], const char* s, size_t n) { return strncpy_s(out, N, s, n); }
template <size_t N> inline int wcsncpy_s(wchar_t (&out)[N], const wchar_t* s, size_t n) { return wcsncpy_s(out, N, s, n); }
template <size_t N> inline int wcscat_s(wchar_t (&out)[N], const wchar_t* s) { return wcscat_s(out, N, s); }
// The characters written, or -1 when the text was cut. count: _TRUNCATE, the only one the engine uses.
inline int _snwprintf_s(wchar_t* out, size_t cap, size_t count, const wchar_t* f, ...) {
  va_list ap;
  va_start(ap, f);
  const std::wstring s = FormatWide(f, ap);
  va_end(ap);
  return detail::CopyS(out, cap, 0, s.c_str(), count) ? -1 : static_cast<int>(s.size());
}

namespace detail {
template <class C>
inline int CompareNoCase(const C* a, const C* b, size_t n) {  // (ASCII letters only, as the C locale)
  const auto low = [](C c) { return static_cast<std::make_unsigned_t<C>>(c >= 'A' && c <= 'Z' ? c + 32 : c); };
  for (; n; a++, b++, n--) {
    const auto x = low(*a), y = low(*b);
    if (x != y) return x < y ? -1 : 1;
    if (!x) return 0;
  }
  return 0;
}
}  // namespace detail
inline int _stricmp(const char* a, const char* b) { return detail::CompareNoCase(a, b, static_cast<size_t>(-1)); }
inline int _strnicmp(const char* a, const char* b, size_t n) { return detail::CompareNoCase(a, b, n); }
inline int _wcsicmp(const wchar_t* a, const wchar_t* b) { return detail::CompareNoCase(a, b, static_cast<size_t>(-1)); }
inline int _wcsnicmp(const wchar_t* a, const wchar_t* b, size_t n) { return detail::CompareNoCase(a, b, n); }

// ---- the environment

namespace detail {
template <class C, class S>
inline DWORD PutText(const S& s, C* out, DWORD cap) {  // (the length, or the size needed with the terminator)
  if (s.size() + 1 > cap) return static_cast<DWORD>(s.size() + 1);
  std::copy(s.begin(), s.end(), out);
  out[s.size()] = 0;
  return static_cast<DWORD>(s.size());
}
inline DWORD None(DWORD e) {
  SetLastError(e);
  return 0;
}
}  // namespace detail
inline DWORD GetEnvironmentVariableA(const char* name, char* out, DWORD cap) {
  const char* v = std::getenv(name);
  if (!v) return detail::None(kErrEnvVarNotFound);
  SetLastError(kErrSuccess);
  return detail::PutText(std::string(v), out, cap);
}
inline DWORD GetEnvironmentVariableW(const wchar_t* name, wchar_t* out, DWORD cap) {
  const char* v = std::getenv(detail::Utf8(name, std::wcslen(name)).c_str());
  if (!v) return detail::None(kErrEnvVarNotFound);
  SetLastError(kErrSuccess);
  return detail::PutText(detail::Wide(std::string(v)), out, cap);
}

// ---- files

constexpr DWORD kGenericRead = 0x80000000u, kGenericWrite = 0x40000000u;
constexpr DWORD kShareRead = 1, kShareWrite = 2, kShareDelete = 4;
constexpr DWORD kCreateNew = 1, kCreateAlways = 2, kOpenExisting = 3, kOpenAlways = 4;
constexpr DWORD kAttrReadOnly = 1, kAttrDirectory = 0x10, kAttrNormal = 0x80, kAttrReparse = 0x400;
constexpr DWORD kNoAttributes = 0xFFFFFFFFu;
constexpr DWORD kMoveReplace = 1, kMoveWriteThrough = 8;

namespace detail {
inline std::filesystem::path FsPath(const wchar_t* p) {
  std::string s = Utf8(p, std::wcslen(p));
  std::replace(s.begin(), s.end(), '\\', '/');
  return std::filesystem::path(std::u8string(s.begin(), s.end()));
}
inline std::wstring BackPath(const std::filesystem::path& p) {  // (the engine looks for L'\\')
  const std::u8string u = p.generic_u8string();
  std::wstring w = Wide(std::string(u.begin(), u.end()));
  std::replace(w.begin(), w.end(), L'/', L'\\');
  return w;
}
struct Object {  // what a HANDLE points at
  virtual ~Object() = default;
};
struct File : Object {
  std::FILE* f = nullptr;
  bool wrote = false;
  ~File() override {
    if (f) std::fclose(f);
  }
};
inline HANDLE NoHandle() { return reinterpret_cast<HANDLE>(intptr_t{-1}); }
inline HANDLE BadHandle(DWORD e) {
  SetLastError(e);
  return NoHandle();
}
template <class T>
inline T* As(HANDLE h) {
  return h && h != NoHandle() ? dynamic_cast<T*>(static_cast<Object*>(h)) : nullptr;
}
inline std::FILE* Open(const std::filesystem::path& p, const char* mode) {
#if defined(_WIN32)
  return ::_wfopen(p.c_str(), Wide(std::string(mode)).c_str());
#else
  std::FILE* f = std::fopen(p.c_str(), mode);
  // (Windows hands no file to a program started later; a copy of a locked file's number would keep its lock)
  if (f) fcntl(fileno(f), F_SETFD, FD_CLOEXEC);
  return f;
#endif
}
// the change time as Windows counts it: 100 ns steps since 1601
inline FILETIME TimeOf(std::filesystem::file_time_type t) {
#if defined(_WIN32)
  const auto v = static_cast<uint64_t>(t.time_since_epoch().count());
#else
  const auto s = std::filesystem::file_time_type::clock::to_sys(t).time_since_epoch();
  const auto v = static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(s).count() / 100 + 116444736000000000ll);
#endif
  return {static_cast<DWORD>(v), static_cast<DWORD>(v >> 32)};
}
struct Info {
  DWORD attributes = kNoAttributes;
  FILETIME time{};
  uint64_t size = 0;
};
inline bool Look(const std::filesystem::path& p, Info* out) {
  std::error_code ec;
  const auto own = std::filesystem::symlink_status(p, ec);
  if (own.type() == std::filesystem::file_type::none) {
    // (it could not be looked at, which is not "there is none": the mod store starts empty only for the second)
    SetLastError(ec ? FromErrno(ec.default_error_condition().value()) : kErrAccessDenied);
    return false;
  }
  if (!std::filesystem::exists(own)) {
    // (no such file in a folder that is there, or no folder: the engine tells them apart)
    const bool folder = p.parent_path().empty() || std::filesystem::is_directory(p.parent_path(), ec);
    SetLastError(folder ? kErrFileNotFound : kErrPathNotFound);
    return false;
  }
  const auto st = std::filesystem::status(p, ec);
  out->attributes = std::filesystem::is_directory(st) ? kAttrDirectory : 0;
  if (std::filesystem::is_symlink(own)) out->attributes |= kAttrReparse;
  else if ((own.permissions() & std::filesystem::perms::owner_write) == std::filesystem::perms::none)
    out->attributes |= kAttrReadOnly;
  if (!out->attributes) out->attributes = kAttrNormal;
  const auto t = std::filesystem::last_write_time(p, ec);
  if (!ec) out->time = TimeOf(t);
  if (std::filesystem::is_regular_file(st)) {
    const auto n = std::filesystem::file_size(p, ec);
    out->size = ec ? 0 : n;
  }
  return true;
}
// A new name in a folder that isn't there: "path not found", as Windows says it
inline BOOL FailNewName(const std::error_code& ec) {
  const auto e = ec.default_error_condition();
  return Fail(e == std::errc::no_such_file_or_directory ? kErrPathNotFound : FromErrno(e.value()));
}
inline BOOL Truncate(std::FILE* f) {
#if defined(_WIN32)
  return _chsize_s(_fileno(f), 0) == 0;
#else
  return ftruncate(fileno(f), 0) == 0;
#endif
}
}  // namespace detail

inline HANDLE CreateFileW(const wchar_t* path, DWORD access, DWORD share, void*, DWORD how, DWORD, HANDLE) {
  const std::filesystem::path p = detail::FsPath(path);
  detail::Info info;
  const bool there = detail::Look(p, &info);
  if (there && how == kCreateNew) return detail::BadHandle(kErrFileExists);
  if (there && (info.attributes & kAttrDirectory)) return detail::BadHandle(kErrAccessDenied);
  if (!there && how == kOpenExisting) return detail::NoHandle();  // (Look's error)
  const bool write = (access & kGenericWrite) != 0;
  errno = 0;
  std::FILE* f = nullptr;
  if (!write) {
    f = detail::Open(p, "rb");
  } else if (how == kCreateNew) {
    f = detail::Open(p, "w+bx");
  } else {
    // (never emptied by the opening itself: another process may hold it. "a+b" makes a missing file, but only appends)
    if (!there) {
      std::FILE* make = detail::Open(p, "a+b");
      if (!make) return detail::BadHandle(errno == ENOENT ? kErrPathNotFound : detail::FromErrno(errno));
      std::fclose(make);
    }
    f = detail::Open(p, "r+b");
  }
  if (!f) {
    if (errno == ENOENT) return detail::BadHandle(kErrPathNotFound);  // (a missing file was made or said above)
    return detail::BadHandle(how == kCreateNew && errno == EEXIST ? kErrFileExists : detail::FromErrno(errno));
  }
#if !defined(_WIN32)
  if (write && share == 0 && flock(fileno(f), LOCK_EX | LOCK_NB) != 0 && errno == EWOULDBLOCK) {
    std::fclose(f);
    return detail::BadHandle(kErrSharingViolation);
  }
#else
  (void)share;
#endif
  if (write && how == kCreateAlways && !detail::Truncate(f)) {
    const DWORD e = detail::FromErrno(errno);
    std::fclose(f);
    return detail::BadHandle(e);
  }
  auto* file = new detail::File;
  file->f = f;
  SetLastError(there && (how == kCreateAlways || how == kOpenAlways) ? kErrAlreadyExists : kErrSuccess);
  return static_cast<detail::Object*>(file);
}
inline BOOL CloseHandle(HANDLE h) {
  if (!h || h == detail::NoHandle()) return detail::Fail(kErrInvalidHandle);
  delete static_cast<detail::Object*>(h);
  return 1;
}
inline BOOL GetFileSizeEx(HANDLE h, LARGE_INTEGER* out) {
  auto* f = detail::As<detail::File>(h);
  if (!f) return detail::Fail(kErrInvalidHandle);
#if defined(_WIN32)
  out->QuadPart = _filelengthi64(_fileno(f->f));
#else
  struct stat st {};
  if (fstat(fileno(f->f), &st) != 0) return detail::Fail(detail::FromErrno(errno));
  out->QuadPart = static_cast<LONGLONG>(st.st_size);
#endif
  return 1;
}
inline BOOL ReadFile(HANDLE h, void* out, DWORD n, DWORD* got, void*) {
  if (got) *got = 0;
  auto* f = detail::As<detail::File>(h);
  if (!f) return detail::Fail(kErrInvalidHandle);
  if (f->wrote) std::fseek(f->f, 0, SEEK_CUR), f->wrote = false;  // (C wants a seek between writing and reading)
  errno = 0;
  const size_t r = std::fread(out, 1, n, f->f);
  const bool bad = r < n && std::ferror(f->f);
  const int e = errno;
  std::clearerr(f->f);  // (at the end: 0 bytes and true, and a later read asks again)
  if (bad) return detail::Fail(detail::FromErrno(e ? e : EIO));
  if (got) *got = static_cast<DWORD>(r);
  return 1;
}
inline BOOL WriteFile(HANDLE h, const void* p, DWORD n, DWORD* put, void*) {
  if (put) *put = 0;
  auto* f = detail::As<detail::File>(h);
  if (!f) return detail::Fail(kErrInvalidHandle);
  if (!f->wrote) std::fseek(f->f, 0, SEEK_CUR), f->wrote = true;
  errno = 0;
  const size_t r = std::fwrite(p, 1, n, f->f);
  // (flushed at once: Windows' WriteFile has no buffer in the process, and a full disk must show here)
  if (r != n || std::fflush(f->f) != 0) return detail::Fail(detail::FromErrno(errno ? errno : EIO));
  if (put) *put = static_cast<DWORD>(r);
  return 1;
}
inline BOOL FlushFileBuffers(HANDLE h) {
  auto* f = detail::As<detail::File>(h);
  if (!f) return detail::Fail(kErrInvalidHandle);
#if defined(_WIN32)
  const bool ok = std::fflush(f->f) == 0 && _commit(_fileno(f->f)) == 0;
#else
  const bool ok = std::fflush(f->f) == 0 && fsync(fileno(f->f)) == 0;
#endif
  return ok ? 1 : detail::Fail(detail::FromErrno(errno));
}

struct WIN32_FILE_ATTRIBUTE_DATA {
  DWORD dwFileAttributes;
  FILETIME ftCreationTime, ftLastAccessTime, ftLastWriteTime;  // (the first two: the last change as well)
  DWORD nFileSizeHigh, nFileSizeLow;
};
struct WIN32_FIND_DATAW {
  DWORD dwFileAttributes;
  FILETIME ftCreationTime, ftLastAccessTime, ftLastWriteTime;
  DWORD nFileSizeHigh, nFileSizeLow;
  wchar_t cFileName[260];
};
enum GET_FILEEX_INFO_LEVELS { GetFileExInfoStandard };

inline DWORD GetFileAttributesW(const wchar_t* path) {
  detail::Info i;
  return detail::Look(detail::FsPath(path), &i) ? i.attributes : kNoAttributes;
}
inline BOOL GetFileAttributesExW(const wchar_t* path, GET_FILEEX_INFO_LEVELS, void* out) {
  detail::Info i;
  if (!detail::Look(detail::FsPath(path), &i)) return 0;
  *static_cast<WIN32_FILE_ATTRIBUTE_DATA*>(out) = {i.attributes, i.time, i.time, i.time, static_cast<DWORD>(i.size >> 32),
                                                   static_cast<DWORD>(i.size)};
  return 1;
}
inline BOOL DeleteFileW(const wchar_t* path) {
  const std::filesystem::path p = detail::FsPath(path);
  detail::Info i;
  if (!detail::Look(p, &i)) return 0;
  if (i.attributes & kAttrDirectory) return detail::Fail(kErrAccessDenied);
  std::error_code ec;
  return std::filesystem::remove(p, ec) ? 1 : detail::FailFs(ec);
}
inline BOOL CreateDirectoryW(const wchar_t* path, void*) {
  const std::filesystem::path p = detail::FsPath(path);
  std::error_code ec;
  if (std::filesystem::exists(std::filesystem::symlink_status(p, ec))) return detail::Fail(kErrAlreadyExists);
  if (std::filesystem::create_directory(p, ec)) return 1;
  return ec ? detail::FailNewName(ec) : detail::Fail(kErrAlreadyExists);
}
namespace detail {
// After a rename the new name is only in the folder's entry, which the system writes back later: a power cut before
// that can bring the old file (an older mod store) back. Off Windows the folder itself is synced; best effort: some
// file systems (FAT, Android's shared storage) refuse fsync on a folder, and the rename has happened all the same.
inline void SyncFolderOf(const std::filesystem::path& p) {
#if !defined(_WIN32)
  std::filesystem::path d = p.parent_path();
  if (d.empty()) d = ".";
  const int fd = ::open(d.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
  if (fd < 0) return;
  ::fsync(fd);
  ::close(fd);
#else
  (void)p;  // (Windows: the system's own write-through)
#endif
}
}  // namespace detail
inline BOOL MoveFileExW(const wchar_t* from, const wchar_t* to, DWORD flags) {
  const std::filesystem::path a = detail::FsPath(from), b = detail::FsPath(to);
  detail::Info i, j;
  if (!detail::Look(a, &i)) return 0;
  if (detail::Look(b, &j)) {
    // (a rename replaces without asking off Windows)
    if (!(flags & kMoveReplace)) return detail::Fail(kErrAlreadyExists);
    if (j.attributes & kAttrDirectory) return detail::Fail(kErrAccessDenied);
  }
  std::error_code ec;
  std::filesystem::rename(a, b, ec);
  if (ec) return detail::FailNewName(ec);
  if (flags & kMoveWriteThrough) {  // (MOVEFILE_WRITE_THROUGH: the store's and the chapters' saves)
    detail::SyncFolderOf(b);
    if (a.parent_path() != b.parent_path()) detail::SyncFolderOf(a);
  }
  return 1;
}
// `with` takes the place of `path`, whose old content is kept as `backup` (an older backup goes). There is a file at
// `path` at every moment: the backup is first a second name for the old one.
inline BOOL ReplaceFileW(const wchar_t* path, const wchar_t* with, const wchar_t* backup, DWORD, void*, void*) {
  const std::filesystem::path p = detail::FsPath(path), w = detail::FsPath(with);
  detail::Info i;
  if (!detail::Look(p, &i) || !detail::Look(w, &i)) return 0;
  std::error_code ec;
  if (backup) {
    const std::filesystem::path b = detail::FsPath(backup);
    std::filesystem::remove(b, ec);
    if (!ec) std::filesystem::create_hard_link(p, b, ec);
    if (ec) {  // (Android's shared storage and FAT have no hard links)
      ec.clear();
      std::filesystem::copy_file(p, b, std::filesystem::copy_options::overwrite_existing, ec);
    }
    if (ec) return detail::FailFs(ec);
  }
  std::filesystem::rename(w, p, ec);
  if (ec) return detail::FailFs(ec);
  detail::SyncFolderOf(p);  // (the backup's entry too: every caller keeps it in the same folder)
  if (w.parent_path() != p.parent_path()) detail::SyncFolderOf(w);
  return 1;
}
inline DWORD GetFullPathNameW(const wchar_t* path, DWORD cap, wchar_t* out, wchar_t** file) {
  if (file) *file = nullptr;  // (no caller asks)
  if (!*path) return detail::None(kErrInvalidName);
  std::error_code ec;
  const std::filesystem::path p = std::filesystem::absolute(detail::FsPath(path), ec);
  if (ec) return detail::None(kErrInvalidName);
  return detail::PutText(detail::BackPath(p.lexically_normal()), out, cap);
}

namespace detail {
struct Find : Object {
  std::filesystem::directory_iterator at;
  std::wstring pattern;
};
// * and ?, without regard to case
inline bool Matches(const wchar_t* p, const wchar_t* s) {
  for (; *p; p++, s++) {
    if (*p == L'*') {
      while (*p == L'*') p++;
      if (!*p) return true;
      for (; *s; s++)
        if (Matches(p, s)) return true;
      return false;
    }
    if (!*s || (*p != L'?' && std::towlower(static_cast<std::wint_t>(*p)) != std::towlower(static_cast<std::wint_t>(*s))))
      return false;
  }
  return !*s;
}
inline BOOL Next(Find* f, WIN32_FIND_DATAW* out) {
  while (f->at != std::filesystem::directory_iterator()) {
    const std::filesystem::path p = f->at->path();
    std::error_code ec;
    f->at.increment(ec);
    if (ec) f->at = {};
    const std::wstring name = BackPath(p.filename());
    Info i;
    // (a name that doesn't fit the struct is left out: no file of ours has one)
    if (name.size() >= 260 || !Matches(f->pattern.c_str(), name.c_str()) || !Look(p, &i)) continue;
    *out = {i.attributes, i.time, i.time, i.time, static_cast<DWORD>(i.size >> 32), static_cast<DWORD>(i.size), {}};
    std::copy(name.begin(), name.end(), out->cFileName);
    return 1;
  }
  return Fail(kErrNoMoreFiles);
}
}  // namespace detail
// (no "." and ".." entries, and the order is the system's own: no caller needs either)
inline HANDLE FindFirstFileW(const wchar_t* pattern, WIN32_FIND_DATAW* out) {
  const std::filesystem::path p = detail::FsPath(pattern);
  std::error_code ec;
  std::filesystem::directory_iterator at(p.has_parent_path() ? p.parent_path() : std::filesystem::path("."), ec);
  if (ec) return detail::BadHandle(kErrPathNotFound);
  auto* f = new detail::Find;
  f->at = at;
  f->pattern = detail::BackPath(p.filename());
  if (!detail::Next(f, out)) {
    delete f;
    return detail::BadHandle(kErrFileNotFound);
  }
  return static_cast<detail::Object*>(f);
}
inline BOOL FindNextFileW(HANDLE h, WIN32_FIND_DATAW* out) {
  auto* f = detail::As<detail::Find>(h);
  return f ? detail::Next(f, out) : detail::Fail(kErrInvalidHandle);
}
inline BOOL FindClose(HANDLE h) { return CloseHandle(h); }

inline std::FILE* _wfopen(const wchar_t* path, const wchar_t* mode) {
  const std::filesystem::path p = detail::FsPath(path);
  std::error_code ec;
  if (std::filesystem::is_directory(p, ec)) return nullptr;  // (fopen opens a folder for reading off Windows)
  return detail::Open(p, detail::Utf8(mode, std::wcslen(mode)).c_str());
}

// ---- events and threads (bh_store.h's lock worker)

constexpr DWORD kWaitObject = 0, kWaitTimeout = 258, kWaitFailed = 0xFFFFFFFFu, kForever = 0xFFFFFFFFu;
namespace detail {
struct Event : Object {
  std::atomic<uint32_t> set{0};
  bool manual = false;
};
struct Thread : Object {};  // (the engine never waits for one: the handle is only closed)
}  // namespace detail
inline HANDLE CreateEventW(void*, BOOL manual, BOOL set, const wchar_t*) {
  auto* e = new detail::Event;
  e->manual = manual != 0;
  e->set.store(set ? 1 : 0);
  return static_cast<detail::Object*>(e);
}
inline BOOL SetEvent(HANDLE h) {
  auto* e = detail::As<detail::Event>(h);
  if (!e) return detail::Fail(kErrInvalidHandle);
  e->set.store(1, std::memory_order_release);
  e->set.notify_all();
  return 1;
}
inline DWORD WaitForSingleObject(HANDLE h, DWORD ms) {
  auto* e = detail::As<detail::Event>(h);
  if (!e) {
    SetLastError(kErrInvalidHandle);
    return kWaitFailed;
  }
  const ULONGLONG end = GetTickCount64() + ms;
  for (;;) {
    uint32_t on = 1;
    if (e->manual ? e->set.load(std::memory_order_acquire) == 1
                  : e->set.compare_exchange_strong(on, 0, std::memory_order_acquire))
      return kWaitObject;
    if (ms == kForever) {
      e->set.wait(0, std::memory_order_acquire);
    } else {  // (an atomic has no timed wait)
      if (GetTickCount64() >= end) return kWaitTimeout;
      Sleep(1);
    }
  }
}
using LPTHREAD_START_ROUTINE = DWORD (*)(void*);
inline HANDLE CreateThread(void*, size_t, LPTHREAD_START_ROUTINE fn, void* param, DWORD, DWORD*) {
  try {
    std::thread([fn, param] { fn(param); }).detach();
  } catch (const std::system_error&) {
    SetLastError(kErrNotEnoughMemory);
    return nullptr;
  }
  return static_cast<detail::Object*>(new detail::Thread);
}

inline long long _strtoi64(const char* s, char** end, int base) { return std::strtoll(s, end, base); }

#if !defined(_WIN32)
// ---- modules: none but the program itself, whose functions can't be looked up

inline HMODULE LoadLibraryW(const wchar_t*) {
  SetLastError(kErrModNotFound);
  return nullptr;
}
inline HMODULE GetModuleHandleW(const wchar_t*) {
  SetLastError(kErrModNotFound);
  return nullptr;
}
inline FARPROC GetProcAddress(HMODULE, const char*) {
  SetLastError(kErrProcNotFound);
  return nullptr;
}
inline BOOL FreeLibrary(HMODULE) { return 1; }
inline HANDLE LocalFree(HANDLE) { return nullptr; }
// (the engine looks in it for --user_data_root only, which OpenHoD's host gives it itself)
inline LPWSTR GetCommandLineW() {
  static wchar_t none[1] = {0};
  return none;
}
// The program's file, with L'\\' as the separator. nullptr is the only module there is.
inline DWORD GetModuleFileNameW(HMODULE m, wchar_t* out, DWORD cap) {
  if (m || !cap) return detail::None(kErrInvalidParameter);
  std::filesystem::path exe;
#if defined(__APPLE__)
  char buf[4096];
  uint32_t size = sizeof buf;
  if (_NSGetExecutablePath(buf, &size) == 0) exe = std::filesystem::path(buf).lexically_normal();
#else
  std::error_code ec;
  exe = std::filesystem::read_symlink("/proc/self/exe", ec);
#endif
  const std::wstring w = detail::BackPath(exe);
  if (w.empty()) return detail::None(kErrFileNotFound);
  if (w.size() < cap) return detail::PutText(w, out, cap);
  std::copy(w.begin(), w.begin() + (cap - 1), out);
  out[cap - 1] = 0;
  SetLastError(kErrInsufficientBuffer);
  return cap;
}

// ---- memory

constexpr DWORD kPageNoAccess = 1, kPageReadOnly = 2, kPageReadWrite = 4, kPageWriteCopy = 8, kPageExecute = 0x10,
                kPageExecuteRead = 0x20, kPageExecuteReadWrite = 0x40, kPageExecuteWriteCopy = 0x80, kPageGuard = 0x100;
constexpr DWORD kMemCommit = 0x1000, kMemReserve = 0x2000, kMemRelease = 0x8000, kMemFree = 0x10000;
struct MEMORY_BASIC_INFORMATION {
  void* BaseAddress;
  void* AllocationBase;  // (BaseAddress here)
  DWORD AllocationProtect;
  size_t RegionSize;
  DWORD State, Protect, Type;
};
namespace detail {
inline DWORD PageOf(bool r, bool w, bool x) {
  return x ? (w ? kPageExecuteReadWrite : r ? kPageExecuteRead : kPageExecute) : w ? kPageReadWrite : r ? kPageReadOnly : kPageNoAccess;
}
inline int ProtOf(DWORD page) {
  switch (page & 0xFF) {
    case kPageReadOnly: return PROT_READ;
    case kPageReadWrite:
    case kPageWriteCopy: return PROT_READ | PROT_WRITE;
    case kPageExecute:
    case kPageExecuteRead: return PROT_READ | PROT_EXEC;
    case kPageExecuteReadWrite:
    case kPageExecuteWriteCopy: return PROT_READ | PROT_WRITE | PROT_EXEC;
    default: return PROT_NONE;
  }
}
struct Pages {  // the whole pages (4, 16 or 64 KB) that hold [p, p + n)
  size_t page = static_cast<size_t>(sysconf(_SC_PAGESIZE));
  uintptr_t at, end;
  Pages(const void* p, size_t n)
      : at(reinterpret_cast<uintptr_t>(p) & ~(page - 1)), end((reinterpret_cast<uintptr_t>(p) + n + page - 1) & ~(page - 1)) {}
  bool Protect(int prot) const { return mprotect(reinterpret_cast<void*>(at), end - at, prot) == 0; }
};
}  // namespace detail
// The mapping that holds p. Slow (Linux: reads the process's map; elsewhere it knows one 4 KB page only, and calls it
// read-only when it can be read): for the rare words a set-up changes. Code that runs each frame asks guarded.h.
inline size_t VirtualQuery(const void* p, MEMORY_BASIC_INFORMATION* out, size_t size) {
  if (size < sizeof *out) return detail::None(kErrInvalidParameter);
  const auto at = reinterpret_cast<uintptr_t>(p);
#if defined(__linux__)
  std::FILE* f = std::fopen("/proc/self/maps", "re");
  if (!f) return detail::None(kErrAccessDenied);
  char line[512];
  uintptr_t gap = 0;  // (where the mapping before ended)
  bool start = true;  // (a line longer than the buffer comes in pieces)
  size_t answer = 0;
  while (!answer && std::fgets(line, sizeof line, f)) {
    const bool first = start;
    start = std::strchr(line, '\n') != nullptr;
    unsigned long long a = 0, b = 0;
    char prot[5] = {};
    if (!first || std::sscanf(line, "%llx-%llx %4s", &a, &b, prot) != 3) continue;
    if (at >= b) {
      gap = static_cast<uintptr_t>(b);
      continue;
    }
    if (at < a) {
      *out = {reinterpret_cast<void*>(gap), nullptr, 0, static_cast<uintptr_t>(a) - gap, kMemFree, kPageNoAccess, 0};
    } else {
      void* const base = reinterpret_cast<void*>(static_cast<uintptr_t>(a));
      const DWORD page = detail::PageOf(prot[0] == 'r', prot[1] == 'w', prot[2] == 'x');
      *out = {base, base, page, static_cast<size_t>(b - a), page == kPageNoAccess ? kMemReserve : kMemCommit, page, 0};
    }
    answer = sizeof *out;
  }
  std::fclose(f);
  return answer;
#else
  void* const page = reinterpret_cast<void*>(at & ~uintptr_t{0xFFF});
  const bool ok = platform::detail::ReadableByte(p);
  *out = {page, page, kPageReadOnly, 0x1000, ok ? kMemCommit : kMemFree, ok ? kPageReadOnly : kPageNoAccess, 0};
  return sizeof *out;
#endif
}
inline BOOL VirtualProtect(void* p, size_t n, DWORD to, DWORD* old) {
  MEMORY_BASIC_INFORMATION mi;
  if (!n || !old || !VirtualQuery(p, &mi, sizeof mi) || mi.State == kMemFree) return detail::Fail(kErrInvalidParameter);
  *old = mi.Protect;
  return detail::Pages(p, n).Protect(detail::ProtOf(to)) ? 1 : detail::Fail(detail::FromErrno(errno));
}
// p null: a new block, reserved (no memory behind it) or committed; else pages of a reserved block, committed.
// VirtualFree names no size, so a page of its own before each block holds it.
inline void* VirtualAlloc(void* p, size_t n, DWORD how, DWORD page) {
  if (p) {
    if ((how & kMemCommit) && detail::Pages(p, n).Protect(detail::ProtOf(page))) return p;
    SetLastError(kErrNotEnoughMemory);
    return nullptr;
  }
  const size_t head = static_cast<size_t>(sysconf(_SC_PAGESIZE));
  const size_t size = head + ((n + head - 1) & ~(head - 1));
  void* const m = mmap(nullptr, size, PROT_NONE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
  if (m == MAP_FAILED) {
    SetLastError(kErrNotEnoughMemory);
    return nullptr;
  }
  uint8_t* const block = static_cast<uint8_t*>(m) + head;
  if (mprotect(m, head, PROT_READ | PROT_WRITE) != 0 ||
      ((how & kMemCommit) && mprotect(block, size - head, detail::ProtOf(page)) != 0)) {
    munmap(m, size);
    SetLastError(kErrNotEnoughMemory);
    return nullptr;
  }
  *static_cast<size_t*>(m) = size;
  return block;
}
inline BOOL VirtualFree(void* p, size_t, DWORD) {  // (MEM_RELEASE of a whole block only)
  if (!p) return detail::Fail(kErrInvalidParameter);
  void* const m = static_cast<uint8_t*>(p) - sysconf(_SC_PAGESIZE);
  return munmap(m, *static_cast<size_t*>(m)) == 0 ? 1 : detail::Fail(detail::FromErrno(errno));
}
// the process's heap: malloc's (there is no other)
constexpr DWORD kHeapZero = 8;
inline HANDLE GetProcessHeap() { return detail::NoHandle(); }
inline void* HeapAlloc(HANDLE, DWORD flags, size_t n) { return flags & kHeapZero ? std::calloc(1, n ? n : 1) : std::malloc(n ? n : 1); }
inline void* HeapReAlloc(HANDLE, DWORD, void* p, size_t n) { return std::realloc(p, n ? n : 1); }  // (new bytes: not zeroed)
inline BOOL HeapFree(HANDLE, DWORD, void* p) {
  std::free(p);
  return 1;
}
inline HANDLE GetCurrentProcess() { return detail::NoHandle(); }
inline BOOL FlushInstructionCache(HANDLE, const void* p, size_t n) {
  auto* const at = static_cast<char*>(const_cast<void*>(p));
  __builtin___clear_cache(at, at + n);
  return 1;
}

// ---- the compiler's own

inline uint16_t _byteswap_ushort(uint16_t v) { return __builtin_bswap16(v); }
inline uint32_t _byteswap_ulong(uint32_t v) { return __builtin_bswap32(v); }
inline uint64_t _byteswap_uint64(uint64_t v) { return __builtin_bswap64(v); }
#endif
// the lowest bit set; 0 when there is none (*at is then left alone)
template <class T>  // (DWORD, or the unsigned long it is on Windows)
inline unsigned char _BitScanForward64(T* at, uint64_t v) {
  if (!v) return 0;
  *at = static_cast<T>(__builtin_ctzll(v));
  return 1;
}

}  // namespace hod::wincompat
