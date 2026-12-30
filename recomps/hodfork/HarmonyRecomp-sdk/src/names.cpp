// OpenHoD: the program's names, and what it takes over from the old ones (names.h).

#include "names.h"

#include <chrono>
#include <system_error>
#include <thread>

namespace harmony::names {
namespace {

namespace fs = std::filesystem;

std::string Utf8(const fs::path& path) {
  const std::u8string text = path.u8string();
  return std::string(text.begin(), text.end());
}

fs::path With(fs::path path, const char* suffix) {
  path += suffix;
  return path;
}

// A name beside `path` that no other start uses, so that two copies started together don't write into one file.
fs::path Unfinished(const fs::path& path) {
  const auto now = std::chrono::steady_clock::now().time_since_epoch().count();
  return With(path, (".part-" + std::to_string(now)).c_str());
}

// Whether anything is in a save folder but its cache, which is built anew.
bool HoldsAnything(const fs::path& folder) {
  std::error_code ec;
  for (fs::directory_iterator it(folder, ec), end; !ec && it != end; it.increment(ec)) {
    if (it->path().filename() != "cache") return true;
  }
  return false;
}

// Whether a copy of the game is in `folder`: every one has its stamp.
[[maybe_unused]] bool HasGame(const fs::path& folder) {
  std::error_code ec;
  return fs::exists(folder / "openhod.json", ec) || fs::exists(folder / "hodfork.json", ec);
}

// Whether `folder` is one of a save folder's that hold a save, DLC or an installed level: <player>/<this game's id>.
bool IsPlayer(const fs::path& folder) {
  std::error_code ec;
  return fs::is_directory(folder / "58410A7A", ec);
}

// Whether `folder` is a save folder in use.
bool InUse(const fs::path& folder) {
  std::error_code ec;
  for (fs::directory_iterator it(folder, ec), end; !ec && it != end; it.increment(ec)) {
    if (IsPlayer(it->path())) return true;
  }
  return false;
}

}  // namespace

fs::path SettingsIn(const fs::path& folder) {
  std::error_code ec;
  if (!fs::exists(folder / kSettings, ec) && fs::exists(folder / kOldSettings, ec)) return folder / kOldSettings;
  return folder / kSettings;
}

std::string TakeSettings(const fs::path& from, const fs::path& to, bool* failed) {
  std::error_code ec;
  const auto fail = [&](const std::string& why) {
    std::error_code none;
    if (failed) *failed = !fs::exists(to, none);  // (another start may have been faster)
    return Utf8(from / kOldSettings) + " could not be copied to " + Utf8(to) + ": " + why;
  };
  const fs::path old = from / kOldSettings;
  if (fs::exists(to, ec) || !fs::is_regular_file(old, ec)) return {};
  fs::create_directories(to.parent_path(), ec);
  const fs::path part = Unfinished(to);
  if (!fs::copy_file(old, part, ec) || ec) {
    const std::string why = ec.message();
    fs::remove(part, ec);
    return fail(why);
  }
  fs::permissions(part, fs::perms::owner_write, fs::perm_options::add, ec);
  fs::rename(part, to, ec);
  if (ec) {
    const std::string why = ec.message();
    fs::remove(part, ec);
    return fail(why);
  }
  std::string said = "settings taken over from " + Utf8(old);
  if (fs::equivalent(from, to.parent_path(), ec)) {
    const fs::path kept = With(old, ".old");
    fs::rename(old, kept, ec);
    said += ec ? " (which could not be renamed: " + ec.message() + ")" : ", kept as " + Utf8(kept.filename());
  }
  return said;
}

fs::path SaveFolderIn(const fs::path& parent) {
  if (InUse(parent / kSaves)) return parent / kSaves;
  for (const char* old : {kApp, kOldApp}) {
    if (InUse(parent / old)) return parent / old;
  }
  return parent / kSaves;
}

fs::path TakeSaves(const fs::path& parent, std::string* error) {
  const fs::path to = parent / kSaves, old = SaveFolderIn(parent);
  if (old == to) return to;
  std::error_code ec;
  if (fs::exists(to, ec) && !fs::is_directory(to, ec)) {  // (a rename would put the folder over it)
    *error = Utf8(to) + " is a file";
    return old;
  }
  if (HoldsAnything(to)) {
    *error = "other files are in " + Utf8(to);
    return old;
  }
#if defined(__ANDROID__)
  fs::remove(to, ec);  // (an empty one)
  fs::rename(old, to, ec);
  if (!ec) return to;
  *error = ec.message();
  return old;
#else
  const fs::path part = Unfinished(to);
  const bool game = HasGame(old);  // (then the saves alone: the players' folders and what the mods save)
  fs::create_directories(part, ec);
  for (fs::directory_iterator it(old, ec), end; !ec && it != end; it.increment(ec)) {
    if (it->path().filename() == "cache") continue;  // (built anew)
    if (game && it->path().filename() != "hodmods" && !IsPlayer(it->path())) continue;
    fs::copy(it->path(), part / it->path().filename(), fs::copy_options::recursive, ec);
    if (ec) break;
  }
  if (!ec) {
    std::error_code none;
    if (fs::is_directory(to, none)) {  // (empty, or with a cache: that goes along)
      fs::rename(to / "cache", part / "cache", none);
      fs::remove(to, none);
    }
    for (int i = 0; i < 30; ++i) {  // (a virus scanner may hold a file of the new copy for a moment)
      fs::rename(part, to, ec);
      if (!ec || InUse(to)) break;  // (in use: another start was faster)
      std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
  }
  if (!ec) return to;
  *error = ec.message();
  std::error_code left;
  fs::remove_all(part, left);
  return SaveFolderIn(parent);  // (the new one when another start was faster)
#endif
}

std::string Title(const std::string& version, const std::string& sdk) {
  std::string title = kApp;
  if (!version.empty()) title += " " + version;
  if (version.empty() || version == "dev" || version.find('-') != std::string::npos) title += " (test build)";
  if (!sdk.empty()) title += " [ReXGlue " + sdk + "]";
  return title;
}

}  // namespace harmony::names
