// OpenHoD: the equipped items whose mod is off this run, where the save keeps them: the character's rows (rows.h), or OHEQ's
// kept entries for the game's own characters (../items/items_save.h). The skill sets and slot groups move them along
// with the slot they switch (sets.h, groups.h Guest::pending and keep).
#pragma once

#include "../ids/registry.h"
#include "../items/items_save.h"
#include "chars.h"
#include "rows.h"

namespace hod::chars::offitems {

inline Uuid Take(const Uuid& character, uint32_t slot) {
  const Uuid item = rows::Global().TakePending(character, slot);
  return item.IsNil() ? items::save::TakeKeptEquip(character, slot) : item;
}

inline bool Keep(const Uuid& character, uint32_t slot, const Uuid& item) {
  return rows::Global().PutPending(character, slot, item) || items::save::KeepEquip(character, slot, item);
}

// The game is about to empty a worn slot because the item has no row in any table (sub_82224DD0, at every stage's entry): its
// mod's tables are not in the game although the item has a number and a UUID (the game started without the Mod Loader, a
// table that could not be read). The item stays the character's, as one whose mod is off, and is worn again when its table
// is there. An official item, or one with no UUID, is left to the game.
inline bool KeepRowless(uint32_t character, uint32_t slot, uint32_t item) {
  Uuid iu, cu;
  if (item == 0 || ids::IsOfficial(ids::Kind::Item, item) || !ids::UuidOf(ids::Kind::Item, item, &iu)) return false;
  if (!Global().UuidOfRun(character, &cu) && !ids::UuidOf(ids::Kind::Character, character, &cu)) return false;
  return Keep(cu, slot, iu);
}

}  // namespace hod::chars::offitems
