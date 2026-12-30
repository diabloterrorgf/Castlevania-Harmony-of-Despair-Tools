// openhod: what the tests of batch G share (test_fs_g_gergoth.cpp, test_fs_g_effects.cpp, test_fs_g_skills.cpp,
// test_fs_g_menus.cpp), on top of fs_f_parttest.h: one function's two checks in one go.
//
// Same60 (fs_f_parttest.h): on random objects in the state with the per-frame step, the port is the game's generated
// function at frames = 1 and through the hook at the setting 60, whatever the frame time: memory, calls, registers.
// Rates: the state's own run at 30, 120 and 144 FPS, and with the rate switched at every call, against the game's run at
// 60 FPS.
#pragma once

#include "fs_f_parttest.h"
#include "fs_g_consts.h"

namespace fs_g_test {
using namespace parttest;

// A pointer to a block of the world for a field at `at`.
constexpr u32 kModel = kAux + 0x2800, kBones = kAux + 0x2A00, kBone = kAux + 0x2C00, kTable = kAux + 0x3000;
inline void Ptr(World& w, u32 at, u32 to) { w.m.W32(at, to); }

// A model as Gergoth's code reads it: its bones (+204), all of them one point.
inline void Model(World& w, u32 field, float x, float y) {
  Ptr(w, kObj + field, kModel);
  Ptr(w, kModel + 204, kBones);
  for (u32 o = 0; o < 0x100; o += 4) Ptr(w, kBones + o, kBone);
  Fw(w.m, kBone + 4, x);
  Fw(w.m, kBone + 8, y);
}

// Every word of the windows is, at each time, what the 60 FPS run has within one frame before or after: for values that
// go in whole steps (counts, bytes), which a comparison on the line between two frames cannot judge.
inline void Stepwise(const Life& s, double switch_secs) {
  const Run o = Live(s, {60, 60, 0});
  std::printf("%s: 60 FPS (the game's): ended at %.4f s", s.what, o.ended);
  PrintEvents(o);
  std::printf("\n");
  int times = 0;
  const auto check = [&](const Switch& sw) {
    const Run k = Live(s, sw);
    const std::string who = Who(s, sw);
    for (size_t i = 1; i < k.t.size() && g_fail < 10; ++i) {
      const int at = static_cast<int>(k.t[i] * 60 + 0.01);
      if (at + 1 >= static_cast<int>(o.obj.size())) break;
      ++times;
      for (size_t n = 0; n < k.obj[i].size(); ++n) {
        bool ok = false;
        for (int j = std::max(0, at - 1); j <= at + 1; ++j) ok = ok || k.obj[i][n] == o.obj[j][n];
        EXPECT(ok, "%s: word %zu at %.4f s is %08X, at 60 FPS %08X", who.c_str(), n, k.t[i], k.obj[i][n], o.obj[at][n]);
      }
    }
    for (const auto& [name, n] : o.events) {
      const auto it = k.events.find(name);
      const double have = it == k.events.end() ? 0 : it->second;
      EXPECT(Near(have, n, s.event_tol), "%s: %s %g times, 60 FPS %g", who.c_str(), name.c_str(), have, n);
    }
  };
  for (int fps : {30, 120, 144}) check({fps, fps, 0});
  const int runs = g_fail ? 0 : EverySwitch(switch_secs, check);
  std::printf("  30, 120, 144 FPS and %d runs with the rate switched: %d times like 60 FPS\n", runs, times);
  EXPECT(times > 0, "%s: no time compared", s.what);
}

inline std::function<double(double)> Tol(double fixed, double per_second = 0) {
  return [=](double d) { return fixed + per_second * d; };
}
inline bool Never(const World&) { return false; }

}  // namespace fs_g_test

// a function that answers `fixed` in the rate runs and one of the random stream else
#define FSG_INT(a, fixed_answer, random_answer)                                        \
  extern "C" REX_FUNC(sub_##a) {                                                       \
    objtest::Record(0x##a, ctx);                                                       \
    ctx.r3.s64 = objtest::g_w->fixed ? static_cast<i64>(fixed_answer) : static_cast<i64>(random_answer); \
  }
// ... that writes the point (x, y) to `out` and answers with it
#define FSG_POINT(a, out, x, y)                                                        \
  extern "C" REX_FUNC(sub_##a) {                                                       \
    using namespace objtest;                                                           \
    Record(0x##a, ctx);                                                                \
    const u32 at = (out);                                                              \
    Fw(g_w->m, at, g_w->fixed ? (x) : static_cast<float>(Draw() % 1000) - 500.0f);      \
    Fw(g_w->m, at + 4, g_w->fixed ? (y) : static_cast<float>(Draw() % 1000) - 500.0f);  \
    ctx.r3.u64 = at;                                                                   \
  }
#define FSG_NORMALIZE() extern "C" REX_FUNC(sub_82454930) { objtest::Normalize(ctx); }
#define FSG_RANDFLOAT() extern "C" REX_FUNC(sub_825C0958) { objtest::RandomFloat(ctx); }
#define FSG_SUB()                                                                       \
  extern "C" REX_FUNC(sub_82340028) {                                                   \
    using namespace objtest;                                                            \
    Record(0x82340028, ctx);                                                            \
    const float x = Fr(g_w->m, ctx.r4.u32) - Fr(g_w->m, ctx.r5.u32);                     \
    const float y = Fr(g_w->m, ctx.r4.u32 + 4) - Fr(g_w->m, ctx.r5.u32 + 4);             \
    Fw(g_w->m, ctx.r3.u32, x);                                                          \
    Fw(g_w->m, ctx.r3.u32 + 4, y);                                                      \
  }
#define FSG_SINE()                                                                                             \
  extern "C" REX_FUNC(sub_82755380) { objtest::Record(0x82755380, ctx); ctx.f1.f64 = std::sin(ctx.f1.f64); }   \
  extern "C" REX_FUNC(sub_82755460) { objtest::Record(0x82755460, ctx); ctx.f1.f64 = std::cos(ctx.f1.f64); }
