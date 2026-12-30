// openhod: where a script's lift stops (stageorder.h Stop): the one place in the game's own code that must know, the way of
// moveFloor / moveFloor2 (sub_8239C2D0, ports/wp_floor_move.inc). When it comes to a point it stands exactly on it, notes it
// (+304) and asks for the next one (sub_8239CA60); a lift that is to stop there faces the way the host's does, stops
// running, and spends none of the frame's way that is left. Header-only: the port's offline tests link nothing else.
#pragma once

#include <atomic>
#include <cstdint>
#include <map>
#include <mutex>

#include "../guestaddr.h"

namespace hod::stageorder {

struct LiftStop {
  int32_t point = 0;
  bool back = false;
};
struct LiftStops {   // by the lift's object (the game's threads: the stage's drain sets, the lift's update reads)
  std::mutex mu;
  std::map<uint32_t, LiftStop> of;
  std::atomic<uint32_t> n{0};
  void Set(uint32_t obj, const LiftStop& s) {
    std::lock_guard<std::mutex> lock(mu);
    of[obj] = s;
    n.store(static_cast<uint32_t>(of.size()), std::memory_order_release);
  }
  bool Take(uint32_t obj, int32_t point, LiftStop* out) {   // (point < 0: whatever its point)
    if (!n.load(std::memory_order_acquire)) return false;
    std::lock_guard<std::mutex> lock(mu);
    const auto it = of.find(obj);
    if (it == of.end() || (point >= 0 && it->second.point != point)) return false;
    if (out) *out = it->second;
    of.erase(it);
    n.store(static_cast<uint32_t>(of.size()), std::memory_order_release);
    return true;
  }
  void Clear() {
    std::lock_guard<std::mutex> lock(mu);
    of.clear();
    n.store(0, std::memory_order_release);
  }
};
inline LiftStops& Lifts() {
  static LiftStops* s = new LiftStops();   // never destroyed: a game worker may still call in at exit
  return *s;
}

// The lift obj stands on `point` now, before it asks for the next: true when it stops here
inline bool LiftArrives(uint8_t* base, uint32_t obj, int32_t point) {
  LiftStop s;
  if (point < 0 || !Lifts().Take(obj, point, &s)) return false;
  *::hod::GuestAt(base, obj + 265) = s.back ? 1 : 0;
  *::hod::GuestAt(base, obj + 264) = 0;
  return true;
}

}  // namespace hod::stageorder
