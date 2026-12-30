// OpenHoD: the rows of dark magic, spirits and beasts in the packages' tables (HoD Map Editor KNOWN_BUGS.md
// B-fork-copy-row-base-table-only).
//
// [code] Each item kind has a table manager (92 bytes, made by sub_823C76A0): +4 the base table's file object (its data
// at +16), +12 a vector of 60-byte entries, one per package table (begin +16, end +20). A package's tables are loaded by
// sub_823C85A0 with sub_8246D160, and sub_8246D530 then checks each one and writes its first (+32) and last (+36) index
// and its end (+40). Weapons, armour, sub-weapons, souls, spells and glyphs find a row with sub_8246D8E8, which looks in
// the base table and then in that vector. Three kinds have the same manager, but the game never finished them: their
// getters (sub_8246E3B0, sub_8246EDE0, sub_8246E328) look in the base table alone, the menus' lists count the base
// table alone, sub_823C8C40 says "the base game" for every index, the loader never asks for darkmagicset and beast4set,
// and it loads spiritset without sub_8246D530's check.
//
// Here are those kinds' lookups with the packages' rows, as sub_8246D8E8, sub_8246D6A8 and sub_8246D740 give them for the
// other kinds (packrows_game.cpp has the ports of the getters and of the loader; the menus' counts are edits in
// items_walks.cpp, the package question one in items_ports.cpp). An index of the base table never reads the packages.
// They read guest memory only and call nothing of the game's.
#pragma once

#include <cstdint>

namespace hod::items::packrows {

// The managers' pointers (lis -32110, then -9860, -9828, -9864).
inline constexpr uint32_t kDarkMagic = 0x8291D97C, kSpirit = 0x8291D99C, kBeast = 0x8291D978;
inline constexpr uint32_t kReady = 0x8291D974;  // lis -32110, -9868: 0 until the game's file system is there
inline constexpr uint32_t kRowBytes = 62;       // a DKMG, SPRT or BST4 row
inline constexpr uint32_t kRowsAt = 20;         // the first row's record in a table's data
inline constexpr uint32_t kEntryBytes = 60;     // a package table in a manager's vector

// The manager's pointer for an item type (7 dark magic, 10 spirit, 11 beast), 0 for every other.
constexpr uint32_t ManagerOf(uint32_t item_type) {
  return item_type == 7 ? kDarkMagic : item_type == 10 ? kSpirit : item_type == 11 ? kBeast : 0;
}

// The row of `index`: the base table's, else the first package table's that covers it, else 0.
uint32_t Row(uint8_t* base, uint32_t manager, uint32_t index);
// One past the highest index of any table. Indexes between the tables have no row.
uint32_t Count(uint8_t* base, uint32_t manager);
// Where the row of `index` is from: 0 the base game, else the package's number, -1 no table has it. Before the base
// table is loaded 0, as the game says.
int32_t Package(uint8_t* base, uint32_t manager, uint32_t index);

}  // namespace hod::items::packrows
