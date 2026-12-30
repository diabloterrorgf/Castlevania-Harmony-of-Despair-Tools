// OpenHoD: a weapon's own art from the item table of format 2 mods (HoD Map Editor MODS_100_INSTALL_PLAN.md §4.3; work
// package F3): what the copy-ports of the weapon object's art loader and path builder ask (ports/weapon_art.cpp,
// gen_copyport.py "weapon_art" and "weapon_path"), and Julius's whip art (chars/modules_game.cpp).
//
// The game finds a weapon's art in its row (WEPN): one u32 of sprite ids per official character, at most 4 parts of 8
// bits, each a file name by a format. An item's openhod_items.json entry replaces that:
//   "files"  the part count is the list's length and part n is the n-th file under data/opd/weapon/ of the package that
//            declared them; the row's sprite ids are not read, so any character draws it;
//   "like"   a game weapon's index stands in for the item's, for the row, the package prefix and the category (the two
//            path forms of character 2): the weapon draws as that game weapon does for the same character.
// Anything not listed keeps the game's own answer.
//
// The game's limits (read in its code): sub_8246CA28's path buffer is 128 bytes of its stack frame; sub_825B5BB8 keeps
// 124 characters of a path after the drive; sub_82486648 and sub_823D2280 copy the file name up to its '.' (or the
// first "_arc" in the whole path) into 32 bytes of their stack frames with no check. A path past those is refused: the
// part is left out, with a log line.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_weapon_files.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace hod::items::weapon_files {

inline constexpr size_t kMaxPath = 124;  // with the drive
inline constexpr size_t kMaxStem = 31;   // the file name without ".opd"

// Where log lines go (nullptr: nowhere). A line is written once per run.
void SetLog(void (*fn)(const std::string&));

// "<drive>:data/opd/weapon/<file>", false (and *why) when the game can't take it.
bool PathOf(const std::string& drive, const std::string& file, std::string* path, std::string* why);

// ---- the ports' questions (base: guest memory; index: a weapon's index, as in the weapon object's +388) ----
// The weapon whose row, prefix and category the art comes from: `index`, or its "like"'s.
uint32_t ArtIndex(uint8_t* base, uint32_t index);
// The part count: the files' number, or `stock` for a weapon with no files.
uint32_t Parts(uint8_t* base, uint32_t index, uint32_t stock);
// The weapon has files of its own.
bool HasFiles(uint8_t* base, uint32_t index);
// Writes part `part`'s path and a NUL into the guest buffer `to` (kMaxPath + 1 bytes or more); its length, 0 when the
// part has no usable file (the art loader skips a part with an empty path).
uint32_t PutPath(uint8_t* base, uint32_t index, uint32_t part, uint32_t to);

// The packageNN.dat number of row `row` of the game's table of open packages (a player's +2344). False: no such row.
// The drive ("package12") the game opened an installed package under, by packageNN.dat's number. False: not open.
bool DriveOf(const uint8_t* base, uint32_t package, std::string* drive);
bool PackageAt(const uint8_t* base, uint32_t row, uint32_t* package);

// ---- Julius's whip art ----
// The first file of item `item_id` (a run-time item id): its package, its path there, and its path for the game. False
// when the item has no files or the path can't be used.
bool FirstFile(uint8_t* base, uint32_t item_id, uint32_t* package, std::string* in_package, std::string* path);
// The .opd has what the whip's two components draw: 9 animations and 2 frames (tools/charhost/templates/julius.json
// "whip_art" "needs"). The game's draw reads a frame past the end unchecked, so a file with fewer isn't used there.
bool DrawsAsWhip(const std::string& opd);

}  // namespace hod::items::weapon_files
