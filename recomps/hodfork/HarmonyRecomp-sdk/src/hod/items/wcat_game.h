// OpenHoD: weapon category pages in the running game (wcat.h; OPENHOD_MOVE_SLOTS.md §4.4a (b)).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "wcat.h"  // (PageBound: the page apply's port in items_walks.cpp)

namespace hod::items::wcat {

// In place of `bl sub_8246C700` in the menu's walks (gen_items_walks.py CALL): r3 a weapon index (sub_823C8BE8's), out
// r3 its menu category: a declared "menu_category" when the weapon has one, else sub_8246C700's answer.
void MenuCategoryCall(PPCContext& ctx, uint8_t* base);

// After the game's row build sub_823EAC40 (r3 the equipment page): adds the extra category pages (wcat.h ExtraPages)
// that the row's list has a weapon of, and selects the saved page (wcat_page.h PageOf) when it is one of them.
void AfterRowBuild(PPCContext& ctx, uint8_t* base, uint32_t menu);

}  // namespace hod::items::wcat
