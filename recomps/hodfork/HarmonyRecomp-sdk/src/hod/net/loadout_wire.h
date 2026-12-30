// openhod: the loadout message on the wire, with u32 item ids (HoD Tools docs/research/OPENHOD_MOVE_SLOTS.md §6, row
// T-recomp-fork-moveslots-net).
//
// The stock loadout message (game message type 2, alloc tag 110) is sent by sub_8245F528 and applied to the remote
// copy by sub_8245F690 (queued by sub_8247D988, applied in sub_82479998). Stock packs each of the 15 Loadout words as
// `id << 16 | slot` (rlwimi r9,r10,16,0,15), so an item id has 16 bits and an extension id (>= 0x10000, hod::items)
// can't ride it; then comes a 50-byte ability block. 110 bytes.
//
// The fork's form (both ports, ports_loadout.cpp), all big-endian. One loadout is as many messages as it needs, its parts:
//
//   +0   u8   kFormat
//   +1   u8   the loadout's number (the sender counts them): the parts of one loadout have the same
//   +2   u16  count: the slot entries in this part
//   +4   u16  the part, from 0
//   +6   u16  the active skill set
//   +8   200  part 0 only: the ability block: the u32 and the flag (as a u32) at +20 and +24 of the ability record, then the 48
//             f32 from +28 on: speeds and the 44 ability values. (Stock and format 2: 50 bytes, each cut to a signed one, so
//             a total past 127 came wrong: B-fork-online-ability-over-127.)
//   then count x {u32 slot, u32 item id}: part 0 has the 15 stock slots, then the layout's extra slots as far as they
//   fit; the next parts have the rest
//
// so part 0 is 208 + 8 * count bytes and a later one 8 + 8 * count, at most kMaxLen (the session drops a payload over
// 1020 bytes: [session+432] = 1022, checked as len + 2 > 1022 in sub_82441518). Part 0 alone is a whole loadout for the
// game (the stock slots and the abilities); the extra slots are only kept (Assembly), so a lost part loses those and
// nothing else. The item id field is a whole u32: idsync (src/online/game) rewrites it in place to this PC's number
// before the game's handler copies the message, so the receive port reads this PC's ids.
//
// Changing this form bumps online::mesh::kProtocolVersion: fork peers of another version, and stock peers, are refused
// at admission (F7_ONLINE.md §5).
//
// Pure and header-only: used by the ports, by idsync (src/online/game/idsync.cpp) and by the unit tests.
#pragma once

#include <cstdint>
#include <vector>

namespace hod::net::loadout {

inline constexpr uint8_t kFormat = 3;  // (1: one message, u16 slots: online protocol 3 to 14; 2: the abilities as bytes: to 26)
inline constexpr uint32_t kStockSlots = 15;
inline constexpr uint32_t kHeaderBytes = 8;
inline constexpr uint32_t kAbilityBytes = 200;
inline constexpr uint32_t kAbilityAt = kHeaderBytes;  // (part 0)
inline constexpr uint32_t kEntryBytes = 8;
inline constexpr uint32_t kMaxLen = 1020;
inline constexpr uint32_t kMinLen = kHeaderBytes + kEntryBytes;  // a later part with one entry

// Where a part's entries start, the entries that fit in it, and its length with `count` entries.
constexpr uint32_t EntriesAt(uint32_t part) { return part == 0 ? kAbilityAt + kAbilityBytes : kHeaderBytes; }
constexpr uint32_t MaxEntries(uint32_t part) { return (kMaxLen - EntriesAt(part)) / kEntryBytes; }  // 101, then 126
constexpr uint32_t SizeFor(uint32_t count, uint32_t part = 0) { return EntriesAt(part) + kEntryBytes * count; }
// The parts a loadout with `extra` entries after the stock slots needs.
constexpr uint32_t PartsFor(uint32_t extra) {
  const uint32_t first = MaxEntries(0) - kStockSlots;
  return extra <= first ? 1 : 1 + (extra - first + MaxEntries(1) - 1) / MaxEntries(1);
}

inline uint16_t Be16(const uint8_t* p) { return static_cast<uint16_t>((p[0] << 8) | p[1]); }
inline uint32_t Be32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}

// The slot entries of a message of len bytes, or 0 when it is not one of ours: another format byte, no entries, or a
// length other than its part's with that count.
inline uint32_t Count(const uint8_t* p, uint32_t len) {
  if (!p || len < kMinLen || len > kMaxLen || p[0] != kFormat) return 0;
  const uint32_t n = Be16(p + 2);
  return n != 0 && len == SizeFor(n, Be16(p + 4)) ? n : 0;
}
// Of a message Count took:
inline uint8_t SerialOf(const uint8_t* p) { return p[1]; }
inline uint32_t PartOf(const uint8_t* p) { return Be16(p + 4); }
inline uint16_t ActiveOf(const uint8_t* p) { return Be16(p + 6); }
inline uint32_t SlotAt(const uint8_t* p, uint32_t i) { return Be32(p + EntriesAt(PartOf(p)) + kEntryBytes * i); }
// The offset of entry i's item id (the field idsync rewrites).
inline uint32_t IdOffset(const uint8_t* p, uint32_t i) { return EntriesAt(PartOf(p)) + kEntryBytes * i + 4; }
inline uint32_t IdAt(const uint8_t* p, uint32_t i) { return Be32(p + IdOffset(p, i)); }

struct SlotItem {
  uint32_t slot = 0;  // 15 and up (the stock slots 0-14 are the Loadout head's, read and written by the ports)
  uint32_t id = 0;    // this PC's item id (0: empty)
};

// A remote player's extra slots, put together from its loadouts' parts. Part 0 starts over; a later part counts only as
// the next one of the same loadout (one was lost or is late: the slots after it stay out until the next loadout).
struct Assembly {
  uint16_t active = 0;
  std::vector<SlotItem> slots;
  uint8_t serial = 0;
  uint32_t next = 0;  // the part waited for (0: none yet)
  bool Take(uint8_t s, uint32_t part, uint16_t act, const std::vector<SlotItem>& in) {
    if (part == 0) {
      serial = s;
      active = act;
      slots.clear();
    } else if (part != next || s != serial) {
      return false;
    }
    next = part + 1;
    slots.insert(slots.end(), in.begin(), in.end());
    return true;
  }
};

}  // namespace hod::net::loadout
