// OpenHoD: hod/windowkeys.h, the keyboard for scripts on Linux.
#include <cstdio>

#include "../windowkeys.h"

static int g_pass = 0, g_fail = 0;
static void check(bool ok, const char* what) {
  if (ok) ++g_pass;
  else ++g_fail, std::printf("FAIL %s\n", what);
}

int main() {
  constexpr int kF5 = 0x74, kShift = 0x10;
  constexpr auto kNew = static_cast<int16_t>(0x8001), kHeld = static_cast<int16_t>(0x8000);
  hod::windowkeys::Keys keys;
  check(keys.Look(kF5) == 0, "nothing pressed");
  keys.Event(kF5, true, false);
  check(keys.Look(kF5) == kNew, "down, and new");
  keys.Event(kF5, true, true);
  check(keys.Look(kF5) == kHeld, "a repeat is held, no new press");
  keys.Event(kF5, true, true);
  keys.Event(kF5, false, false);
  check(keys.Look(kF5) == 0, "let go after a repeat: no tap is left over");
  keys.Event(kF5, true, false);
  keys.Event(kF5, false, false);
  check(keys.Look(kF5) == 1, "a tap between two looks");
  check(keys.Look(kF5) == 0, "is seen once");
  keys.Event(kShift, true, false);
  keys.Event(kF5, true, false);
  check(keys.Look(kShift) == kNew && keys.Look(kF5) == kNew, "two keys at once");
  keys.Event(kF5, false, false);
  check(keys.Look(kShift) == kHeld && keys.Look(kF5) == 0, "one of them let go");
  keys.Event(kF5, true, false);
  keys.Event(kF5, false, false);
  keys.FocusChanged();
  check(keys.Look(kShift) == 0 && keys.Look(kF5) == 0, "another window is in front: nothing is held, no tap is kept");
  keys.Event(kShift, false, false);
  check(keys.Look(kShift) == 0, "an 'up' without its 'down'");
  keys.Event(kShift, true, false);
  check(keys.Look(kShift) == kNew, "pressed again in the game's window");
  keys.Event(0, true, false), keys.Event(0xFFFF, true, false);
  check(keys.Look(0) == 0 && keys.Look(0xFFFF) == 0, "a code that is no key");
  std::printf("windowkeys: %d checks, %d failed\n", g_pass + g_fail, g_fail);
  return g_fail != 0;
}
