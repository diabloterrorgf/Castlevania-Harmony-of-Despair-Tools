// OpenHoD: looks in a lobby (looks.h; HoD Tools docs/research/OPENHOD_LOOKS.md section 7; row T-recomp-fork-looks-online).
//
// A look's UUID travels beside the game's color 0-7 (hod/net/char_tail.h): in the messages that state a member (type 5
// sub-ops 0, 1 and 4: the sender's own look) and in a guest's pick (sub-op 2: the look it asks for). The host's check of
// a pick (824022D0, chars/wide_sites.py) asks PickColor here, so a look is taken only by the same look, and a color only
// by the same color without a look. A join keeps the game's rule (824023A8): it may double a look, and the color the host
// gives a joiner goes to its member record only, never to its own saved color, so its look stays.
//
// After a pick is granted every PC, host or guest, commits it in Character Select (82411980 state 5) and then sends its
// record to everyone (8247D6C8: sub-op 0): that message carries the new look.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "looks.h"

namespace hod::chars::looks {

// The look this PC's player wears as the messages state it: what looks_game.cpp's Arm sets (LocalLookUuid); nil without.
using OwnLookFn = Uuid (*)(uint8_t* base);
void SetOwnLook(OwnLookFn fn);
Uuid OwnLook(uint8_t* base);
// The messages that state this PC's member (type 5 sub-ops 0/1/4, chapter_unlocks.cpp Send) take its look from here: OwnLook,
// told first to the hook (online/game/palsync_game.cpp: a custom palette's colors go to the others). nullptr: none.
using StatingFn = void (*)(uint8_t* base, const Uuid& look);
void SetStating(StatingFn fn);
Uuid StateOwnLook(uint8_t* base);

// This PC's member id while it is the lobby's host, else -1 (online/game/looksync.cpp). The host's check tells its own
// pick from a guest's by it, so a guest's pick kept from an earlier lobby under the same member id is never taken for the
// host's own. Without one (-1 or none set) a pick with no guest's message heard counts as the host's own.
using HostSelfFn = int (*)();
void SetHostSelf(HostSelfFn fn);

// The pick's send (824135C0's port, in place of its call's arguments): Pending()'s UUID after the 10 stock bytes at r4,
// in the function's own frame (its message is at r1+96, its saved registers start at r1+136), and the length in r5.
void AddPick(PPCContext& ctx, uint8_t* base);

// A received type 5 message that may reach the game (after idsync). `host` is this PC's member id when it is the host,
// else -1.
enum class Heard : uint8_t {
  kNothing,  // no such message
  kMember,   // the member's look is kept (none too); *look
  kPick,     // a pick this host decides next; *look
};
Heard Receive(uint32_t member, uint32_t type, const uint8_t* data, uint32_t len, int host, Uuid* look);
void MemberLeft(uint32_t member);
void LobbyOver();

// 824022D0 (the pick `picker` asks for, in the color `color`), for another member's record of the same character: what the
// game compares with `color`. Without a look on either side the record's own color; else `color` for the same look, and
// something else for another one. The look asked for: the host's open picker (Pending) for its own pick, the guest's
// message for a guest's (none heard: no look). A custom palette is never taken, not even by an equal one (looks.h IsCustom;
// user, 2026-12-21).
uint32_t PickColor(uint8_t* base, uint32_t record, uint32_t picker, uint32_t color);
// ... and its store of the granted color at `at`: a guest's granted look is kept for it, and the host's own granted look
// stands for the host until its commit (Character Select, about a second later) changes OwnLook.
void PutPickColor(uint8_t* base, uint32_t at, uint32_t color, uint32_t picker);

}  // namespace hod::chars::looks
