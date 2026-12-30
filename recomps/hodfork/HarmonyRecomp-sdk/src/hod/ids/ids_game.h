// OpenHoD: the identity registry in the game (registry.h): the files it is built from and the game's record map.
#pragma once

#include <cstddef>
#include <filesystem>
#include <string>
#include <vector>

#include "registry.h"

namespace hod::ids {

// Once the DLC packages are installed (harmonyrecomp_app.h OnTitleLaunch, after InstallDlcPackages): reads
// <exe folder>\hodmods\identity.txt and each installed package's mod.json and openhod_ids.json from the content
// folder, builds the table (official, packages, identity; enemy records once the game has made them) and publishes
// it. With title_update, Refresh also runs when the
// game's enemy record loader has ended (enemyrec::Loaded, before the main menu) and at each stage start (hook
// stage_enter).
void Arm(const std::filesystem::path& exe_dir, const std::filesystem::path& content_folder, bool title_update);

// On a game thread (the end of the enemy record loader, a stage start): when the game's record map
// differs from the one the table was built from, the table is rebuilt with it and published. Cheap when nothing
// changed (one walk of the map, about 200 nodes). Never during a stage's frames.
void Refresh();

// Where the registry's conflicts go as player notices (Table::Conflicts; the native overlay's notices, set before Arm).
// Each conflict is posted once per run, after a build, outside the registry's lock: at most kMaxConflictNotices, then
// one line counting the rest (all of them are in the log as "hodids:" lines). nullptr: the log only.
inline constexpr size_t kMaxConflictNotices = 3;
void SetNoticeSink(void (*sink)(const std::string& text));
// One text to that sink (the characters the table's build refused: chars_game.cpp).
void Notify(const std::string& text);

// The installed packages' "characters" declarations (openhod_ids.json; key: the def path in the package), as read at
// Arm. The character table matches its records to them (src/hod/chars: the registry numbers no characters itself).
struct DeclaredCharacter {
  uint32_t package = 0;  // packageNN.dat's number
  std::string folder;    // the package's content folder name
  Declared decl;
  Uuid owner;            // the mod it belongs to: its own "owner", else the package's UUID (nil: neither)
};
std::vector<DeclaredCharacter> DeclaredCharacters();

// The package a chapter of this run is from: the one that declares its UUID (0: none, or the chapter has no UUID).
uint32_t PackageOfChapter(uint32_t chapter);

// What an installed chapter, item or character is called (registry.h NamesOf), as read at Arm; empty: nothing says so. Any
// thread.
std::string NameOf(Kind k, const Uuid& u);

// A file of an installed package's folder (`path` relative to it, with '/', in any case), by packageNN.dat's
// number.
bool ReadPackageFile(uint32_t package, const std::string& path, std::string* out);

// The installed packages, in the order their files are read (content folder order): packageNN.dat's number and the folder.
struct InstalledPackage {
  uint32_t number = 0;
  std::string folder;           // its name
  std::filesystem::path path;   // the whole path
};
std::vector<InstalledPackage> InstalledPackages();

// The packages' "select_voice" (mod.json), as read at Arm: the voice Character Select plays for a mod character
// (src/hod/chars/selvoice.h). A character named by two packages keeps the first one's.
struct DeclaredSelectVoice {
  uint32_t package = 0;
  Uuid character;
  SelectVoiceDecl decl;
};
std::vector<DeclaredSelectVoice> DeclaredSelectVoices();

// The packages' "game_characters" (openhod_ids.json: additions to an official character's item rule), as read at Arm.
// Used by src/hod/chars/equip.h (GameAddedFrom).
struct DeclaredGameCharacter {
  uint32_t package = 0;
  std::string folder;
  GameCharacterDecl decl;
};
std::vector<DeclaredGameCharacter> DeclaredGameCharacters();

}  // namespace hod::ids
