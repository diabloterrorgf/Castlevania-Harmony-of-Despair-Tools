// openhod: the start reads the names of the files beside the game (dlc.cpp HostLibraries, LibraryFileOf; cut out by
// cut_text.py) also when one is outside the Windows code page (B-fork-unicode-file-name-crash: path::string() throws for it
// on a Western Windows). A Windows whose code page is UTF-8 has no such name: there the old code passes too.
#include <cstdio>
#include <exception>
#include <filesystem>
#include <fstream>
#include <set>
#include <string>
#include <system_error>

#include <process.h>

#include <rex/platform/file.h>
#include <rex/string/text.h>

static std::filesystem::path g_folder;
static std::filesystem::path OwnLibraryFolder() { return g_folder; }
static const std::string kLibraryPrefix = "harmonyrecomp_";
#include "host_names.inc"

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

int main() {
  namespace fs = std::filesystem;
  g_folder = fs::temp_directory_path() / ("openhod_names_" + std::to_string(::_getpid()));
  std::error_code ec;
  fs::remove_all(g_folder, ec);
  fs::create_directories(g_folder);
  std::ofstream(g_folder / L"\u30E1\u30E2.txt") << "x";
  std::ofstream(g_folder / L"HarmonyRecomp_Bat.DLL") << "x";
  try {
    const std::set<std::string> names = HostLibraries();
    CHECK(names.count("\xE3\x83\xA1\xE3\x83\xA2.txt") == 1);
    CHECK(names.count("harmonyrecomp_bat.dll") == 1);
#if defined(_WIN32)
    CHECK(LibraryFileOf(L"dll/enemy/\u30E1 1.dll") == "harmonyrecomp_\xE3\x83\xA1_1.dll");
#else
    CHECK(LibraryFileOf(L"dll/enemy/\u30E1 1.dll") == "libharmonyrecomp_\xE3\x83\xA1_1.so");
#endif
  } catch (const std::exception& e) {
    std::printf("FAIL: a file name stopped the start: %s\n", e.what());
    ++g_failures;
  }
  fs::remove_all(g_folder, ec);
  std::printf("test_host_names: %d failed\n", g_failures);
  return g_failures ? 1 : 0;
}
