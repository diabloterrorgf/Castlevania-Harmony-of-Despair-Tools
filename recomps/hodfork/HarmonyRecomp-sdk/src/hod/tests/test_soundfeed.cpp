// The sound feed (src/hod/sound/feed.h): counts and lines of a stretch, and the raise of a thread (platform/threadpriority.h). No game files needed.
#include "platform/threadpriority.h"
#include "sound/feed.h"

#include <cstdio>

static int g_bad = 0, g_n = 0;
#define CHECK(x) (++g_n, (x) ? void() : (++g_bad, void(std::printf("FAILED line %d: %s\n", __LINE__, #x))))

int main() {
  hod::sound::FeedWatch w;
  auto has = [](const std::string& s, const char* t) { return s.find(t) != std::string::npos; };
  w.Start(5, 1'000'000);   // (5 empty periods before this stretch are not its own)
  w.OnFrame(1'000'000, 1'001'000);
  w.OnFrame(1'006'000, 1'008'000);
  w.OnFrame(1'058'000, 1'061'500);
  CHECK(!w.Due(30'999'999));
  CHECK(w.Due(31'000'000));
  CHECK(w.Empty(5) == 0 && w.Empty(7) == 2 && w.Empty(4) == 0);
  std::string l = w.Take("in the stage", 8, 31'000'000);
  CHECK(has(l, "sound: in the stage, 30.0 s: 3 empty period(s) (16 ms of silence), 3 frame(s)"));
  CHECK(has(l, "between two frames 50.0 ms"));
  CHECK(has(l, "sound thread 3.5 ms"));
  // the next stretch counts from here; its first gap reaches back to the last frame
  w.OnFrame(31'061'500, 31'062'500);
  l = w.Take("at the stage's end", 8, 32'000'000);
  CHECK(has(l, "at the stage's end, 1.0 s: 0 empty period(s) (0 ms of silence), 1 frame(s)"));
  CHECK(has(l, "between two frames 30000.0 ms"));
  CHECK(has(l, "sound thread 1.0 ms"));
  l = w.Take("in the stage", 8, 33'000'000);
  CHECK(has(l, "0 frame(s), longest time between two frames 0.0 ms"));
  // a scope raises and gives back, also when an exception leaves it; a nested one leaves the outer's raise alone
  const int before = openhod::ThisThreadPriority();
  try {
    openhod::SoundPriorityScope outer(true);
    const int up = openhod::ThisThreadPriority();
    { openhod::SoundPriorityScope inner(true); }
    CHECK(openhod::ThisThreadPriority() == up);
#if defined(_WIN32)
    CHECK(up == 15);
#endif
    throw 1;
  } catch (int) {
  }
  CHECK(openhod::ThisThreadPriority() == before);
  {
    openhod::SoundPriorityScope off(false);
    CHECK(openhod::ThisThreadPriority() == before);
  }
  const bool ok = openhod::RaiseThisThreadForSound();
  CHECK(!ok || openhod::ThisThreadPriority() == openhod::kSoundPriority);
#if defined(_WIN32)
  CHECK(ok && openhod::ThisThreadPriority() == 15);
#endif
  std::printf("test_soundfeed: %d check(s), %d failed\n", g_n, g_bad);
  return g_bad ? 1 : 0;
}
