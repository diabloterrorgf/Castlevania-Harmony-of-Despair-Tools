// openhod: the player looks at another app on a phone (src/hod/away/away.h, T-recomp-fork-android-background).
#include <atomic>
#include <cstdio>
#include <stdexcept>
#include <string>
#include <thread>

#include "../away/away.h"
#include "../ports/loading_page.h"

using namespace hod::away;
static int g_fail = 0, g_checks = 0;
#define CHECK(c) \
  do { ++g_checks; if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

struct FakeGame {
  std::string& log;
  std::atomic<bool>& stop;
  void PauseSound(bool on) { log += on ? "sound off," : "sound on,"; }
  void HoldTime(bool on) { log += on ? "time off," : "time on,"; }
  bool Stopping() { return stop.load(); }
};

struct Throwing : FakeGame {
  bool Stopping() { throw std::runtime_error("the thread ends"); }
};

int main() {
  // playing alone: still at once, whatever was on before; back: on
  {
    Judge j;
    CHECK(!j.Hold(false, {}) && j.Hold(true, {}) && j.Hold(true, {}) && !j.Hold(false, {}));
  }
  // online: never, also with a save or a load; the online game ends meanwhile: still
  {
    Judge j;
    CHECK(!j.Hold(true, {.online = true}) && !j.Hold(true, {.online = true, .saving = true}));
    CHECK(!j.Hold(true, {.online = true, .loads = 5}));
    CHECK(!j.Hold(true, {.loads = 5}));   // (the online save just now: its next job may follow)
    for (int i = 0; i < kQuietFrames; ++i) j.Hold(true, {.online = true, .loads = 5});
    CHECK(j.Hold(true, {.loads = 5}));
  }
  // a save ends first, and the job that may follow it
  {
    Judge j;
    CHECK(!j.Hold(true, {.saving = true}));
    int frames = 0;
    while (!j.Hold(true, {})) ++frames;
    CHECK(frames == kQuietFrames - 1);
    CHECK(!j.Hold(true, {.saving = true}) && !j.Hold(true, {}));
    for (int i = 0; i < kQuietFrames; ++i) CHECK(!j.Hold(false, {}));   // back meanwhile
    CHECK(j.Hold(true, {}));   // away again long after the save: nothing to wait for
  }
  // a job that begins and ends within one frame is only seen in the count
  {
    Judge j;
    CHECK(!j.Hold(true, {.saves = 1}));
    int frames = 0;
    while (!j.Hold(true, {.saves = 1})) ++frames;
    CHECK(frames == kQuietFrames - 1);
    CHECK(!j.Hold(true, {.saves = 3}) && !j.Hold(true, {.saves = 3}));
    CHECK(!j.Hold(true, {.saving = true, .saves = 4}));   // one that takes longer: from its end
    for (int i = 1; i < kQuietFrames; ++i) CHECK(!j.Hold(true, {.saves = 4}));
    CHECK(j.Hold(true, {.saves = 4}));
    CHECK(!j.Hold(false, {.saves = 5}) && !j.Hold(true, {.saves = 5}));   // they leave right after it
  }
  // the player leaves between two jobs of one save
  {
    Judge j;
    CHECK(!j.Hold(false, {.saving = true}) && !j.Hold(false, {}));
    CHECK(!j.Hold(true, {}) && !j.Hold(true, {.saving = true}) && !j.Hold(true, {}));
  }
  // a loading stage ends first: the count goes up in each of its frames. Counts from before are none
  {
    hod::loadingpage::Watch w;
    Judge j;
    auto frame = [&] { return Frame{.loads = w.loads.load()}; };
    w.Note(1), w.Note(6), w.Note(11);
    CHECK(w.loads == 0);
    for (uint32_t state : {2u, 3u}) { w.Note(state); CHECK(!j.Hold(false, frame())); }
    for (uint32_t state : {3u, 4u, 5u, 5u}) { w.Note(state); CHECK(!j.Hold(true, frame())); }
    w.Note(6);
    CHECK(j.Hold(true, frame()));
    // (the page's own watch is as it was)
    CHECK(!w.Loading());
    w.Note(2);
    CHECK(w.Loading());
  }
  // the door: news only once
  {
    Door d;
    CHECK(!d.Away() && !d.Set(false) && d.Set(true) && !d.Set(true) && d.Away() && d.Set(false) && !d.Away());
    CHECK(d.Wait([] { return true; }));   // (nobody away: no wait, and nobody asked)
  }
  // standing still: sound, time; back in the other order, soon after the player is
  {
    Door d;
    d.Set(true);
    std::string log;
    std::atomic<bool> stop{false}, done{false};
    bool back = false;
    std::thread game([&] { back = StandStill(d, FakeGame{log, stop}), done = true; });
    std::this_thread::sleep_for(std::chrono::milliseconds(250));
    CHECK(!done);
    d.Set(false);
    game.join();
    CHECK(back && log == "sound off,time off,time on,sound on,");
  }
  // the game ends meanwhile: everything back as it was, and the caller knows
  {
    Door d;
    d.Set(true);
    std::string log;
    std::atomic<bool> stop{false};
    bool back = true;
    std::thread game([&] { back = StandStill(d, FakeGame{log, stop}); });
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
    stop = true;
    game.join();
    CHECK(!back && log == "sound off,time off,time on,sound on," && d.Away());
    log.clear();
    try {
      StandStill(d, Throwing{{log, stop}});
      CHECK(false);
    } catch (const std::runtime_error&) {
      CHECK(log == "sound off,time off,time on,sound on,");
    }
  }
  std::printf("test_away: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
