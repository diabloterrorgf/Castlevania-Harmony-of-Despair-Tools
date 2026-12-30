// harmonyrecomp - moves a player's settings file from the ReXGlue v0.8 format to v0.14.
//
// v0.8 read flat keys ("license_mask = 1"; a table [a] with key b meant "a_b"). v0.14 reads scoped settings
// ("[kernel] license_mask = 1") and ignores several old names with only a warning: license_mask,
// game_data_root and user_language among them. Without this step an install would start as the trial
// (kernel.license_mask defaults to 0), lose its game folder and its language.
//
// The app runs MigrateFile in OnConfigure, before the SDK reads the file. The step is idempotent: a file
// without old flat keys is left as it is. Tables in the old file are kept unchanged: a v0.8 table
// [netplay] enabled = ... meant netplay_enabled, which is netplay.enabled in v0.14 as well.
//
// No SDK dependency (toml++ only), so src/tests/test_config_migration.cpp tests it offline.
#pragma once

#include <filesystem>
#include <string>
#include <vector>

#include "vendor/tomlplusplus/toml.hpp"

namespace harmony::config {

struct MigrationResult {
  bool changed = false;
  // One line per moved, converted or dropped key, for the log.
  std::vector<std::string> notes;
};

// Moves every known v0.8 flat key of `table` to its v0.14 scoped name, in place. A value under the new name
// that is already present wins; the old key is dropped then. Unknown flat keys are kept as they are.
// Quoted dotted keys ("gpu.vsync" = true) go into their tables. A file with v0.8's keyboard pad on, or keys of it, gets
// v0.8's default for each key it does not name.
MigrationResult MigrateTable(toml::table& table);

enum class FileStatus {
  kNoFile,      // neither file exists: nothing to do
  kUpToDate,    // no old keys, and source == target: untouched
  kMigrated,    // written (source == target: the original kept as the backup)
  kCopied,      // source != target and source had no old keys: copied to target as it was
  kParseError,  // the source is not valid TOML: left alone (the SDK warns about it as well)
  kWriteError,  // the target or the backup could not be written: left alone
};

struct FileResult {
  FileStatus status = FileStatus::kNoFile;
  std::filesystem::path backup;  // set when a backup was written
  std::string message;           // parse or write error
  std::vector<std::string> notes;
};

// The backup name for a migrated file: "<file>.v08.bak" next to it.
std::filesystem::path BackupPathFor(const std::filesystem::path& file);

// Migrates `source` into `target`.
//  - source == target: rewrites the file when it has old keys, after copying the original to
//    BackupPathFor(target) (an existing backup is never replaced: it holds the first original).
//  - source != target: used when the SDK keeps the settings in another folder than the exe's (an exe folder
//    it cannot write to). Only when `target` does not exist yet: writes the migrated `source` there and leaves
//    `source` untouched. When `target` exists, it is migrated in place instead.
FileResult MigrateFile(const std::filesystem::path& source, const std::filesystem::path& target);

}  // namespace harmony::config
