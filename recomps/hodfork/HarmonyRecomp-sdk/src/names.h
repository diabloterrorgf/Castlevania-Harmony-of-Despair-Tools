// OpenHoD: what the program, its settings file and its save folder are called, and what they were called up to 2026-12
// ("harmonyrecomp", the name of the build OpenHoD is a fork of). The first start under the new name takes the old settings and
// saves over, once, and leaves a copy of the old (T-recomp-fork-exe-openhod in the HoD Tools repo).
//
// HoD Tools has the same names (tools/hodlib/buildtarget.py) and has to find the same files: change both together.
//
// No SDK here, so src/tests/test_names.cpp tests it offline.
#pragma once

#include <filesystem>
#include <string>

namespace harmony::names {

inline constexpr const char* kApp = "OpenHoD";                    // the program (and .exe)
#if defined(__ANDROID__)
inline constexpr const char* kSaves = "OpenHoD";                  // the save folder in the app's own files
#else
// The save folder in Documents. Not the program's name: a player may put the game in Documents\OpenHoD, and deletes that folder with it.
inline constexpr const char* kSaves = "OpenHoD Saves";
#endif
inline constexpr const char* kSettings = "OpenHoD.toml";          // beside the program
inline constexpr const char* kOldApp = "harmonyrecomp";
inline constexpr const char* kOldSettings = "harmonyrecomp.toml";

// The settings file in `folder`: under the new name, or the old one when only that is there.
std::filesystem::path SettingsIn(const std::filesystem::path& folder);

// <from>/harmonyrecomp.toml becomes `to` when `to` is not there. In one folder the old file stays as harmonyrecomp.toml.old, so that
// it is taken over once only; in another folder it is left alone. -> a line for the log, "" when there was nothing to do. `*failed`: it could
// not be copied, so the old file is the one to use: without it the game would write a new one, and the old would never be taken over.
std::string TakeSettings(const std::filesystem::path& from, const std::filesystem::path& to, bool* failed = nullptr);

// The save folder in `parent` (Documents): the new one, or an old one while the new one isn't in use: a save, DLC or an installed level is in
// it. Other files there (a download, a program) don't count. The old ones: Documents\OpenHoD (OpenHoD's own test builds of December 2026;
// not on a phone), then Documents\harmonyrecomp.
std::filesystem::path SaveFolderIn(const std::filesystem::path& parent);

// Copies the old save folder in `parent` to the new name, whole or not at all, without its cache; the old one stays as it is. On a phone
// it is renamed: there is no other build it could belong to, and no room for two. -> the folder to use: the new one, or the old one when
// it could not be done (`*error` says why), also when other files are in the new one. From an old folder that a copy of the game is in, only the saves are taken, never the game.
std::filesystem::path TakeSaves(const std::filesystem::path& parent, std::string* error);

// The window title: "OpenHoD 1.0.0 [ReXGlue 0.15.0]", for a test build "OpenHoD 1.0.0-test.24 (test build) [ReXGlue 0.15.0]". sdk: the number
// alone (version_text.h). It begins with "OpenHoD": HoD Tools looks for that.
std::string Title(const std::string& version, const std::string& sdk);

}  // namespace harmony::names
