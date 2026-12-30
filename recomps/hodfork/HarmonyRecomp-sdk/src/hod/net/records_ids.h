// openhod: item numbers inside the player records, mapped to this PC's by UUID (HoD Tools
// docs/research/OPENHOD_UUID_CONTENT.md §5.3 W3/W4; row T-recomp-fork-uuid-item-online-records).
//
// Two player records (message types 0/1, parsed by the port of sub_82440108 in ports_player.cpp) carry an item as an
// index within its item kind, in the SENDER's numbering:
//   - PAMA (record type 0): the guardian soul, record +72 u8 soul index (255 = none), then its level at +73; whole on the
//     wire (a u32 at the end of the body) and in the record (records_wide.h).
//     The replay (sub_824626F0) hands it to sub_824504F0(player, index or -1, level), which makes or kills the remote
//     copy's guardian soul. The sender has it from player+2696 (sub_82461F50 type 0).
//   - PASH (record type 3): n 20-byte spawn entries, each +0 u16 index, +6 u8 cast kind, +7 sub. The replay hands each
//     to sub_8244CA98(player, index, kind, sub, ...), which makes the launcher (sub_8246C4B0) that spawns the shot.
// Type 1 records are compressed (sub_825F20B8), so the mapping is in the parser's port, after the record is unpacked
// and before it is queued for the replay: never a receive-buffer rewrite.
//
// The cast kinds are the launcher's (BEHAVIOUR_API_SPEC.md G7b): 1 weapon, 2 subweapon, 3 soul, 4 dark magic, 5 spell,
// 6 glyph, 7 spirit, 8 beast, 10 martial art index items of the item type below; 9 (weapon skill) and 11 (union; sub 1
// is the mods' own channel) do not, and keep their index. An entry on the mods' channel names a script mod: MapMod below.
//
// What the parser does with the answer (ports_player.cpp):
//   - kKeep: nothing (the same number here, no UUID on either side, or no mapper armed);
//   - kMapped: the index becomes `local`;
//   - kMissing: the item isn't installed here (or its index here doesn't fit the field): a PASH entry is dropped, so
//     the replay never spawns a shot for it (never another item's shot); a guardian soul becomes none.
// Notices are the mapper's (idsync_game.cpp), once per member and item.
#pragma once

#include <atomic>
#include <cstdint>

namespace hod::net::records {

// The item type (hod::items' type-table types: weapon 3, subweapon 5, soul 6, dark magic 7, spell 8, glyph 9,
// spirit 10, beast 11, martial art 12) a PASH cast kind indexes, or 0 when its index is not an item index.
constexpr uint32_t ItemTypeOfCast(uint32_t cast_kind) {
  switch (cast_kind) {
    case 1: return 3;    // weapon
    case 2: return 5;    // subweapon
    case 3: return 6;    // soul
    case 4: return 7;    // dark magic
    case 5: return 8;    // spell
    case 6: return 9;    // glyph
    case 7: return 10;   // spirit
    case 8: return 11;   // beast
    case 10: return 12;  // martial art
    default: return 0;   // 9 weapon skill, 11 union (sub 1: the mods' channel), anything else
  }
}
inline constexpr uint32_t kSoulType = 6;

enum class Map : uint8_t { kKeep, kMapped, kMissing };

// member: the sender's game member id (the parser's r3, as sub_8247BD18 takes it); type/index: the sender's item;
// limit: the highest index the field holds here (PASH 0xFFFF, PAMA wide::kSoulMax).
using MapIndexFn = Map (*)(uint32_t member, uint32_t type, uint32_t index, uint32_t limit, uint32_t* local);

inline std::atomic<MapIndexFn>& MapperSlot() {
  static std::atomic<MapIndexFn> slot{nullptr};
  return slot;
}
// idsync_game.cpp sets it while armed (nullptr: every number kept).
inline void SetMapper(MapIndexFn fn) { MapperSlot().store(fn); }
inline Map MapIndex(uint32_t member, uint32_t type, uint32_t index, uint32_t limit, uint32_t* local) {
  const MapIndexFn fn = MapperSlot().load(std::memory_order_acquire);
  return fn ? fn(member, type, index, limit, local) : Map::kKeep;
}

// The mods' channel (kind 11 / sub 1): an entry that names a script mod by the sender's number for it. `entry` = its 20
// bytes as on the wire, rewritten in place to this PC's number (online/game/modsync.h). False: the entry is left out (the
// mod isn't here). modsync_game.cpp sets it while armed (nullptr: every entry kept as it is).
using MapModFn = bool (*)(uint32_t member, uint8_t entry[20]);
inline std::atomic<MapModFn>& ModMapperSlot() {
  static std::atomic<MapModFn> slot{nullptr};
  return slot;
}
inline void SetModMapper(MapModFn fn) { ModMapperSlot().store(fn); }
inline bool MapMod(uint32_t member, uint8_t entry[20]) {
  const MapModFn fn = ModMapperSlot().load(std::memory_order_acquire);
  return !fn || fn(member, entry);
}

}  // namespace hod::net::records
