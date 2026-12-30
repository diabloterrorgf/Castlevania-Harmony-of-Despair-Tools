// openhod: a PASH entry (a cast in another player's record) the game's cast 8244CA98 can take. Its slot, the byte at +8 of the
// 20-byte entry, picks one of five places in each of three lists of the player object (+2564, +2584, +2604: 0 = none, 1-4), and
// the game never checks it: a larger one from a changed client would write over the player object or past it. The mods' channel
// (kind 11, sub 1) has a mark of its own there and never reaches those lists. Pure; tested by src/online/tests/test_netlimits.cpp.
#pragma once

#include <cstdint>

namespace hod::net {

inline constexpr uint32_t kCastSlotAt = 8;
constexpr bool CastFits(uint8_t slot) { return slot <= 4; }

}  // namespace hod::net
