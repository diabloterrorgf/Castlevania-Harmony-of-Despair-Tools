// Direct play's scratch save (src/hod/play/scratch.h): the mode, the paths, seeding a copy from a made-up user data
// folder, and the game API's save argument. Run by run_tests.cmd. Every file is made under %TEMP%.
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>

#include "../play/scratch.h"

namespace fs = std::filesystem;
using namespace hod::play::scratch;

namespace {

int g_fail = 0;
#define CHECK(c)                                                      \
  do {                                                                \
    if (!(c)) {                                                       \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);        \
      ++g_fail;                                                       \
    }                                                                 \
  } while (0)

void WriteFile(const fs::path& p, const std::string& text) {
  fs::create_directories(p.parent_path());
  std::ofstream(p, std::ios::binary) << text;
}

std::string ReadFile(const fs::path& p) {
  std::ifstream f(p, std::ios::binary);
  return std::string(std::istreambuf_iterator<char>(f), {});
}

void TestMode() {
  Mode m = Mode::kScratch;
  std::string why;
  CHECK(ParseMode("", &m, &why) && m == Mode::kReal);
  CHECK(ParseMode("real", &m, &why) && m == Mode::kReal);
  CHECK(ParseMode("scratch", &m, &why) && m == Mode::kScratch);
  CHECK(!ParseMode("Scratch!", &m, &why) && !why.empty());

  CHECK(CheckSaveArg("", Mode::kReal).empty());
  CHECK(CheckSaveArg("", Mode::kScratch).empty());
  CHECK(CheckSaveArg("real", Mode::kReal).empty());
  CHECK(CheckSaveArg("scratch", Mode::kScratch).empty());
  CHECK(CheckSaveArg("scratch", Mode::kReal).find("--play.save=scratch") != std::string::npos);
  CHECK(!CheckSaveArg("real", Mode::kScratch).empty());
  CHECK(!CheckSaveArg("bogus", Mode::kReal).empty());

  CHECK(StartMode() == Mode::kReal);
  SetStartMode(Mode::kScratch);
  CHECK(StartMode() == Mode::kScratch);
  SetStartMode(Mode::kReal);
  CHECK(ThisProcessId() != 0);
}

void TestPaths() {
  const Paths p = PlanPaths(fs::path("U"), 42);
  CHECK(p.root == fs::path("U") / "scratch" / "play-42");
  CHECK(p.saves_from == fs::path("U") / "B13EBABEBABEBABE" / "58410A7A" / "00000001");
  CHECK(p.saves_to == p.root / "B13EBABEBABEBABE" / "58410A7A" / "00000001");
  CHECK(p.headers_from == fs::path("U") / "B13EBABEBABEBABE" / "58410A7A" / "Headers" / "00000001");
  CHECK(p.headers_to == p.root / "B13EBABEBABEBABE" / "58410A7A" / "Headers" / "00000001");
  CHECK(p.achievements_from == fs::path("U") / "achievements" / "58410A7A.toml");
  CHECK(p.achievements_to == p.root / "achievements" / "58410A7A.toml");
}

void TestSeed(const fs::path& tmp) {
  // A player with a save, a replay, headers and unlocks; plus a DLC package (another content type) that is not copied.
  const fs::path user = tmp / "user";
  const Paths p = PlanPaths(user, 7);
  const fs::path save = p.saves_from / "dchd_savedata" / "savedata.dat";
  WriteFile(save, "SAVE-BYTES");
  WriteFile(p.saves_from / "replay000" / "replay.dat", "REPLAY");
  WriteFile(p.headers_from / "dchd_savedata.header", "HEADER");
  WriteFile(p.achievements_from, "[[unlocked]]\n");
  WriteFile(user / "0000000000000000" / "58410A7A" / "00000002" / "dlc" / "x.bin", "DLC");
  // a left-over root of the same process id is replaced
  WriteFile(p.root / "stale.txt", "old");

  bool seeded = false;
  CHECK(Seed(p, &seeded).empty());
  CHECK(seeded);
  CHECK(ReadFile(p.saves_to / "dchd_savedata" / "savedata.dat") == "SAVE-BYTES");
  CHECK(ReadFile(p.saves_to / "replay000" / "replay.dat") == "REPLAY");
  CHECK(ReadFile(p.headers_to / "dchd_savedata.header") == "HEADER");
  CHECK(ReadFile(p.achievements_to) == "[[unlocked]]\n");
  CHECK(!fs::exists(p.root / "stale.txt"));
  CHECK(!fs::exists(p.root / "0000000000000000"));

  // Writing to the copy leaves the player's save as it was.
  WriteFile(p.saves_to / "dchd_savedata" / "savedata.dat", "CHANGED");
  CHECK(ReadFile(save) == "SAVE-BYTES");

  Remove(p);
  CHECK(!fs::exists(p.root));
  CHECK(ReadFile(save) == "SAVE-BYTES");
}

void TestSeedNoSave(const fs::path& tmp) {
  // A first start: nothing to copy; the root is still made (the title asks to create a save there).
  const Paths p = PlanPaths(tmp / "empty_user", 8);
  bool seeded = true;
  CHECK(Seed(p, &seeded).empty());
  CHECK(!seeded);
  CHECK(fs::is_directory(p.root));
  CHECK(!fs::exists(p.achievements_to));
  Remove(p);
  CHECK(!fs::exists(p.root));
}

void TestSeedFails(const fs::path& tmp) {
  // The scratch root's parent is a file: Seed says why and leaves nothing.
  const fs::path user = tmp / "blocked_user";
  WriteFile(user / "scratch", "a file, not a folder");
  const Paths p = PlanPaths(user, 9);
  bool seeded = true;
  CHECK(!Seed(p, &seeded).empty());
  CHECK(!seeded);
  CHECK(!fs::is_directory(p.root));
}

}  // namespace

int main() {
  const fs::path tmp = fs::temp_directory_path() / ("hodfork_scratch_test_" + std::to_string(ThisProcessId()));
  std::error_code ec;
  fs::remove_all(tmp, ec);
  fs::create_directories(tmp);
  TestMode();
  TestPaths();
  TestSeed(tmp);
  TestSeedNoSave(tmp);
  TestSeedFails(tmp);
  fs::remove_all(tmp, ec);
  if (g_fail) {
    std::printf("test_play_scratch: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_play_scratch: OK\n");
  return 0;
}
