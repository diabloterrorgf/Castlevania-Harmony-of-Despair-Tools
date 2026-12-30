// openhod: what the tests of batch F's shot ports share (test_fs_f_mg14bottle.cpp, test_fs_f_sniperarrow.cpp,
// test_fs_f_harpyshot.cpp), on top of fs_objtest.h: a flight at any frame rate, with the rate switched at any call, that
// keeps the whole object after every frame, and the check of every word of it against the game's own flight at 60 FPS.
#pragma once

#include "fs_objtest.h"

extern "C" REX_FUNC(sub_824822B8);  // the shared gravity's hook (fs_objgravity.cpp)

namespace shottest {
using namespace objtest;

constexpr u32 kX = 44, kY = 48, kVx = 68, kVy = 72, kFalls = 262, kFallTime = 264, kReady = 328, kWords = 0x200 / 4;

// One frame as the game's object manager makes it: the shared gravity (825BF068), the move by velocity * dt (824823A0,
// written here) and the update it calls.
inline void Frame(World& w, float dt, PPCFunc* update) {
  g_w = &w;
  w.log.clear();
  w.saved.clear();
  PPCContext g = Ctx(dt);
  sub_824822B8(g, w.m.base());
  Fw(w.m, kObj + kX, Fr(w.m, kObj + kX) + Fr(w.m, kObj + kVx) * dt);
  Fw(w.m, kObj + kY, Fr(w.m, kObj + kY) + Fr(w.m, kObj + kVy) * dt);
  PPCContext c = Ctx(dt);
  update(c, w.m.base());
}

struct Shot {
  const char* what;
  PPCFunc* update;
  u32 state_off;
  std::function<void(World&)> start;
  double secs;
  // how far a word may be off the 60 FPS flight for a reason the port's comment gives: (offset, tolerance for a frame
  // time `d` seconds off 1/60, an int and not a float)
  struct Word {
    u32 off;
    std::function<double(double d)> tol;
    bool is_int = false;
  };
  std::vector<Word> words;
  // checks of the frame's calls, after each frame (or empty)
  std::function<void(const World&, const std::string&)> each;
};

struct Flight {
  std::vector<double> t;
  std::vector<std::vector<u32>> obj;
  double ended = -1;  // when the state changed
};
inline std::string Who(const Shot& s, const Switch& sw) {
  return std::string(s.what) + " " + std::to_string(sw.from) + ">" + std::to_string(sw.to) + " at " + std::to_string(sw.at);
}

inline Flight Fly(const Shot& s, const Switch& sw) {
  World w;
  s.start(w);
  const u32 st = w.m.R32(kObj + s.state_off);
  const std::string who = Who(s, sw);
  Flight f;
  RunSwitched(sw, s.secs, [&](float dt, double t) {
    Frame(w, dt, s.update);
    if (s.each) s.each(w, who);
    if (w.m.R32(kObj + s.state_off) != st || w.m.R8(kObj + 23)) f.ended = t;
    std::vector<u32> o(kWords);
    for (u32 i = 0; i < kWords; ++i) o[i] = w.m.R32(kObj + 4 * i);
    f.t.push_back(t);
    f.obj.push_back(std::move(o));
    return f.ended < 0;
  });
  return f;
}

inline float AsF(u32 u) {
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// Every word of the object after every frame, before either flight ends, against the 60 FPS flight at that game time;
// and the end. Between two frames of the 60 FPS flight a word that changes is taken on the line between them. `worst`:
// the most each named word was off (kept over many flights).
inline int CompareAll(const Shot& s, const Flight& k, const Flight& o, const Switch& sw, std::vector<double>& worst) {
  const std::string who = Who(s, sw);
  const double d = std::max(std::fabs(1.0 / sw.from - 1.0 / 60), std::fabs(1.0 / sw.to - 1.0 / 60));
  worst.resize(s.words.size());
  int times = 0;
  size_t j = 0;
  for (size_t i = 0; i < k.t.size() && g_fail < 10; ++i) {
    if (k.ended >= 0 && i + 1 == k.t.size()) break;
    while (j < o.t.size() && o.t[j] < k.t[i] - 1e-7) ++j;
    if (j == o.t.size() || (o.ended >= 0 && j + 1 == o.t.size())) break;
    const bool at = std::fabs(o.t[j] - k.t[i]) < 1e-7;
    if (!at && j == 0) continue;  // (before the first frame)
    const double u = at ? 1.0 : (k.t[i] - o.t[j - 1]) / (o.t[j] - o.t[j - 1]);
    ++times;
    for (u32 n = 0; n < kWords; ++n) {
      const u32 a = k.obj[i][n], b = o.obj[j][n], b0 = at ? b : o.obj[j - 1][n];
      if (a == b && b == b0) continue;
      size_t q = 0;
      while (q < s.words.size() && s.words[q].off != 4 * n) ++q;
      const bool named = q < s.words.size(), is_int = named && s.words[q].is_int;
      auto num = [is_int](u32 v) { return is_int ? static_cast<double>(static_cast<i32>(v)) : static_cast<double>(AsF(v)); };
      const double want = num(b0) + (num(b) - num(b0)) * u, off = std::fabs(num(a) - want);
      const double tol = named ? s.words[q].tol(d) : 2e-5 * std::max(1.0, std::fabs(want));
      if (named) worst[q] = std::max(worst[q], off);
      EXPECT(off <= tol, "%s: +%u at %.4f s is %08X (%g), at 60 FPS %g", who.c_str(), 4 * n, k.t[i], a, num(a), want);
    }
  }
  EXPECT(times > 3 || g_fail >= 10, "%s: only %d times compared", who.c_str(), times);
  EXPECT((k.ended < 0) == (o.ended < 0) && Near(k.ended, o.ended, sw.slow() + 1e-3), "%s: ended at %.4f s, 60 FPS %.4f",
         who.c_str(), k.ended, o.ended);
  return times;
}

inline void Report(const Shot& s, const std::vector<double>& worst) {
  for (size_t q = 0; q < worst.size(); ++q) std::printf(" +%u %.4g", s.words[q].off, worst[q]);
}

// at 30, 120 and 144 FPS against the game's own flight at 60, and with the rate switched at every call
inline void RatesAndSwitches(const Shot& s, double switch_secs) {
  const Flight o = Fly(s, {60, 60, 0});
  std::printf("%s: 60 FPS (the game's): ended at %.4f s\n", s.what, o.ended);
  for (int fps : {30, 120, 144}) {
    std::vector<double> worst;
    const Switch sw{fps, fps, 0};
    const Flight k = Fly(s, sw);
    const int times = CompareAll(s, k, o, sw, worst);
    std::printf("%s %3d FPS: ended at %.4f s; every word at %d times, most off:", s.what, fps, k.ended, times);
    Report(s, worst);
    std::printf("\n");
  }
  std::vector<double> worst;
  double end = 0;
  const int runs = EverySwitch(switch_secs, [&](const Switch& sw) {
    const Flight k = Fly(s, sw);
    CompareAll(s, k, o, sw, worst);
    end = std::max(end, std::fabs(k.ended - o.ended));
  });
  std::printf("%s: %d runs with the rate switched at each call: ended within %.4f s, most off:", s.what, runs, end);
  Report(s, worst);
  std::printf("\n");
}

// the end with frame times jittering between `lo` and `hi` seconds
inline void JitterEnd(const Shot& s, double want, float lo, float hi) {
  std::mt19937 r(77);
  double first = 99, last = 0;
  for (int i = 0; i < 40; ++i) {
    World w;
    s.start(w);
    const u32 st = w.m.R32(kObj + s.state_off);
    double t = 0;
    while (w.m.R32(kObj + s.state_off) == st && t < 12) {
      const float dt = lo + (hi - lo) * static_cast<float>(r() % 1001) / 1000.0f;
      Frame(w, dt, s.update);
      t += dt;
    }
    first = std::min(first, t);
    last = std::max(last, t);
  }
  std::printf("%s, frames of %.4f to %.4f s: ended after %.4f to %.4f s (60 FPS %.4f)\n", s.what, lo, hi, first, last, want);
  EXPECT(first > want - 1.0 / 60 - 1e-3 && last < want + hi + 1e-3, "%s, jitter: ended after %.4f to %.4f s", s.what, first,
         last);
}

inline int Finish(const char* what) {
  if (g_fail) {
    std::printf("FAIL: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: %s\n", what);
  return 0;
}

}  // namespace shottest
