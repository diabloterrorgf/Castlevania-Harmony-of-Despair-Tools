// OpenHoD direct play: the scratch save (HoD Map Editor docs/research/OPENHOD_DIRECT_PLAY_RE.md §2.5, §7; row
// T-recomp-fork-direct-play-scratch). A start with --play.save=scratch plays on a copy of the player's save: the
// SDK's content manager keeps saved games (content type 1) under a scratch root for this start
// (IContentManager::SetSavedGameRoot), seeded with a copy of the player's save folder and its headers, so the title
// loads it silently and every save the game writes (the save, replays) goes to the copy. The achievements' unlock
// file is copied too and the achievement manager saves to the copy. The player's own files are only read.
//
// Cold only: the root is set at title launch, before the game opens any save. A warm scratch (switching an already
// loaded save) is not built: the game API's stage.play {save} must match this start.
//
// This file has no SDK or game code (paths, copying, checks), tested offline by src/hod/tests/test_play_scratch.cpp;
// harmonyrecomp_app.h calls the SDK with its results.
#pragma once

#include <cstdint>
#include <filesystem>
#include <string>

namespace hod::play::scratch {

enum class Mode : uint8_t { kReal, kScratch };

// "" or "real": the player's save; "scratch": a copy. false (and *why) for anything else.
bool ParseMode(const std::string& text, Mode* out, std::string* why);

// Where this start's scratch save lives, and what it is copied from (the SDK's layout under a user data root:
// <root>/<xuid>/<title>/00000001/<save>, <root>/<xuid>/<title>/Headers/00000001/<save>.header,
// <root>/achievements/<title>.toml).
struct Paths {
  std::filesystem::path root;               // the saved-game root for this start: <user data>/scratch/play-<pid>
  std::filesystem::path saves_from, saves_to;       // the profile's saved-games folder (all packages: save, replays)
  std::filesystem::path headers_from, headers_to;   // their headers
  std::filesystem::path achievements_from, achievements_to;
};
Paths PlanPaths(const std::filesystem::path& user_root, uint32_t process_id);

// Makes the scratch root afresh (a left-over one of the same name is removed first) and copies the player's saved
// games, headers and achievements into it. "" when done (*seeded: the player had a save to copy; without one the
// title asks to create a save, as on a first start), else what went wrong (nothing is left half made: the root is
// removed again).
std::string Seed(const Paths& p, bool* seeded);

// This process's id (the scratch root's name, so two games started at once have their own).
uint32_t ThisProcessId();

// Removes the scratch root (at shutdown). Errors are ignored: a left-over root is removed by the next Seed of the same
// process id, and holds only copies.
void Remove(const Paths& p);

// This start's mode (set once at title launch).
void SetStartMode(Mode m);
Mode StartMode();

// The game API's stage.play `save` argument ("" = this start's) against this start: "" when fine, else why not.
std::string CheckSaveArg(const std::string& asked, Mode start);

}  // namespace hod::play::scratch
