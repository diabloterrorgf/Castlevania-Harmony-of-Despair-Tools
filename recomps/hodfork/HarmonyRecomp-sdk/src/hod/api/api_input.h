// OpenHoD game API: input.inject / input.suppress (HoD Map Editor docs/research/OPENHOD_GAME_API.md §2.1, §4.4; row
// T-recomp-fork-api-commands). Pad buttons held for, or masked from, a seat for a number of frames, applied in the
// SDK's pad filter (src/controller_remap.cpp calls Apply after the button remap), so every reader of that pad sees
// them: the title's reads, the presses latched between two reads and the dialogs' pad navigation. Not guest memory.
//
// Frames are the API's drain points: Set at a drain holds from the next game frame; each later drain counts one
// (Tick, first in the drain, before the commands), so ticks = n gives n frames. While a seat holds anything, Active()
// keeps the API armed (the drain keeps counting); at 0 the seat lets go.
//
// Limits: the filter runs only for a user the SDK has a pad for (a seat with no pad assigned reads "not connected"
// before any filter: inject reaches it only when a pad, real or virtual, is there). The SDK's shared_pads makes every
// pad control user 0. Keyboard input is not filtered.
//
// No SDK or game types here, so the offline test runs it. Threads: Set and Tick on the drain's thread (under the API
// lock); Apply on the SDK's input thread (atomics only, never a lock).
#pragma once

#include <cstdint>
#include <string>

#include "json.h"

namespace hod::api::input {

inline constexpr int kSeats = 4;
inline constexpr int kMaxTicks = 3600;   // (60 s at 60 fps)

// PadButton bits (the title's XINPUT layout, rex/hid/pad.h) plus two of our own for the triggers.
inline constexpr uint32_t kLT = 0x10000, kRT = 0x20000;

// The bits of an array of button names (up down left right start back ls rs lb rb lt rt a b x y; case ignored).
// False (and *bad the name) for an unknown name or a non-string.
bool Parse(const json::Value& names, uint32_t* bits, std::string* bad);

// Holds (suppress false) or masks (true) bits on seat for ticks frames; ticks 0 lets that kind go. Replaces the seat's
// earlier hold (or mask). False: seat or ticks out of range.
bool Set(int seat, uint32_t bits, int ticks, bool suppress);
// One frame passed (the drain): every seat's counts go down by one, and a count reaching 0 lets go.
void Tick();
// Anything held or masked on any seat.
bool Active();
// The pad filter: buttons |= held, then &= ~masked; a held trigger reads 255, a masked one 0. user: 0-3.
void Apply(uint32_t user, uint16_t& buttons, uint8_t& left_trigger, uint8_t& right_trigger);
// Everything let go (tests; the API's reset).
void Clear();

}  // namespace hod::api::input
