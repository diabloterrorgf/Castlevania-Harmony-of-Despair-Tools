// openhod: the loadout message's ports (ports_loadout.cpp; the wire form is loadout_wire.h). Row
// T-recomp-fork-moveslots-net, HoD Tools docs/research/OPENHOD_MOVE_SLOTS.md §6.
//
// The seams for the layout row (T-recomp-fork-moveslots-layout, §4.1/§4.3): the extra slots (15 and up) and the active
// skill set live in the Loadout tail, which that row builds. Until it sets these, the send writes the 15 stock slots and
// active set 0, and the receive applies the 15 stock slots and ignores any extra entries (counted).
#pragma once

#include <cstdint>
#include <vector>

#include <rex/ppc/context.h>

#include "loadout_wire.h"

namespace hod::net::loadout {

struct Extra {
  std::vector<SlotItem> slots;
  uint16_t active_set = 0;
  // Received: which message this is (Assembly::Take). A sender leaves them.
  uint8_t serial = 0;
  uint32_t part = 0;
};

// Send: the extra slots and the active set of `player` (whose Loadout is `loadout`, player+2504): all of them, in as many
// parts as they need.
using ReadExtra = void (*)(PPCContext& ctx, uint8_t* base, uint32_t player, uint32_t loadout, Extra* out);
// Receive, once for each part: apply them to the remote copy `player` (ids already this PC's: idsync maps them before the game's handler).
// Its own checks (the character may use the item, the slot is in its layout) are the layout row's.
using ApplyExtra = void (*)(PPCContext& ctx, uint8_t* base, uint32_t player, uint32_t loadout, const Extra& in);

// nullptr: none (the default).
void SetExtraSeams(ReadExtra read, ApplyExtra apply);

// Counters (tests, the online summary line).
struct Counts {
  uint64_t sent = 0;            // messages sent (each part is one)
  uint64_t applied = 0;         // messages applied
  uint64_t malformed = 0;       // messages not in the fork's form (not applied)
  uint64_t extra_ignored = 0;   // extra entries received with no ApplyExtra seam
};
Counts Stats();
void ResetStats();

}  // namespace hod::net::loadout
