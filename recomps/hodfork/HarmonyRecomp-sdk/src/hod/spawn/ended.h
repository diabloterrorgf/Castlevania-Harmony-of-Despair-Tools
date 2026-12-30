// openhod: an enemy that ended because the one that let it go is gone (letgo.h "ends_with_parent"): nobody beat it, so it
// drops nothing, leaves no soul and isn't counted. For the kill handler (ports/bestiary_ports.cpp); no other headers.
#pragma once

#include <atomic>
#include <cstdint>

namespace hod::spawn {

// The spawn's glue says it once it is armed; until then nobody did
inline std::atomic<bool (*)(uint32_t enemy)> g_ended_with_parent{nullptr};
// The game's enemy object at this address. Any thread
inline bool EndedWithParent(uint32_t enemy) {
  const auto ask = g_ended_with_parent.load(std::memory_order_acquire);
  return ask && ask(enemy);
}

// How one whose parent is gone ends
enum class HowItEnds {
  kRemoved,   // it was never shown: its pictures still load, and the game sets it up (+278, then its class's own start) once they are
              // there. Its class's death expects that (partframe.cpp), and one that is dying is never set up: it would stay, unseen
  kBeaten,    // a player's blow took its last HP, its class only hasn't seen it yet: that death is his, with all it gives
  kEnded,     // its class's own death, and it gives nothing
};
inline HowItEnds HowEnds(uint8_t set_up, float hp) {
  return !set_up ? HowItEnds::kRemoved : hp <= 0 ? HowItEnds::kBeaten : HowItEnds::kEnded;
}

}  // namespace hod::spawn
