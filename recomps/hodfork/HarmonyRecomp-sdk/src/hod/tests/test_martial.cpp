// openhod: the Martial Arts page's window over more than 5 arts (src/hod/items/martial.h; OPENHOD_MOVE_SLOTS.md
// §4.4a (c)). n <= 5 is the game's page unchanged; past 5 a wrap at a window edge moves the window instead, and at the
// list's ends wraps the whole list; a move inside the window is the game's.
#include "gen_harness.h"

#include "../items/martial.h"

namespace m = hod::items::martial;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

bool Is(const m::Window& w, uint32_t top, uint32_t cursor) { return w.top == top && w.cursor == cursor; }

void TestUpTo5() {
  for (uint32_t n = 0; n <= 5; ++n) {
    CHECK(Is(m::Scroll(n, 0, 0, 4), 0, 4));  // the game's wrap stays
    CHECK(Is(m::Scroll(n, 0, 4, 0), 0, 0));
    CHECK(Is(m::Scroll(n, 0, 1, 2), 0, 2));
  }
}

void TestInside() {
  CHECK(Is(m::Scroll(8, 2, 1, 2), 2, 2));
  CHECK(Is(m::Scroll(8, 2, 3, 2), 2, 2));
  CHECK(Is(m::Scroll(8, 2, 2, 2), 2, 2));  // no move
  CHECK(Is(m::Scroll(8, 1, 0, 0), 1, 0));
}

void TestDown() {
  // 7 arts: the window walks down one art per press at the last row, then wraps to the top
  CHECK(Is(m::Scroll(7, 0, 4, 0), 1, 4));
  CHECK(Is(m::Scroll(7, 1, 4, 0), 2, 4));
  CHECK(Is(m::Scroll(7, 2, 4, 0), 0, 0));
}

void TestUp() {
  CHECK(Is(m::Scroll(7, 2, 0, 4), 1, 0));
  CHECK(Is(m::Scroll(7, 1, 0, 4), 0, 0));
  CHECK(Is(m::Scroll(7, 0, 0, 4), 2, 4));  // the first art: up goes to the last
  CHECK(Is(m::Scroll(11, 0, 0, 4), 6, 4));
}

void TestOddInputs() {
  CHECK(Is(m::Scroll(7, 9, 2, 3), 2, 3));          // a top past the end comes back to the last window
  CHECK(Is(m::Scroll(7, 0, 0xFFFFFFFFu, 0), 0, 0));  // the cursor was -1 (none): no scroll
}

}  // namespace

int main() {
  TestUpTo5();
  TestInside();
  TestDown();
  TestUp();
  TestOddInputs();
  std::printf(g_fail ? "test_martial: %d FAILED\n" : "test_martial: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
