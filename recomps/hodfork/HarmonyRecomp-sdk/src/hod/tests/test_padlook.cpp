// OpenHoD: hod/padlook.h, the pads' buttons for scripts where there is no XInput.
#include <cstdio>

#include "../padlook.h"

static int g_pass = 0, g_fail = 0;
static void check(bool ok, const char* what) {
  if (ok) ++g_pass;
  else ++g_fail, std::printf("FAIL %s\n", what);
}

int main() {
  constexpr uint16_t kLS = 0x40, kA = 0x1000;
  hod::padlook::Look look;
  uint16_t b = 7;
  check(!look.Buttons(1000, &b) && b == 0, "no pad was read: none is there, nothing is held");
  look.Saw(1, kLS, 1000);
  check(look.Buttons(1000, &b) && b == kLS, "a held button");
  look.Saw(2, 0, 1010);
  check(look.Buttons(1010, &b) && b == kLS, "a second pad that holds nothing takes nothing away");
  look.Saw(2, kA, 1020);
  check(look.Buttons(1020, &b) && b == (kLS | kA), "both pads' buttons");
  look.Saw(1, 0, 1030);
  check(look.Buttons(1030, &b) && b == kA, "let go at the next read");
  check(look.Buttons(1025, &b) && b == kA, "a look from just before the last read");
  look.Saw(1, kLS, 1040);
  look.Saw(2, 0, 1500);
  check(look.Buttons(1540, &b) && b == kLS, "read half a second ago: still there");
  check(look.Buttons(1541, &b) && b == 0, "a pad that went away while a button was down holds nothing");
  check(!look.Buttons(9000, &b) && b == 0, "no pad is read any more");
  look.Saw(3, kA, 9100);
  check(look.Buttons(9100, &b) && b == kA, "a new pad after that");
  look.Saw(1, kLS, 9200);
  check(look.Buttons(9200, &b) && b == (kA | kLS), "the first one is back");
  std::printf("padlook: %d checks, %d failed\n", g_pass + g_fail, g_fail);
  return g_fail != 0;
}
