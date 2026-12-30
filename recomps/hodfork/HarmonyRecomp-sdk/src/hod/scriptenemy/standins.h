// OpenHoD: which of the game's enemies are script enemies (body.cpp). Without the body's other headers, for src/online.
#pragma once

#include <atomic>
#include <cstdint>

namespace hod::scriptenemy {

bool AnyStandin();                 // there is one
bool IsStandin(uint32_t enemy);    // the game's enemy object at this address stands in for one of ours. Any thread
// A module's object that is a copy of a DLC enemy on the official module (dlccopy.h), while its think is still that copy's (not a
// mod's own enemy made from it): its base's name and the base's own think. mode: 0 its base's AI alone, 1 beside a script, 2 the
// script alone. Any thread
bool DlcCopy(uint32_t object, uint32_t think, const char** base, uint32_t* base_think, int* mode);
// Whether the script of a copy, beside its base's AI, moves it now (its last order to move holds)
bool DlcCopyMoves(uint32_t object);
// Whether that script has turned the game's gravity on for it (its last word on it)
bool DlcCopyFalls(uint32_t object);

// The game's enemy object is one of ours that is a thing and no enemy (brain.h Kind::object). Any thread. The body says it
// once it made the first one; until then nothing is
inline std::atomic<bool (*)(uint32_t standin)> g_is_object{nullptr};
inline bool IsObject(uint32_t standin) {
  const auto ask = g_is_object.load(std::memory_order_acquire);
  return ask && ask(standin);
}
// It hangs in the air at its start (brain.h Kind::hangs). Any thread; as g_is_object
inline std::atomic<bool (*)(uint32_t standin)> g_hangs{nullptr};
inline bool Hangs(uint32_t standin) {
  const auto ask = g_hangs.load(std::memory_order_acquire);
  return ask && ask(standin);
}
// It breaks at its next frame, as if its health were gone. False: no thing, or broken already
inline std::atomic<bool (*)(uint32_t standin)> g_break_object{nullptr};
inline bool BreakObject(uint32_t standin) {
  const auto ask = g_break_object.load(std::memory_order_acquire);
  return ask && ask(standin);
}

}  // namespace hod::scriptenemy
