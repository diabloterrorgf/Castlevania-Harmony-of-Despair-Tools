// OpenHoD online: the looks of the lobby's members on the receive side (T-recomp-fork-looks-online; HoD Tools
// docs/research/OPENHOD_LOOKS.md section 7). What travels and the host's "taken" rule: hod/chars/looks_net.h.
//
// Every type 5 sub-op 0/1/4 message carries the look its sender wears, a pick (sub-op 2) the look a guest asks the host for.
// A look that isn't installed here, or belongs to another character, changes nothing: its member is drawn in the game's
// color, with one log line. A message is never dropped here.
#pragma once

#include <cstdint>

namespace online::game::looksync {

// nettap.cpp, the dispatch tap, after chsync::OnDispatch (and idsync in it) let the message through. `data` = its guest
// address. Guest threads only.
void OnDispatch(uint32_t sender_member_id, uint32_t type, uint32_t data, uint32_t len);
// nettap.cpp, the leave hook: that member's look goes (ids are reused).
void OnMemberLeft(uint8_t member_id);
// startup.cpp, next to unlocks' Arm / Disarm: the members' looks are cleared.
void Arm();
void Disarm();

}  // namespace online::game::looksync
