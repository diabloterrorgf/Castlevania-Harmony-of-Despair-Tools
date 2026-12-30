// OpenHoD: the pads' buttons for mods' scripts (hod.key("PAD_LS") and the like) where there is no XInput: Android and Linux. On
// Windows the behaviour engine asks XInput itself. What the SDK read from each pad is kept here as it passes the pad filter
// (src/controller_remap.cpp): the pads this copy of the game reads, real ones and a phone's touch controls, their buttons as
// on the pad itself, before the player's own mapping. The keyboard's pad is none.
#pragma once

#include <chrono>
#include <cstdint>
#include <mutex>
#include <vector>

namespace hod::padlook {

inline uint64_t Now() {
  using namespace std::chrono;
  return static_cast<uint64_t>(duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count());
}

class Look {
 public:
  // A pad not read for so long is gone (it was unplugged, or the game stands still): nothing on it is held.
  static constexpr uint64_t kGoneMs = 500;

  // The state a pad gave just now. device: the SDK's PadFilterCall::device.
  void Saw(uint64_t device, uint16_t buttons, uint64_t now_ms) {
    std::lock_guard lock(mutex_);
    for (Pad& p : pads_)
      if (p.device == device) {
        p.buttons = buttons, p.at = now_ms;
        return;
      }
    std::erase_if(pads_, [&](const Pad& p) { return now_ms > p.at && now_ms - p.at > kGoneMs; });
    pads_.push_back({device, buttons, now_ms});
  }
  // The buttons held on any of them. False: no pad.
  bool Buttons(uint64_t now_ms, uint16_t* buttons) {
    std::lock_guard lock(mutex_);
    bool any = false;
    *buttons = 0;
    for (const Pad& p : pads_)
      if (now_ms <= p.at || now_ms - p.at <= kGoneMs) any = true, *buttons |= p.buttons;
    return any;
  }

 private:
  struct Pad {
    uint64_t device;
    uint16_t buttons;
    uint64_t at;
  };
  std::mutex mutex_;   // (held for a few reads only: the filter runs under the SDK's input lock)
  std::vector<Pad> pads_;
};

inline Look& Pads() {
  static Look* look = new Look();   // (never destroyed: the input thread may still call at process exit)
  return *look;
}

}  // namespace hod::padlook
