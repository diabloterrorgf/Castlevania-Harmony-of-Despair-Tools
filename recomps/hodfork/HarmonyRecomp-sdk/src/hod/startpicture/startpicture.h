// OpenHoD: what a phone's start picture shows (T-recomp-fork-android-slow-start). Until the game draws its first own
// picture the window is black, on a Galaxy Z Fold4 for 13 to 23 seconds. The app lays a picture with a bar over it
// (HoD Tools' StartPicture.java) and asks here, ten times a second, how far the start is and when to take it away.
#pragma once

#include <cstdint>

#include <rex/gpu/start_progress.h>

namespace hod::startpicture {

// The answer in one number: a bar from 0 to 1000, or one of these. StartPicture.java has the same ones.
inline constexpr int32_t kMoving = -1;  // nothing to count now: a bar that only moves
inline constexpr int32_t kGone = -2;    // the game draws

// The graphics are ready, but the game has shown nothing for this long: the picture goes all the same, so that it can never
// hide a game that draws in a way this doesn't know (no logos: a direct start into an online room).
inline constexpr int64_t kLongestMs = 15000;

// drew: the game drew something of its own. ready_ms: how long the graphics have been ready, the app in front (0: not yet).
inline int32_t Answer(const rex::gpu::StartProgress& p, bool drew, int64_t ready_ms) {
  if (drew || ready_ms > kLongestMs) return kGone;
  // Kept ones are read in a moment: a bar would only flash by.
  if (p.finished || p.stored || p.total == 0) return kMoving;
  // (never full while the driver still works; the last ones may come before the total is right)
  const uint64_t part = uint64_t{p.done} * 1000 / p.total;
  return static_cast<int32_t>(part < 999 ? part : 999);
}

// The game drew something the player can see (any thread).
void Drew();

}  // namespace hod::startpicture
