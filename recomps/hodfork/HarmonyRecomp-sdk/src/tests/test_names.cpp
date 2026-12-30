// OpenHoD: offline test of the program's names and what it takes over from the old ones (names.h).
// Build and run: src\tests\run_tests.cmd (no game files, no SDK needed). Argument: a work folder.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <thread>
#include <vector>

#include "../names.h"

using namespace harmony::names;
namespace fs = std::filesystem;

static int g_failures = 0;

#define CHECK(cond)                                                    \
  do {                                                                 \
    if (!(cond)) {                                                     \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);      \
      ++g_failures;                                                    \
    }                                                                  \
  } while (0)

static void Put(const fs::path& p, const std::string& text) {
  fs::create_directories(p.parent_path());
  std::ofstream(p, std::ios::binary | std::ios::trunc) << text;
}

static std::string Read(const fs::path& p) {
  std::ifstream in(p, std::ios::binary);
  return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

static size_t Entries(const fs::path& p) {
  return size_t(std::distance(fs::directory_iterator(p), fs::directory_iterator()));
}

static void TestSettings(const fs::path& work) {
  const fs::path dir = work / fs::path(u8"\u30BB game \u00FC"), kept = dir / "harmonyrecomp.toml.old";
  fs::create_directories(dir);
  CHECK(SettingsIn(dir) == dir / kSettings);
  CHECK(TakeSettings(dir, dir / kSettings).empty() && Entries(dir) == 0);
  Put(dir / kOldSettings, "[ui]\r\nfullscreen = true\r\n");
  CHECK(SettingsIn(dir) == dir / kOldSettings);
  CHECK(TakeSettings(dir, dir / kSettings).find("kept as harmonyrecomp.toml.old") != std::string::npos);
  CHECK(Read(dir / kSettings) == "[ui]\r\nfullscreen = true\r\n" && Read(kept) == Read(dir / kSettings));
  CHECK(!fs::exists(dir / kOldSettings) && Entries(dir) == 2 && SettingsIn(dir) == dir / kSettings);
  // once: a player who deletes the file to start afresh does not get the old one back
  fs::remove(dir / kSettings);
  CHECK(TakeSettings(dir, dir / kSettings).empty() && !fs::exists(dir / kSettings));
  // a new file is never written over
  Put(dir / kSettings, "new");
  Put(dir / kOldSettings, "old");
  CHECK(TakeSettings(dir, dir / kSettings).empty() && Read(dir / kSettings) == "new" && Read(dir / kOldSettings) == "old");
  // the settings go to another folder than the program's: the file beside the program is only read
  const fs::path other = work / "roaming" / kApp / kSettings;
  CHECK(!TakeSettings(dir, other).empty() && Read(other) == "old" && Read(dir / kOldSettings) == "old");
  // it can't be copied: said, and the old file stays the one to use
  Put(work / "blocked", "a file in the folder's place");
  bool failed = false;
  CHECK(!TakeSettings(dir, work / "blocked" / kSettings, &failed).empty() && failed && Read(dir / kOldSettings) == "old");
  failed = false;
  CHECK(!TakeSettings(dir, work / "roaming2" / kSettings, &failed).empty() && !failed);
  // read-only, as a copy from a CD
  const fs::path cd = work / "cd";
  Put(cd / kOldSettings, "cd");
  fs::permissions(cd / kOldSettings, fs::perms::owner_write, fs::perm_options::remove);
  CHECK(!TakeSettings(cd, cd / kSettings).empty() && Read(cd / kSettings) == "cd");
  Put(cd / kSettings, "written");
  CHECK(Read(cd / kSettings) == "written");
  fs::permissions(cd / "harmonyrecomp.toml.old", fs::perms::owner_write, fs::perm_options::add);
}

static void TestSaves(const fs::path& work) {
  const fs::path docs = work / "docs", save = fs::path("B13EBABEBABEBABE") / "58410A7A" / "00000001" / "savedata.dat";
  std::string error;
  fs::create_directories(docs);
  CHECK(SaveFolderIn(docs) == docs / kSaves && TakeSaves(docs, &error) == docs / kSaves && Entries(docs) == 0);
  Put(docs / kOldApp / "cache" / "shaders.bin", "c");
  CHECK(SaveFolderIn(docs) == docs / kSaves);  // (a cache alone is nothing)
  Put(docs / kOldApp / save, "my save");
  Put(docs / kOldApp / "note.txt", "n");
  Put(docs / kSaves / "cache" / "a.bin", "a");
  CHECK(SaveFolderIn(docs) == docs / kOldApp);
  CHECK(TakeSaves(docs, &error) == docs / kSaves && error.empty());
  CHECK(Read(docs / kSaves / save) == "my save" && Read(docs / kSaves / "note.txt") == "n" && Entries(docs) == 2);
  CHECK(Read(docs / kOldApp / save) == "my save" && fs::exists(docs / kOldApp / "cache" / "shaders.bin"));
  // once
  Put(docs / kOldApp / save, "played with an older OpenHoD");
  CHECK(TakeSaves(docs, &error) == docs / kSaves && Read(docs / kSaves / save) == "my save");
  // it can't be done: the old folder is used, whole, and nothing half is left
  const fs::path bad = work / "bad";
  Put(bad / kOldApp / save, "s");
  Put(bad / kSaves, "a file with the folder's name");
  CHECK(TakeSaves(bad, &error) == bad / kOldApp && !error.empty() && Read(bad / kOldApp / save) == "s" && Entries(bad) == 2);
  // Documents\OpenHoD is no save folder: the game may be in it, and is left alone
  const fs::path game = work / "game";
  Put(game / kOldApp / save, "s");
  Put(game / kApp / "openhod.json", "{}");
  Put(game / kApp / "user" / save, "beside");
  error.clear();
  CHECK(std::string(kSaves) != kApp && TakeSaves(game, &error) == game / kSaves && error.empty() && Read(game / kSaves / save) == "s");
  CHECK(Entries(game) == 3 && Entries(game / kApp) == 2);
  // other files in the new folder: the old saves are used on, and those files are left alone
  const fs::path junk = work / "junk";
  Put(junk / kOldApp / save, "s");
  Put(junk / kSaves / "download.zip", "z");
  CHECK(SaveFolderIn(junk) == junk / kOldApp && TakeSaves(junk, &error) == junk / kOldApp && !error.empty());
  CHECK(Entries(junk) == 2 && Entries(junk / kSaves) == 1);
  Put(junk / kSaves / save, "a save after all");
  CHECK(SaveFolderIn(junk) == junk / kSaves);
  // files that are no save in the old one, too
  Put(work / "other" / kOldApp / "readme.txt", "r");
  CHECK(SaveFolderIn(work / "other") == work / "other" / kSaves);
  // the game and saves in one old folder: the saves are taken, the game is not
  for (const char* name : {kApp, kOldApp}) {
    const fs::path was = work / "was" / name;
    Put(was / name / "openhod.json", "{}");
    Put(was / name / "assets" / "default.xex", "x");
    CHECK(SaveFolderIn(was) == was / kSaves);
    Put(was / name / save, "s");
    Put(was / name / "hodmods" / "numbers.json", "n");
    error.clear();
    CHECK(SaveFolderIn(was) == was / name && TakeSaves(was, &error) == was / kSaves && error.empty() && Entries(was) == 2);
    CHECK(Entries(was / kSaves) == 2 && Read(was / kSaves / save) == "s" && Read(was / kSaves / "hodmods" / "numbers.json") == "n");
    CHECK(Entries(was / name) == 4);
  }
  // the test builds' folder before the older one
  const fs::path both = work / "both";
  Put(both / kOldApp / save, "older");
  Put(both / kApp / save, "newer");
  CHECK(TakeSaves(both, &error) == both / kSaves && Read(both / kSaves / save) == "newer" && Entries(both) == 3);
#ifdef _WIN32
  // a file of the fresh copy is held for a moment, as a virus scanner does: it is tried again
  const fs::path held = work / "held";
  for (int i = 0; i < 300; ++i) Put(held / kOldApp / "0000000000000000" / "58410A7A" / std::to_string(i), std::string(5000, 'x'));
  std::atomic<bool> caught{false}, over{false};
  std::jthread scanner([&] {
    while (!over && !caught) {
      std::error_code ec;
      for (fs::directory_iterator it(held, ec), end; !ec && it != end; it.increment(ec)) {
        if (it->path().filename().string().find(".part-") == std::string::npos) continue;
        std::ifstream in(it->path() / "0000000000000000" / "58410A7A" / "0", std::ios::binary);  // (open: its folder can't be renamed)
        if (!in) continue;
        caught = true;
        std::this_thread::sleep_for(std::chrono::milliseconds(900));
        break;
      }
    }
  });
  error.clear();
  const fs::path got = TakeSaves(held, &error);
  over = true;
  scanner.join();
  CHECK(caught && got == held / kSaves && error.empty() && Entries(held) == 2 && Entries(held / kSaves / "0000000000000000" / "58410A7A") == 300);
#endif
  // several copies started together (HoD Tools' instances)
  const fs::path many = work / "many", pack = fs::path("0000000000000000") / "58410A7A";
  for (int i = 0; i < 40; ++i) Put(many / kOldApp / pack / std::to_string(i), std::string(20000, char('a' + i % 26)));
  std::vector<fs::path> used(6);
  {
    std::vector<std::jthread> starts;
    for (auto& u : used) starts.emplace_back([&u, &many] { std::string why; u = TakeSaves(many, &why); });
  }
  for (const auto& u : used) CHECK(u == many / kSaves);
  CHECK(Entries(many) == 2 && Entries(many / kSaves / pack) == 40 && fs::file_size(many / kSaves / pack / "39") == 20000);
}

int main(int argc, char** argv) {
  if (argc < 2) return std::printf("usage: test_names WORK\n"), 2;
  const fs::path work = fs::absolute(argv[1]);
  std::error_code ec;
  fs::remove_all(work, ec);
  CHECK(Title("1.0.0", "0.15.0") == "OpenHoD 1.0.0 [ReXGlue 0.15.0]");
  CHECK(Title("1.0.0-test.24", "0.15.0") == "OpenHoD 1.0.0-test.24 (test build) [ReXGlue 0.15.0]");
  CHECK(Title("dev", "") == "OpenHoD dev (test build)");
  TestSettings(work);
  TestSaves(work);
  fs::remove_all(work, ec);
  if (g_failures) return std::printf("%d check(s) failed\n", g_failures), 1;
  std::printf("the program's names: all checks passed\n");
  return 0;
}
