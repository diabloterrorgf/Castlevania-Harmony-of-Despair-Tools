// openhod: the platform layer (src/hod/platform): the environment, whole files, memory that is not there, and the
// source ports' conversions beside the CPU's own instructions. No game files. Runs on Windows and POSIX.
#include "../platform/convert.h"
#include "../platform/librarybuild.h"
#include "../platform/longpaths.h"
#include "../platform/nocase.h"
#include "../platform/platform.h"
#include "../platform/programexport.h"
#include "../platform/shell.h"

#include <cfloat>
#include <climits>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>
#include <map>
#include <string>
#include <vector>

#if defined(_WIN32)
#include <emmintrin.h>
#endif

namespace fs = std::filesystem;
using namespace hod::platform;

static int g_checks, g_failed;
#define CHECK(x) \
  do { \
    ++g_checks; \
    if (!(x)) ++g_failed, std::printf("FAILED %s:%d: %s\n", __FILE__, __LINE__, #x); \
  } while (0)

static void SetEnv(const char* name, const fs::path& value) {
#if defined(_WIN32)
  SetEnvironmentVariableW(fs::path(name).c_str(), value.empty() ? nullptr : value.c_str());
#else
  if (value.empty()) unsetenv(name);
  else setenv(name, value.c_str(), 1);
#endif
}

// Pages of address space: reserved, then each given an access
struct Pages {
  static constexpr size_t kPage = 0x10000;  // (a multiple of every system's page)
  uint8_t* at;
  explicit Pages(size_t n) : n_(n) {
#if defined(_WIN32)
    at = static_cast<uint8_t*>(VirtualAlloc(nullptr, n * kPage, MEM_RESERVE, PAGE_NOACCESS));
#else
    at = static_cast<uint8_t*>(mmap(nullptr, n * kPage, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0));
#endif
  }
  ~Pages() {
#if defined(_WIN32)
    VirtualFree(at, 0, MEM_RELEASE);
#else
    munmap(at, n_ * kPage);
#endif
  }
  enum Access { kNone, kRead, kWrite };
  void Commit(size_t i, Access a) {
#if defined(_WIN32)
    const DWORD prot = a == kNone ? PAGE_NOACCESS : a == kRead ? PAGE_READONLY : PAGE_READWRITE;
    VirtualAlloc(at + i * kPage, kPage, MEM_COMMIT, prot);
#else
    mprotect(at + i * kPage, kPage, a == kNone ? PROT_NONE : a == kRead ? PROT_READ : PROT_READ | PROT_WRITE);
#endif
  }
  size_t n_;
};

static void TestEnv() {
  SetEnv("HOD_PLATFORM_TEST", {});
  CHECK(Env("HOD_PLATFORM_TEST").empty());
  SetEnv("HOD_PLATFORM_TEST", "a b");
  CHECK(Env("HOD_PLATFORM_TEST") == "a b");
  const std::string odd = "C:/\xE6\x82\xAA\xE9\xAD\x94/\xC3\xA9";  // (letters outside any one code page)
  SetEnv("HOD_PLATFORM_TEST", Utf8Path(odd));
  CHECK(Env("HOD_PLATFORM_TEST") == odd);
  for (size_t n : {254, 255, 256, 257, 5000}) {  // (around the first buffer)
    SetEnv("HOD_PLATFORM_TEST", std::string(n, 'x'));
    CHECK(Env("HOD_PLATFORM_TEST") == std::string(n, 'x'));
  }
  SetEnv("HOD_PLATFORM_TEST", {});

  SetEnv("HOD_FEATURE_DATA", {});
  CHECK(KindFile("a.txt").empty());
  for (const char* end : {"", "/"}) {
    SetEnv("HOD_FEATURE_DATA", Utf8Path(odd + end));
    CHECK(KindFile("a.txt") == Utf8Path(odd) / "kinds" / "a.txt");
  }
  SetEnv("HOD_FEATURE_DATA", {});
}

static void TestFiles() {
  const fs::path dir = fs::temp_directory_path() / Utf8Path("openhod_platform_\xC3\xA9_" + std::to_string(ProcessId()));
  fs::create_directories(dir);
  const auto write = [&](const char* name, const std::string& s) {
    std::ofstream(dir / name, std::ios::binary) << s;
    return dir / name;
  };
  std::string text = "before";
  CHECK(ReadWholeFile({}, 100, &text) == FileRead::kMissing && text.empty());
  CHECK(ReadWholeFile(dir / "none.txt", 100, &text) == FileRead::kMissing);
  CHECK(ReadWholeFile(dir / "none" / "none.txt", 100, &text) == FileRead::kMissing);
  CHECK(ReadWholeFile(dir, 100, &text) == FileRead::kUnreadable);  // (a folder)
  const std::string bytes("a\r\n\0\x1A z", 7);
  const fs::path file = write("a.txt", bytes);
  CHECK(ReadWholeFile(file, 100, &text) == FileRead::kOk && text == bytes);
  CHECK(ReadWholeFile(file, 7, &text) == FileRead::kOk && text == bytes);
  CHECK(ReadWholeFile(file, 6, &text) == FileRead::kUnreadable && text.empty());
  CHECK(ReadWholeFile(write("empty.txt", ""), 100, &text) == FileRead::kOk && text.empty());
#if defined(_WIN32)
  HANDLE h = CreateFileW(file.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  CHECK(h != INVALID_HANDLE_VALUE);
  CHECK(ReadWholeFile(file, 100, &text) == FileRead::kUnreadable);
  CHECK(ReadWholeFile(file, 100, &text, Share::kAnyone) == FileRead::kOk && text == bytes);
  CloseHandle(h);
#endif
  std::error_code ec;
  fs::remove_all(dir, ec);
}

static void TestMemory() {
  constexpr size_t kPage = Pages::kPage;
  Pages m(5);  // 0 writable, 1 read-only, 2 no access, 3 never committed, 4 writable
  m.Commit(0, Pages::kWrite), m.Commit(1, Pages::kRead), m.Commit(2, Pages::kNone), m.Commit(4, Pages::kWrite);
  uint8_t* const p = m.at;

  CHECK(!Readable(nullptr, 4));
  CHECK(Readable(p, 1) && Readable(p, kPage) && Readable(p + 5, kPage - 5) && Readable(p + kPage, kPage));
  CHECK(!Readable(p + kPage, kPage + 1) && !Readable(p + 2 * kPage - 2, 4));
  CHECK(!Readable(p + 2 * kPage, 1) && !Readable(p + 3 * kPage, 1) && !Readable(p + 3 * kPage + 100, 4));
  CHECK(Readable(p + 4 * kPage, kPage));

  // GuestReadable: the same answers for a guest address, but two protections side by side are fine
  constexpr uint32_t kAt = 0x82000000u;
  const auto guest = [&](size_t off, uint32_t n) {
    return GuestReadable(p + off, kAt + static_cast<uint32_t>(off), n);
  };
  CHECK(!GuestReadable(nullptr, kAt, 4));
  CHECK(guest(0, 0) && guest(0, 1) && guest(0, kPage) && guest(5, kPage - 5) && guest(kPage, kPage));
  CHECK(guest(0, 2 * kPage) && guest(kPage - 2, 4) && guest(5, 2 * kPage - 5));
  CHECK(!guest(kPage, kPage + 1) && !guest(2 * kPage - 2, 4) && !guest(5, 2 * kPage - 4));
  CHECK(!guest(2 * kPage, 1) && !guest(3 * kPage, 1) && !guest(3 * kPage + 100, 4) && !guest(3 * kPage, 0));
  CHECK(guest(4 * kPage, kPage) && !guest(0, 5 * kPage));
  // (addresses never touched, whatever the host has there)
  CHECK(!GuestReadable(p, 0, 4) && !GuestReadable(p, 0xFFFC, 4) && GuestReadable(p, 0x10000, 4));
  CHECK(GuestReadable(p, 0x7EFFFFFC, 4) && !GuestReadable(p, 0x7EFFFFFC, 5) && !GuestReadable(p, 0x7FFFFFFC, 4));
  CHECK(GuestReadable(p, 0x80000000, 4) && GuestReadable(p, 0xFFFFFFFC, 4) && !GuestReadable(p, 0xFFFFFFFC, 5));

  std::memcpy(p, "\1\2\3\4\5\6\7\10", 8);
  uint32_t v = 0;
  CHECK(GuardedCopy(&v, p, 4) && v == 0x04030201);
  CHECK(GuardedCopy(&v, p + 1, 4) && v == 0x05040302);
  uint16_t h = 0;
  CHECK(GuardedCopy(&h, p + 2, 2) && h == 0x0403);
  uint8_t b = 0;
  CHECK(GuardedCopy(&b, p + 7, 1) && b == 8);
  v = 7;
  CHECK(!GuardedCopy(&v, p + 2 * kPage, 4) && !GuardedCopy(&v, p + 3 * kPage, 4) && v == 7);
  v = 0x11223344;
  CHECK(!GuardedCopy(p + 2 * kPage, &v, 4) && !GuardedCopy(p + 3 * kPage, &v, 4));
  CHECK(GuardedCopy(p + 8, &v, 4) && std::memcmp(p + 8, &v, 4) == 0);
#if defined(_WIN32)
  CHECK(!GuardedCopy(p + kPage, &v, 4));  // (a write to a read-only page)
#endif

  CHECK(MakePageWritable(p) == PageWrite::kOk);
  CHECK(MakePageWritable(p + kPage) == PageWrite::kOk);
  CHECK(GuardedCopy(p + kPage, &v, 4) && std::memcmp(p + kPage, &v, 4) == 0);
  CHECK(MakePageWritable(p + 3 * kPage) == PageWrite::kUnmapped);
}

static void TestConvert() {
  constexpr double kInf = std::numeric_limits<double>::infinity();
  // (the values the ports hand over: no NaN, nothing at or above the type's largest)
  const double all[] = {0.0, -0.0, 0.5, -0.5, 1.5, -1.5, 2.5, -2.5, 3.5, 0.49999999999999994, 1.0 - DBL_EPSILON, 1e9,
                        -1e9, 2147483646.5, -2147483647.5, -2147483648.0, DBL_MIN, -DBL_MIN};
  for (double d : all) {
    CHECK(TruncToInt32(d) == static_cast<int32_t>(d));
    CHECK(TruncToInt64(d) == static_cast<int64_t>(d));
    CHECK(RoundToInt64(d) == std::llrint(d));
  }
  CHECK(RoundToInt64(0.5) == 0 && RoundToInt64(1.5) == 2 && RoundToInt64(2.5) == 2 && RoundToInt64(-2.5) == -2);
  for (double d : {4503599627370497.5, 9223372036854774784.0, -9223372036854775808.0})
    CHECK(TruncToInt64(d) == static_cast<int64_t>(d) && RoundToInt64(d) == std::llrint(d));
  for (double d : {-2147483649.0, -1e300, -kInf}) CHECK(TruncToInt32(d) == INT_MIN);
#if defined(_WIN32)
  for (double d : {-1e300, -kInf, -9223372036854777856.0}) {
    CHECK(TruncToInt64(d) == _mm_cvttsd_si64(_mm_set_sd(d)) && TruncToInt64(d) == INT64_MIN);
    CHECK(RoundToInt64(d) == _mm_cvtsd_si64(_mm_set_sd(d)) && RoundToInt64(d) == INT64_MIN);
  }
#endif
}

// Files named in another case (nocase.h): through a made-up case-sensitive file system, then this one's
static void TestNoCase() {
  const std::map<std::string, std::vector<std::string>> files = {
      {"pkg", {"data", "Data2", "readme.txt"}},
      {"pkg/data", {"enemy", "player"}},
      {"pkg/data/enemy", {"P_Wpa9.opd", "p_both.opd", "P_BOTH.opd"}},
  };
  const auto key = [](const fs::path& p) {
    const auto u = p.generic_u8string();
    return std::string(u.begin(), u.end());
  };
  const auto names = [&](const fs::path& dir) {
    const auto it = files.find(key(dir));
    return it == files.end() ? std::vector<std::string>{} : it->second;
  };
  const auto exists = [&](const fs::path& p) {
    for (const auto& n : names(p.parent_path()))
      if (key(p.parent_path() / n) == key(p)) return true;
    return false;
  };
  const auto find = [&](const char* path) { return key(FindNoCase("pkg", path, exists, names)); };
  CHECK(find("data/enemy/p_wpa9.opd") == "pkg/data/enemy/P_Wpa9.opd");
  CHECK(find("DATA\\Enemy\\P_WPA9.OPD") == "pkg/data/enemy/P_Wpa9.opd");
  CHECK(find("data/enemy/P_Wpa9.opd") == "pkg/data/enemy/P_Wpa9.opd");
  CHECK(find("data/enemy/p_both.opd") == "pkg/data/enemy/p_both.opd");  // (as it is spelled, when that is there)
  CHECK(find("data/enemy/P_Both.opd") == "pkg/data/enemy/P_BOTH.opd");  // (else the first in byte order)
  CHECK(find("data/enemy/p_none.opd") == "pkg/data/enemy/p_none.opd" && !exists(find("data/enemy/p_none.opd")));
  CHECK(find("data/nowhere/P_Wpa9.opd") == "pkg/data/nowhere/P_Wpa9.opd");
  CHECK(find("data//enemy/p_wpa9.opd") == "pkg/data/enemy/P_Wpa9.opd");
  CHECK(find("") == "pkg");

  const fs::path dir = fs::temp_directory_path() / ("openhod_nocase_" + std::to_string(ProcessId()));
  fs::create_directories(dir / "Data");
  std::ofstream(dir / "Data" / "P_Wpa9.opd") << "x";
  std::error_code ec;
  CHECK(fs::is_regular_file(FindFileNoCase(dir, "data/p_wpa9.opd"), ec));
  CHECK(!fs::exists(FindFileNoCase(dir, "data/p_wpa8.opd"), ec));
  fs::remove_all(dir, ec);
}

// The running build of a library (librarybuild.h)
static void TestLibraryBuild() {
  // two notes: another one first (a 5 byte value, padded), then the linker's build id
  const uint8_t notes[] = {4, 0, 0, 0, 5, 0, 0, 0, 1, 0, 0, 0, 'A', 'B', 'C', 0, 1, 2, 3, 4, 5, 0, 0, 0,
                           4, 0, 0, 0, 4, 0, 0, 0, 3, 0, 0, 0, 'G', 'N', 'U', 0, 0xDE, 0xAD, 0x0B, 0x01};
  CHECK(BuildIdInNotes(notes, sizeof notes, 4) == "id:dead0b01");
  CHECK(BuildIdInNotes(notes, 24, 4).empty() && BuildIdInNotes(notes, sizeof notes - 1, 4).empty());
  CHECK(BuildIdInNotes(notes, 0, 4).empty() && BuildIdInNotes(notes, 11, 4).empty());
  const uint8_t huge[] = {0xFC, 0xFF, 0xFF, 0xFF, 4, 0, 0, 0, 3, 0, 0, 0, 'G', 'N', 'U', 0};
  CHECK(BuildIdInNotes(huge, sizeof huge, 4).empty());
  const LibraryBuild none = LoadedLibraryBuild("openhod_no_such_library.dll");
  CHECK(!none.time_stamp && !none.image_size && none.id.empty());
#if defined(_WIN32)
  const LibraryBuild k = LoadedLibraryBuild("kernel32.dll");
  CHECK(k.image_size && k.id.empty());
#endif
  CHECK(!openhod::ProgramExport("openhod_no_such_export"));
}

// Files whose full path has 260 characters and more (longpaths.h): refused before the mark, everything after it. A real
// folder under %TEMP%; this program has no manifest, as the game.
static void TestLongPaths() {
  std::error_code ec;
  const fs::path root = fs::temp_directory_path() / ("openhod_long_" + std::to_string(ProcessId()));
  fs::path dir = root;
  while (dir.native().size() < 300) dir /= "a folder name of some length";
  const fs::path file = dir / "data.bin";
#if defined(_WIN32)
  CHECK(!LongPathsOn());
  CHECK(!LongPathNote(file).empty() && LongPathNote(root).empty());
  fs::create_directories(dir, ec);
  CHECK(ec && !fs::exists(dir));
#endif
  CHECK(EnableLongPaths() && LongPathsOn() && EnableLongPaths());
  CHECK(LongPathNote(file).empty());
  ec.clear();
  fs::create_directories(dir, ec);
  CHECK(!ec);
  std::ofstream(file, std::ios::binary) << "long";
  std::string text;
  CHECK(ReadWholeFile(file, 100, &text) == FileRead::kOk && text == "long");
  CHECK(ReadWholeFile(Utf8Path(file.generic_string()), 100, &text) == FileRead::kOk);  // (with "/", as the SDK joins them)
  CHECK(fs::is_regular_file(FindFileNoCase(root, fs::relative(dir, root).generic_string() + "/DATA.bin"), ec));
  fs::rename(file, dir / "moved.bin", ec);
  CHECK(!ec && fs::file_size(dir / "moved.bin", ec) == 4);
  int seen = 0;
  for (const auto& e : fs::recursive_directory_iterator(root, ec)) seen += e.is_regular_file(ec);
  CHECK(seen == 1);
  // (No DLL is loaded here: one of Windows' own, without a manifest, loads from any length and says nothing about the
  // module DLLs. The SDK's test of DynamicLibrary has one with a manifest.)
  fs::remove_all(root, ec);
  CHECK(!fs::exists(root));
}

int main() {
  TestEnv();
  TestNoCase();
  TestLibraryBuild();
  TestLongPaths();
  TestFiles();
  TestMemory();
  TestConvert();
  std::string why;
  CHECK(!OpenProgram(fs::temp_directory_path() / "openhod_no_such_program.exe", &why) && !why.empty());
  std::printf("test_platform: %d checks, %d failures\n", g_checks, g_failed);
  std::fflush(stdout);   // (threads ShellExecuteEx left behind can end the process before the C library writes this out)
  return g_failed ? 1 : 0;
}
