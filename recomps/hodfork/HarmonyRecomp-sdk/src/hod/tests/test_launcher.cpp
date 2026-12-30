// OpenHoD started without HoD Tools: openhod.json's tools_dir and the launcher picked from it (src/hod/launcher.h).
#include <cstdio>
#include <set>
#include <string>

#include "../launcher.h"
#include "../platform/shell.h"

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond, what)                                  \
  do {                                                     \
    ++g_checks;                                            \
    if (!(cond)) {                                         \
      ++g_failures;                                        \
      std::printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                      \
  } while (0)

using hod::launcher::PickLauncher;
using hod::launcher::ToolsDirFromStamp;
namespace fs = std::filesystem;

#if defined(_WIN32)
static void TestSystem() {
  // tools_dir
  CHECK(ToolsDirFromStamp(R"({"version": "0.6.0-hod.1", "tools_dir": "C:\\Games\\HoD Tools"})") ==
            fs::path(L"C:\\Games\\HoD Tools"),
        "an absolute tools_dir is read");
  CHECK(ToolsDirFromStamp(R"({"tools_dir": "C:/Games/HoD Tools/"})").lexically_normal() ==
            fs::path(L"C:/Games/HoD Tools/").lexically_normal(),
        "forward slashes are fine");
  CHECK(ToolsDirFromStamp(R"({"version": "1"})").empty(), "no tools_dir: empty");
  CHECK(ToolsDirFromStamp(R"({"tools_dir": ""})").empty(), "an empty tools_dir: empty");
  CHECK(ToolsDirFromStamp(R"({"tools_dir": 5})").empty(), "a tools_dir that isn't text: empty");
  CHECK(ToolsDirFromStamp(R"({"tools_dir": "HoD Tools"})").empty(), "a relative tools_dir: empty");
  CHECK(ToolsDirFromStamp(R"({"tools_dir": "\\HoD Tools"})").empty(), "a drive-relative tools_dir: empty");
  CHECK(ToolsDirFromStamp(R"({"tools_dir": "C:\\x"})") == fs::path("C:/x").lexically_normal().make_preferred(),
        "a short one is read");
  CHECK(ToolsDirFromStamp(R"({"tools_dir": "C:\\Spiele\\H\u00f6D \ud83e\udd87"})") ==
            fs::path(u8"C:\\Spiele\\H\u00f6D \U0001F987"),
        "escaped non-ASCII (Python's json.dump) comes back as the same folder");

  // the launcher
  const fs::path dir = L"C:\\Games\\HoD Tools";
  auto only = [](std::set<std::wstring> present) {
    return [present](const fs::path& p) { return present.count(p.filename().wstring()) != 0; };
  };
  CHECK(PickLauncher(dir, only({L"HoD Tools.exe", L"HoD Mod Loader.cmd", L"start-modloader.cmd"})) ==
            dir / "HoD Tools.exe",
        "the window first");
  CHECK(PickLauncher(dir, only({L"HoD Mod Loader.cmd", L"start-modloader.cmd"})) == dir / "HoD Mod Loader.cmd",
        "then the package's .cmd");
  CHECK(PickLauncher(dir, only({L"start-modloader.cmd"})) == dir / "start-modloader.cmd", "then the checkout's");
}
#else
static void TestSystem() {
  CHECK(ToolsDirFromStamp(R"({"tools_dir": "/home/a/HoD T\u00f6ols/"})").parent_path() ==
            fs::path(u8"/home/a/HoD T\u00f6ols"),
        "an absolute tools_dir is read");
  CHECK(ToolsDirFromStamp(R"({"tools_dir": "C:\\Games\\HoD Tools"})").empty(), "a Windows folder: empty");
  const fs::path dir = "/home/a/HoD Tools";
  auto only = [](std::set<std::string> present) {
    return [present](const fs::path& p) { return present.count(p.filename().string()) != 0; };
  };
  CHECK(PickLauncher(dir, only({"HoD Tools.exe", "start-modloader.cmd", "start-modloader.sh"})) ==
            dir / "start-modloader.sh",
        "the start script, never a Windows program");
  CHECK(PickLauncher(dir, only({"HoD Tools.exe"})).empty(), "Windows programs only: empty");
#if !defined(__ANDROID__)
  // (a script in a folder with a space writes where it ran; it outlives nothing here, so wait for the file)
  std::error_code ec;
  const fs::path work = fs::temp_directory_path() / ("hod launcher " + std::to_string(getpid()));
  fs::create_directories(work, ec);
  const fs::path script = work / "start-modloader.sh";
  if (std::FILE* f = std::fopen(script.c_str(), "wb")) {
    std::fputs("pwd > out.tmp\nmv out.tmp out.txt\n", f);
    std::fclose(f);
  }
  std::string why;
  CHECK(hod::platform::OpenProgram(script, &why), "a script opens");
  for (int i = 0; i < 100 && !fs::exists(work / "out.txt", ec); i++) usleep(50000);
  std::string text;
  if (std::FILE* f = std::fopen((work / "out.txt").c_str(), "rb")) {
    char buf[4096];
    text.assign(buf, std::fread(buf, 1, sizeof buf, f));
    std::fclose(f);
  }
  CHECK(!text.empty() && fs::equivalent(text.substr(0, text.find('\n')), work, ec), "in its own folder");
  fs::remove_all(work, ec);
#endif
}
#endif

int main() {
  TestSystem();
  CHECK(ToolsDirFromStamp(R"({"tools_dir": "C:\\x",)").empty(), "bad JSON: empty");
  CHECK(ToolsDirFromStamp("").empty(), "an empty file: empty");
  CHECK(ToolsDirFromStamp(R"(["C:\\x"])").empty(), "not an object: empty");
  // (saved in the ANSI code page by an editor; F6 ended the game)
  CHECK(ToolsDirFromStamp("{\"tools_dir\": \"C:\\\\Spiele\\\\H\xF6" "D\"}").empty(), "a tools_dir that isn't UTF-8: empty");
  CHECK(PickLauncher("x", [](const fs::path&) { return false; }).empty(), "none there: empty");
  CHECK(PickLauncher(fs::path(), [](const fs::path&) { return true; }).empty(), "no folder: empty");

  std::printf("%d checks, %d failed\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
