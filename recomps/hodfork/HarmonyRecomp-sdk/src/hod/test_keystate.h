// OpenHoD: the keys a Game-sense kit holds now (HOD_TEST_KEYS=1 only; test_keys.h posts them), for the script
// engine's hod.key and debug panel, which otherwise read the system's key state and only with the game in front.
// Written by SDL's event thread, read by the game's threads. No SDK, SDL or Windows headers: tested natively
// (tests/test_test_keys.cpp).
#pragma once

#include <atomic>
#include <cstdint>

namespace hod::testkeys {

// A tap that nobody read for this long no longer counts (a kit's key is long over by then).
constexpr uint64_t kTapMs = 1000;

struct Key {
  std::atomic<bool> down{false};
  std::atomic<uint64_t> tapped{0};  // the time of the last press nobody read yet, plus 1; 0 none
};
inline Key g_keys[256];

// A posted key went down or up at `now_ms`. False for a code that is no key.
inline bool Set(uint32_t vk, bool down, uint64_t now_ms) {
  if (vk == 0 || vk > 255) return false;
  Key& k = g_keys[vk];
  if (down) k.tapped.store(now_ms + 1, std::memory_order_relaxed);
  k.down.store(down, std::memory_order_release);
  return true;
}

// The key is held; with `tap`, also a press that came and went since the last such read (each press counts once).
inline bool Read(int vk, bool tap, uint64_t now_ms) {
  if (vk <= 0 || vk > 255) return false;
  Key& k = g_keys[vk];
  const bool down = k.down.load(std::memory_order_acquire);
  if (!tap) return down;
  const uint64_t at = k.tapped.exchange(0, std::memory_order_relaxed);
  return down || (at != 0 && now_ms - (at - 1) <= kTapMs);
}

}  // namespace hod::testkeys
