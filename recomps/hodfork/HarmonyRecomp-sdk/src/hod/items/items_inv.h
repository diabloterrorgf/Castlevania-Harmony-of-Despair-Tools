// OpenHoD: the inventory bytes of extension ids (OPENHOD_MOVE_SLOTS.md §3.2; row T-recomp-fork-moveslots-ids).
//
// The game keeps one inventory byte per item id at save model + 0x3E8 + id (bits: 0 seen, 1 owned, high nibble
// copies), for ids below 8331. Extension ids (items.h) keep theirs here, per save model: the ported accessors
// (items_walks.cpp, gen_items_walks.py "inv" edits) read and write this store when the id is an extension id, and the
// guest bytes otherwise. OHIT (OPENHOD_UUID_CONTENT.md §4.2) saves it by item UUID: Snapshot / Restore.
#pragma once

#include <cstdint>
#include <utility>
#include <vector>

#include "items.h"

namespace hod::items::inv {

inline constexpr uint32_t kInvOffset = 1000;  // save model + 0x3E8

uint8_t Get(uint32_t model, uint32_t id);
void Set(uint32_t model, uint32_t id, uint8_t value);
// Every extension id with a nonzero byte in this model, sorted by id (for OHIT and the owned count).
std::vector<std::pair<uint32_t, uint8_t>> Snapshot(uint32_t model);
// Replaces this model's bytes (OHIT load; an empty list clears them).
void Restore(uint32_t model, const std::vector<std::pair<uint32_t, uint8_t>>& bytes);
void Clear(uint32_t model);
// How many extension ids of this model have the owned bit (1) set: their share of the game's owned count
// (sub_82224B48, achievement 9 at 300 owned).
uint32_t CountOwned(uint32_t model);

// The compare `cmplwi id,8331` in a ported accessor: an extension id passes the bound (it has a byte here).
constexpr uint32_t Bounded(uint32_t id) { return hod::items::IsExt(id) ? 0 : id; }

}  // namespace hod::items::inv
