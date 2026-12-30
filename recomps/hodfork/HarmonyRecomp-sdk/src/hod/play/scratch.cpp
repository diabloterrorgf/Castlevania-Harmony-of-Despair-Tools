// OpenHoD direct play: the scratch save (scratch.h).
#include "scratch.h"

#include "../platform/platform.h"

#include <atomic>
#include <system_error>

#if defined(_WIN32)
#include <process.h>
#else
#include <unistd.h>
#endif

namespace hod::play::scratch {

namespace fs = std::filesystem;

namespace {

// The game's profile (the SDK's offline profile) and title, as in src/saves.cpp.
constexpr const char* kProfile = "B13EBABEBABEBABE";
constexpr const char* kTitle = "58410A7A";
constexpr const char* kSavedGames = "00000001";   // XContentType kSavedGame
constexpr const char* kHeaders = "Headers";
constexpr const char* kAchievementsDir = "achievements";
constexpr const char* kAchievementsFile = "58410A7A.toml";

std::atomic<Mode> g_mode{Mode::kReal};

// Copies a folder's tree when it exists (false + *why on an error).
bool CopyTree(const fs::path& from, const fs::path& to, bool* copied, std::string* why) {
  std::error_code ec;
  *copied = false;
  if (!fs::is_directory(from, ec)) return true;
  fs::create_directories(to, ec);
  if (ec) {
    *why = "could not make " + platform::PathUtf8(to) + ": " + ec.message();
    return false;
  }
  fs::copy(from, to, fs::copy_options::recursive | fs::copy_options::overwrite_existing, ec);
  if (ec) {
    *why = "could not copy " + platform::PathUtf8(from) + ": " + ec.message();
    return false;
  }
  *copied = true;
  return true;
}

}  // namespace

bool ParseMode(const std::string& text, Mode* out, std::string* why) {
  if (text.empty() || text == "real") {
    *out = Mode::kReal;
    return true;
  }
  if (text == "scratch") {
    *out = Mode::kScratch;
    return true;
  }
  *why = "save is real or scratch, not \"" + text + "\"";
  return false;
}

Paths PlanPaths(const fs::path& user_root, uint32_t process_id) {
  Paths p;
  p.root = user_root / "scratch" / ("play-" + std::to_string(process_id));
  p.saves_from = user_root / kProfile / kTitle / kSavedGames;
  p.saves_to = p.root / kProfile / kTitle / kSavedGames;
  p.headers_from = user_root / kProfile / kTitle / kHeaders / kSavedGames;
  p.headers_to = p.root / kProfile / kTitle / kHeaders / kSavedGames;
  p.achievements_from = user_root / kAchievementsDir / kAchievementsFile;
  p.achievements_to = p.root / kAchievementsDir / kAchievementsFile;
  return p;
}

std::string Seed(const Paths& p, bool* seeded) {
  *seeded = false;
  std::error_code ec;
  fs::remove_all(p.root, ec);
  if (ec) return "could not clear " + platform::PathUtf8(p.root) + ": " + ec.message();
  fs::create_directories(p.root, ec);
  if (ec) return "could not make " + platform::PathUtf8(p.root) + ": " + ec.message();
  std::string why;
  bool saves = false, headers = false;
  bool ok = CopyTree(p.saves_from, p.saves_to, &saves, &why) && CopyTree(p.headers_from, p.headers_to, &headers, &why);
  if (ok && fs::is_regular_file(p.achievements_from, ec)) {
    fs::create_directories(p.achievements_to.parent_path(), ec);
    if (!ec) fs::copy_file(p.achievements_from, p.achievements_to, fs::copy_options::overwrite_existing, ec);
    if (ec) {
      why = "could not copy " + platform::PathUtf8(p.achievements_from) + ": " + ec.message();
      ok = false;
    }
  }
  if (!ok) {
    Remove(p);
    return why;
  }
  *seeded = saves;
  return {};
}

uint32_t ThisProcessId() {
#if defined(_WIN32)
  return static_cast<uint32_t>(_getpid());
#else
  return static_cast<uint32_t>(getpid());
#endif
}

void Remove(const Paths& p) {
  std::error_code ec;
  fs::remove_all(p.root, ec);
}

void SetStartMode(Mode m) { g_mode.store(m, std::memory_order_release); }
Mode StartMode() { return g_mode.load(std::memory_order_acquire); }

std::string CheckSaveArg(const std::string& asked, Mode start) {
  if (asked.empty()) return {};
  Mode m = Mode::kReal;
  std::string why;
  if (!ParseMode(asked, &m, &why)) return why;
  if (m == start) return {};
  if (m == Mode::kScratch)
    return "a scratch play needs a start with --play.save=scratch (this start plays on the player's save)";
  return "this start plays on a scratch save (--play.save=scratch): restart without it for the player's save";
}

}  // namespace hod::play::scratch
