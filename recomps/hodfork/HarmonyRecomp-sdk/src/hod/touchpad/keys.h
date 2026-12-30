// OpenHoD: a keyboard's keys, pressed on a phone's screen (HoD Tools TouchPad.java: the KEYS button), for mods' scripts alone.
// hod.key sees such a press as it sees a real key's on Windows: held while the finger is down, and a tap shorter than a frame once
// at the next look. Nothing else in the game hears of it: it is no key event.
#pragma once

#include <array>
#include <atomic>
#include <cstdint>

namespace hod::touchpad {

class Keys {
 public:
  // vk: a key's code as Windows has them; one that is none does nothing. Any thread.
  void Set(int vk, bool down) {
    if (vk <= 0 || vk >= static_cast<int>(keys_.size())) return;
    if (down) keys_[vk].fetch_or(kHeld | kTapped, std::memory_order_acq_rel);
    else keys_[vk].fetch_and(static_cast<uint8_t>(~kHeld), std::memory_order_acq_rel);
  }
  // As GetAsyncKeyState: the top bit while it is held, the lowest when it went down since the last such look.
  int16_t Look(int vk) {
    if (vk <= 0 || vk >= static_cast<int>(keys_.size())) return 0;
    const uint8_t was = keys_[vk].fetch_and(static_cast<uint8_t>(~kTapped), std::memory_order_acq_rel);
    return static_cast<int16_t>(((was & kHeld) ? 0x8000 : 0) | ((was & kTapped) ? 1 : 0));
  }

  // Nothing is held and no tap is waiting. Any thread.
  void Clear() {
    for (auto& key : keys_) key.store(0, std::memory_order_release);
  }

 private:
  static constexpr uint8_t kHeld = 1, kTapped = 2;
  std::array<std::atomic<uint8_t>, 256> keys_{};   // (a key's code is one byte)
};

inline Keys& ScreenKeys() {
  static Keys keys;
  return keys;
}

// A script's name of a key ("F5", "END") -> its code, -1 for none. The behaviour engine's own table, set at its start.
inline std::atomic<int (*)(const char*)> g_key_code{nullptr};

// False: there is no such key, or no script engine to press it for.
inline bool PressKey(const char* name, bool down) {
  const auto code = g_key_code.load(std::memory_order_acquire);
  const int vk = code ? code(name) : -1;
  if (vk <= 0 || vk > 255) return false;   // (a pad's button is no key)
  ScreenKeys().Set(vk, down);
  return true;
}

}  // namespace hod::touchpad
