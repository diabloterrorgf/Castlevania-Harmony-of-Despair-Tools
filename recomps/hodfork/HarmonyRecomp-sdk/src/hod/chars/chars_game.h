// OpenHoD: the character table as a roster, the game side (chars.h; OPENHOD_UUID_CONTENT.md §4c.1-§4c.2).
//
// - sub_8245BFA8 (the table's build, at every title visit) is wrapped: the records set aside go back first (the
//   build's clear destroys them), then the stock build, then Roster::AfterBuild (run ids by UUID). Nothing changes the
//   table between two builds.
// - Every declared character gets its row block (rowblocks.h) before AfterBuild; then the blocks are filled (rows.h)
//   and a selected character the last load was waiting for is set. A character no block can be made for is refused.
// - Before Arm (or beside the HoD proxy) the wrapper runs the stock build alone.
#pragma once

#include <cstdint>
#include <string>

#include "chars.h"

namespace hod::chars {

void Arm(bool title_update);

// What a PC without one of our mod characters needs to show another in its place (notinstalled.h) and to say where it is from.
struct ToOthers {
  uint32_t template_id = 0;  // the game's character its mod's template is made from (0: a module of its own, or not known)
  std::string mod;           // its mod's title (empty: not known)
};
ToOthers ForOthers(const Uuid& character);  // any thread, after Arm

}  // namespace hod::chars
