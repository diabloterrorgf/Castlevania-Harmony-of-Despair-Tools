// OpenHoD: skill sets in the running game (sets.h; OPENHOD_MOVE_SLOTS.md §4.3a).
//
// - Arm (with the character table, title update 2 only): the item resolvers, the frame end (the chord's "skill held"
//   for the pad filter), the stage's enter and leave (pending presses and latches cleared), the loadout message's
//   extra seams (net/ports_loadout.h: the active set's number goes out; the stored sets stay on this PC).
// - OnSkillGate: called from the port of the skill input sub_82450C88 (items_walks.cpp, generated: one `add` line after
//   the three gates and the input record's read). A pending switch applies there, where the game would let a cast
//   start: local player, no attack running. Every guest call puts every register back (behaviour/bh_guestcall.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::chars::sets {

void Arm(bool title_update);
void OnSkillGate(PPCContext& ctx, uint8_t* base);

// The local player's skill sets for the game API's read (frame end / drain thread). False: no local player in a stage.
struct LiveSets {
  uint32_t character = 0;  // run id
  uint16_t sets = 1, active = 0;
  uint32_t pending = 0;
};
bool LocalSets(LiveSets* out);

// The equipment menu (§4.4a (a); hooks in sets_game.cpp): the selector before the page's update (true: it switched)
// and the skill rows' title after the row build.
bool MenuSelectHook(PPCContext& ctx, uint8_t* base, uint32_t menu);
void MenuTitleHook(PPCContext& ctx, uint8_t* base, uint32_t menu);

}  // namespace hod::chars::sets
