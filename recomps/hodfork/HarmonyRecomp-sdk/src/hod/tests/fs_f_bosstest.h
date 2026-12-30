// openhod: what the tests of batch F's boss ports share (test_fs_f_braunermove.cpp and its neighbours), on top of
// fs_objtest.h: a run of one object at any frame rate, with the rate switched at any call, that keeps the whole object
// after every frame, and the check of every word of it against the game's own run at 60 FPS. (fs_f_shottest.h does it for
// a shot with the shared gravity.)
#pragma once

#include "fs_objtest.h"

namespace bosstest {
using namespace objtest;

constexpr u32 kWords = kObjSize / 4;

// how far a word may be off the 60 FPS run for a reason the port's comment gives: (offset, tolerance for a frame time
// `d` seconds off 1/60, an int and not a float)
struct Word {
  u32 off;
  std::function<double(double d)> tol;
  bool is_int = false;
};
struct Act {
  const char* what;
  std::function<void(World&)> start;
  std::function<void(World&, float dt)> frame;  // one frame: the call and what the game does around it
  std::function<bool(const World&)> ended;
  double secs;
  std::vector<Word> words;
  double end_tol = 0;  // the end may be this much more than one slow frame off
};
struct Played {
  std::vector<double> t;
  std::vector<std::vector<u32>> obj;
  double ended = -1;
  u32 count = 0;  // events: what the frame function counted in g_count
};
inline u32 g_count = 0;

// 0x82920000 to 0x82940000 too (the game's zero vector 0x82931880 and more), once a world; Mapped is a function that
// sees to it before it runs (checks 1 and 2 of fs_objtest.h make their own worlds)
inline Const g_more{};  // a constant of the test's function up there
inline void MapMore(World& w) {
  MEMORY_BASIC_INFORMATION q{};
  VirtualQuery(w.m.At(0x82930000), &q, sizeof q);
  if (q.State == MEM_COMMIT) return;
  w.m.Map(0x82920000, 0x20000);
  if (g_more.a) w.m.W32(g_more.a, g_more.v);
}
template <PPCFunc* F>
void Mapped(PPCContext& __restrict c, u8* base) {
  MapMore(*g_w);
  F(c, base);
}
template <void (*F)(PPCContext&, u8*, float)>
void MappedRun(PPCContext& c, u8* base, float frames) {
  MapMore(*g_w);
  F(c, base, frames);
}
inline void Call(World& w, PPCFunc* fn, float dt) {
  g_w = &w;
  w.log.clear();
  w.saved.clear();
  PPCContext c = Ctx(dt);
  fn(c, w.m.base());
}
inline float AsF(u32 u) {
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline std::string Who(const Act& s, const Switch& sw) {
  return std::string(s.what) + " " + std::to_string(sw.from) + ">" + std::to_string(sw.to) + " at " + std::to_string(sw.at);
}
inline Played Play(const Act& s, const Switch& sw) {
  static World w;
  static bool up = false;
  if (!up) Setup(w, nullptr, 0), up = true;
  std::memset(w.m.At(kObj), 0, kObjSize);
  std::memset(w.m.At(kAux), 0, kAuxSize);
  g_w = &w;
  w.fixed = true;
  w.even_rand = false;
  w.answer = 0;
  w.rng.seed(4242);
  hod::framestep::SetOriginalStepNow(sw.from == 60);
  s.start(w);
  Played f;
  g_count = 0;
  RunSwitched(sw, s.secs, [&](float dt, double t) {
    s.frame(w, dt);
    if (s.ended(w)) f.ended = t;
    std::vector<u32> o(kWords);
    std::memcpy(o.data(), w.m.At(kObj), kObjSize);
    f.t.push_back(t);
    f.obj.push_back(std::move(o));
    return f.ended < 0;
  });
  f.count = g_count;
  return f;
}

// Every word of the object after every frame, before either run ends, against the 60 FPS run at that game time; and the
// end. Between two frames of the 60 FPS run a word that changes is taken on the line between them. `worst`: the most each
// named word was off (kept over many runs).
inline int CompareAll(const Act& s, const Played& k, const Played& o, const Switch& sw, std::vector<double>& worst) {
  const std::string who = Who(s, sw);
  static const bool measure = GetEnvironmentVariableA("BOSSTEST_MEASURE", nullptr, 0) != 0;  // only print how far the named words are off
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
    const std::vector<u32>&ka = k.obj[i], &oa = o.obj[j], &ob = at ? oa : o.obj[j - 1];
    ++times;
    for (u32 n = 0; n < kWords; ++n) {
      if (ka[n] == oa[n] && oa[n] == ob[n]) continue;
      const u32 a = __builtin_bswap32(ka[n]), b = __builtin_bswap32(oa[n]), b0 = __builtin_bswap32(ob[n]);
      size_t q = 0;
      while (q < s.words.size() && s.words[q].off != 4 * n) ++q;
      const bool named = q < s.words.size(), is_int = named && s.words[q].is_int;
      auto num = [is_int](u32 v) { return is_int ? static_cast<double>(static_cast<i32>(v)) : static_cast<double>(AsF(v)); };
      const double want = num(b0) + (num(b) - num(b0)) * u, off = std::fabs(num(a) - want);
      const double tol = named && measure ? 1e30 : named ? s.words[q].tol(d) : 2e-5 * std::max(1.0, std::fabs(want));
      if (named) worst[q] = std::max(worst[q], off);
      EXPECT(off <= tol, "%s: +%u at %.4f s is %08X (%g), at 60 FPS %g", who.c_str(), 4 * n, k.t[i], a, num(a), want);
    }
  }
  EXPECT(times > 3 || g_fail >= 10, "%s: only %d times compared", who.c_str(), times);
  EXPECT(measure || (k.ended < 0) == (o.ended < 0) && Near(k.ended, o.ended, sw.slow() + 1e-3 + s.end_tol),
         "%s: ended at %.4f s, 60 FPS %.4f", who.c_str(), k.ended, o.ended);
  return times;
}
inline void Report(const Act& s, const std::vector<double>& worst) {
  for (size_t q = 0; q < worst.size(); ++q) std::printf(" +%u %.3g", s.words[q].off, worst[q]);
}

// at 30, 120 and 144 FPS against the game's own run at 60, and with the rate switched at every call of `switch_secs`
inline void RatesAndSwitches(const Act& s, double switch_secs, u32 count_tol = 0) {
  if (g_fail >= 10) return;
  const Played o = Play(s, {60, 60, 0});
  std::printf("%s: 60 FPS (the game's): ended at %.4f s, %u events\n", s.what, o.ended, o.count);
  for (int fps : {30, 120, 144}) {
    std::vector<double> worst;
    const Switch sw{fps, fps, 0};
    const Played k = Play(s, sw);
    const int times = CompareAll(s, k, o, sw, worst);
    EXPECT(Near(k.count, o.count, count_tol), "%s %d FPS: %u events, 60 FPS %u", s.what, fps, k.count, o.count);
    std::printf("  %3d FPS: ended at %.4f s, %u events; every word at %d times, most off:", fps, k.ended, k.count, times);
    Report(s, worst);
    std::printf("\n");
  }
  std::vector<double> worst;
  double end = 0;
  const int runs = EverySwitch(switch_secs, [&](const Switch& sw) {
    const Played k = Play(s, sw);
    CompareAll(s, k, o, sw, worst);
    EXPECT(Near(k.count, o.count, count_tol), "%s: %u events, 60 FPS %u", Who(s, sw).c_str(), k.count, o.count);
    end = std::max(end, std::fabs(k.ended - o.ended));
  });
  std::printf("  %d runs with the rate switched at each call: ended within %.4f s, most off:", runs, end);
  Report(s, worst);
  std::printf("\n");
}

inline int Finish(const char* what) {
  if (g_fail) {
    std::printf("FAIL: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: %s\n", what);
  return 0;
}

}  // namespace bosstest
