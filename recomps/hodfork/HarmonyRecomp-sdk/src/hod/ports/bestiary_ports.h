// openhod: the Monster Compendium's fixed-slot functions as source ports (bestiary_ports.cpp, compendium_page.cpp).
#pragma once

#include <cstdint>

#include "../guestaddr.h"

namespace hod::bestiary_ports {

// A Compendium list entry (sub_823F7178's list): stock {u32 record, u8 index (wraps above 255), u8 never_defeated}
// in 8 bytes; the port's entries are 12 bytes with the whole record index as a u32 at +8.
inline constexpr uint32_t kEntryBytes = 12;
inline constexpr uint32_t kEntryIndex = 8;

// The record index of a list entry, whole. The game's `lbz 4(entry)` wraps above 255: another enemy's picture or name.
inline uint32_t EntryIndex(uint8_t* base, uint32_t entry) {
  return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, entry + kEntryIndex)));
}

}  // namespace hod::bestiary_ports
