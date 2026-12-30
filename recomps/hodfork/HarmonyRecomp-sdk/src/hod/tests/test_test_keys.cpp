// OpenHoD: the held state of posted test keys (test_keystate.h).
#include "../test_keystate.h"

#include <cstdio>

static int g_bad = 0;
#define CHECK(x) \
  do { \
    if (!(x)) std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x), ++g_bad; \
  } while (0)

int main() {
  namespace tk = hod::testkeys;
  constexpr int kHome = 0x24, kCtrl = 0x11, kInsert = 0x2D;
  CHECK(!tk::Read(kHome, true, 5) && !tk::Read(kHome, false, 5));
  // held: every read, both kinds; released after a read: nothing is left
  CHECK(tk::Set(kHome, true, 100));
  CHECK(tk::Read(kHome, true, 101) && tk::Read(kHome, true, 102) && tk::Read(kHome, false, 103));
  CHECK(tk::Set(kHome, false, 110));
  CHECK(!tk::Read(kHome, true, 111) && !tk::Read(kHome, false, 111));
  // a press shorter than a frame counts once, and only for a tap read
  tk::Set(kHome, true, 200), tk::Set(kHome, false, 201);
  CHECK(!tk::Read(kHome, false, 210) && tk::Read(kHome, true, 210) && !tk::Read(kHome, true, 211));
  // a stale one doesn't; the clock's first millisecond does
  tk::Set(kHome, true, 300), tk::Set(kHome, false, 301);
  CHECK(!tk::Read(kHome, true, 300 + tk::kTapMs + 1));
  tk::Set(kHome, true, 0), tk::Set(kHome, false, 0);
  CHECK(tk::Read(kHome, true, 0));
  // keys don't touch each other (CTRL+INSERT)
  tk::Set(kCtrl, true, 400);
  CHECK(tk::Read(kCtrl, false, 401) && !tk::Read(kInsert, false, 401));
  tk::Set(kInsert, true, 402);
  CHECK(tk::Read(kCtrl, false, 403) && tk::Read(kInsert, false, 403));
  tk::Set(kInsert, false, 404), tk::Set(kCtrl, false, 405);
  CHECK(!tk::Read(kCtrl, false, 406) && !tk::Read(kInsert, false, 406));
  // not keys
  CHECK(!tk::Set(0, true, 1) && !tk::Set(256, true, 1) && !tk::Read(0, true, 1) && !tk::Read(-1, true, 1) &&
        !tk::Read(256, true, 1));
  std::printf(g_bad ? "test_test_keys: %d FAILED\n" : "test_test_keys: all ok\n", g_bad);
  return g_bad ? 1 : 0;
}
