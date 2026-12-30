// OpenHoD online: the colors of custom palettes, the game side (palsync.h for the rules).
#pragma once

#include <cstdint>

#include "../../hod/ids/uuid.h"

namespace online::game::palsync {

// startup.cpp, beside looksync: off without title update 2. Arm hooks the side channel's kind 11, a roster slot, the frame
// end, and the looks' two senders (hod/chars/looks_net.h SetStating, looks_picker_game.h SetWornSender). Disarm forgets
// what the others sent (their looks then show the base color).
void Arm(bool on);
void Disarm();

// looksync.cpp (guest thread): member `vaddr` states that it wears `look` (any look; nil: a color).
void Stated(uint32_t vaddr, const hod::ids::Uuid& look);
// chsync's AskAll handler: the member asks for everything again, our palette too.
void AskedAll(uint32_t vaddr);

}  // namespace online::game::palsync
