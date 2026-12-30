// harmonyrecomp - the settings file from the ReXGlue v0.8 format to v0.14 (config_migration.h).

#include "config_migration.h"

#include <algorithm>
#include <cctype>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <limits>
#include <optional>
#include <sstream>
#include <string_view>
#include <system_error>
#include <utility>

namespace harmony::config {
namespace {

// What the v0.14 setting takes; the old value is converted to it (v0.8 accepted any type as text).
enum class Kind { kBool, kInt, kUInt, kFloat, kString };

struct Rename {
  std::string_view old_name;
  std::vector<std::string_view> new_names;  // several: one old key sets more than one setting
  Kind kind;
};

// v0.8 SDK names (cvars.md "Old Names" and "Removed Names" of v0.14), the names the old SDK changes in
// scripts/build.py added (vsync_rate, merge_controllers), and the app's own (show_fps, remap_*, netplay_*, ...).
const std::vector<Rename>& Renames() {
  static const std::vector<Rename> kRenames = [] {
    std::vector<Rename> r = {
        // Kernel and paths: the three that matter most (trial, game folder, language).
        {"license_mask", {"kernel.license_mask"}, Kind::kUInt},
        {"user_language", {"kernel.user_language"}, Kind::kUInt},
        {"user_country", {"kernel.user_country"}, Kind::kUInt},
        {"headless", {"kernel.headless"}, Kind::kBool},
        {"game_data_root", {"title.game_root"}, Kind::kString},
        // Graphics.
        {"vsync", {"gpu.vsync"}, Kind::kBool},
        {"vsync_rate", {"gpu.vblank_rate"}, Kind::kFloat},  // SDK change 13: the frame rate limit
        {"resolution_scale", {"gpu.resolution_scale_x", "gpu.resolution_scale_y"}, Kind::kInt},
        {"anisotropic_override", {"gpu.anisotropic_override"}, Kind::kInt},
        {"swap_post_effect", {"gpu.xenos.swap_post_effect"}, Kind::kString},
        // Window.
        {"fullscreen", {"ui.fullscreen"}, Kind::kBool},
        {"fullscreen_exclusive", {"ui.fullscreen_exclusive"}, Kind::kBool},
        {"monitor", {"ui.monitor"}, Kind::kInt},
        {"video_mode_width", {"ui.video_mode_width"}, Kind::kInt},
        {"video_mode_height", {"ui.video_mode_height"}, Kind::kInt},
        {"video_mode_refresh_rate", {"ui.video_mode_refresh_rate"}, Kind::kInt},
        {"resolution", {"ui.resolution"}, Kind::kString},
        // Input.
        {"merge_controllers", {"hid.shared_pads"}, Kind::kBool},  // SDK change 25
        {"mnk_mode", {"hid.mnk_mode"}, Kind::kBool},
        {"mnk_mouse", {"hid.mnk_mouse"}, Kind::kBool},
        {"mnk_passthrough", {"hid.mnk_passthrough"}, Kind::kBool},
        {"mnk_sensitivity", {"hid.mnk_sensitivity"}, Kind::kFloat},
        {"guide_button", {"hid.guide_button"}, Kind::kBool},
        {"vibration", {"hid.vibration"}, Kind::kBool},
        // Audio and log.
        {"audio_mute", {"apu.mute"}, Kind::kBool},
        {"log_level", {"log.level"}, Kind::kString},
        // The app's own settings (settings.h).
        {"show_fps", {"harmony.show_fps"}, Kind::kBool},
        {"check_for_updates", {"harmony.check_for_updates"}, Kind::kBool},
        {"aspect_ratio", {"harmony.aspect_ratio"}, Kind::kString},
        {"aspect_ratio_ui_fix", {"harmony.aspect_ratio_ui_fix"}, Kind::kBool},
        {"netplay_enabled", {"netplay.enabled"}, Kind::kBool},
        {"netplay_name", {"netplay.name"}, Kind::kString},
        {"netplay_ip", {"netplay.ip"}, Kind::kString},
        {"netplay_peers", {"netplay.peers"}, Kind::kString},
        {"netplay_port", {"netplay.port"}, Kind::kUInt},
        {"netplay_remote_port", {"netplay.remote_port"}, Kind::kUInt},
        {"netplay_search_ms", {"netplay.search_ms"}, Kind::kUInt},
        {"netplay_server", {"netplay.server"}, Kind::kString},
        {"netplay_public_rooms", {"netplay.public_rooms"}, Kind::kBool},
    };
    // Key binds of the keyboard-and-mouse pad.
    static const char* const kBinds[] = {
        "a", "b", "x", "y", "left_trigger", "right_trigger", "left_shoulder", "right_shoulder",
        "lstick_up", "lstick_down", "lstick_left", "lstick_right", "lstick_press",
        "rstick_up", "rstick_down", "rstick_left", "rstick_right", "rstick_press",
        "dpad_up", "dpad_down", "dpad_left", "dpad_right", "back", "start", "guide"};
    static std::vector<std::string> bind_names;  // owns the text the string_views point at
    bind_names.reserve(std::size(kBinds) * 2);
    for (const char* bind : kBinds) {
      bind_names.push_back(std::string("keybind_") + bind);
      bind_names.push_back(std::string("hid.keybind_") + bind);
    }
    for (size_t i = 0; i < bind_names.size(); i += 2) {
      r.push_back({bind_names[i], {bind_names[i + 1]}, Kind::kString});
    }
    // Controller remap (controller_remap.cpp).
    static const char* const kRemaps[] = {"a",  "b",  "x",    "y",     "lb", "rb", "lt",   "rt",
                                          "back", "start", "ls", "rs", "up", "down", "left", "right"};
    static std::vector<std::string> remap_names;
    remap_names.reserve(std::size(kRemaps) * 2);
    for (const char* remap : kRemaps) {
      remap_names.push_back(std::string("remap_") + remap);
      remap_names.push_back(std::string("remap.") + remap);
    }
    for (size_t i = 0; i < remap_names.size(); i += 2) {
      r.push_back({remap_names[i], {remap_names[i + 1]}, Kind::kString});
    }
    return r;
  }();
  return kRenames;
}

// Old names that are not carried over, and why (written to the log).
struct Dropped {
  std::string_view name;
  std::string_view why;
};
constexpr Dropped kDropped[] = {
    // SDK change 31: the game set it itself at every start (widescreen.cpp).
    {"present_guest_aspect", "no longer a setting"},
    // The v0.14 loader always applies a sibling .xexp.
    {"xex_apply_patches", "no longer a setting"},
    // v0.8 wrote the last window size here. Upstream v0.14 would make ui.window_width/height the video mode
    // (a maximised window gave a stretched ~1600x837 picture); the window opens at its default size instead.
    {"window_width", "the window opens at its default size"},
    {"window_height", "the window opens at its default size"},
    // v0.8 never read these (it kept saves in Documents\harmonyrecomp), but the F6 Save button wrote them into
    // the file. Carried over they would move v0.14's saves and cache away from the player's existing ones:
    // harmony.save_location / cache_location choose those folders now (harmonyrecomp_app.h).
    {"user_data_root", "harmony.save_location chooses the folder; saves already in Documents stay there"},
    {"cache_root", "the cache folder follows harmony.cache_location"},
    {"cache_path", "the cache folder follows harmony.cache_location"},
    {"update_data_root", "the game finds the title update next to default.xex"},
    {"metadata_root", "the game finds its metadata near the game folder"},
};

// A path as UTF-8 text. path::string() uses the ANSI code page on Windows: a folder name outside it throws
// std::system_error (an uncaught one ended the game at start), and toml++ reads a narrow file name as UTF-8.
std::string Utf8(const std::filesystem::path& path) {
  const std::u8string text = path.u8string();
  return std::string(text.begin(), text.end());
}

std::string Lower(std::string_view text) {
  std::string out(text);
  std::transform(out.begin(), out.end(), out.begin(), [](unsigned char c) { return char(std::tolower(c)); });
  return out;
}

std::string Trim(std::string_view text) {
  size_t b = 0, e = text.size();
  while (b < e && std::isspace(static_cast<unsigned char>(text[b]))) ++b;
  while (e > b && std::isspace(static_cast<unsigned char>(text[e - 1]))) --e;
  return std::string(text.substr(b, e - b));
}

std::optional<int64_t> ParseInt(std::string_view raw) {
  std::string text = Trim(raw);
  if (text.empty()) return std::nullopt;
  int base = 10;
  size_t start = 0;
  bool negative = false;
  if (text[0] == '-' || text[0] == '+') {
    negative = text[0] == '-';
    start = 1;
  }
  if (text.size() > start + 2 && text[start] == '0' && (text[start + 1] == 'x' || text[start + 1] == 'X')) {
    base = 16;
    start += 2;
  }
  uint64_t value = 0;
  const char* first = text.data() + start;
  const char* last = text.data() + text.size();
  auto [ptr, ec] = std::from_chars(first, last, value, base);
  if (ec != std::errc() || ptr != last || first == last) return std::nullopt;
  if (value > uint64_t(std::numeric_limits<int64_t>::max())) return std::nullopt;
  return negative ? -int64_t(value) : int64_t(value);
}

std::optional<double> ParseFloat(std::string_view raw) {
  std::string text = Trim(raw);
  if (text.empty()) return std::nullopt;
  std::istringstream in(text);
  in.imbue(std::locale::classic());
  double value = 0;
  in >> value;
  if (in.fail() || !in.eof() || !std::isfinite(value)) return std::nullopt;
  return value;
}

bool Convert(const toml::node& node, Kind kind, toml::table& out_holder, std::string_view key) {
  // Writes the converted value into out_holder[key]; false when the value does not fit the kind.
  switch (kind) {
    case Kind::kBool: {
      if (auto b = node.value_exact<bool>()) {
        out_holder.insert_or_assign(key, *b);
        return true;
      }
      if (auto i = node.value_exact<int64_t>(); i && (*i == 0 || *i == 1)) {
        out_holder.insert_or_assign(key, *i == 1);
        return true;
      }
      if (auto s = node.value_exact<std::string>()) {
        const std::string t = Lower(Trim(*s));
        if (t == "true" || t == "1") {
          out_holder.insert_or_assign(key, true);
          return true;
        }
        if (t == "false" || t == "0") {
          out_holder.insert_or_assign(key, false);
          return true;
        }
      }
      return false;
    }
    case Kind::kInt:
    case Kind::kUInt: {
      std::optional<int64_t> value;
      if (auto i = node.value_exact<int64_t>()) {
        value = *i;
      } else if (auto f = node.value_exact<double>(); f && std::isfinite(*f) && std::floor(*f) == *f &&
                                                       std::fabs(*f) < 9.0e15) {
        value = static_cast<int64_t>(*f);
      } else if (auto s = node.value_exact<std::string>()) {
        value = ParseInt(*s);
      } else if (auto b = node.value_exact<bool>()) {
        value = *b ? 1 : 0;
      }
      if (!value) return false;
      if (kind == Kind::kUInt && (*value < 0 || *value > int64_t(std::numeric_limits<uint32_t>::max()))) {
        return false;
      }
      out_holder.insert_or_assign(key, *value);
      return true;
    }
    case Kind::kFloat: {
      std::optional<double> value;
      if (auto f = node.value_exact<double>()) {
        value = *f;
      } else if (auto i = node.value_exact<int64_t>()) {
        value = static_cast<double>(*i);
      } else if (auto s = node.value_exact<std::string>()) {
        value = ParseFloat(*s);
      }
      if (!value || !std::isfinite(*value)) return false;
      out_holder.insert_or_assign(key, *value);
      return true;
    }
    case Kind::kString: {
      if (auto s = node.value_exact<std::string>()) {
        out_holder.insert_or_assign(key, *s);
        return true;
      }
      if (auto b = node.value_exact<bool>()) {
        out_holder.insert_or_assign(key, std::string(*b ? "true" : "false"));
        return true;
      }
      if (auto i = node.value_exact<int64_t>()) {
        out_holder.insert_or_assign(key, std::to_string(*i));
        return true;
      }
      return false;
    }
  }
  return false;
}

// The table for the scope of a dotted name ("gpu.xenos.swap_post_effect" -> [gpu.xenos]), created when
// missing; null when a part of the path is a value, not a table. `leaf` receives the last part.
toml::table* ScopeTable(toml::table& root, std::string_view dotted, std::string_view* leaf) {
  toml::table* current = &root;
  size_t start = 0;
  while (true) {
    const size_t dot = dotted.find('.', start);
    if (dot == std::string_view::npos) {
      *leaf = dotted.substr(start);
      return current;
    }
    const std::string_view part = dotted.substr(start, dot - start);
    toml::node* child = current->get(part);
    if (!child) {
      current->insert(part, toml::table{});
      child = current->get(part);
    }
    current = child ? child->as_table() : nullptr;
    if (!current) return nullptr;
    start = dot + 1;
  }
}

// The value at a dotted name, written as nested tables or as one quoted flat key ("gpu.vsync" = true,
// which v0.14 reads the same way).
bool HasSetting(const toml::table& root, std::string_view dotted) {
  if (root.contains(dotted)) return true;
  const toml::table* current = &root;
  size_t start = 0;
  while (current) {
    const size_t dot = dotted.find('.', start);
    if (dot == std::string_view::npos) return current->contains(dotted.substr(start));
    const toml::node* child = current->get(dotted.substr(start, dot - start));
    current = child ? child->as_table() : nullptr;
    start = dot + 1;
  }
  return false;
}

// The keys v0.8's keyboard-and-mouse pad had by default. Its file named only the keys the player had changed, and
// v0.14's defaults are others (Back is "Z,Tab": a file with A on Z pressed both), so an old file gets the rest written.
constexpr std::pair<std::string_view, std::string_view> kOldBinds[] = {
    {"hid.keybind_a", "Space"}, {"hid.keybind_b", "Shift"}, {"hid.keybind_x", "R"}, {"hid.keybind_y", "E"},
    {"hid.keybind_left_trigger", "RMB"}, {"hid.keybind_right_trigger", "LMB"},
    {"hid.keybind_left_shoulder", "Q"}, {"hid.keybind_right_shoulder", "F"},
    {"hid.keybind_lstick_up", "W"}, {"hid.keybind_lstick_down", "S"}, {"hid.keybind_lstick_left", "A"},
    {"hid.keybind_lstick_right", "D"}, {"hid.keybind_lstick_press", "C"},
    // (v0.8 had no keys for the right stick's directions: the mouse moved it)
    {"hid.keybind_rstick_up", ""}, {"hid.keybind_rstick_down", ""}, {"hid.keybind_rstick_left", ""},
    {"hid.keybind_rstick_right", ""}, {"hid.keybind_rstick_press", "MMB"},
    {"hid.keybind_dpad_up", "Up"}, {"hid.keybind_dpad_down", "Down"}, {"hid.keybind_dpad_left", "Left"},
    {"hid.keybind_dpad_right", "Right"}, {"hid.keybind_back", "Tab"}, {"hid.keybind_start", "Escape"},
    {"hid.keybind_guide", ""},
};

// Quoted dotted keys ("gpu.vblank_rate" = 30) into their tables. v0.14 reads them, but its save writes the table form
// beside them and the quoted line wins again at the next start, so a change made in the game was lost.
void MoveQuotedKeys(toml::table& table, MigrationResult& result) {
  std::vector<std::string> keys;
  for (const auto& [key, node] : table) {
    const std::string_view k = key.str();
    if (!node.is_table() && k.find('.') != k.npos && k.front() != '.' && k.back() != '.' && k.find("..") == k.npos)
      keys.emplace_back(k);
  }
  for (const std::string& key : keys) {
    std::string_view leaf;
    toml::table* scope = ScopeTable(table, key, &leaf);
    const toml::node* there = scope ? scope->get(leaf) : nullptr;
    if (!scope || (there && there->is_table())) continue;  // (a value or a table is in the way: left as it is)
    table.get(key)->visit([&](const auto& v) { scope->insert_or_assign(leaf, v); });  // (the quoted one won so far)
    table.erase(key);
    result.notes.push_back("\"" + key + "\": moved into its table");
    result.changed = true;
  }
}

std::string Shown(const toml::node& node) {
  std::ostringstream out;
  node.visit([&](const auto& v) { out << v; });
  return out.str();
}

}  // namespace

MigrationResult MigrateTable(toml::table& table) {
  MigrationResult result;
  MoveQuotedKeys(table, result);
  // v0.8's keyboard-and-mouse pad in use, or keys of it changed
  bool mnk_on = false, mnk_keys = false;
  // Collect first: the loop below changes the table.
  std::vector<std::string> flat_keys;
  for (const auto& [key, node] : table) {
    if (!node.is_table()) flat_keys.emplace_back(key.str());
  }
  for (const std::string& key : flat_keys) {
    if (key.find('.') != std::string::npos) continue;  // a quoted v0.14 name such as "gpu.vsync"
    const toml::node* node = table.get(key);
    if (!node) continue;
    if (key == "mnk_mode") {
      toml::table as_bool;
      mnk_on = Convert(*node, Kind::kBool, as_bool, key) && as_bool[key].value_or(false);
    }
    mnk_keys = mnk_keys || key.rfind("keybind_", 0) == 0;

    const auto dropped = std::find_if(std::begin(kDropped), std::end(kDropped),
                                      [&](const Dropped& d) { return d.name == key; });
    if (dropped != std::end(kDropped)) {
      result.notes.push_back(key + ": dropped (" + std::string(dropped->why) + ")");
      table.erase(key);
      result.changed = true;
      continue;
    }

    if (key == "input_backend") {  // v0.8 "sdl" / "xinput" -> hid.drivers "sdl3" / "xinput"
      const std::string value = Lower(Trim(node->value_or(std::string())));
      const std::string driver = value == "sdl" || value == "sdl3" ? "sdl3" : value == "xinput" ? "xinput" : "";
      if (driver.empty()) {
        result.notes.push_back("input_backend = " + Shown(*node) + ": dropped (not sdl or xinput)");
      } else if (HasSetting(table, "hid.drivers")) {
        result.notes.push_back("input_backend: dropped (hid.drivers is set already)");
      } else {
        std::string_view leaf;
        if (toml::table* scope = ScopeTable(table, "hid.drivers", &leaf)) {
          scope->insert_or_assign(leaf, driver);
          result.notes.push_back("input_backend = " + value + " -> hid.drivers = " + driver);
        }
      }
      table.erase(key);
      result.changed = true;
      continue;
    }

    const auto& renames = Renames();
    const auto it = std::find_if(renames.begin(), renames.end(), [&](const Rename& r) { return r.old_name == key; });
    if (it == renames.end()) continue;  // unknown: kept, the SDK reports it

    std::string moved;
    for (std::string_view target : it->new_names) {
      if (HasSetting(table, target)) {
        result.notes.push_back(key + ": " + std::string(target) + " is set already, kept that value");
        continue;
      }
      std::string_view leaf;
      toml::table* scope = ScopeTable(table, target, &leaf);
      if (!scope) {
        result.notes.push_back(key + ": " + std::string(target) + " cannot be written (a value is in the way)");
        continue;
      }
      if (!Convert(*node, it->kind, *scope, leaf)) {
        result.notes.push_back(key + " = " + Shown(*node) + ": dropped (not a valid value for " +
                               std::string(target) + ")");
        break;
      }
      if (!moved.empty()) moved += ", ";
      moved += std::string(target);
    }
    if (!moved.empty()) result.notes.push_back(key + " -> " + moved);
    table.erase(key);
    result.changed = true;
  }
  if (mnk_on || mnk_keys) {
    const auto put = [&](std::string_view name, auto value) {
      std::string_view leaf;
      if (HasSetting(table, name)) return;
      if (toml::table* scope = ScopeTable(table, name, &leaf)) scope->insert_or_assign(leaf, value);
    };
    for (const auto& [name, keys] : kOldBinds) put(name, std::string(keys));
    if (mnk_on) put("hid.mnk_mouse", true);  // (v0.8: always with mnk_mode)
    result.notes.push_back("keyboard and mouse: the keys not in the file are v0.8's defaults");
  }
  return result;
}

std::filesystem::path BackupPathFor(const std::filesystem::path& file) {
  std::filesystem::path backup = file;
  backup += ".v08.bak";
  return backup;
}

namespace {

bool WriteText(const std::filesystem::path& path, const std::string& text, std::string* error) {
  std::error_code ec;
  if (path.has_parent_path()) std::filesystem::create_directories(path.parent_path(), ec);
  std::filesystem::path temp = path;
  temp += ".tmp";
  {
    std::ofstream out(temp, std::ios::binary | std::ios::trunc);
    if (!out) {
      *error = "cannot write " + Utf8(temp);
      return false;
    }
    out << text;
    out.flush();
    if (!out) {
      *error = "cannot write " + Utf8(temp);
      out.close();
      std::filesystem::remove(temp, ec);
      return false;
    }
  }
  std::filesystem::rename(temp, path, ec);
  if (ec) {
    *error = "cannot replace " + Utf8(path) + ": " + ec.message();
    std::filesystem::remove(temp, ec);
    return false;
  }
  return true;
}

std::string Serialize(const toml::table& table) {
  std::ostringstream out;
  out << "# Settings of OpenHoD (ReXGlue v0.14 format: one table per scope, such as [kernel]).\n"
         "# Moved from the old flat format by the game (the original is kept beside it with .v08.bak behind its\n"
         "# name when it was in this folder).\n\n";
  out << table << "\n";
  return out.str();
}

}  // namespace

FileResult MigrateFile(const std::filesystem::path& source, const std::filesystem::path& target) {
  FileResult result;
  std::error_code ec;
  const bool same = source == target || std::filesystem::equivalent(source, target, ec);
  // A target that exists already is the file the SDK reads: migrate that one in place.
  const std::filesystem::path from = (!same && std::filesystem::exists(target, ec)) ? target : source;
  const bool in_place = same || from == target;
  if (!std::filesystem::exists(from, ec)) {
    result.status = FileStatus::kNoFile;
    return result;
  }

  toml::table table;
  try {
    table = toml::parse_file(Utf8(from));
  } catch (const toml::parse_error& err) {
    result.status = FileStatus::kParseError;
    result.message = std::string(err.description()) + " (line " + std::to_string(err.source().begin.line) +
                     ", column " + std::to_string(err.source().begin.column) + ")";
    return result;
  }

  MigrationResult migration = MigrateTable(table);
  result.notes = std::move(migration.notes);

  if (in_place) {
    if (!migration.changed) {
      result.status = FileStatus::kUpToDate;
      return result;
    }
    const std::filesystem::path backup = BackupPathFor(target);
    if (!std::filesystem::exists(backup, ec)) {
      std::filesystem::copy_file(target, backup, ec);
      if (ec) {
        result.status = FileStatus::kWriteError;
        result.message = "cannot write the backup " + Utf8(backup) + ": " + ec.message();
        return result;
      }
      result.backup = backup;
    }
  }
  std::string error;
  // Copied unchanged: the bytes as they were (comments included).
  std::string text;
  if (!in_place && !migration.changed) {
    std::ifstream in(from, std::ios::binary);
    std::ostringstream buffer;
    buffer << in.rdbuf();
    text = buffer.str();
  } else {
    text = Serialize(table);
  }
  if (!WriteText(target, text, &error)) {
    result.status = FileStatus::kWriteError;
    result.message = error;
    return result;
  }
  result.status = (in_place || migration.changed) ? FileStatus::kMigrated : FileStatus::kCopied;
  return result;
}

}  // namespace harmony::config
