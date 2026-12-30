// OpenHoD: the item icon questions inside the game's functions (icons.h; gen_items_walks.py ICON puts the calls in).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "itemtable.h"

namespace hod::items::icons {

bool CellSlow(PPCContext& ctx, uint8_t* base);
uint32_t SheetSlow(PPCContext& ctx, uint8_t* base, uint32_t id, uint32_t stock);

// At the entry of sub_823C9448 (r3 = the item id). True: answered, r3 is the cell. False: the game's code goes on, with r3
// the id to read (another item's for "like": it is only decoded from there on).
inline bool Cell(PPCContext& ctx, uint8_t* base) { return AnyListed() && CellSlow(ctx, base); }

// The sheet index of `id`, where `stock` is the index the game's code has just made. Changes no register.
inline uint32_t Sheet(PPCContext& ctx, uint8_t* base, uint32_t id, uint32_t stock) {
  return AnyListed() ? SheetSlow(ctx, base, id, stock) : stock;
}

}  // namespace hod::items::icons
