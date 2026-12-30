// openhod: copies whose source or target may be memory that is not there (guest addresses a mod or a stale handle
// names). Part of platform.h; apart from it so that a header can use it without windows.h.
#pragma once

#include <cstddef>
#include <cstdint>

#if !defined(_WIN32)
#include <cerrno>
#include <unistd.h>
#if defined(__linux__)
#include <csignal>
#include <sys/syscall.h>
#else
#include <fcntl.h>
#endif
#endif

namespace hod::platform {

#if !defined(_WIN32)
namespace detail {
// One byte at p can be read, asked of the kernel (no fault, no signal handler).
inline bool ReadableByte(const void* p) {
#if defined(__linux__)
  // rt_sigprocmask copies the 8-byte set before it looks at `how`: an address it can't read answers EFAULT, a good
  // one EINVAL for the bad `how`, and nothing is changed (Abseil's AddressIsReadable asks the same way).
  const uintptr_t at = reinterpret_cast<uintptr_t>(p) & ~uintptr_t{7};
  if (!at) return false;
  const int saved = errno;
  const bool ok = syscall(SYS_rt_sigprocmask, ~0, at, nullptr, 8) == -1 && errno != EFAULT;
  errno = saved;
  return ok;
#else
  // write() answers EFAULT for a source it can't read; the byte is read back so that the pipe never fills
  struct Pipe {
    int fd[2] = {-1, -1};
    Pipe() {
      if (pipe(fd) == 0) {
        fcntl(fd[0], F_SETFD, FD_CLOEXEC);
        fcntl(fd[1], F_SETFD, FD_CLOEXEC);
      }
    }
    ~Pipe() {
      if (fd[0] >= 0) close(fd[0]);
      if (fd[1] >= 0) close(fd[1]);
    }
  };
  static thread_local Pipe pipe_;
  if (!p || pipe_.fd[1] < 0) return false;
  const int saved = errno;
  ssize_t n;
  do n = write(pipe_.fd[1], p, 1);
  while (n < 0 && errno == EINTR);
  if (n == 1) {
    char drop;
    while (read(pipe_.fd[0], &drop, 1) < 0 && errno == EINTR) {
    }
  }
  errno = saved;
  return n == 1;
#endif
}
// each 4 KB page of the n bytes at p
inline bool PagesReadable(const void* p, size_t n) {
  const uintptr_t first = reinterpret_cast<uintptr_t>(p), last = first + (n ? n - 1 : 0);
  if (last < first || !detail::ReadableByte(p)) return false;
  for (uintptr_t page = (first & ~uintptr_t{0xFFF}) + 0x1000; page > first && page <= last; page += 0x1000)
    if (!detail::ReadableByte(reinterpret_cast<const void*>(page))) return false;
  return true;
}
}  // namespace detail
#endif

namespace detail {
#if defined(_MSC_VER)
#define HOD_PLATFORM_NOINLINE __declspec(noinline)
#else
#define HOD_PLATFORM_NOINLINE __attribute__((noinline))
#endif
// (whole aligned words a word at a time: a field another thread writes is never seen torn. noinline: clang's SEH
//  without -fasync-exceptions catches a fault only across a call)
HOD_PLATFORM_NOINLINE inline void RawCopy(void* dst, const void* src, uint32_t n) {
  const uintptr_t both = reinterpret_cast<uintptr_t>(dst) | reinterpret_cast<uintptr_t>(src);
  if (((both | n) & 3) == 0) {
    for (uint32_t i = 0; i < n / 4; i++)
      static_cast<volatile uint32_t*>(dst)[i] = static_cast<const volatile uint32_t*>(src)[i];
    return;
  }
  if (n == 2 && (both & 1) == 0) {
    *static_cast<volatile uint16_t*>(dst) = *static_cast<const volatile uint16_t*>(src);
    return;
  }
  for (uint32_t i = 0; i < n; i++) static_cast<volatile uint8_t*>(dst)[i] = static_cast<const volatile uint8_t*>(src)[i];
}
}  // namespace detail

// Copies n bytes, either side of which may be memory that is not there: false then (a fault part-way leaves the bytes
// before it). Windows catches the fault. Elsewhere a fault can't be caught this way, so both sides are asked first;
// a page the SDK keeps read-only to see writes is readable, and its own fault handler lets the write through. (A
// page that is read-only for good is the one difference: Windows answers false, elsewhere the write would fault.)
HOD_PLATFORM_NOINLINE inline bool GuardedCopy(void* dst, const void* src, uint32_t n) {
#if defined(_WIN32)
  __try {
    detail::RawCopy(dst, src, n);
  } __except (1 /* EXCEPTION_EXECUTE_HANDLER */) {
    return false;
  }
  return true;
#else
  if (!detail::PagesReadable(src, n) || !detail::PagesReadable(dst, n)) return false;
  detail::RawCopy(dst, src, n);
  return true;
#endif
}

namespace detail {
template <class T>
HOD_PLATFORM_NOINLINE inline T RawLoad(const void* p) { return *static_cast<const volatile T*>(p); }
}  // namespace detail

// GuardedCopy for one number (1, 2 or 4 bytes as they lie in memory), for code that reads many of them.
template <class T>
inline bool GuardedLoad(T* out, const void* src) {
#if defined(_WIN32)
  __try {
    *out = detail::RawLoad<T>(src);
  } __except (1 /* EXCEPTION_EXECUTE_HANDLER */) {
    return false;
  }
  return true;
#else
  return GuardedCopy(out, src, sizeof(T));
#endif
}

#if defined(_WIN32)
namespace detail {
HOD_PLATFORM_NOINLINE inline void TouchByte(const volatile uint8_t* p) { (void)*p; }
}  // namespace detail
#endif

// The n bytes at guest address a can be read (host: where the host sees a), for code that runs for each enemy of a
// frame: the pages are touched, never a VirtualQuery (platform.h Readable), which walks the whole region: 0.5 to 3 ms
// on the game's 256 MB heap. Asks for no single region or protection. Never touched, always false: the first 64 KB (a
// null pointer plus an offset) and 0x7F000000-0x7FFFFFFF (the GPU and XMA register windows). On Windows a page that is
// not there costs a caught fault (no crash report: crash_log.cpp CaughtByACheck); Readable is cheaper where that is the
// usual case.
HOD_PLATFORM_NOINLINE inline bool GuestReadable(const void* host, uint32_t a, uint32_t n) {
  if (!n) n = 1;
  const uint64_t end = uint64_t{a} + n;
  if (!host || a < 0x10000u || end > 0x100000000ull || (end > 0x7F000000ull && a < 0x80000000u)) return false;
#if defined(_WIN32)
  const auto* const p = static_cast<const volatile uint8_t*>(host);
  __try {
    for (uint32_t o = 0; o < n; o += 0x1000) {
      detail::TouchByte(p + o);
      if (n - o <= 0x1000) break;  // (no wrap of o)
    }
    detail::TouchByte(p + n - 1);
  } __except (1 /* EXCEPTION_EXECUTE_HANDLER */) {
    return false;
  }
  return true;
#else
  return detail::PagesReadable(host, n);
#endif
}
#undef HOD_PLATFORM_NOINLINE

}  // namespace hod::platform
