// OpenHoD only: the behaviour engine's item calls take a mod's extension item ids (row T-recomp-fork-lua-item-ext; HoD
// Tools docs/research/OPENHOD_MOVE_SLOTS.md §3, OPENHOD_GAME_API.md "API 5"). Not part of the vendored proxy copy
// (sync_behaviour.py never writes it).
//
// On the proxy the engine's item calls stop at the stock ids 1-8330 (bh_game_api.h kMaxItemId: the save's inventory
// bytes). OpenHoD gives a mod item past its kind's stock range an extension id (src/hod/items/items.h), whose
// inventory byte and mastery points live in the fork's stores (items_inv.h, items_mastery.h). The vendored engine's
// HOD_FORK_HOST blocks ask this header:
//   - hod.equip (Lua and WASM): an extension id passes the argument check (item_ext); features.h behaviour_equip then
//     looks up its row (sub_823C8C40 >= 0, as the game API's ItemArg) at the drain, before any other game function
//     sees it: no row, no equip (refused, logged as the game's refusals are);
//   - hod.owned (Lua and WASM): an extension id, or a (kind, index) past the kind's stock range, reads its copies from
//     the fork's inventory store (owned_ext); an id no loaded mod has reads 0, as the game API's save.owned;
//   - hod.mastery (Lua and WASM): a skill whose (kind, index) the game's ports keep in the fork's mastery store
//     (items::mastery::Routed: past the stock range, an index of 50 or more, or a mod item with a UUID) reads it there
//     (mastery_ext), as the game API's save.mastery; every other skill keeps the save's stock word.
//
// Everything here is plain C++ on the engine's numbers, so src/hod/tests/test_itemext.cpp runs it natively with fake
// resolvers. bh_host.cpp sets the resolvers at boot (the live model's item type table and save, the items stores).
#pragma once
#include <cstdint>

#include "../items/items.h"
#include "bh_charuuid.h"   // (run_known: a mod character's number)

namespace bhfork {

static const int64_t kStockItemLast = 0x208A;   // (8330: the save's inventory bytes, bh_game_api.h kMaxItemId)

// ---- the resolvers (bh_host.cpp: the live model and src/hod/items; a test: its fakes) ----
// The item type table (the image's u32[17] at items::kTypeTable, host order); false: unreadable now.
inline bool (*g_item_table)(uint32_t table[17]) = nullptr;
// This machine's save model's inventory byte of an extension id (copies = byte >> 4); -1: no save model now.
inline int (*g_item_ext_byte)(uint32_t id) = nullptr;
// This machine's save model's mastery points of a character (1-16 or a run id) on an item kept in the fork's store; -1:
// no save model.
inline int64_t (*g_item_ext_mastery)(int character, uint32_t id) = nullptr;
// items::mastery::Routed: true when (id, index) is kept in the fork's mastery store, not a stock word.
inline bool (*g_item_routed)(uint32_t id, uint32_t index) = nullptr;

// A mod's extension item id (items.h: a type 3-15 above 0x10000): the shape only, no game function asked.
inline bool item_ext(int64_t id) {
  return id > kStockItemLast && id <= 0xFFFFFFFFll && ::hod::items::IsExt(static_cast<uint32_t>(id));
}

// hod.owned past the stock bytes. type -1: index is an item id; else an item kind 1-15 and its index. -2: not an
// extension item (the engine's stock read answers it); -1: nil (no save model, or the type table unreadable for a
// (kind, index) past the stock range); else the copies (byte >> 4; 0 for an id no loaded mod has).
inline int owned_ext(int type, int64_t index) {
  uint32_t id = 0;
  if (type == -1) {
    if (!item_ext(index)) return -2;
    id = static_cast<uint32_t>(index);
  } else {
    if (type < static_cast<int>(::hod::items::kExtFirstType) || type > static_cast<int>(::hod::items::kExtLastType) ||
        index < 0 || index > 0xFFFFFFFFll)
      return -2;
    uint32_t t[17];
    if (!g_item_table || !g_item_table(t)) return -1;
    if (t[type + 1] < t[type] || static_cast<uint64_t>(index) < t[type + 1] - t[type]) return -2;   // (in range)
    if (!::hod::items::IdOf(t, static_cast<uint32_t>(type), static_cast<uint32_t>(index), &id) ||
        !::hod::items::IsExt(id))
      return -1;
  }
  const int byte = g_item_ext_byte ? g_item_ext_byte(id) : -1;
  return byte < 0 ? -1 : byte >> 4;
}

// The item type of a game skill kind the mastery counts (bh_game.h game_mastery_kind: 1 subweapon, 3 glyph, 6 spirit,
// 7 beast; 8245D008's item types 5, 9, 10, 11); 0 for any other.
inline uint32_t mastery_item_type(int game_kind) {
  switch (game_kind) {
    case 1: return 5;
    case 3: return 9;
    case 6: return 10;
    case 7: return 11;
    default: return 0;
  }
}

// hod.mastery for skill (game kind, index) of a character (1-16 or a mod character's run id): its item id (the kind's base + index, or the extension
// id past the stock range: items::IdOf), then the fork's store when items::mastery::Routed says the game keeps it there.
// -2: a stock word (the engine's own read answers it: index below 50); -1: nil (no save model, the type table
// unreadable); else the points.
inline int64_t mastery_ext(int character, int game_kind, int64_t index) {
  const uint32_t type = mastery_item_type(game_kind);
  if (!type || !((character >= 1 && character <= 16) || run_known(character)) || index < 0 || index > 0xFFFFFFFFll) return -2;
  uint32_t t[17], id = 0;
  if (!g_item_table || !g_item_table(t)) return index < 50 ? -2 : -1;
  if (!::hod::items::IdOf(t, type, static_cast<uint32_t>(index), &id)) return -1;
  if (!g_item_routed || !g_item_routed(id, static_cast<uint32_t>(index))) return index < 50 ? -2 : -1;
  return g_item_ext_mastery ? g_item_ext_mastery(character, id) : -1;
}

}  // namespace bhfork
