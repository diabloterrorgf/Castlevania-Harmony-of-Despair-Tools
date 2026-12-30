// Time limits in tests, on a PC that may be busy (builds and other checkouts' tests beside it).
//
// While a test measures, one more thread is ready to run all the time (Watch): the share of the time the PC kept it from
// running says whether the PC had room just then. (Not a sleeping thread's wake-up: Windows lets those go first, they are
// quick on a full PC too, 2026-12-22.) Timed() repeats a measurement that missed its limit only when the PC had no room,
// at most 3 times, each time after waiting up to 30 s for a calmer moment. Slow on a PC with room is a real slowdown: it
// fails at once. Three busy tries fail too (nothing was measured), and say so. The limits stay the test's.
#pragma once
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <functional>
#include <thread>

namespace busy {

struct Load {
  double kept = 0;          // the share of the time (0 to 1) a ready thread was kept from running
  double longest_ms = 0;    // at a stretch
};

// A quiet PC keeps a ready thread from running for well under 1 % of the time; one with every core taken for most of it.
inline bool Busy(const Load& l) { return l.kept > 0.10 || l.longest_ms > 20; }

class Watch {
 public:
  Watch() : thread_([this, start = std::chrono::steady_clock::now()] {   // (waiting for its first turn counts)
    using C = std::chrono::steady_clock;
    const auto ms = [](C::duration d) { return std::chrono::duration<double, std::milli>(d).count(); };
    auto last = start;
    double kept = 0;
    do {
      std::this_thread::yield();
      const auto now = C::now();
      const double gap = ms(now - last);
      last = now;
      if (gap > 0.1) kept += gap, load_.longest_ms = std::max(load_.longest_ms, gap);
    } while (!stop_);
    load_.kept = kept / std::max(0.001, ms(last - start));
  }) {}
  ~Watch() { Stop(); }
  Load Stop() {
    stop_ = true;
    if (thread_.joinable()) thread_.join();
    return load_;
  }

 private:
  std::atomic<bool> stop_{false};
  Load load_;
  std::thread thread_;   // (last: it uses the rest)
};

inline Load Measure(int ms) {
  Watch w;
  std::this_thread::sleep_for(std::chrono::milliseconds(ms));
  return w.Stop();
}

struct Result {
  bool ok = false;
  int tries = 0;
  bool busy = false;   // the last try's PC was too busy to tell
};

// once: measures, returns whether the limit was met. watched, calm_seconds: only for the test of this file.
inline Result Timed(const char* label, const std::function<bool()>& once,
                    const std::function<bool(const std::function<bool()>&, Load*)>& watched = {}, int calm_seconds = 30) {
  Result r;
  while (r.tries < 3) {
    if (r.tries) {
      const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(calm_seconds);
      while (std::chrono::steady_clock::now() < end && Busy(Measure(200))) {}
    }
    ++r.tries;
    Load l;
    if (watched) {
      r.ok = watched(once, &l);
    } else {
      Watch w;
      r.ok = once();
      l = w.Stop();
    }
    r.busy = !r.ok && Busy(l);
    if (r.ok) break;
    std::printf("  %s: missed its limit in try %d; a ready thread was kept waiting %.0f%% of the time, longest %.1f ms: %s\n", label,
                r.tries, l.kept * 100, l.longest_ms, r.busy ? "the PC was busy" : "the PC was NOT busy, a real slowdown");
    if (!r.busy) break;
  }
  if (r.busy) std::printf("  %s: the PC was too busy in all %d tries: nothing measured, run it again\n", label, r.tries);
  return r;
}

}  // namespace busy
