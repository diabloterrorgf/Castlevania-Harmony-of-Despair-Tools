// OpenHoD: the enemy step of a replay's frames (T-recomp-fork-original-step-60; ports/framestep.h).
//
// The fixed-step ports step as the original game at the frame rate setting 60 and by the frame time at any other. A
// replay feeds the recorded frame times back, so it must also play with the step it was recorded with, whatever the
// setting is now. Each recorded frame says which one it was, in two bits of its flags word that the game neither sets
// nor tests (it writes the word as it is and looks only at its own bits, so a stock game still plays the replay):
//   kFMarked   the frame was recorded by a build that knows the two steps
//   kFScaled   it ran with the scaled step
// A replay without marks is the console's or an older build's: the original step, unless its frame times are clearly
// not 60 FPS ones; then an older OpenHoD recorded it at 30 or 120 FPS, with the scaled step.
#pragma once

#include <cstdint>

namespace hod::replaystep {

inline constexpr uint32_t kFMarked = 0x20000000, kFScaled = 0x40000000;

// The flags word a recorded frame gets.
inline uint32_t Mark(uint32_t flags, bool original) {
  return (flags & ~(kFMarked | kFScaled)) | kFMarked | (original ? 0u : kFScaled);
}
// Whether a played frame takes the original step.
inline bool PlaysOriginal(uint32_t flags, bool unmarked_original) {
  return flags & kFMarked ? !(flags & kFScaled) : unmarked_original;
}

// Whether the frames without marks of the stream at `stream` (`len` bytes) are 60 FPS ones: their mean frame time is
// between 1/90 and 1/40 of a second (true with no such frame).
bool UnmarkedOriginal(uint8_t* base, uint32_t stream, uint32_t len);

// A replay's start (sub_82478148, replay_ids_game.cpp), the stream decompressed at the replay object.
void PlaybackStart(uint8_t* base);

}  // namespace hod::replaystep
