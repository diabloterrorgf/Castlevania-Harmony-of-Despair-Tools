// OpenHoD: extra slot groups in the running game (groups.h; OPENHOD_MOVE_SLOTS.md §4.3b).
//
// - Arm (with the character table, title update 2 only): the item resolvers; with no groups this start nothing else
//   runs (every hook below returns at once).
// - The equipment menu (hooks in sets_game.cpp, one strong hook per function): MenuSelectHook before the page's update
//   (left / right on a ring's host row rotate it: true when it did), MenuTitleHook after the row build (the host row's
//   title names the front).
// - OnStatRebuild: called from the port of the Loadout's stat rebuild sub_8245ABE8 (items_walks.cpp, generated: one `add`
//   line where the 15-slot loop starts, after its gate). It adds the local player's character's live stored items
//   through sub_8245DF78 into the same stat sums. Every guest call puts every register back (behaviour/bh_guestcall.h).
// - The copy count sub_82224F48 (REX_HOOK_RAW in groups_game.cpp): the game's count plus the live stored items of the
//   character in the slot's duplicate group.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::chars::groups {

void Arm(bool title_update);
void OnStatRebuild(PPCContext& ctx, uint8_t* base);
bool MenuSelectHook(PPCContext& ctx, uint8_t* base, uint32_t menu);
void MenuTitleHook(PPCContext& ctx, uint8_t* base, uint32_t menu);

}  // namespace hod::chars::groups
