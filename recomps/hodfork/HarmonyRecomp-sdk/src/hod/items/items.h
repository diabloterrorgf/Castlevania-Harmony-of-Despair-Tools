// OpenHoD: item ids without fixed per-kind ranges (HoD Map Editor docs/research/OPENHOD_MOVE_SLOTS.md §3; row
// T-recomp-fork-moveslots-ids).
//
// The game decodes an item id against a static table of 17 type bases at 0x821D4878 (0, 1, 41, 51, 551, 1551, 1651,
// 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331): type t holds the ids [T[t], T[t+1]), so each kind has a
// fixed number of indexes (glyphs 100, spells 200, souls 200, ...). This codec keeps every stock id exactly as the
// table gives it, and adds **extension ids** for indexes past a kind's stock range:
//
//   id = 0x10000 + (type << 20) + (index - range(type)),   range(type) = T[type+1] - T[type]
//
// so an extension id names its kind and index by itself: no run table, the same id on every PC for the same
// (kind, index), and an index within a kind may go up to range + 2^20 - 1. Types 3-15 (the item kinds) only. The Mod
// Loader writes a mod's table rows from that index on (the table's `first`), and its identity.txt numbers are these ids.
//
// The core here is pure (the table is passed in); the ports (items_ports.cpp) read the table from guest memory.
#pragma once

#include <cstdint>

namespace hod::items {

inline constexpr uint32_t kTypeTable = 0x821D4878;  // u32[17], big-endian, in the game image
inline constexpr uint32_t kTypeCount = 16;          // types 0-15; entry 16 is the end of type 15
inline constexpr uint32_t kStockIdEnd = 8331;       // T[16]: the inventory byte array's size (save +0x3E8)
inline constexpr uint32_t kExtBase = 0x10000;
inline constexpr uint32_t kExtShift = 20;
inline constexpr uint32_t kExtMask = (1u << kExtShift) - 1;
inline constexpr uint32_t kExtFirstType = 3, kExtLastType = 15;

// True for an extension id (a valid type 3-15 in bits 20-23 above kExtBase).
constexpr bool IsExt(uint32_t id) {
  if (id < kExtBase) return false;
  const uint32_t t = (id - kExtBase) >> kExtShift;
  return t >= kExtFirstType && t <= kExtLastType;
}
constexpr uint32_t ExtType(uint32_t id) { return (id - kExtBase) >> kExtShift; }
constexpr uint32_t ExtOffset(uint32_t id) { return (id - kExtBase) & kExtMask; }

struct Decoded {
  uint32_t type;   // 0-15
  uint32_t index;  // within the kind
  bool ext;
};

// The game's decode (sub_823C8BE8 and the inline walks), exact for every id that is not an extension id: type = the
// t with T[t] <= id < T[t+1], searched from t = 0 against T[1..16]; an id at or past T[16] gives type 0 and index 0,
// and id 0 gives index -1 (0xFFFFFFFF), as the game does. An extension id gives its own type and range + offset.
Decoded Decode(const uint32_t table[17], uint32_t id);

// The id of (type, index): T[type] + index inside the stock range, else the extension id. False for a type outside
// 3-15 with an index past its range, or an offset that doesn't fit 20 bits.
bool IdOf(const uint32_t table[17], uint32_t type, uint32_t index, uint32_t* id);

// The inline id builds (`T[type] + index`, sweep_items.py kind "build"): base_word is the T[type] the code loaded and
// index the word it adds. An index past the stock range of an item kind (3-15) gives the extension id (IdOf); every
// other input gives the game's own sum, bit for bit (so stock data, whose indexes are in range, is unchanged). The
// type comes from base_word: the bases of types 3-15 are all different.
uint64_t BuildId(const uint32_t table[17], uint64_t base_word, uint64_t index);

// The per-kind loops with a type base as an immediate (gen_items_walks.py LITERAL), which run from the kind's base to
// base + count, count being the kind's highest table index + 1 (sub_8246D6A8), mod tables included:
// IndexIn is `addi D,id,-kbase`, the index of id within kbase's kind: an extension id of that kind gives range +
// offset, every other id the game's difference, bit for bit.
uint64_t IndexIn(const uint32_t table[17], uint64_t id, uint32_t kbase);
// NextInKind is `addi id,id,1` as the loop's step: after the last stock id of an item kind (3-15) comes the kind's
// first extension id, so with the bound built by BuildId (or tested by IndexIn) the loop goes on to the mod rows past
// the stock range; every other id gives the game's sum.
uint64_t NextInKind(const uint32_t table[17], uint64_t id);

}  // namespace hod::items
