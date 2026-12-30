// Where title update 2 is found, and when its folder is laid over the game's (src/title_update.h).
#include <cstdio>
#include <fstream>

#include "../title_update.h"

namespace fs = std::filesystem;
using namespace harmony;
static int g_fail = 0, g_checks = 0;
#define CHECK(c) \
  do { ++g_checks; if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

int main() {
  const fs::path top = fs::temp_directory_path() / "openhod_test_title_update";
  std::error_code ec;
  fs::remove_all(top, ec);
  const fs::path game = top / "assets", update = top / "update", mine = top / "mine", none = top / "none";
  for (const auto& d : {game, update, mine}) fs::create_directories(d);
  const auto put = [](const fs::path& p) { std::ofstream(p) << "x"; };
  // no update anywhere
  CHECK(!TitleUpdateApplied(game, {}) && !LayUpdateOver(game, update, {}) && !LayUpdateOver(game, {}, {}) && !LayUpdateOver(game, none, {}));
  // in a folder of its own: only laying it over the game applies it
  put(update / "default.xexp");
  CHECK(!TitleUpdateApplied(game, {}) && LayUpdateOver(game, update, {}) && TitleUpdateApplied(game, update));
  // the player laid something else over the game: theirs stays, and counts only with an update in it
  CHECK(!LayUpdateOver(game, update, mine) && !TitleUpdateApplied(game, mine));
  put(mine / "default.xexp");
  CHECK(TitleUpdateApplied(game, mine));
  // no game: nothing
  CHECK(!TitleUpdateApplied({}, update) && !LayUpdateOver({}, update, {}));
  // copied over the game, as a build does: nothing to lay
  put(game / "default.xexp");
  CHECK(TitleUpdateApplied(game, {}) && !LayUpdateOver(game, update, {}));
  // a folder of that name is no update
  fs::remove(game / "default.xexp");
  fs::create_directory(game / "default.xexp");
  CHECK(!TitleUpdateApplied(game, {}));
  fs::remove_all(top, ec);
  std::printf("title update: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
