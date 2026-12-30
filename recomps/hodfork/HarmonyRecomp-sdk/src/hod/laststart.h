// OpenHoD started without HoD Tools runs the game mods of its last start from there (HoD Tools
// docs/research/OPENHOD_LAUNCHER_SPEC.md §4b; T-recomp-fork-start-with-last-mods).
//
// What a start from HoD Tools hands the game is six environment variables and the files they name. The Mod Loader leaves a
// record of it beside the exe, hodmods\last_start.json (tools/hodlib/laststart.py says what is in it). A start by the exe,
// a shortcut, Steam or Discord reads the record, looks at every part of the set, and when all of it is as it was sets the
// variables in its own process: everything after that is as in a start from HoD Tools, and a restart into a Discord room
// (discord_game.cpp) hands them on. When anything is different nothing of it is used: the player is told, and opens HoD
// Tools or plays without.
//
// The record comes only from the exe's own folder, where nobody writes who couldn't replace the exe. It can set only the
// six variables, paths among them only to places on this PC, and starts no program.
//
// This half (Read, Check) has no SDK and no game: src/hod/tests/test_laststart.cpp. The game's side: laststart_game.cpp.
#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace hod::laststart {

inline constexpr const char* kFile = "last_start.json";      // in hodmods beside the exe
inline constexpr const char* kOptOut = "HOD_NO_LAST_START";  // "1": this start goes without (set by tests, and by a start without mods)
inline constexpr const char* kTestToo = "HOD_LAST_START";    // "1": a test start (software pads, a test token) takes it too
// The mods' variables: the only ones a record may set.
inline constexpr const char* kVars[] = {"HOD_FEATURES",  "HOD_FEATURE_DATA", "HOD_BEHAVIOUR",
                                        "HOD_REDIRECTS", "HOD_WASM_AOT_DIR", "HOD_OVERLAY_STYLE"};

struct TextMark {
  std::filesystem::path path;
  std::string sha256;  // "": not there
};
struct FileMark {
  std::filesystem::path path;
  int64_t size = -1;  // -1: not there
  std::string time;
};
struct TreeMark {
  std::filesystem::path path;
  bool content = false;           // by the files' content, not their time
  std::vector<std::string> skip;  // files whose name starts so don't count
  uint64_t count = 0;
  std::string sha256;
};
struct Record {
  std::string id;
  int64_t mods = 0;  // game mods of the player's
  std::vector<std::pair<std::string, std::string>> env;
  std::filesystem::path save_root, game_root, update_root, id_file;  // (game_root, update_root "": not told)
  std::vector<std::filesystem::path> absent;
  std::vector<TextMark> texts;
  std::vector<FileMark> files;
  std::vector<TreeMark> trees;
};

enum class Found {
  kNone,     // no record: HoD Tools never started this copy, or its setting is off
  kForeign,  // of another copy of the game (a copied folder)
  kChanged,  // the set was changed since the last start, or the record can't be used (*why, for the log)
  kRecord,
};
// exe_dir: the running exe's. kChanged: out->mods still says how many mods the last start had, 1 when nobody can tell.
Found Read(const std::filesystem::path& file, const std::filesystem::path& exe_dir, Record* out, std::string* why);

// Whether everything the record names is as it was, for an exe in exe_dir that reads its saves from save_root and its data from
// game_root. False with the reason, for the log.
bool Check(const Record& r, const std::filesystem::path& exe_dir, const std::filesystem::path& save_root,
           const std::filesystem::path& game_root, std::string* why);

// The first save under save_root that HoD Tools has to look at before mods run: an old game's save file (no OHSV area)
// with something of a mod in it. holds_mods: whether the 15,104 bytes have (ports/save_record.h). "": none.
std::filesystem::path OldSave(const std::filesystem::path& save_root,
                              const std::function<bool(const uint8_t* stock)>& holds_mods);

// Sets (or with "" takes away) a variable of this process, for the C library's readers and the system's.
void SetVar(const char* name, const std::string& value);

// Runs `start` with none of kVars and kOptOut in the environment (a program this game opens inherits it), then puts them back.
void WithoutVars(const std::function<void()>& start);

// --- the game's side (laststart_game.cpp)

struct Start {
  std::filesystem::path save_root, game_root;
  bool without = false;      // --hod.mods=off
  bool direct_play = false;  // --play.*
  bool test = false;         // software pads or a test token
};
// Once per process, before the mod host reads its variables (host.h OnPostSetup). ask: a box with these buttons, the
// first the default, the last the one of Esc -> the button, -1 when it could not be shown. tell: a notice.
// set_roots: the game's data and update folders, written as HoD Tools hands them over: the redirects of the mods' files go by
// that text, so another way to write the same folder, or an update folder of the player's own, would leave files out.
// False: the player chose to close the game (HoD Tools may have been opened).
bool Take(const Start& start,
          const std::function<int(const std::string& title, const std::string& body, const std::vector<std::string>& buttons)>& ask,
          const std::function<void(const std::string&)>& tell,
          const std::function<void(const std::filesystem::path& game, const std::filesystem::path& update)>& set_roots);

}  // namespace hod::laststart
