// openhod: what a phone's start picture shows (src/hod/startpicture/startpicture.h, T-recomp-fork-android-slow-start).
#include <cstdio>

#include "../startpicture/startpicture.h"

using namespace hod::startpicture;
static int g_fail = 0, g_checks = 0;
#define CHECK(c) \
  do { ++g_checks; if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

int main() {
  using P = rex::gpu::StartProgress;
  // before the driver says anything, and while it doesn't know how many: moving
  CHECK(Answer(P{}, false, 0) == kMoving && Answer(P{.done = 20}, false, 0) == kMoving);
  // compiled: the real part, full only when it is over
  CHECK(Answer(P{.done = 0, .total = 50}, false, 0) == 0 && Answer(P{.done = 25, .total = 50}, false, 0) == 500);
  CHECK(Answer(P{.done = 50, .total = 50}, false, 0) == 999 && Answer(P{.done = 60, .total = 50}, false, 0) == 999);
  CHECK(Answer(P{.done = 4000000000u, .total = 4000000000u}, false, 0) == 999);
  // from the file: no bar that flashes by
  CHECK(Answer(P{.done = 25, .total = 50, .stored = true}, false, 0) == kMoving);
  // ready, the game still loads: moving; its first picture: gone, at any time
  CHECK(Answer(P{.done = 50, .total = 50, .finished = true}, false, 2000) == kMoving);
  CHECK(Answer(P{.done = 50, .total = 50, .finished = true}, true, 2000) == kGone && Answer(P{}, true, 0) == kGone);
  // never for ever over a game whose picture isn't known; but as long as the driver needs
  CHECK(Answer(P{.finished = true}, false, kLongestMs) == kMoving && Answer(P{.finished = true}, false, kLongestMs + 1) == kGone);
  std::printf("startpicture: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
