// busy_pc.h: a slow result on a quiet PC fails at once, on a busy one it is measured again, and never passes unmeasured.
#include "busy_pc.h"

#include <vector>

static int g_checks, g_failed;
#define CHECK(x) ((void)(++g_checks, (x) ? 0 : (++g_failed, std::printf("FAILED line %d: %s\n", __LINE__, #x))))

int main() {
  using namespace busy;
  const auto run = [&](std::vector<bool> met, std::vector<double> load) {
    size_t i = 0;
    return Timed("planted", [&] { return static_cast<bool>(met[i]); },
                 [&](const std::function<bool()>& once, Load* l) {
                   const bool ok = once();
                   l->kept = load[i++];
                   return ok;
                 }, 0);
  };
  Result r = run({true}, {0.6});
  CHECK(r.ok && r.tries == 1 && !r.busy);          // (met on a busy PC: met)
  r = run({false, true}, {0.001, 0.001});
  CHECK(!r.ok && r.tries == 1 && !r.busy);         // slow on a quiet PC: no second try
  r = run({false, true}, {0.6, 0.6});
  CHECK(r.ok && r.tries == 2);
  r = run({false, false, true}, {0.6, 0.001, 0.001});
  CHECK(!r.ok && r.tries == 2 && !r.busy);         // slow again, now on a quiet PC
  r = run({false, false, false, true}, {0.6, 0.6, 0.6, 0.001});
  CHECK(!r.ok && r.tries == 3 && r.busy);          // never measured: no pass

  // the real watch, a real slowdown: work that takes 20 ms and has 5 fails, whatever the PC does
  const auto slow = [] {
    const auto t0 = std::chrono::steady_clock::now();
    std::this_thread::sleep_for(std::chrono::milliseconds(20));
    return std::chrono::steady_clock::now() - t0 < std::chrono::milliseconds(5);
  };
  r = Timed("planted, the real watch", slow, {}, 1);
  CHECK(!r.ok && r.tries >= 1 && (r.busy ? r.tries == 3 : r.tries <= 3));
  CHECK(!Busy({0.01, 2}) && Busy({0.5, 5}) && Busy({0.02, 60}));
  const Load l = Measure(100);
  CHECK(l.kept >= 0 && l.kept <= 1.001 && l.longest_ms >= 0);
  std::printf("  this PC now: a ready thread is kept waiting %.1f%% of the time, longest %.1f ms\n", l.kept * 100, l.longest_ms);
  std::printf("test_busy_pc: %d checks, %d failures\n", g_checks, g_failed);
  return g_failed ? 1 : 0;
}
