// openhod: the compatibility windows.h's code (src/hod/platform/wincompat.h), each call beside the real one on Windows.
// Elsewhere the compatibility side runs alone, against the answers written here. No game files.
// (wincompat.h first: the real windows.h makes macros of some names it declares)
#define _CRT_SECURE_NO_WARNINGS
#include "../platform/wincompat.h"

namespace compat {  // (those names, taken while they are still names)
namespace w = hod::wincompat;
constexpr auto Exchange = &w::InterlockedExchange;
constexpr auto Increment = &w::InterlockedIncrement;
constexpr auto Or = &w::InterlockedOr;
constexpr auto CompareExchange = &w::InterlockedCompareExchange;
constexpr auto Exchange64 = &w::InterlockedExchange64;
constexpr auto CompareExchange64 = &w::InterlockedCompareExchange64;
constexpr auto CompareExchangePointer = &w::InterlockedCompareExchangePointer;
inline unsigned char ScanForward(uint32_t* at, uint64_t v) { return w::_BitScanForward64(at, v); }
}  // namespace compat

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#include <string>
#include <thread>
#include <vector>

namespace fs = std::filesystem;
namespace w = hod::wincompat;

static int g_checks, g_failed;
#define CHECK(x) \
  do { \
    ++g_checks; \
    if (!(x)) ++g_failed, std::printf("FAILED %s:%d: %s\n", __FILE__, __LINE__, #x); \
  } while (0)

static std::string Narrow(const std::wstring& s) { return w::detail::Utf8(s.data(), s.size()); }

static void CheckSame(const char* what, const std::vector<std::string>& got, const std::vector<std::string>& want) {
  for (size_t i = 0; i < std::max(got.size(), want.size()); i++) {
    const std::string a = i < got.size() ? got[i] : "(nothing)", b = i < want.size() ? want[i] : "(nothing)";
    ++g_checks;
    if (a != b) ++g_failed, std::printf("FAILED %s %zu: \"%s\", not \"%s\"\n", what, i, a.c_str(), b.c_str());
  }
}

// ---- atomics

static void TestAtomics() {
  w::LONG a = 5;
  CHECK(compat::Exchange(&a, -7) == 5 && a == -7);
  CHECK(compat::Increment(&a) == -6 && a == -6);
  a = 0x7FFFFFFF;
  CHECK(compat::Increment(&a) == INT32_MIN);  // (wraps)
  a = 0x10;
  CHECK(compat::Or(&a, 3) == 0x10 && a == 0x13);
  CHECK(compat::CompareExchange(&a, 9, 1) == 0x13 && a == 0x13);
  CHECK(compat::CompareExchange(&a, 9, 0x13) == 0x13 && a == 9);
  w::LONG64 b = 1ll << 40;
  CHECK(compat::Exchange64(&b, -2) == 1ll << 40 && b == -2);
  CHECK(compat::CompareExchange64(&b, 3, 4) == -2 && b == -2);
  CHECK(compat::CompareExchange64(&b, 3, -2) == -2 && b == 3);
  void* p = &a;
  CHECK(compat::CompareExchangePointer(&p, &b, nullptr) == &a && p == &a);
  CHECK(compat::CompareExchangePointer(&p, &b, &a) == &a && p == &b);
#if defined(_WIN32)
  // the real ones, on the same values
  ::LONG r = 5;
  CHECK(InterlockedExchange(&r, -7) == 5 && InterlockedIncrement(&r) == -6 && InterlockedOr(&r, 3) == -6 && r == (-6 | 3));
  a = -6;
  CHECK(compat::Or(&a, 3) == -6 && a == r);
  r = 0x13;
  CHECK(InterlockedCompareExchange(&r, 9, 1) == 0x13 && InterlockedCompareExchange(&r, 9, 0x13) == 0x13 && r == 9);
#endif
  // many threads: every step counts, with both kinds of loop
  w::LONG n = 0, m = 0;
  std::vector<std::thread> t;
  for (int i = 0; i < 4; i++)
    t.emplace_back([&] {
      for (int k = 0; k < 20000; k++) {
        compat::Increment(&n);
        for (w::LONG s = compat::CompareExchange(&m, 0, 0);;) {
          const w::LONG was = compat::CompareExchange(&m, s + 1, s);
          if (was == s) break;
          s = was;
        }
      }
    });
  for (auto& x : t) x.join();
  CHECK(n == 80000 && m == 80000);
  for (const uint64_t v : {uint64_t{0}, uint64_t{1}, uint64_t{0x8000000000000000}, uint64_t{0x500}, ~uint64_t{0}}) {
    uint32_t at = 77;
    const bool any = compat::ScanForward(&at, v) != 0;
    CHECK(any == (v != 0) && (any ? (v >> at & 1) && (at == 0 || !(v << (64 - at))) : at == 77));
#if defined(_WIN32)
    unsigned long real = 77;
    CHECK((_BitScanForward64(&real, v) != 0) == any && (!any || real == at));
#endif
  }
}

// ---- locks, once, events. A type for each side, so that one test runs both.

struct CompatLock {
  using Lock = w::SRWLOCK;
  static void In(Lock* l) { w::AcquireSRWLockExclusive(l); }
  static void Out(Lock* l) { w::ReleaseSRWLockExclusive(l); }
  static void InShared(Lock* l) { w::AcquireSRWLockShared(l); }
  static void OutShared(Lock* l) { w::ReleaseSRWLockShared(l); }
  static bool Try(Lock* l) { return w::TryAcquireSRWLockExclusive(l) != 0; }
  static bool TryShared(Lock* l) { return w::TryAcquireSRWLockShared(l) != 0; }
  static void Init(Lock* l) { w::InitializeSRWLock(l); }
};
#if defined(_WIN32)
struct RealLock {
  using Lock = ::SRWLOCK;
  static void In(Lock* l) { ::AcquireSRWLockExclusive(l); }
  static void Out(Lock* l) { ::ReleaseSRWLockExclusive(l); }
  static void InShared(Lock* l) { ::AcquireSRWLockShared(l); }
  static void OutShared(Lock* l) { ::ReleaseSRWLockShared(l); }
  static bool Try(Lock* l) { return ::TryAcquireSRWLockExclusive(l) != 0; }
  static bool TryShared(Lock* l) { return ::TryAcquireSRWLockShared(l) != 0; }
  static void Init(Lock* l) { ::InitializeSRWLock(l); }
};
#endif

template <class L>
static void TestLock() {
  static typename L::Lock l = {0};  // (SRWLOCK_INIT)
  // what may be held together
  CHECK(L::Try(&l));
  CHECK(!L::Try(&l) && !L::TryShared(&l));
  L::Out(&l);
  CHECK(L::TryShared(&l) && L::TryShared(&l));
  CHECK(!L::Try(&l));
  L::OutShared(&l);
  CHECK(!L::Try(&l));
  L::OutShared(&l);
  CHECK(L::Try(&l));
  L::Out(&l);
  // a writer keeps everyone out, a reader only writers
  int64_t a = 0, b = 0;
  std::atomic<int> bad{0}, readers{0};
  std::vector<std::thread> t;
  for (int i = 0; i < 3; i++)
    t.emplace_back([&] {
      for (int k = 0; k < 5000; k++) {
        L::In(&l);
        a++;
        if (readers.load()) bad++;
        b++;
        L::Out(&l);
      }
    });
  for (int i = 0; i < 3; i++)
    t.emplace_back([&] {
      for (int k = 0; k < 5000; k++) {
        L::InShared(&l);
        ++readers;
        if (a != b) bad++;
        --readers;
        L::OutShared(&l);
      }
    });
  for (auto& x : t) x.join();
  CHECK(a == 15000 && b == 15000 && bad == 0);
  CHECK(L::Try(&l));  // (nothing left behind)
  L::Out(&l);
  // a writer that waits behind a reader gets in when the reader leaves; those behind a writer as well
  for (int round = 0; round < 200; round++) {
    std::atomic<int> in{0};
    L::InShared(&l);
    std::thread writer([&] { L::In(&l), ++in, L::Out(&l); });
    if (round % 8 == 0) std::this_thread::sleep_for(std::chrono::milliseconds(1));
    CHECK(in == 0);
    L::OutShared(&l);
    writer.join();
    CHECK(in == 1);
    in = 0;
    L::In(&l);
    std::thread r1([&] { L::InShared(&l), ++in, L::OutShared(&l); });
    std::thread w1([&] { L::In(&l), ++in, L::Out(&l); });
    std::thread w2([&] { L::In(&l), ++in, L::Out(&l); });
    if (round % 8 == 0) std::this_thread::sleep_for(std::chrono::milliseconds(1));
    CHECK(in == 0);
    L::Out(&l);
    r1.join(), w1.join(), w2.join();
    CHECK(in == 3);
  }
  L::Init(&l);
  CHECK(L::Try(&l));
  L::Out(&l);
}

static w::INIT_ONCE g_once = {0}, g_once_fails = {0};
static std::atomic<int> g_once_runs{0};
static void TestOnce() {
  std::atomic<int> early{0};
  std::vector<std::thread> t;
  for (int i = 0; i < 8; i++)
    t.emplace_back([&] {
      const w::BOOL ok = w::InitOnceExecuteOnce(
          &g_once,
          [](w::PINIT_ONCE, void* p, void**) -> w::BOOL {
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
            ++*static_cast<std::atomic<int>*>(p);
            return 1;
          },
          &g_once_runs, nullptr);
      if (!ok || g_once_runs != 1) early++;  // (nobody goes on before it is done)
    });
  for (auto& x : t) x.join();
  CHECK(g_once_runs == 1 && early == 0);
  int runs = 0;
  const auto fails = [](w::PINIT_ONCE, void* p, void**) -> w::BOOL { return ++*static_cast<int*>(p) >= 2; };
  CHECK(!w::InitOnceExecuteOnce(&g_once_fails, fails, &runs, nullptr) && runs == 1);
  CHECK(w::InitOnceExecuteOnce(&g_once_fails, fails, &runs, nullptr) && runs == 2);
  CHECK(w::InitOnceExecuteOnce(&g_once_fails, fails, &runs, nullptr) && runs == 2);
}

static void TestEvents() {
  const w::HANDLE once = w::CreateEventW(nullptr, 0, 0, nullptr), stays = w::CreateEventW(nullptr, 1, 1, nullptr);
  CHECK(w::WaitForSingleObject(once, 0) == w::kWaitTimeout);
  CHECK(w::SetEvent(once) && w::WaitForSingleObject(once, 0) == w::kWaitObject);
  CHECK(w::WaitForSingleObject(once, 5) == w::kWaitTimeout);  // (one wait used it up)
  CHECK(w::WaitForSingleObject(stays, 0) == w::kWaitObject && w::WaitForSingleObject(stays, w::kForever) == w::kWaitObject);
  static std::atomic<int> got;
  got = 0;
  const w::HANDLE th = w::CreateThread(
      nullptr, 0,
      [](void* e) -> w::DWORD {
        got = w::WaitForSingleObject(e, w::kForever) == w::kWaitObject ? 1 : 2;
        return 0;
      },
      once, 0, nullptr);
  CHECK(th && w::CloseHandle(th));  // (the thread runs on without its handle)
  std::this_thread::sleep_for(std::chrono::milliseconds(3));
  CHECK(got == 0 && w::SetEvent(once));
  for (int i = 0; i < 5000 && !got; i++) std::this_thread::sleep_for(std::chrono::milliseconds(1));
  CHECK(got == 1);
  CHECK(w::WaitForSingleObject(nullptr, 0) == w::kWaitFailed && w::GetLastError() == w::kErrInvalidHandle);
  CHECK(!w::SetEvent(w::detail::NoHandle()) && !w::CloseHandle(w::detail::NoHandle()));
  CHECK(w::CloseHandle(once) && w::CloseHandle(stays));
}

// ---- clocks (wide limits: a busy PC)

static void TestClocks() {
  w::LARGE_INTEGER f{}, a{}, b{};
  CHECK(w::QueryPerformanceFrequency(&f) && f.QuadPart == 10'000'000);
  const w::ULONGLONG t0 = w::GetTickCount64();
#if defined(_WIN32)
  const ::ULONGLONG r0 = ::GetTickCount64();
  ::LARGE_INTEGER rf{}, ra{}, rb{};
  ::QueryPerformanceFrequency(&rf), ::QueryPerformanceCounter(&ra);
#endif
  CHECK(w::QueryPerformanceCounter(&a));
  w::Sleep(60);
  CHECK(w::QueryPerformanceCounter(&b));
  const double took = static_cast<double>(b.QuadPart - a.QuadPart) / static_cast<double>(f.QuadPart);
  CHECK(took >= 0.059 && took < 10);
  CHECK(w::GetTickCount64() - t0 >= 59 && w::GetTickCount64() - t0 < 10000);
#if defined(_WIN32)
  ::QueryPerformanceCounter(&rb);
  const double real = static_cast<double>(rb.QuadPart - ra.QuadPart) / static_cast<double>(rf.QuadPart);
  CHECK(real >= took - 0.000001 && real - took < 1);
  const auto d = static_cast<long long>(::GetTickCount64() - r0) - static_cast<long long>(w::GetTickCount64() - t0);
  CHECK(d > -1000 && d < 1000);  // (the real one steps by 16 ms)
  // the calendar: the same second, unless it changed between the two
  for (const bool local : {false, true}) {
    bool same = false;
    for (int i = 0; i < 20 && !same; i++) {
      w::SYSTEMTIME m{};
      ::SYSTEMTIME r{};
      if (local) w::GetLocalTime(&m), ::GetLocalTime(&r);
      else w::GetSystemTime(&m), ::GetSystemTime(&r);
      same = m.wYear == r.wYear && m.wMonth == r.wMonth && m.wDayOfWeek == r.wDayOfWeek && m.wDay == r.wDay &&
             m.wHour == r.wHour && m.wMinute == r.wMinute && m.wSecond == r.wSecond && r.wMilliseconds - m.wMilliseconds < 30;
    }
    CHECK(same);
  }
#endif
  w::SYSTEMTIME s{};
  w::GetSystemTime(&s);
  CHECK(s.wYear >= 2025 && s.wMonth >= 1 && s.wMonth <= 12 && s.wMilliseconds < 1000);
  const w::DWORD me = w::GetCurrentThreadId();
  w::DWORD other = 0;
  std::thread([&] { other = w::GetCurrentThreadId(); }).join();
  CHECK(me && other && me != other && me == w::GetCurrentThreadId());
}

// ---- text

static int Sign(int v) { return (v > 0) - (v < 0); }

static void TestText() {
  struct Case {
    const char* s;
    int n;
  };
  const Case cases[] = {{"plain", -1}, {"", -1}, {"\xC3\xA9\xE6\x97\xA5\xF0\x9F\x98\x80z", -1}, {"a\0b", 3}, {"\xC3", 1},
                        {"\xE6\x97", 2}, {"a\xFF\x80z", 4}, {"\xC0\x80", 2}, {"\xED\xA0\x80", 3}, {"\xF4\x90\x80\x80", 4}};
  for (const Case& c : cases) {
    wchar_t a[32] = {};
    const int size = w::MultiByteToWideChar(65001, 0, c.s, c.n, nullptr, 0);
    const int loose = w::MultiByteToWideChar(65001, 0, c.s, c.n, a, 32);
    wchar_t s[32] = {};
    const int strict = w::MultiByteToWideChar(65001, w::kStrictText, c.s, c.n, s, 32);
    CHECK(size == loose && loose > 0 && (strict == loose || strict == 0));
    if (strict) {
      char back[64];
      const int m = w::WideCharToMultiByte(65001, 0, a, loose, back, 64, nullptr, nullptr);
      CHECK(m == (c.n < 0 ? static_cast<int>(std::strlen(c.s)) + 1 : c.n) && !std::memcmp(back, c.s, static_cast<size_t>(m)));
    }
#if defined(_WIN32)
    wchar_t r[32] = {};
    CHECK(::MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, c.s, c.n, r, 32) == strict);
    // (bytes that are no UTF-8 without the strict flag: how many U+FFFD they become differs)
    if (strict) CHECK(!std::memcmp(r, a, sizeof r));
#endif
  }
  wchar_t small[3];
  char tiny[3];
  CHECK(!w::MultiByteToWideChar(65001, 0, "four", -1, small, 3) && w::GetLastError() == w::kErrInsufficientBuffer);
  CHECK(!w::WideCharToMultiByte(65001, 0, L"four", -1, tiny, 3, nullptr, nullptr) && w::GetLastError() == w::kErrInsufficientBuffer);
  CHECK(!w::MultiByteToWideChar(65001, 0, "x", 0, small, 3) && w::GetLastError() == w::kErrInvalidParameter);
  const wchar_t lone[] = {0xD83D, L'x', 0};
  char out[16] = {};
  CHECK(w::WideCharToMultiByte(65001, 0, lone, -1, out, 16, nullptr, nullptr) == 5 && !std::strcmp(out, "\xEF\xBF\xBDx"));

  // (case outside ASCII: CompareStringOrdinal folds it by the system's table, here towupper's; the C locale's has none)
  const wchar_t* names[] = {L"", L"a", L"A", L"ab", L"B", L"z", L"_", L"\x00E9", L"store\\A.lock", L"STORE\\a.lock"};
  for (const wchar_t* a : names)
    for (const wchar_t* b : names) {
      const int any = w::CompareStringOrdinal(a, -1, b, -1, 1), exact = w::CompareStringOrdinal(a, -1, b, -1, 0);
      CHECK(any >= 1 && any <= 3 && Sign(exact - 2) == Sign(std::wcscmp(a, b)));
#if defined(_WIN32)
      CHECK(::CompareStringOrdinal(a, -1, b, -1, FALSE) == exact);
      CHECK(::CompareStringOrdinal(a, -1, b, -1, TRUE) == any);
      CHECK(Sign(::_wcsicmp(a, b)) == Sign(w::_wcsicmp(a, b)));
      CHECK(Sign(::_wcsnicmp(a, b, 2)) == Sign(w::_wcsnicmp(a, b, 2)));
      const std::string na = Narrow(a), nb = Narrow(b);
      CHECK(Sign(::_stricmp(na.c_str(), nb.c_str())) == Sign(w::_stricmp(na.c_str(), nb.c_str())));
      CHECK(Sign(::_strnicmp(na.c_str(), nb.c_str(), 1)) == Sign(w::_strnicmp(na.c_str(), nb.c_str(), 1)));
#endif
    }
  CHECK(w::CompareStringOrdinal(L"abX", 2, L"ABY", 2, 1) == w::kCompareEqual);
  CHECK(!w::_stricmp("Alucard", "aLUCARD") && w::_stricmp("a", "b") < 0 && !w::_strnicmp("abc", "ABD", 2) && !w::_strnicmp("a", "b", 0));
}

// One format, through both: the text, the return value, and the cut of a buffer too small
template <class... A>
static void Format(const wchar_t* want, const wchar_t* f, A... a) {
  wchar_t m[128];
  const int n = w::_snwprintf_s(m, 128, w::kTruncate, f, a...);
  ++g_checks;
  if (std::wcscmp(m, want) || n != static_cast<int>(std::wcslen(want)))
    ++g_failed, std::printf("FAILED format \"%s\": \"%s\" (%d), not \"%s\"\n", Narrow(f).c_str(), Narrow(m).c_str(), n, Narrow(want).c_str());
  wchar_t cut[5];
  const int c = w::_snwprintf_s(cut, 5, w::kTruncate, f, a...);
  CHECK(std::wcslen(want) < 5 ? c == n : c == -1 && !std::wcsncmp(cut, want, 4) && !cut[4]);
#if defined(_WIN32)
  wchar_t r[128];
  const int rn = ::_snwprintf_s(r, 128, _TRUNCATE, f, a...);
  ++g_checks;
  if (std::wcscmp(m, r) || n != rn)
    ++g_failed, std::printf("FAILED format \"%s\": \"%s\" (%d), Windows \"%s\" (%d)\n", Narrow(f).c_str(), Narrow(m).c_str(), n, Narrow(r).c_str(), rn);
  wchar_t rc[5];
  CHECK(::_snwprintf_s(rc, 5, _TRUNCATE, f, a...) == c && !std::wcscmp(rc, cut));
#endif
}

static void TestFormats() {
  Format(L"plain", L"plain");
  Format(L"100%", L"%d%%", 100);
  Format(L"C:\\x\\mods.json", L"%s\\%s.json", L"C:\\x", L"mods");
  Format(L"narrow wide", L"%S %ls", "narrow", L"wide");
  Format(L"narrow", L"%hs", "narrow");
  Format(L"[  ab][ab  ][ab]", L"[%4s][%-4s][%.2s]", L"ab", L"ab", L"abcdef");
  Format(L"[  ab]", L"[%*.*s]", 4, 2, L"abcdef");
  Format(L"-5 5 0005 +5 4294967291", L"%d %i %04d %+d %u", -5, 5, 5, 5, -5);
  Format(L"0x1f 001F 0X1F", L"0x%x %04X %#X", 31u, 31u, 31u);
  Format(L"12 34 4294967295", L"%ld %lu %lu", int32_t{12}, uint32_t{34}, UINT32_MAX);
  Format(L"-1234567890123 1234567890123 deadbeef0", L"%lld %I64d %llx", -1234567890123ll, 1234567890123ll, 0xDEADBEEF0ull);
  Format(L"00000000000000ff", L"%016llx", 255ull);
  Format(L"7 -1 65535", L"%zu %hd %hu", size_t{7}, 65535, 65535);
  Format(L"a\x00E9", L"%c%c", static_cast<int>(L'a'), 0xE9);
  Format(L"(null)", L"%s", static_cast<const wchar_t*>(nullptr));
  Format(L"[00012]", L"[%.5d]", 12);
}

static void TestCopies() {
  char a[6];
  wchar_t b[6];
  CHECK(w::strcpy_s(a, "hello") == 0 && !std::strcmp(a, "hello"));
  CHECK(w::strcpy_s(a, size_t{6}, "") == 0 && !a[0]);
  CHECK(w::strncpy_s(a, "hello there", 3) == 0 && !std::strcmp(a, "hel"));
  CHECK(w::strncpy_s(a, "hi", 5) == 0 && !std::strcmp(a, "hi"));
  CHECK(w::strncpy_s(a, "hello there", w::kTruncate) == 80 && !std::strcmp(a, "hello"));
  CHECK(w::wcscpy_s(b, L"abc") == 0 && w::wcscat_s(b, L"de") == 0 && !std::wcscmp(b, L"abcde"));
  CHECK(w::wcsncpy_s(b, L"hello there", w::kTruncate) == 80 && !std::wcscmp(b, L"hello"));
  CHECK(w::wcsncpy_s(b, size_t{6}, L"hello", 2) == 0 && !std::wcscmp(b, L"he"));
  for (const char* n : {"12", "-9223372036854775808", "99999999999999999999", "-99999999999999999999", "7]", "x"}) {
    char* end = nullptr;
    const long long v = w::_strtoi64(n, &end, 10);
    CHECK(v == std::strtoll(n, nullptr, 10) && (end == n) == (n[0] == 'x'));
#if defined(_WIN32)
    CHECK(::_strtoi64(n, nullptr, 10) == v);
#endif
  }
#if defined(_WIN32)
  CHECK(::strncpy_s(a, "hello there", _TRUNCATE) == 80 && !std::strcmp(a, "hello"));
  CHECK(::strncpy_s(a, "hello there", 3) == 0 && !std::strcmp(a, "hel"));
#endif
}

// ---- files: one list of steps through either side. Each step says its answer, with the error when it failed.

#define SIDE(ns, wfopen_) \
  using DWORD = ns::DWORD; \
  using HANDLE = ns::HANDLE; \
  using Size = ns::LARGE_INTEGER; \
  using Attributes = ns::WIN32_FILE_ATTRIBUTE_DATA; \
  using Found = ns::WIN32_FIND_DATAW; \
  static DWORD Error() { return ns::GetLastError(); } \
  static void Clear() { ns::SetLastError(0); } \
  static HANDLE Open(const wchar_t* p, DWORD access, DWORD share, DWORD how) { \
    return ns::CreateFileW(p, access, share, nullptr, how, 0x80, nullptr); \
  } \
  static bool Close(HANDLE h) { return ns::CloseHandle(h); } \
  static bool Read(HANDLE h, void* p, DWORD n, DWORD* got) { return ns::ReadFile(h, p, n, got, nullptr); } \
  static bool Write(HANDLE h, const void* p, DWORD n, DWORD* put) { return ns::WriteFile(h, p, n, put, nullptr); } \
  static bool Flush(HANDLE h) { return ns::FlushFileBuffers(h); } \
  static bool SizeOf(HANDLE h, Size* out) { return ns::GetFileSizeEx(h, out); } \
  static DWORD Attr(const wchar_t* p) { return ns::GetFileAttributesW(p); } \
  static bool AttrEx(const wchar_t* p, Attributes* out) { return ns::GetFileAttributesExW(p, ns::GetFileExInfoStandard, out); } \
  static bool Delete(const wchar_t* p) { return ns::DeleteFileW(p); } \
  static bool Folder(const wchar_t* p) { return ns::CreateDirectoryW(p, nullptr); } \
  static bool Move(const wchar_t* a, const wchar_t* b, DWORD f) { return ns::MoveFileExW(a, b, f); } \
  static bool Replace(const wchar_t* a, const wchar_t* b, const wchar_t* c) { return ns::ReplaceFileW(a, b, c, 2, nullptr, nullptr); } \
  static DWORD Full(const wchar_t* p, DWORD n, wchar_t* out) { return ns::GetFullPathNameW(p, n, out, nullptr); } \
  static HANDLE First(const wchar_t* p, Found* out) { return ns::FindFirstFileW(p, out); } \
  static bool Next(HANDLE h, Found* out) { return ns::FindNextFileW(h, out); } \
  static bool CloseFind(HANDLE h) { return ns::FindClose(h); } \
  static std::FILE* Stream(const wchar_t* p, const wchar_t* m) { return wfopen_(p, m); }
struct CompatFiles {
  SIDE(hod::wincompat, hod::wincompat::_wfopen)
};
#if defined(_WIN32)
struct RealFiles {
  SIDE(, ::_wfopen)
};
#endif

template <class A>
static std::vector<std::string> FileSteps(const std::wstring& root) {
  using Number = typename A::DWORD;
  std::vector<std::string> log;
  // (`more` only after the error is read: it may open files itself)
  const auto say = [&](const char* what, bool ok, auto... more) {
    log.push_back(std::string(what) + (ok ? " ok" : " error " + std::to_string(A::Error())));
    ((log.back() += " " + more()), ...);
    A::Clear();
  };
  const auto at = [&](const wchar_t* name) { return root + L"\\" + name; };
  const auto none = reinterpret_cast<typename A::HANDLE>(intptr_t{-1});
  constexpr auto kR = w::kGenericRead, kW = w::kGenericWrite;
  const auto put = [&](const wchar_t* name, const char* text) {
    const auto h = A::Open(at(name).c_str(), kW, 0, w::kCreateAlways);
    Number n = 0;
    const bool wrote = h != none && A::Write(h, text, static_cast<Number>(std::strlen(text)), &n) && n == std::strlen(text);
    if (h != none) A::Close(h);
    if (!wrote) log.push_back("put failed");
    A::Clear();
  };
  const auto get = [&](const wchar_t* name) -> std::string {
    const auto h = A::Open(at(name).c_str(), kR, 1 | 2 | 4, w::kOpenExisting);
    if (h == none) return "nothing";
    char buf[64];
    Number n = 0;
    const bool ok = A::Read(h, buf, sizeof buf, &n);
    A::Close(h);
    return ok ? "'" + std::string(buf, n) + "'" : "unreadable";
  };
  const auto holds = [&](const wchar_t* name) { return [&get, name] { return get(name); }; };
  A::Clear();
  say("folder", A::Folder(at(L"d").c_str()));
  say("folder again", A::Folder(at(L"d").c_str()));
  say("folder in no folder", A::Folder(at(L"no\\d").c_str()));
  say("open what is not there", A::Open(at(L"a.txt").c_str(), kR, 1, w::kOpenExisting) != none);
  say("open in no folder", A::Open(at(L"no\\a.txt").c_str(), kR, 1, w::kOpenExisting) != none);
  say("make in no folder", A::Open(at(L"no\\a.txt").c_str(), kW, 0, w::kCreateAlways) != none);
  say("open a folder", A::Open(at(L"d").c_str(), kR, 1, w::kOpenExisting) != none);

  // a new file: written, its size, read back in pieces
  auto h = A::Open(at(L"a.txt").c_str(), kR | kW, 1, w::kCreateNew);
  say("create new", h != none);
  Number n = 0;
  const auto count = [&] { return std::to_string(n); };
  say("write", A::Write(h, "hello", 5, &n), count);
  say("flush", A::Flush(h));
  typename A::Size size{};
  say("size", A::SizeOf(h, &size), [&] { return std::to_string(size.QuadPart); });
  say("close", A::Close(h));
  say("create new again", A::Open(at(L"a.txt").c_str(), kW, 0, w::kCreateNew) != none);
  h = A::Open(at(L"a.txt").c_str(), kR, 1, w::kOpenExisting);
  char buf[8] = {};
  const auto bytes = [&] { return std::string(buf, n); };
  say("read", A::Read(h, buf, 3, &n), count, bytes);
  say("read the rest", A::Read(h, buf, 8, &n), count, bytes);
  say("read at the end", A::Read(h, buf, 8, &n), count);
  say("write without the right", A::Write(h, "x", 1, &n));
  A::Close(h);

  // opening what is there and what is not
  const auto opened = [&](const char* what, const wchar_t* name, uint32_t how, const char* text) {
    A::Clear();
    const auto f = A::Open(at(name).c_str(), kW, 0, how);
    log.push_back(std::string(what) + (f != none ? " ok " : " error ") + std::to_string(A::Error()));
    if (*text) A::Write(f, text, static_cast<Number>(std::strlen(text)), &n);
    A::Close(f);
    log.back() += " " + get(name);
  };
  opened("open always, there", L"a.txt", w::kOpenAlways, "J");
  opened("open always, new", L"b.txt", w::kOpenAlways, "");
  opened("create always, there", L"a.txt", w::kCreateAlways, "");
  opened("create always, new", L"b2.txt", w::kCreateAlways, "x");
  opened("open existing", L"b2.txt", w::kOpenExisting, "yz");

  // attributes
  for (const wchar_t* name : {L"a.txt", L"d", L"x", L"no\\x"}) {
    const uint32_t v = A::Attr(at(name).c_str());
    const bool there = v != w::kNoAttributes;
    say("attributes", there, [&] { return std::string(!there ? "none" : v & w::kAttrDirectory ? "folder" : "file"); });
  }
  put(L"five", "12345");
  typename A::Attributes data{};
  say("attributes and size", A::AttrEx(at(L"five").c_str(), &data),
      [&] { return std::to_string(data.nFileSizeHigh) + " " + std::to_string(data.nFileSizeLow); });
  say("attributes of nothing", A::AttrEx(at(L"x").c_str(), &data));

  // moving and replacing
  put(L"one", "1"), put(L"two", "2");
  say("move onto a file", A::Move(at(L"one").c_str(), at(L"two").c_str(), 0), holds(L"two"));
  say("move over a file", A::Move(at(L"one").c_str(), at(L"two").c_str(), 1 | 8), holds(L"one"), holds(L"two"));
  say("move nothing", A::Move(at(L"one").c_str(), at(L"three").c_str(), 1));
  say("move to no folder", A::Move(at(L"two").c_str(), at(L"no\\two").c_str(), 1));
  say("move over a folder", A::Move(at(L"two").c_str(), at(L"d").c_str(), 1));
  put(L"new", "new"), put(L"bak", "older");
  say("replace", A::Replace(at(L"two").c_str(), at(L"new").c_str(), at(L"bak").c_str()), holds(L"two"), holds(L"bak"), holds(L"new"));
  put(L"new", "newer");
  say("replace, no backup", A::Replace(at(L"two").c_str(), at(L"new").c_str(), nullptr), holds(L"two"), holds(L"new"));
  put(L"new", "n");
  say("replace nothing", A::Replace(at(L"x").c_str(), at(L"new").c_str(), nullptr), holds(L"new"));
  say("replace by nothing", A::Replace(at(L"two").c_str(), at(L"x").c_str(), nullptr), holds(L"two"));

  // finding, with a name outside ASCII
  put(L"\x00E9t\x00E9.JSON", "e"), put(L"c.json", "cc"), put(L"c.json.bak", "");
  for (const wchar_t* pattern : {L"*.json", L"?.json", L"*", L"c*.*k", L"*.none"}) {
    std::vector<std::string> names;
    typename A::Found f{};
    const auto find = A::First(at(pattern).c_str(), &f);
    if (find == none) {
      say(("find " + Narrow(pattern)).c_str(), false);
      continue;
    }
    do {
      const std::string name = Narrow(f.cFileName);
      if (name != "." && name != "..")
        names.push_back(name + (f.dwFileAttributes & w::kAttrDirectory ? "/" : " " + std::to_string(f.nFileSizeLow)));
    } while (A::Next(find, &f));
    std::string line = "find " + Narrow(pattern) + " until " + std::to_string(A::Error()) + ":";
    A::CloseFind(find);
    std::sort(names.begin(), names.end());
    for (const auto& s : names) line += " " + s + ",";
    log.push_back(line);
    A::Clear();
  }
  typename A::Found found{};
  say("find in no folder", A::First(at(L"no\\*").c_str(), &found) != none);

  // deleting
  say("delete", A::Delete(at(L"c.json").c_str()));
  say("delete again", A::Delete(at(L"c.json").c_str()));
  say("delete a folder", A::Delete(at(L"d").c_str()));
  say("delete in no folder", A::Delete(at(L"no\\c").c_str()));

  // whole paths
  wchar_t full[1024] = {};
  const std::wstring odd = root + L"\\d\\..\\.\\e/f";
  const Number len = A::Full(odd.c_str(), 1024, full);
  log.push_back("full path " + (len == root.size() + 4 && full == root + L"\\e\\f" ? std::string("ok") : Narrow(full)));
  // (Windows may ask for more than the path takes, the compatibility side asks for exactly that)
  log.push_back(std::string("the room it needs: ") + (A::Full(odd.c_str(), 3, full) > len ? "ok" : "too little"));

  // streams
  const auto stream = [&](const wchar_t* name, const wchar_t* mode) {
    std::FILE* s = A::Stream(at(name).c_str(), mode);
    if (s) std::fclose(s);
    return std::string(s ? " yes" : " no");
  };
  std::string streams = "streams:";  // (one at a time: a chain of + may run its calls in any order, and the second makes the file)
  streams += stream(L"s.bin", L"rb");
  streams += stream(L"s.bin", L"wb");
  streams += stream(L"s.bin", L"rb");
  streams += stream(L"d", L"rb");
  log.push_back(streams);
  return log;
}

static void TestFiles() {
  std::error_code ec;
  const fs::path top = fs::temp_directory_path() /
                       ("hod-wincompat-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
  const std::vector<std::string> want = {
      "folder ok",
      "folder again error 183",
      "folder in no folder error 3",
      "open what is not there error 2",
      "open in no folder error 3",
      "make in no folder error 3",
      "open a folder error 5",
      "create new ok",
      "write ok 5",
      "flush ok",
      "size ok 5",
      "close ok",
      "create new again error 80",
      "read ok 3 hel",
      "read the rest ok 2 lo",
      "read at the end ok 0",
      "write without the right error 5",
      "open always, there ok 183 'Jello'",
      "open always, new ok 0 ''",
      "create always, there ok 183 ''",
      "create always, new ok 0 'x'",
      "open existing ok 0 'yz'",
      "attributes ok file",
      "attributes ok folder",
      "attributes error 2 none",
      "attributes error 3 none",
      "attributes and size ok 0 5",
      "attributes of nothing error 2",
      "move onto a file error 183 '2'",
      "move over a file ok nothing '1'",
      "move nothing error 2",
      "move to no folder error 3",
      "move over a folder error 5",
      "replace ok 'new' '1' nothing",
      "replace, no backup ok 'newer' nothing",
      "replace nothing error 2 'n'",
      "replace by nothing error 2 'newer'",
      "find *.json until 18: c.json 2, \xC3\xA9t\xC3\xA9.JSON 1,",
      "find ?.json until 18: c.json 2,",
      "find * until 18: a.txt 0, b.txt 0, b2.txt 2, bak 1, c.json 2, c.json.bak 0, d/, five 5, new 1, two 5, \xC3\xA9t\xC3\xA9.JSON 1,",
      "find c*.*k until 18: c.json.bak 0,",
      "find *.none error 2",
      "find in no folder error 3",
      "delete ok",
      "delete again error 2",
      "delete a folder error 5",
      "delete in no folder error 3",
      "full path ok",
      "the room it needs: ok",
      "streams: no yes yes no",
  };
  const auto folder = [&](const wchar_t* name) {
    const std::wstring root = w::detail::BackPath(top) + L"\\" + name;
    fs::create_directories(w::detail::FsPath(root.c_str()));
    return root;
  };
  CheckSame("files", FileSteps<CompatFiles>(folder(L"f\x00FCr compat")), want);
#if defined(_WIN32)
  CheckSame("files on Windows", FileSteps<RealFiles>(folder(L"f\x00FCr real")), want);
#endif

  // the change time is the one the system's own call gives
  const std::wstring file = folder(L"t") + L"\\x";
  std::fclose(w::_wfopen(file.c_str(), L"wb"));
  w::WIN32_FILE_ATTRIBUTE_DATA d{};
  CHECK(w::GetFileAttributesExW(file.c_str(), w::GetFileExInfoStandard, &d));
  const uint64_t when = uint64_t{d.ftLastWriteTime.dwHighDateTime} << 32 | d.ftLastWriteTime.dwLowDateTime;
  const uint64_t now = static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
                           std::chrono::system_clock::now().time_since_epoch()).count() / 100) + 116444736000000000ull;
  CHECK(when <= now + 100'000'000 && now - 600'000'000 < when);
#if defined(_WIN32)
  ::WIN32_FILE_ATTRIBUTE_DATA r{};
  CHECK(::GetFileAttributesExW(file.c_str(), ::GetFileExInfoStandard, &r));
  CHECK(r.ftLastWriteTime.dwLowDateTime == d.ftLastWriteTime.dwLowDateTime && r.ftLastWriteTime.dwHighDateTime == d.ftLastWriteTime.dwHighDateTime);
#else
  // a lock file: held until it is closed
  const auto lock = [&] { return w::CreateFileW(file.c_str(), w::kGenericWrite, 0, nullptr, w::kOpenAlways, 0, nullptr); };
  const w::HANDLE held = lock();
  CHECK(held != w::detail::NoHandle());
  CHECK(lock() == w::detail::NoHandle() && w::GetLastError() == w::kErrSharingViolation);
  w::CloseHandle(held);
  const w::HANDLE after = lock();
  CHECK(after != w::detail::NoHandle() && w::CloseHandle(after));
#endif
  fs::remove_all(top, ec);
}

static void TestEnvironment() {
#if defined(_WIN32)
  ::_putenv_s("HOD_WINCOMPAT_TEST", "a value");
#else
  setenv("HOD_WINCOMPAT_TEST", "a value", 1);
#endif
  char a[16];
  wchar_t b[16];
  CHECK(w::GetEnvironmentVariableA("HOD_WINCOMPAT_TEST", a, 16) == 7 && !std::strcmp(a, "a value"));
  CHECK(w::GetEnvironmentVariableW(L"HOD_WINCOMPAT_TEST", b, 16) == 7 && !std::wcscmp(b, L"a value"));
  CHECK(w::GetEnvironmentVariableA("HOD_WINCOMPAT_TEST", a, 7) == 8);  // (the room it needs)
  CHECK(w::GetEnvironmentVariableW(L"HOD_WINCOMPAT_NONE", b, 16) == 0 && w::GetLastError() == w::kErrEnvVarNotFound);
#if defined(_WIN32)
  CHECK(::GetEnvironmentVariableA("HOD_WINCOMPAT_TEST", a, 16) == 7 && ::GetEnvironmentVariableA("HOD_WINCOMPAT_TEST", a, 7) == 8);
  CHECK(::GetEnvironmentVariableW(L"HOD_WINCOMPAT_NONE", b, 16) == 0 && ::GetLastError() == w::kErrEnvVarNotFound);
#endif
}

#if defined(_WIN32)
// the numbers behind the macros of compat/windows.h
static void TestNumbers() {
  static_assert(w::kErrFileNotFound == ERROR_FILE_NOT_FOUND && w::kErrPathNotFound == ERROR_PATH_NOT_FOUND &&
                w::kErrTooManyOpenFiles == ERROR_TOO_MANY_OPEN_FILES && w::kErrAccessDenied == ERROR_ACCESS_DENIED &&
                w::kErrInvalidHandle == ERROR_INVALID_HANDLE && w::kErrNotEnoughMemory == ERROR_NOT_ENOUGH_MEMORY &&
                w::kErrNoMoreFiles == ERROR_NO_MORE_FILES && w::kErrGenFailure == ERROR_GEN_FAILURE &&
                w::kErrSharingViolation == ERROR_SHARING_VIOLATION && w::kErrFileExists == ERROR_FILE_EXISTS &&
                w::kErrInvalidParameter == ERROR_INVALID_PARAMETER && w::kErrDiskFull == ERROR_DISK_FULL &&
                w::kErrInsufficientBuffer == ERROR_INSUFFICIENT_BUFFER && w::kErrInvalidName == ERROR_INVALID_NAME &&
                w::kErrModNotFound == ERROR_MOD_NOT_FOUND && w::kErrProcNotFound == ERROR_PROC_NOT_FOUND &&
                w::kErrDirNotEmpty == ERROR_DIR_NOT_EMPTY && w::kErrAlreadyExists == ERROR_ALREADY_EXISTS &&
                w::kErrEnvVarNotFound == ERROR_ENVVAR_NOT_FOUND && w::kErrNoUnicodeTranslation == ERROR_NO_UNICODE_TRANSLATION);
  static_assert(ERROR_LOCK_VIOLATION == 33 && ERROR_DEVICE_NOT_CONNECTED == 1167 && ERROR_UNABLE_TO_REMOVE_REPLACED == 1175 &&
                ERROR_UNABLE_TO_MOVE_REPLACEMENT == 1176 && ERROR_UNABLE_TO_MOVE_REPLACEMENT_2 == 1177);
  static_assert(w::kGenericRead == GENERIC_READ && w::kGenericWrite == GENERIC_WRITE && w::kShareRead == FILE_SHARE_READ &&
                w::kShareWrite == FILE_SHARE_WRITE && w::kShareDelete == FILE_SHARE_DELETE && w::kCreateNew == CREATE_NEW &&
                w::kCreateAlways == CREATE_ALWAYS && w::kOpenExisting == OPEN_EXISTING && w::kOpenAlways == OPEN_ALWAYS &&
                w::kAttrReadOnly == FILE_ATTRIBUTE_READONLY && w::kAttrDirectory == FILE_ATTRIBUTE_DIRECTORY &&
                w::kAttrNormal == FILE_ATTRIBUTE_NORMAL && w::kAttrReparse == FILE_ATTRIBUTE_REPARSE_POINT &&
                w::kNoAttributes == INVALID_FILE_ATTRIBUTES && w::kMoveReplace == MOVEFILE_REPLACE_EXISTING &&
                w::kMoveWriteThrough == MOVEFILE_WRITE_THROUGH && MOVEFILE_WRITE_THROUGH == 8 && REPLACEFILE_IGNORE_MERGE_ERRORS == 2);
  static_assert(w::kWaitObject == WAIT_OBJECT_0 && w::kWaitTimeout == WAIT_TIMEOUT && w::kWaitFailed == WAIT_FAILED &&
                w::kForever == INFINITE && w::kTruncate == _TRUNCATE && w::kStrictText == MB_ERR_INVALID_CHARS &&
                w::kCompareLess == CSTR_LESS_THAN && w::kCompareEqual == CSTR_EQUAL && w::kCompareGreater == CSTR_GREATER_THAN);
  static_assert(sizeof(w::LONG) == sizeof(::LONG) && sizeof(w::DWORD) == sizeof(::DWORD) && sizeof(w::GUID) == sizeof(::GUID) &&
                sizeof(w::SYSTEMTIME) == sizeof(::SYSTEMTIME) && sizeof(w::FILETIME) == sizeof(::FILETIME) &&
                sizeof(w::WIN32_FILE_ATTRIBUTE_DATA) == sizeof(::WIN32_FILE_ATTRIBUTE_DATA));
  CHECK(w::detail::NoHandle() == INVALID_HANDLE_VALUE);
}
#else
static void TestMemory() {
  const size_t page = static_cast<size_t>(sysconf(_SC_PAGESIZE));
  auto* const p = static_cast<uint8_t*>(w::VirtualAlloc(nullptr, page * 4, w::kMemReserve, w::kPageNoAccess));
  CHECK(p && w::VirtualAlloc(p + page, page, w::kMemCommit, w::kPageReadWrite) == p + page);
  p[page] = 5;
  w::MEMORY_BASIC_INFORMATION mi;
  CHECK(w::VirtualQuery(p + page, &mi, sizeof mi) == sizeof mi && mi.State == w::kMemCommit);
  w::DWORD old = 0;
  CHECK(w::VirtualProtect(p + page, page, w::kPageReadOnly, &old) && p[page] == 5);
#if defined(__linux__)
  CHECK(old == w::kPageReadWrite);
  CHECK(w::VirtualQuery(p + page, &mi, sizeof mi) && mi.Protect == w::kPageReadOnly);
  CHECK(w::VirtualQuery(p + page * 2, &mi, sizeof mi) && mi.State == w::kMemReserve);
#endif
  CHECK(w::VirtualFree(p, 0, w::kMemRelease));
  auto* const q = static_cast<uint8_t*>(w::VirtualAlloc(nullptr, 100, w::kMemCommit | w::kMemReserve, w::kPageReadWrite));
  CHECK(q && !q[0] && !q[99] && w::VirtualFree(q, 0, w::kMemRelease));
  const w::DWORD slot = w::TlsAlloc();
  CHECK(slot != w::kNoSlot && !w::TlsGetValue(slot) && w::TlsSetValue(slot, q) && w::TlsGetValue(slot) == q);
  void* there = q;
  std::thread([&] { there = w::TlsGetValue(slot); }).join();
  CHECK(!there && w::TlsFree(slot));
  auto* heap = static_cast<uint8_t*>(w::HeapAlloc(w::GetProcessHeap(), w::kHeapZero, 8));
  CHECK(heap && !heap[7]);
  heap[7] = 3;
  heap = static_cast<uint8_t*>(w::HeapReAlloc(w::GetProcessHeap(), 0, heap, 4096));
  CHECK(heap && heap[7] == 3 && w::HeapFree(w::GetProcessHeap(), 0, heap));
  for (const bool own : {false, true}) {  // (the first thread, and one that was made)
    bool in = false;
    const auto ask = [&in] {
      uintptr_t lo = 0, hi = 0;
      volatile char here = 0;
      w::GetCurrentThreadStackLimits(&lo, &hi);
      in = lo && reinterpret_cast<uintptr_t>(&here) > lo + 0x10000 && reinterpret_cast<uintptr_t>(&here) < hi;
    };
    if (own) std::thread(ask).join();
    else ask();
    CHECK(in);
  }
  wchar_t exe[1024];
  const w::DWORD n = w::GetModuleFileNameW(nullptr, exe, 1024);
  CHECK(n && exe[0] == L'\\' && w::GetFileAttributesW(exe) != w::kNoAttributes);
  w::ULONG64 a = 0, b = 0;
  CHECK(w::QueryThreadCycleTime(w::GetCurrentThread(), &a));
  // (Android's thread clock stands still now and then, for longer than one loop takes: 2 to 5 of 100 times on the emulator)
  bool read = true;
  b = a;
  for (int tries = 0; tries < 1000 && read && b == a; ++tries) {
    for (volatile int i = 0; i < 1000000; i = i + 1) {
    }
    read = w::QueryThreadCycleTime(w::GetCurrentThread(), &b);
  }
  CHECK(read && b > a);
}
#endif

int main() {
  TestAtomics();
  TestLock<CompatLock>();
#if defined(_WIN32)
  TestLock<RealLock>();
  TestNumbers();
#else
  TestMemory();
#endif
  TestOnce();
  TestEvents();
  TestClocks();
  TestText();
  TestFormats();
  TestCopies();
  TestEnvironment();
  TestFiles();
  if (g_failed) return std::printf("test_wincompat: %d of %d checks FAILED\n", g_failed, g_checks), 1;
  std::printf("test_wincompat: %d checks\n", g_checks);
  return 0;
}
