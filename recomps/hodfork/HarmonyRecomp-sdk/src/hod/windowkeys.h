// OpenHoD: the keyboard for mods' scripts (hod.key) on Linux, where nothing like GetAsyncKeyState can be asked: X11 and Wayland
// tell a program of its own window's keys only. The window's key events are kept here as they come (src/ui_overlays.cpp's
// listener) and the behaviour engine looks at them (behaviour/bh_host.cpp). Windows asks user32; a phone has touchpad/keys.h.
// A key is known by its place on a US keyboard, as the SDK's own hotkeys are.
#pragma once

#include "touchpad/keys.h"

namespace hod::windowkeys {

class Keys {
 public:
  // The window's key event; vk as Windows has it. A repeat says nothing new: counted, it would be one more tap after the key went up.
  void Event(int vk, bool down, bool repeat) {
    if (!repeat) keys_.Set(vk, down);
  }
  // The window came to the front or left it: its "up" may go to another window, and what was pressed before counts no more.
  void FocusChanged() { keys_.Clear(); }
  // As GetAsyncKeyState (touchpad/keys.h).
  int16_t Look(int vk) { return keys_.Look(vk); }

 private:
  touchpad::Keys keys_;
};

inline Keys& Window() {
  static Keys keys;
  return keys;
}

}  // namespace hod::windowkeys
