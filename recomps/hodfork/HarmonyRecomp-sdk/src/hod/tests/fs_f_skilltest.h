// openhod: what the tests of gen_fs_f_skills.py's ports share (test_fs_f_ram0b.cpp and the others that include it), on
// top of fs_objtest.h: a life of one object at any frame rate, with the rate switched at any call, that keeps every word
// of it after every frame, and the check of those words against the game's own life at 60 FPS. (fs_f_shottest.h does it
// for shots moved by the game's shot move; here a test gives its own frame and the object's size.)
#pragma once

#include "fs_objtest.h"

namespace skilltest {
using namespace objtest;

// How far a word may be off the 60 FPS life for a reason the port's comment gives: (offset, tolerance for a frame time
// `d` seconds off 1/60, an int and not a float).
struct Word {
  u32 off;
  std::function<double(double d)> tol;
  bool is_int = false;
};
struct Life {
  const char* what;
  const Const* consts;
  size_t nconsts;
  u32 words;                                 // of the object, from its start
  std::function<void(World&)> start;
  std::function<void(World&, float)> frame;  // one frame of the game (see Call)
  std::function<bool(const World&)> over;    // its end
  double secs;                               // game time to run at most
  double late = 0;                           // the end may be off by this more than the longest frame
  std::vector<Word> named;
  std::function<void(const World&, const std::string&)> each;  // checks after each frame (or empty)
  std::function<int(const World&)> events;   // how many events the frame's calls were (or empty)
  double events_tol = 1;
};

// one call of the game's function with r3 = the object and f1 = dt, the log cleared first
inline void Call(World& w, float dt, PPCFunc* fn) {
  g_w = &w;
  w.log.clear();
  w.saved.clear();
  PPCContext c = Ctx(dt);
  fn(c, w.m.base());
}

struct Kept {
  std::vector<double> t;
  std::vector<std::vector<u32>> obj;
  double ended = -1;
  int events = 0;
};
inline std::string Who(const Life& s, const Switch& sw) {
  return std::string(s.what) + " " + std::to_string(sw.from) + ">" + std::to_string(sw.to) + " at " + std::to_string(sw.at);
}
inline Kept Live(const Life& s, const Switch& sw) {
  static World w;  // (one for all lives of a test: cleared for each)
  static bool set = false;
  if (!set)
    Setup(w, s.consts, s.nconsts);
  else
    for (auto [a, n] : {std::pair{kObj, kObjSize}, {kAux, kAuxSize}, {kStack, kStackSize}, {0x828F0000u, 0x30000u}})
      std::memset(w.m.At(a), 0, n);
  set = true;
  for (size_t i = 0; i < s.nconsts; ++i) w.m.W32(s.consts[i].a, s.consts[i].v);
  w.fixed = true;
  w.answer = 3;
  w.rng.seed(1);
  w.log.clear();
  w.saved.clear();
  s.start(w);
  const std::string who = Who(s, sw);
  Kept k;
  RunSwitched(sw, s.secs, [&](float dt, double t) {
    s.frame(w, dt);
    if (s.each) s.each(w, who);
    if (s.events) k.events += s.events(w);
    if (s.over(w)) k.ended = t;
    std::vector<u32> o(s.words);
    for (u32 i = 0; i < s.words; ++i) o[i] = w.m.R32(kObj + 4 * i);
    k.t.push_back(t);
    k.obj.push_back(std::move(o));
    return k.ended < 0;
  });
  return k;
}
inline float AsF(u32 u) {
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// Every word after every frame, before either life ends, against the 60 FPS life at that game time (between two of its
// frames on the line between them), and the end. `worst`: the most each named word was off.
inline int Compare(const Life& s, const Kept& k, const Kept& o, const Switch& sw, std::vector<double>& worst) {
  const std::string who = Who(s, sw);
  const double d = std::max(std::fabs(1.0 / sw.from - 1.0 / 60), std::fabs(1.0 / sw.to - 1.0 / 60));
  worst.resize(s.named.size());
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
    for (u32 n = 0; n < s.words; ++n) {
      const u32 a = k.obj[i][n], b = o.obj[j][n], b0 = at ? b : o.obj[j - 1][n];
      if (a == b && b == b0) continue;
      size_t q = 0;
      while (q < s.named.size() && s.named[q].off != 4 * n) ++q;
      const bool named = q < s.named.size(), is_int = named && s.named[q].is_int;
      auto num = [is_int](u32 v) { return is_int ? static_cast<double>(static_cast<i32>(v)) : static_cast<double>(AsF(v)); };
      const double want = num(b0) + (num(b) - num(b0)) * u, off = std::fabs(num(a) - want);
      const double tol = named ? s.named[q].tol(d) : 2e-5 * std::max(1.0, std::fabs(want));
      if (named) worst[q] = std::max(worst[q], off);
      EXPECT(off <= tol, "%s: +%u at %.4f s is %08X (%g), at 60 FPS %g", who.c_str(), 4 * n, k.t[i], a, num(a), want);
    }
  }
  EXPECT(times > 3 || g_fail >= 10, "%s: only %d times compared", who.c_str(), times);
  EXPECT((k.ended < 0) == (o.ended < 0) && Near(k.ended, o.ended, sw.slow() + s.late + 1e-3),
         "%s: ended at %.4f s, 60 FPS %.4f", who.c_str(), k.ended, o.ended);
  EXPECT(Near(k.events, o.events, s.events_tol), "%s: %d events, 60 FPS %d", who.c_str(), k.events, o.events);
  return times;
}
inline void Worst(const Life& s, const std::vector<double>& worst) {
  for (size_t q = 0; q < worst.size(); ++q) std::printf(" +%u %.4g", s.named[q].off, worst[q]);
  std::printf("\n");
}

// at 30, 120 and 144 FPS, and with the rate switched at every call up to `switch_secs`
inline void RatesAndSwitches(const Life& s, double switch_secs) {
  const Kept o = Live(s, {60, 60, 0});
  std::printf("%s: 60 FPS (the game's): ended at %.4f s, %d events\n", s.what, o.ended, o.events);
  for (int fps : {30, 120, 144}) {
    std::vector<double> worst;
    const Switch sw{fps, fps, 0};
    const Kept k = Live(s, sw);
    const int times = Compare(s, k, o, sw, worst);
    std::printf("%s %3d FPS: ended at %.4f s, %d events; every word at %d times, most off:", s.what, fps, k.ended,
                k.events, times);
    Worst(s, worst);
  }
  std::vector<double> worst;
  double end = 0;
  const int runs = EverySwitch(switch_secs, [&](const Switch& sw) {
    const Kept k = Live(s, sw);
    Compare(s, k, o, sw, worst);
    end = std::max(end, std::fabs(k.ended - o.ended));
  });
  std::printf("%s: %d runs with the rate switched at each call: ended within %.4f s, most off:", s.what, runs, end);
  Worst(s, worst);
}

inline int Finish(const char* what) {
  if (g_fail) {
    std::printf("FAIL: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: %s\n", what);
  return 0;
}

}  // namespace skilltest
