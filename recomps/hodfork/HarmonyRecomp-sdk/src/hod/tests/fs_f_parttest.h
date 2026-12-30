// openhod: what the tests of batch F's parts and boss steps share (test_fs_f_minopart.cpp, test_fs_f_succ.cpp,
// test_fs_f_grasha.cpp, test_fs_f_ent.cpp, test_fs_f_amalafire.cpp, test_fs_f_buer.cpp, test_fs_f_gyuka.cpp), on top
// of fs_objtest.h: the equivalence checks with more guest memory (large objects, models), and a run of one of an
// object's states at any frame rate, with the rate switched at any call: every word of the object after every frame
// against the game's own run at 60 FPS, when the state ends, and how many events (calls) of each kind it made.
#pragma once

#include "fs_objtest.h"

#include <map>

#include "../ports/fs_f_partsteps.h"

namespace parttest {
using namespace objtest;

#define V4(a, v) {a, v}, {a + 4, v}, {a + 8, v}, {a + 12, v}

// the guest memory a test maps besides fs_objtest.h's (random before each case, compared after it)
inline std::vector<std::pair<u32, u32>> g_extra;
inline void SetupAll(World& w, const Const* k, size_t n) {
  objtest::Setup(w, nullptr, 0);
  w.m.Map(0x820E0000, 0x10000);
  w.m.Map(0x82920000, 0x20000);
  for (auto [a, size] : g_extra) w.m.Map(a, size);
  for (size_t i = 0; i < n; ++i) w.m.W32(k[i].a, k[i].v);
  w.m.W32(0x8291D918, kMap);
}
inline void CopyAll(World& to, const World& from) {
  CopyRegions(to, from);
  std::memcpy(to.m.At(0x82920000), from.m.At(0x82920000), 0x20000);
  for (auto [a, n] : g_extra) std::memcpy(to.m.At(a), from.m.At(a), n);
}
inline u32 DiffAll(const World& a, const World& b) {
  if (u32 d = Diff(a, b)) return d;
  if (u32 d = GuestMem::FirstDiff(a.m, b.m, 0x82920000, 0x20000)) return d;
  for (auto [x, n] : g_extra)
    if (u32 d = GuestMem::FirstDiff(a.m, b.m, x, n)) return d;
  return 0;
}

inline void SameAll(const Fn& fn, World& a, World& b, PPCContext& ca, PPCContext& cb, const char* what, int i, u32 st) {
  if (const u32 d = DiffAll(a, b))
    EXPECT(d == 0, "%s %s %d (state %u): memory differs at %08X: game %08X port %08X", fn.name, what, i, st, d,
           a.m.R32(d & ~3u), b.m.R32(d & ~3u));
  EXPECT(a.log == b.log, "%s %s %d (state %u): the calls differ (%zu in the game, %zu in the port)", fn.name, what, i,
         st, a.log.size(), b.log.size());
  const std::string why = RegDiff(ca, cb);
  EXPECT(why.empty(), "%s %s %d (state %u): %s differs", fn.name, what, i, st, why.c_str());
}

// 1. at frames = 1 (`runs` of one call), then through the hook at the setting 60 with jittering frame times (`runs` /
// 40 of 40 calls); memory, the calls and the whole context the same as the game's. `callees`: how many different
// functions and methods the cases have to reach.
inline void Same60(const Fn& fn, int runs, size_t callees) {
  std::mt19937 r(24680);
  World a, b;
  SetupAll(a, fn.consts, fn.nconsts);
  SetupAll(b, fn.consts, fn.nconsts);
  int per_state[16] = {}, calls = 0;
  std::vector<u32> seen;
  for (int pass = 0; pass < 2; ++pass) {
    hod::framestep::SetOriginalStepNow(pass == 1);
    for (int i = 0; i < (pass ? runs / 40 : runs) && g_fail < 10; ++i) {
      fn.randomize(a, r);
      CopyAll(b, a);
      const u32 seed = r();
      a.rng.seed(seed);
      b.rng.seed(seed);
      for (int c = 0; c < (pass ? 40 : 1) && g_fail < 10; ++c, ++calls) {
        for (World* w : {&a, &b}) w->log.clear(), w->saved.clear();
        const u32 st = fn.state(a);
        PPCContext ca = Ctx(pass ? JitterDt(r) : PickDt(r));
        PPCContext cb = ca;
        g_w = &a;
        fn.gen(ca, a.m.base());
        g_w = &b;
        if (pass)
          fn.hook(cb, b.m.base());
        else
          fn.run(cb, b.m.base(), 1.0f);
        ++per_state[st & 15];
        for (const Rec& rec : a.log)
          if (std::find(seen.begin(), seen.end(), rec.fn) == seen.end()) seen.push_back(rec.fn);
        SameAll(fn, a, b, ca, cb, pass ? "at 60" : "case", i, st);
      }
    }
  }
  hod::framestep::SetOriginalStepNow(false);
  std::printf("%s: %d calls the same as the game's; per state", fn.name, calls);
  for (int s : per_state) std::printf(" %d", s);
  std::printf("; %zu callees and methods reached\n", seen.size());
  EXPECT(seen.size() >= callees, "%s: only %zu callees and methods reached, want %zu", fn.name, seen.size(), callees);
}

inline void Clear(World& w) {  // the object, the lists and the extra memory at 0
  std::memset(w.m.At(kObj), 0, kObjSize);
  std::memset(w.m.At(kAux), 0, kAuxSize);
  for (auto [a, n] : g_extra) std::memset(w.m.At(a), 0, n);
}

// ---- one state's life at any rate
struct Rule {  // words that may be off the 60 FPS run for a reason the port's comment gives
  u32 first, count, stride;
  std::function<double(double d)> tol;  // for a frame time `d` seconds off 1/60
  bool is_int = false;                  // an int, not a float
};
struct Life {
  const char* what;
  const Const* consts;
  size_t nconsts;
  PPCFunc* hook;
  double secs;
  std::vector<std::pair<u32, u32>> windows;                          // the object's words: offset, bytes
  std::function<void(World&)> start;
  std::function<bool(const World&)> over;                            // the state has ended
  std::vector<Rule> rules;
  std::function<void(World&, float dt)> after;                       // what the engine does after the call, or empty
  std::function<void(const World&, std::map<std::string, double>&)> events;  // counts the frame's calls, or empty
  double event_tol = 1.0;                                            // how far a count may be off
  std::function<void(const World&, const std::string&)> each;        // checks after each frame, or empty
};
struct Run {
  std::vector<double> t;
  std::vector<std::vector<u32>> obj;
  double ended = -1;
  std::map<std::string, double> events;
};
inline std::string Who(const Life& s, const Switch& sw) {
  return std::string(s.what) + " " + std::to_string(sw.from) + ">" + std::to_string(sw.to) + " at " + std::to_string(sw.at);
}
inline Run Live(const Life& s, const Switch& sw, u32 seed = 1) {
  static World w;  // (one for every run: `start` sets it all)
  static bool made = false;
  if (!made) SetupAll(w, s.consts, s.nconsts);
  made = true;
  w.fixed = true;
  w.rng.seed(seed);
  g_w = &w;
  Clear(w);
  s.start(w);
  Run f;
  auto keep = [&](double t) {
    std::vector<u32> o;
    for (auto [a, n] : s.windows)
      for (u32 i = 0; i < n; i += 4) o.push_back(w.m.R32(kObj + a + i));
    f.t.push_back(t);
    f.obj.push_back(std::move(o));
  };
  keep(0);
  const std::string who = Who(s, sw);
  RunSwitched(sw, s.secs, [&](float dt, double t) {
    w.log.clear();
    w.saved.clear();
    PPCContext c = Ctx(dt);
    s.hook(c, w.m.base());
    if (s.after) s.after(w, dt);
    if (s.events) s.events(w, f.events);
    if (s.each) s.each(w, who);
    keep(t);
    if (s.over(w)) f.ended = t;
    return f.ended < 0;
  });
  return f;
}
inline float AsF(u32 u) {
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// Every word after every frame, before either run ends, against the 60 FPS run at that game time (between two of its
// frames, on the line between them). `worst`: the most each rule's words were off.
inline int Compare(const Life& s, const Run& k, const Run& o, const Switch& sw, std::vector<double>& worst, bool counts) {
  const std::string who = Who(s, sw);
  const double d = std::max(std::fabs(1.0 / sw.from - 1.0 / 60), std::fabs(1.0 / sw.to - 1.0 / 60));
  worst.resize(s.rules.size());
  int times = 0;
  size_t j = 1;
  for (size_t i = 1; i < k.t.size() && g_fail < 10; ++i) {
    if (k.ended >= 0 && i + 1 == k.t.size()) break;
    while (j < o.t.size() && o.t[j] < k.t[i] - 1e-7) ++j;
    if (j == o.t.size() || (o.ended >= 0 && j + 1 == o.t.size())) break;
    const double u = std::fabs(o.t[j] - k.t[i]) < 1e-7 ? 1.0 : (k.t[i] - o.t[j - 1]) / (o.t[j] - o.t[j - 1]);
    ++times;
    size_t n = 0;
    for (auto [at, bytes] : s.windows)
      for (u32 off = at; off < at + bytes; off += 4, ++n) {
        const u32 a = k.obj[i][n], b = o.obj[j][n], b0 = u == 1.0 ? b : o.obj[j - 1][n];
        if (a == b && b == b0) continue;
        size_t q = 0;
        for (; q < s.rules.size(); ++q) {
          const Rule& r = s.rules[q];
          if (off >= r.first && (off - r.first) % r.stride == 0 && (off - r.first) / r.stride < r.count) break;
        }
        const bool named = q < s.rules.size(), is_int = named && s.rules[q].is_int;
        auto num = [is_int](u32 v) {
          return is_int ? static_cast<double>(static_cast<i32>(v)) : static_cast<double>(AsF(v));
        };
        const double want = num(b0) + (num(b) - num(b0)) * u, miss = std::fabs(num(a) - want);
        const double tol = named ? s.rules[q].tol(d) : 3e-5 * std::max(1.0, std::fabs(want));
        if (named) worst[q] = std::max(worst[q], miss);
        EXPECT(miss <= tol, "%s: +%u at %.4f s is %08X (%g), at 60 FPS %g", who.c_str(), off, k.t[i], a, num(a), want);
      }
  }
  EXPECT(times > 0 || g_fail >= 10, "%s: only %d times compared", who.c_str(), times);
  EXPECT((k.ended < 0) == (o.ended < 0) && Near(k.ended, o.ended, sw.slow() + 2e-3), "%s: ended at %.4f s, 60 FPS %.4f",
         who.c_str(), k.ended, o.ended);
  if (counts)
    for (const auto& [name, n] : o.events) {
      const auto it = k.events.find(name);
      const double have = it == k.events.end() ? 0 : it->second;
      EXPECT(Near(have, n, s.event_tol), "%s: %s %g times, 60 FPS %g", who.c_str(), name.c_str(), have, n);
    }
  return times;
}

inline void Report(const Life& s, const std::vector<double>& worst) {
  for (size_t q = 0; q < worst.size(); ++q) std::printf(" +%u %.3g", s.rules[q].first, worst[q]);
  std::printf("\n");
}
inline void PrintEvents(const Run& r) {
  for (const auto& [name, n] : r.events) std::printf("; %s %g", name.c_str(), n);
}
// at 30, 120 and 144 FPS against the game's own run at 60, then with the rate switched at every call of `switch_secs`
inline void Rates(const Life& s, double switch_secs) {
  const Run o = Live(s, {60, 60, 0});
  std::printf("%s: 60 FPS (the game's): ended at %.4f s", s.what, o.ended);
  PrintEvents(o);
  std::printf("\n");
  for (int fps : {30, 120, 144}) {
    std::vector<double> worst;
    const Switch sw{fps, fps, 0};
    const Run k = Live(s, sw);
    const int times = Compare(s, k, o, sw, worst, true);
    std::printf("  %3d FPS: ended at %.4f s", fps, k.ended);
    PrintEvents(k);
    std::printf("; every word at %d times, most off:", times);
    Report(s, worst);
  }
  if (g_fail) return;
  std::vector<double> worst;
  double end = 0;
  const int runs = EverySwitch(switch_secs, [&](const Switch& sw) {
    const Run k = Live(s, sw);
    Compare(s, k, o, sw, worst, true);
    end = std::max(end, std::fabs(k.ended - o.ended));
  });
  std::printf("  %d runs with the rate switched at each call: ended within %.4f s, most off:", runs, end);
  Report(s, worst);
}

inline double Count(const World& w, u32 fn) {
  double n = 0;
  for (const Rec& r : w.log) n += r.fn == fn;
  return n;
}
inline void Fill(World& w, std::mt19937& r, u32 off, u32 bytes) {  // random floats in the object
  for (u32 o = off; o < off + bytes; o += 4) Fw(w.m, kObj + o, RandomField(r));
}
inline int Finish(const char* what) {
  if (g_fail) {
    std::printf("FAIL: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: %s\n", what);
  return 0;
}

}  // namespace parttest

// the game's position call sub_822400E0 (out, object, ...): the object's place +88/+92; r3 = out
#define PARTTEST_BOXPOINT(name)                                                       \
  extern "C" REX_FUNC(name) {                                                         \
    objtest::Record(0x822400E0, ctx);                                                 \
    objtest::g_w->m.W32(ctx.r3.u32, objtest::g_w->m.R32(ctx.r4.u32 + 88));            \
    objtest::g_w->m.W32(ctx.r3.u32 + 4, objtest::g_w->m.R32(ctx.r4.u32 + 92));        \
  }
// a yes or no: `fixed` in the rate runs
#define PARTTEST_BOOL(a, yes)                                                          \
  extern "C" REX_FUNC(sub_##a) {                                                       \
    objtest::Record(0x##a, ctx);                                                       \
    ctx.r3.u64 = objtest::g_w->fixed ? static_cast<u64>(yes) : objtest::Draw() % 2;    \
  }
// sub_824D3CB8 (out, point, step): out = point + step; r3 = out
#define PARTTEST_ADD()                                                                                        \
  extern "C" REX_FUNC(sub_824D3CB8) {                                                                         \
    using namespace objtest;                                                                                  \
    Record(0x824D3CB8, ctx);                                                                                  \
    const float x = Fr(g_w->m, ctx.r4.u32) + Fr(g_w->m, ctx.r5.u32);                                          \
    const float y = Fr(g_w->m, ctx.r4.u32 + 4) + Fr(g_w->m, ctx.r5.u32 + 4);                                  \
    Fw(g_w->m, ctx.r3.u32, x);                                                                                \
    Fw(g_w->m, ctx.r3.u32 + 4, y);                                                                            \
  }
// sub_825C08C8: a random int from r3 to r4
#define PARTTEST_RANDINT()                                                                                  \
  extern "C" REX_FUNC(sub_825C08C8) {                                                                       \
    using namespace objtest;                                                                                \
    Record(0x825C08C8, ctx);                                                                                \
    ctx.r3.s64 = ctx.r3.s32 + static_cast<i32>(Draw() % static_cast<u32>(ctx.r4.s32 - ctx.r3.s32 + 1));     \
  }
