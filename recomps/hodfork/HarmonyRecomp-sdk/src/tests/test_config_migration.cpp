// harmonyrecomp: offline unit test of the harmonyrecomp.toml migration (config_migration.h).
// Build and run: src\tests\run_tests.cmd (no game files, no SDK needed).
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>

#include "../config_migration.h"

using namespace harmony::config;

static int g_failures = 0;

#define CHECK(cond)                                                     \
  do {                                                                  \
    if (!(cond)) {                                                      \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);       \
      ++g_failures;                                                     \
    }                                                                   \
  } while (0)

static toml::table Parse(const char* text) { return toml::parse(text); }

template <typename T>
static std::optional<T> At(const toml::table& t, const char* dotted) {
  return t.at_path(dotted).value_exact<T>();
}

static std::string ReadAll(const std::filesystem::path& p) {
  std::ifstream in(p, std::ios::binary);
  std::ostringstream s;
  s << in.rdbuf();
  return s.str();
}

static void WriteAll(const std::filesystem::path& p, const std::string& text) {
  std::ofstream out(p, std::ios::binary | std::ios::trunc);
  out << text;
}

// The shipped v0.6.0 template and a typical player file: license, game folder, language survive.
static void TestKeyThree() {
  auto t = Parse(
      "license_mask = 1\n"
      "game_data_root = 'D:\\Games\\HoD\\assets'\n"
      "user_language = 9\n"
      "netplay_enabled = false\n"
      "netplay_name = \"Alucard\"\n");
  auto r = MigrateTable(t);
  CHECK(r.changed);
  CHECK(At<int64_t>(t, "kernel.license_mask") == 1);
  CHECK(At<std::string>(t, "title.game_root") == std::string("D:\\Games\\HoD\\assets"));
  CHECK(At<int64_t>(t, "kernel.user_language") == 9);
  CHECK(At<bool>(t, "netplay.enabled") == false);
  CHECK(At<std::string>(t, "netplay.name") == std::string("Alucard"));
  CHECK(!t.contains("license_mask"));
  CHECK(!t.contains("game_data_root"));
  CHECK(!t.contains("user_language"));
}

// v0.8 accepted any type as text: strings are converted to the setting's type.
static void TestConversions() {
  auto t = Parse(
      "license_mask = \"0x1\"\n"
      "vsync = \"TRUE\"\n"
      "vsync_rate = 30\n"
      "resolution_scale = \"2\"\n"
      "mnk_sensitivity = \"1.5\"\n"
      "fullscreen = 0\n"
      "swap_post_effect = \"fxaa\"\n"
      "merge_controllers = true\n"
      "input_backend = \"sdl\"\n"
      "keybind_a = \"Space\"\n"
      "remap_lt = \"RT\"\n"
      "present_guest_aspect = true\n");
  auto r = MigrateTable(t);
  CHECK(r.changed);
  CHECK(At<int64_t>(t, "kernel.license_mask") == 1);
  CHECK(At<bool>(t, "gpu.vsync") == true);
  CHECK(At<double>(t, "gpu.vblank_rate") == 30.0);
  CHECK(At<int64_t>(t, "gpu.resolution_scale_x") == 2);
  CHECK(At<int64_t>(t, "gpu.resolution_scale_y") == 2);
  CHECK(At<double>(t, "hid.mnk_sensitivity") == 1.5);
  CHECK(At<bool>(t, "ui.fullscreen") == false);
  CHECK(At<std::string>(t, "gpu.xenos.swap_post_effect") == std::string("fxaa"));
  CHECK(At<bool>(t, "hid.shared_pads") == true);
  CHECK(At<std::string>(t, "hid.drivers") == std::string("sdl3"));
  CHECK(At<std::string>(t, "hid.keybind_a") == std::string("Space"));
  CHECK(At<std::string>(t, "remap.lt") == std::string("RT"));
  CHECK(!t.contains("present_guest_aspect"));
  // Only scope tables are left at the top.
  for (const auto& [key, node] : t) CHECK(node.is_table());
}

// Old keys that must not carry over: the window size (upstream v0.14 would make it the video mode) and the
// folders v0.8 never read but F6 Save wrote (they would move saves and cache). game_data_root stays.
static void TestDroppedKeys() {
  auto t = Parse(
      "window_width = 1600\n"
      "window_height = 837\n"
      "user_data_root = 'C:\\old\\user'\n"
      "cache_root = 'C:\\old\\cache'\n"
      "cache_path = 'C:\\old\\cache2'\n"
      "update_data_root = 'C:\\old\\update'\n"
      "metadata_root = 'C:\\old\\meta'\n"
      "game_data_root = 'D:\\HoD\\assets'\n");
  auto r = MigrateTable(t);
  CHECK(r.changed);
  CHECK(!t.at_path("ui.window_width"));
  CHECK(!t.at_path("ui.window_height"));
  CHECK(!t.at_path("app.user_root"));
  CHECK(!t.at_path("app.cache_root"));
  CHECK(!t.at_path("title.update_root"));
  CHECK(!t.at_path("title.metadata_root"));
  CHECK(At<std::string>(t, "title.game_root") == std::string("D:\\HoD\\assets"));
  for (const char* key : {"window_width", "window_height", "user_data_root", "cache_root", "cache_path",
                          "update_data_root", "metadata_root", "game_data_root"}) {
    CHECK(!t.contains(key));
  }
  CHECK(r.notes.size() == 8);
}

// Invalid values are dropped (never a wrong value); unknown keys stay for the SDK to report.
static void TestInvalidAndUnknown() {
  auto t = Parse(
      "license_mask = -1\n"
      "vsync = \"maybe\"\n"
      "input_backend = \"dinput\"\n"
      "some_future_key = 5\n");
  auto r = MigrateTable(t);
  CHECK(r.changed);
  CHECK(!At<int64_t>(t, "kernel.license_mask"));
  CHECK(!At<bool>(t, "gpu.vsync"));
  CHECK(!t.at_path("hid.drivers"));
  CHECK(!t.contains("license_mask"));
  CHECK(At<int64_t>(t, "some_future_key") == 5);
  CHECK(r.notes.size() == 3);
}

// A value already under the new name wins, in a table or as a quoted flat key.
static void TestNewNameWins() {
  auto t = Parse(
      "license_mask = 0\n"
      "user_language = 2\n"
      "\"kernel.user_language\" = 8\n"
      "[kernel]\n"
      "license_mask = 1\n");
  auto r = MigrateTable(t);
  CHECK(r.changed);
  CHECK(At<int64_t>(t, "kernel.license_mask") == 1);
  CHECK(!t.contains("license_mask"));
  CHECK(!t.contains("user_language"));
  CHECK(!t.get("kernel.user_language"));  // (the quoted key itself: moved into [kernel])
  CHECK(At<int64_t>(t, "kernel.user_language") == 8);
}

// A v0.14 file (and an old file's own tables) is left alone: running twice changes nothing.
static void TestIdempotent() {
  auto t = Parse(
      "license_mask = 1\n"
      "[netplay]\n"
      "enabled = true\n");
  CHECK(MigrateTable(t).changed);
  auto again = MigrateTable(t);
  CHECK(!again.changed);
  CHECK(again.notes.empty());
  CHECK(At<bool>(t, "netplay.enabled") == true);
  auto fresh = Parse("[kernel]\nlicense_mask = 1\n[gpu]\nvsync = false\n");
  CHECK(!MigrateTable(fresh).changed);
}

// A value in the way of a scope (gpu = 1) is not overwritten.
static void TestBlockedScope() {
  auto t = Parse("gpu = 1\nvsync = false\n");
  auto r = MigrateTable(t);
  CHECK(r.changed);
  CHECK(At<int64_t>(t, "gpu") == 1);
  CHECK(!t.contains("vsync"));
}

static void TestFiles(const std::filesystem::path& dir) {
  std::error_code ec;
  std::filesystem::remove_all(dir, ec);
  std::filesystem::create_directories(dir);
  const auto file = dir / "harmonyrecomp.toml";
  const std::string original = "# my settings\nlicense_mask = 1\nuser_language = 10\n";

  // Missing file.
  CHECK(MigrateFile(file, file).status == FileStatus::kNoFile);

  // In place: migrated, backup = the original bytes.
  WriteAll(file, original);
  auto r = MigrateFile(file, file);
  CHECK(r.status == FileStatus::kMigrated);
  CHECK(r.backup == BackupPathFor(file));
  CHECK(ReadAll(BackupPathFor(file)) == original);
  auto t = toml::parse_file(file.string());
  CHECK(At<int64_t>(t, "kernel.license_mask") == 1);
  CHECK(At<int64_t>(t, "kernel.user_language") == 10);

  // Second run: up to date, nothing written, backup kept.
  const std::string migrated = ReadAll(file);
  auto again = MigrateFile(file, file);
  CHECK(again.status == FileStatus::kUpToDate);
  CHECK(ReadAll(file) == migrated);

  // A later old-format file never replaces the first backup.
  WriteAll(file, "license_mask = 0\n");
  CHECK(MigrateFile(file, file).status == FileStatus::kMigrated);
  CHECK(ReadAll(BackupPathFor(file)) == original);

  // Parse error: left alone.
  WriteAll(file, "license_mask = = 1\n");
  auto bad = MigrateFile(file, file);
  CHECK(bad.status == FileStatus::kParseError);
  CHECK(!bad.message.empty());
  CHECK(ReadAll(file) == "license_mask = = 1\n");

  // Another folder (the SDK keeps the settings elsewhere): source untouched, target written once.
  const auto other = dir / "appdata" / "harmonyrecomp.toml";
  WriteAll(file, original);
  auto moved = MigrateFile(file, other);
  CHECK(moved.status == FileStatus::kMigrated);
  CHECK(ReadAll(file) == original);
  CHECK(At<int64_t>(toml::parse_file(other.string()), "kernel.license_mask") == 1);
  // Target exists now: it is the one migrated (here: already up to date).
  CHECK(MigrateFile(file, other).status == FileStatus::kUpToDate);

  // Another folder, source already new: copied byte for byte (comments kept).
  const auto other2 = dir / "appdata2" / "harmonyrecomp.toml";
  const std::string fresh = "# kept\n[kernel]\nlicense_mask = 1\n";
  WriteAll(file, fresh);
  CHECK(MigrateFile(file, other2).status == FileStatus::kCopied);
  CHECK(ReadAll(other2) == fresh);

  // A folder name outside the ANSI code page (path::string() threw std::system_error there, which ended the
  // game at start): still migrated.
  const auto wide_dir = dir / std::filesystem::path(u8"\u30BB\u30FC\u30D6 \u00FC\u0436");
  std::filesystem::create_directories(wide_dir);
  const auto wide = wide_dir / "harmonyrecomp.toml";
  WriteAll(wide, original);
  auto w = MigrateFile(wide, wide);
  CHECK(w.status == FileStatus::kMigrated);
  CHECK(ReadAll(BackupPathFor(wide)) == original);
  {
    std::ifstream in(wide, std::ios::binary);
    auto wt = toml::parse(in);
    CHECK(At<int64_t>(wt, "kernel.license_mask") == 1);
  }

  std::filesystem::remove_all(dir, ec);
}

// Quoted dotted keys go into their tables with the value that won so far (B-fork-quoted-setting-comes-back).
static void TestQuotedKeys() {
  auto t = Parse(
      "\"gpu.vblank_rate\" = 30\n"
      "\"harmony.save_location\" = \"install\"\n"
      "\"gpu.xenos.present_filter\" = \"fsr1\"\n"
      "\"odd..name\" = 1\n"
      "\"apu.mute\" = true\n"
      "apu = 3\n"
      "[gpu]\n"
      "vblank_rate = 60\n");
  CHECK(MigrateTable(t).changed);
  CHECK(!t.get("gpu.vblank_rate") && At<int64_t>(t, "gpu.vblank_rate") == 30);
  CHECK(At<std::string>(t, "harmony.save_location") == std::string("install"));
  CHECK(At<std::string>(t, "gpu.xenos.present_filter") == std::string("fsr1"));
  CHECK(t.get("odd..name") && t.get("apu.mute") && At<int64_t>(t, "apu") == 3);  // nowhere to go: left as they are
  CHECK(!MigrateTable(t).changed);
}

// v0.8 wrote only the changed keys; the others keep v0.8's defaults, not v0.14's (B-fork-old-keyboard-keys-change).
static void TestOldKeyboardKeys() {
  auto t = Parse("mnk_mode = \"true\"\nkeybind_a = \"Z\"\n[hid]\nkeybind_x = \"L\"\n");
  CHECK(MigrateTable(t).changed);
  CHECK(At<std::string>(t, "hid.keybind_a") == std::string("Z"));
  CHECK(At<std::string>(t, "hid.keybind_x") == std::string("L"));
  CHECK(At<std::string>(t, "hid.keybind_b") == std::string("Shift"));
  CHECK(At<std::string>(t, "hid.keybind_back") == std::string("Tab"));
  CHECK(At<std::string>(t, "hid.keybind_dpad_up") == std::string("Up"));
  CHECK(At<std::string>(t, "hid.keybind_rstick_up") == std::string(""));
  CHECK(At<bool>(t, "hid.mnk_mouse") == true);
  CHECK(t["hid"].as_table()->size() == 27);  // the 25 keys, mnk_mode, mnk_mouse
  CHECK(!MigrateTable(t).changed);
  // keys changed but the pad off: the keys, not the mouse
  auto off = Parse("keybind_a = \"Z\"\n");
  MigrateTable(off);
  CHECK(At<std::string>(off, "hid.keybind_start") == std::string("Escape") && !off.at_path("hid.mnk_mouse"));
  // not used: nothing added
  auto none = Parse("mnk_mode = false\nvsync = true\n");
  MigrateTable(none);
  CHECK(none["hid"].as_table()->size() == 1);
}

int main(int argc, char** argv) {
  TestKeyThree();
  TestConversions();
  TestDroppedKeys();
  TestInvalidAndUnknown();
  TestNewNameWins();
  TestIdempotent();
  TestQuotedKeys();
  TestOldKeyboardKeys();
  TestBlockedScope();
  const std::filesystem::path dir =
      argc > 1 ? std::filesystem::path(argv[1]) : std::filesystem::temp_directory_path() / "hr_cfgmig_test";
  TestFiles(dir);
  if (g_failures) {
    std::printf("%d check(s) failed\n", g_failures);
    return 1;
  }
  std::printf("config migration: all checks passed\n");
  return 0;
}
