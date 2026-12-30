// OpenHoD: mastery past the stock words (HoD Map Editor docs/research/OPENHOD_MOVE_SLOTS.md §3.3; row
// T-recomp-fork-uuid-mastery).
//
// The game keeps mastery as u32 words at save model + 0x2638 + c * 200 + n * 4 (c = character id - 1, below 16; n =
// the item's index within its kind, below 50), capped at 99,999. It is earned for subweapons, glyphs, spirits and
// beasts (sub_8245D008, kinds 5/9/10/11) and read by sub_823CA6D8 (the wave level sub_8245D320 and the skill pages
// call it) and the menu's progress bar (sub_823E5050). An index of 50 or more, or any extension id (items.h), has no
// word: stock skips the award and reads 0.
//
// Those go here instead, with every mod item that has a UUID (Routed), keyed by (save model, character id, item id):
// the ports (items_walks.cpp, gen_items_walks.py MASTERY edits) read and add through this store when Routed(id, index),
// and use the stock word otherwise, so official items keep their mastery where a stock save has it. OHIT
// (OPENHOD_UUID_CONTENT.md §4.2, items_save) saves the store by item and character UUID; every load and the game's
// reset clear it first (items_save's Loaded).
#pragma once

#include <cstdint>
#include <vector>

namespace hod::items::mastery {

inline constexpr uint32_t kOffset = 0x2638;     // save model + 0x2638
inline constexpr uint32_t kRowBytes = 200;      // 50 words per character
inline constexpr uint32_t kStockIndexes = 50;   // `cmplwi cr6,r3,50`
inline constexpr uint32_t kStockCharacters = 16;  // `cmplwi cr6,r7,16`
inline constexpr uint32_t kCap = 99999;         // `lis r10,1; ori r10,r10,34463`

// True when (id, index) goes to this store instead of a stock word: an extension id, an index of 50 or more, or a
// non-official item with a UUID this run (registry.h; the stock word is keyed by character and index only, shared by
// every kind's item at that index, so only official items and mod items without a UUID keep theirs). Id 0
// (sub_823C8BE8's index 0xFFFFFFFF) is never routed: stock skips it, so do the ports.
bool Routed(uint32_t id, uint32_t index);

// character: the character id (1-16, the game's c + 1).
uint32_t Get(uint32_t model, uint32_t character, uint32_t id);
void Set(uint32_t model, uint32_t character, uint32_t id, uint32_t points);
// The award's add: old + points (u32, as the game adds), then capped at kCap.
void Add(uint32_t model, uint32_t character, uint32_t id, uint32_t points);

struct Entry {
  uint32_t character;
  uint32_t id;
  uint32_t points;
};
// Every nonzero entry of this model, sorted by (character, id).
std::vector<Entry> Snapshot(uint32_t model);
// One character's, sorted by id.
std::vector<Entry> Of(uint32_t model, uint32_t character);
// Replaces this model's entries (OHIT load; an empty list clears them). Entries with points 0, character 0 or id 0
// are dropped.
void Restore(uint32_t model, const std::vector<Entry>& entries);
void Clear(uint32_t model);

}  // namespace hod::items::mastery
