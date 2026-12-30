// OpenHoD online: what each member has open, on the receive side (T-recomp-fork-limit-online-chapters,
// T-recomp-fork-nolimit-chapters step 4; HoD Tools docs/research/OPENHOD_LIMITS.md §4.3).
//
// Every type 5 sub-op 0/1/4 message of the game carries its sender's unlock mask, in the sender's chapter numbers: a u64
// for chapters 1-32 at offset 5. The sender's chapter table (chsync.h) has it for every chapter. Here, after chsync (which
// holds a message until the table it names is here), the table is mapped to this PC's chapter numbers and kept per member for
// the lobby's ported member loops (chapter_unlocks.h SetMember / Narrow), and its 1-32 part is written over the stock u64 so
// the game's own record is in this PC's numbers too. A message is never dropped here.
#pragma once

#include <cstdint>

namespace online::game::unlocks {

// nettap.cpp, the dispatch tap, after chsync::OnDispatch let the message through. `data` = the message's guest address.
void OnDispatch(uint32_t sender_member_id, uint32_t type, uint32_t data, uint32_t len);
// nettap.cpp, the leave hook: that member's mask goes (ids are reused).
void OnMemberLeft(uint8_t member_id);
// startup.cpp, next to chsync's Arm / Disarm: the member masks are cleared.
void Arm();
void Disarm();

}  // namespace online::game::unlocks
