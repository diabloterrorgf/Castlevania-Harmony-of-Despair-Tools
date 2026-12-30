// OpenHoD: the drops format 2 mods give an enemy, on its page of the Monster Compendium (B-fork-compendium-mod-drops).
//
// Read in the code (title update 2): the page's object (sub_823F7700 fills it) shows one or two entries, "sides". For each,
// text widgets for the common and the rare drop (a name and a chance) and the soul's chance; sub_823F82A0 sets them once.
// The page's draw (sub_823F7C40) hides the chances and draws stars in their place (sub_823F8D18) while the player has no
// way to see numbers (page +193), and nine orbs for the soul's level (sub_823F9208). A name is "???" until the player has
// had the item (the save's inventory byte, bit 0; items_inv.h keeps a mod's by UUID in OHIT), a soul until its level is 1.
//
// Here: the mods' list for the enemy (itemtable.h DropFor, as the drop roll reads it) fills the two item rows the
// enemy's own record leaves empty; when there are more, the two rows of that side change every kStepMs to the next two, and
// come back to the first. The first mod soul of an enemy that has none of its own stands in the soul's row, as the game shows
// a soul; any other soul is an item row, by name. An enemy without a list, and every page while no mod has one, is the game's.
//
// The chance shown is the number the roll is held against, as on the game's own rows (loot.h DropChance on the whole list,
// shared by weight; the dice make small ones hit more often, DropRoll) with the Luck and rings
// the page itself reads.
#pragma once

#include <cstdint>
#include <functional>
#include <vector>

#include <rex/ppc/context.h>

#include "../items/loot.h"

namespace hod::compendium_drops {

inline constexpr uint32_t kStepMs = 3000;

struct Row {
  uint32_t id = 0;      // a mod's item, 0: none
  uint8_t own = 0;      // 1 / 2: the record's common / rare drop
  uint32_t chance = 0;  // 1/10,000, as it rolls now (a mod's)
  bool operator==(const Row&) const = default;
};
struct Plan {
  Row soul;               // id 0: the soul's row stays the game's
  std::vector<Row> rows;  // two a step, never empty when the enemy has a list
  size_t Steps() const { return rows.size() / 2; }
};

// What the opening player is, for the chances.
struct Player {
  int32_t luck = 0;
  uint32_t thief_rings = 0, soul_rings = 0;
  bool earns_souls = false;  // souls come from the soul roll, apart from the items (soul_drops.h Earns)
};

// The rows for an enemy whose record has a common drop, a rare drop, a soul or not. `list`: the mods' (loot.h Usable
// of all: one per item).
Plan Make(bool common, bool rare, bool soul, const std::vector<items::loot::Weighted>& list, const Player& p,
          const std::function<bool(uint32_t)>& is_soul, const std::function<bool(uint32_t)>& can_use);

// The game's stars for a chance (sub_823F8DC8): 5 up to 1%, 4 up to 3%, 3 up to 10%, 2 up to 30%, else 1; 0 for none.
uint32_t Stars(uint32_t chance);

// At the end of sub_823F82A0, before its frame goes (page: its object): the first step is put on the page. The registers are left as they were.
void Opened(PPCContext& ctx, uint8_t* base, uint32_t page);

// Tests: the time in milliseconds (nullptr: the steady clock).
void SetClock(uint64_t (*now_ms)());

}  // namespace hod::compendium_drops
