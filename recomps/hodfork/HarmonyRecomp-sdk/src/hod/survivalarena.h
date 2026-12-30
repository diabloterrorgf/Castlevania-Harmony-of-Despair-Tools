// openhod: Survival on a level of the player's choice, in source (HoD Tools docs/research/SURVIVAL_CHAPTERS.md, SURVIVAL_STAGES.md).
//
// Stock, Survival always plays the stage list's position 0 (stage00_00, Chapter 1's map) with data/stage/survival_set.dat
// in place of its own set file: the stage start sub_82593438(index) writes `Survival ? 0 : index` into the stage
// manager's +0x0C, and the stage load (sub_82592B18) then reads list[+0x0C]'s map from its package, and in Survival
// that package's survival_set(_hard).dat. The menus have the chapter's choice in Survival too, held to chapter 1.
//
// Here one rule says which stages Survival plays (Plays): position 0, and every stage whose package has both Survival set
// files, each with a player start. The ports of the menus' functions (ports/make_ports.py, chapters_gen.cpp) ask it:
//   82415AF8            Select a Chapter's list
//   824033C8, 82403560, 82403AF8, 824043D8   Create a Team: the row Chapter, there when Any()
//   8240F870            a new room, 8240B700, 8240C2B8 the team's page, 824073A0, 824077B8 Preparations, 82414908 the choice in
//                       Select a Chapter, 8247CB18 what a guest is told: the room's level
//   82593438            the stage start: the chosen position (GameData +0xFC3, the host's on a guest)
// With no such stage installed every one of them does what the game does.
//
// The first choice in a run of the game is the game's own stage, or once the arena the Mod Loader's old "Survival arena"
// was set to: <HOD_FEATURE_DATA>\kinds\survival_arena.txt (HoD Tools hodlib/survivalarena.py fork_text), ASCII:
//   survivalarena 1
//   <stage name>          the level's stage (its stageNN_def.dat's, e.g. stage31_99)
// The file goes when it was taken. No file, or one that can't be read or parsed (logged): the game's own stage.
//
// Online: the host's level goes with the room state and the start as co-op's chapter does (online/game/chsync.h).
#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <string>

namespace hod::survivalarena {

inline constexpr uint32_t kStageManager = 0x8291D9C8;  // -> the stage manager (heap object)
inline constexpr uint32_t kGameState = 0x82933588;     // +0xFB8: the mode (2 = Survival)
inline constexpr uint32_t kOffMode = 0xFB8;
inline constexpr uint32_t kModeSurvival = 2;
inline constexpr uint32_t kOffChosen = 0xFC3;   // the chosen list position (a wide byte: chars/current.h)
inline constexpr uint32_t kOffList = 0xCC;  // stage list begin / end (pointers to entries)
inline constexpr uint32_t kOffListEnd = 0xD0;
inline constexpr uint32_t kEntryPackage = 4;    // an entry: +0 its chapter, +4 its package's place in the package list (-1: the game's)
inline constexpr uint32_t kEntryName = 0x10;    // +0x10 -> the stage's name (NUL-terminated)
inline constexpr uint32_t kPackageList = 0x8291D9D4;  // -> { +4 begin, +8 end } of 36-byte records, +0 the drive's name (packages.h)
inline constexpr uint32_t kPackageBytes = 36, kDriveRoom = 24;
inline constexpr uint32_t kMaxList = 1u << 20;  // (more records than the game's memory holds: a damaged list)
inline constexpr size_t kMaxName = 31;        // (stage names are short: stage00_00, stage31_99)
inline constexpr size_t kMaxFileBytes = 4096;
inline constexpr size_t kSetHead = 0x20;      // a set file's head (HoD Tools hodlib/stage.py SetFile)
// the lobby's settings (GameData +19228 ->)
inline constexpr uint32_t kOffRoom = 19228;
inline constexpr uint32_t kRoomRow = 200, kRoomNumber = 2356, kRoomCoop = 4;

// Parses the old choice's text: true with the arena's stage name in *stage. False with the reason in why on anything else
// (a header other than "survivalarena 1", no stage line, more than one, a name not of letters, digits, _ - . (1-31)).
bool Parse(const char* text, size_t n, std::string* stage, char* why, size_t why_n);

// The list position of the stage named `stage` in the stage manager at guest address mgr; -1 when it is not there or
// the list can't be read.
int Find(uint8_t* base, uint32_t mgr, const std::string& stage);

// Whether a set file with this head and size has a player start in it.
bool HasStart(const uint8_t* head, size_t n, uint64_t size);

// The first bytes of a file through the game's file system ("DLC20:\data\stage\survival_set.dat"), and its size. False: no such file.
using Reader = bool (*)(const std::string& path, uint8_t* head, size_t n, size_t* got, uint64_t* size);
void SetReader(Reader read);

// The stage list was built again (packages came or went): what is known about its stages counts no more.
inline std::atomic<uint32_t> g_lists{0};
inline void ListMade() { g_lists.fetch_add(1); }

// Survival can play the stage at this list position.
bool Plays(uint8_t* base, uint32_t row);
// The same by the stage's chapter number; false for one that isn't in the list.
bool PlaysChapter(uint8_t* base, uint32_t number);
// A lobby is there and it is Survival's, and the number of its room's level when that isn't the game's own stage (0: it is).
bool InRoom(uint8_t* base, uint32_t* number = nullptr);
// There is one besides the game's own.
bool Any(uint8_t* base);

// The list position Survival starts: the chosen one, or 0 when Survival can't play that. For the stage start's port, and for whoever
// must name the stage that start will pick before it runs (collision.cpp's stage-enter check: quiet, no log line).
uint32_t Index(uint8_t* base, uint32_t mgr, bool quiet = false);

// ---- the menus' ports. `room`: the lobby's settings.
// Create a Team opens in a Survival room: the chapter's number it starts with, in place of the last room's (`number`).
uint32_t FormNumber(uint8_t* base, uint32_t room, uint32_t number);
// The row Chapter there may stop at this list position (co-op, and with no level for Survival: at any).
bool FormTakes(uint8_t* base, uint32_t row);
// The room's level (by its number) is one of Survival's besides the game's own: the port goes the way of co-op with it.
bool RoomPlays(uint8_t* base, uint32_t room);
// The number the room goes on with when its host looks for more members (1: the game's own).
uint32_t KeptNumber(uint8_t* base, uint32_t room);
// The host makes a room: the level it shows is the one just chosen from the start on, not the last room's (a guest who comes at once
// is told by it).
void NewRoom(uint8_t* base, uint32_t room);
// A guest is told the room's level, by its position here: the room's number too, so it stays on that level when this player becomes its host.
void RoomIs(uint8_t* base, uint32_t room, uint32_t row);
// The player chose this position for a Survival room. True: it is one besides the game's own.
bool Chose(uint8_t* base, uint32_t row);

// Tests: the old choice in place of the file's ("": none; nullptr: the file again, read anew), and nothing known or chosen.
void ResetForTest(const std::string* old_choice);

}  // namespace hod::survivalarena
