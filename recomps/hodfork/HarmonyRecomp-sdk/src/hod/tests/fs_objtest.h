// openhod: what the tests of the single-object fixed-step copy-ports share (test_fs_sekika.cpp, test_fs_minoshot.cpp,
// test_fs_moldypart.cpp, test_fs_objgravity.cpp): a small guest
// world with one object, fakes that record their calls and answer from the
// world's own random stream (two worlds set up the same way give the same answers while their calls match), and the
// two checks against the game's generated original: at frames = 1, and through the entry at the setting 60 with
// jittering frame times. Each test includes this once, defines its callees and its rate checks.
#pragma once

#include "gen_harness.h"

#include <algorithm>
#include <cmath>
#include <functional>
#include <random>
#include <string>

#include "../ports/framestep.h"

using rex::f32;
using rex::f64;
using rex::ppc::simd::kVectorMaskL;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace objtest {

constexpr u32 kObj = 0x40000000, kObjSize = 0x11000;
constexpr u32 kVt = 0x41000000;  // every object's vtable: slot i -> kSlot + i
constexpr u32 kAux = 0x42000000, kAuxSize = 0x4000;
constexpr u32 kList = kAux, kSprite = kAux + 0x100;  // a list of eight sprites, 0x100 apart
constexpr u32 kEffect = kAux + 0x1000, kBuf = kAux + 0x1800, kGame = kAux + 0x2000;
constexpr u32 kMap = 0x8291D000;  // the map object [0x8291D918] (only handed to fakes)
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000, kSp = kStack + 0xF000;
constexpr u32 kSlot = 0x83000000;

struct Const {
  u32 a, v;
};

struct Rec {
  u32 fn;
  u64 a[4];
  u64 f[3];
  bool operator==(const Rec& o) const { return std::memcmp(this, &o, sizeof *this) == 0; }
};

struct World {
  GuestMem m;
  std::mt19937 rng;
  std::vector<Rec> log;
  std::vector<PPCContext> saved;
  bool fixed = false;      // the rate runs: fixed answers instead of the stream
  u32 answer = 3;          // ... what the objects' methods answer then
  bool even_rand = false;  // ... but the random floats even over their range (else the middle of it)
};
inline World* g_w = nullptr;

// an access outside the world: say where, then stop
inline LONG WINAPI Fault(EXCEPTION_POINTERS* e) {
  const auto at = static_cast<uintptr_t>(e->ExceptionRecord->ExceptionInformation[1]);
  std::printf("FAIL: fault, guest address %llX\n",
              g_w ? static_cast<unsigned long long>(at - reinterpret_cast<uintptr_t>(g_w->m.base())) : 0ull);
  std::fflush(stdout);
  return EXCEPTION_EXECUTE_HANDLER;
}

inline PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
inline float Fr(const GuestMem& m, u32 a) {
  const u32 u = m.R32(a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline void Fw(GuestMem& m, u32 a, float v) {
  u32 u;
  std::memcpy(&u, &v, 4);
  m.W32(a, u);
}
inline u32 Draw() { return g_w->rng(); }

inline void Record(u32 fn, PPCContext& c) {
  Rec r{};
  r.fn = fn;
  for (int i = 0; i < 4; ++i) r.a[i] = GR(c, 3 + i).u64;
  r.f[0] = c.f1.u64;
  r.f[1] = c.f2.u64;
  r.f[2] = c.f3.u64;
  g_w->log.push_back(r);
}

// sub_825C0958: a random float between f1 and f2
inline void RandomFloat(PPCContext& c) {
  Record(0x825C0958, c);
  const float lo = static_cast<float>(c.f1.f64), hi = static_cast<float>(c.f2.f64);
  const float u = g_w->fixed && !g_w->even_rand ? 0.5f : static_cast<float>(Draw() % 1000001) / 1000000.0f;
  c.f1.f64 = static_cast<double>(lo + (hi - lo) * u);
}
// sub_82454930 (out, in): in made one long into out; r3 = out
inline void Normalize(PPCContext& c) {
  Record(0x82454930, c);
  const float x = Fr(g_w->m, c.r4.u32), y = Fr(g_w->m, c.r4.u32 + 4), l = std::sqrt(x * x + y * y);
  Fw(g_w->m, c.r3.u32, l > 0 ? x / l : x);
  Fw(g_w->m, c.r3.u32 + 4, l > 0 ? y / l : y);
}

// every method of every object: vt+8 answers an animation number (compared with 1, 2 and 3), the others anything
inline void Slot(PPCContext& c, u8*) {
  Record(c.ctr.u32, c);
  c.r3.u64 = g_w->fixed ? g_w->answer
             : c.ctr.u32 - kSlot == 8 ? (static_cast<u64>(Draw()) << 16) | (Draw() % 5)
             : Draw() % 3 ? Draw() & ~0xFFu
                          : Draw();
}

inline void Setup(World& w, const Const* k, size_t n) {
  w.m.Map(0x820F0000, 0x10000);
  w.m.Map(0x82100000, 0x10000);
  w.m.Map(0x821B0000, 0x50000);
  w.m.Map(0x828F0000, 0x30000);
  for (size_t i = 0; i < n; ++i) w.m.W32(k[i].a, k[i].v);
  w.m.Map(kObj, kObjSize);
  w.m.Map(kVt, 0x1000);
  w.m.Map(kAux, kAuxSize);
  w.m.Map(kStack, kStackSize);
  for (u32 i = 0; i < 0x400; i += 4) w.m.W32(kVt + i, kSlot + i);
}

// the vtables, and the object's sprite list of `n` at `list` (begin, end)
inline void Links(World& w, u32 list, u32 n) {
  w.m.W32(kObj, kVt);
  w.m.W32(kObj + list, kList);
  w.m.W32(kObj + list + 4, kList + 4 * n);
  for (u32 i = 0; i < 8; ++i) {
    w.m.W32(kList + 4 * i, kSprite + 0x100 * i);
    w.m.W32(kSprite + 0x100 * i, kVt);
  }
  w.m.W32(kEffect, kVt);
}

// random floats of the sizes the fields have
inline float RandomField(std::mt19937& r) {
  auto rf = [&](float lo, float hi) { return lo + (hi - lo) * static_cast<float>(r() % 100001) / 100000.0f; };
  static const float kPick[] = {1.0f, -1.0f, 0.5f, 5.0f, 8.0f, -8.0f, 60.0f, 120.0f, -120.0f, 150.0f, 200.0f, 255.0f};
  switch (r() % 8) {
    case 0: return 0.0f;
    case 1: return kPick[r() % 12];
    case 2: return rf(-1, 1);
    case 3: return rf(-20, 20);
    case 4: return rf(0, 2);
    default: return rf(-600, 600);
  }
}

inline PPCContext Ctx(double dt) {
  PPCContext c = NewContext(kSp);
  c.r3.u64 = kObj;
  c.f1.f64 = dt;
  c.lr = 0x82200000;
  for (int i = 13; i <= 31; ++i) GR(c, i).u64 = 0x1300000000ull + i;
  for (int i = 14; i <= 31; ++i) (&c.f0)[i].f64 = 1000.0 + i;
  c.fpscr.InitHost();
  return c;
}

inline double PickDt(std::mt19937& r) {
  const double d[] = {static_cast<double>(1.0f / 60.0f), 1.0 / 59.94, static_cast<double>(1.0f / 30.0f),
                      2.0 / 59.94, static_cast<double>(1.0f / 120.0f), 0.0};
  return d[r() % 6];
}
inline float JitterDt(std::mt19937& r) {
  switch (r() % 8) {
    case 0: return static_cast<float>(1.0 / 59.94);
    case 1: return 1.0f / 30.0f;
    case 2: return static_cast<float>(2.0 / 59.94);
    default: return static_cast<float>(1.0 / 130.0 + (2.0 / 59.94 - 1.0 / 130.0) * (r() % 10001) / 10000.0);
  }
}

inline void CopyRegions(World& to, const World& from) {
  for (auto [a, n] : {std::pair{kObj, kObjSize}, {kAux, kAuxSize}, {kStack, kStackSize}, {0x828F0000u, 0x30000u}})
    std::memcpy(to.m.At(a), from.m.At(a), n);
}
inline u32 Diff(const World& a, const World& b) {
  for (auto [x, n] : {std::pair{kObj, kObjSize}, {kAux, kAuxSize}, {kStack, kStackSize}, {0x821B0000u, 0x50000u},
                      {0x828F0000u, 0x30000u}, {0x82100000u, 0x10000u}})
    if (u32 d = GuestMem::FirstDiff(a.m, b.m, x, n)) return d;
  return 0;
}
inline std::string RegDiff(const PPCContext& a, const PPCContext& b) {
  if (std::memcmp(&a, &b, sizeof a) == 0) return "";
  for (int i = 0; i <= 31; ++i)
    if (GR(const_cast<PPCContext&>(a), i).u64 != GR(const_cast<PPCContext&>(b), i).u64) return "r" + std::to_string(i);
  for (int i = 0; i <= 31; ++i)
    if ((&a.f0)[i].u64 != (&b.f0)[i].u64) return "f" + std::to_string(i);
  return "another register (lr / ctr / vector / cr / fpscr)";
}

struct Fn {
  const char* name;
  const Const* consts;
  size_t nconsts;
  PPCFunc* gen;                                           // the game's generated function
  void (*run)(PPCContext&, uint8_t*, float);              // the port with its frames
  PPCFunc* hook;                                          // the port as the game calls it
  std::function<void(World&, std::mt19937&)> randomize;   // a random object
  std::function<u32(const World&)> state;                 // its state, for the counts (under 8)
  std::function<void(PPCContext&, std::mt19937&)> args;   // more arguments, or empty
};

inline void Same(const Fn& fn, World& a, World& b, PPCContext& ca, PPCContext& cb, const char* what, int i, u32 st) {
  const u32 d = Diff(a, b);
  EXPECT(d == 0, "%s %s %d (state %u): memory differs at %08X: game %08X port %08X", fn.name, what, i, st, d,
         a.m.R32(d & ~3u), b.m.R32(d & ~3u));
  EXPECT(a.log == b.log, "%s %s %d (state %u): the calls differ (%zu in the game, %zu in the port)", fn.name, what, i,
         st, a.log.size(), b.log.size());
  const std::string why = RegDiff(ca, cb);
  EXPECT(why.empty(), "%s %s %d (state %u): %s differs", fn.name, what, i, st, why.c_str());
}

// 1. at frames = 1: random objects. `callees`: how many different functions and methods the cases have to reach.
inline void Equivalence(const Fn& fn, int cases, size_t callees) {
  std::mt19937 r(13579);
  World a, b;
  Setup(a, fn.consts, fn.nconsts);
  Setup(b, fn.consts, fn.nconsts);
  int per_state[8] = {};
  std::vector<u32> seen;
  for (int i = 0; i < cases && g_fail < 10; ++i) {
    fn.randomize(a, r);
    CopyRegions(b, a);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    for (World* w : {&a, &b}) w->log.clear(), w->saved.clear();
    const u32 st = fn.state(a);
    PPCContext ca = Ctx(PickDt(r));
    if (fn.args) fn.args(ca, r);
    PPCContext cb = ca;
    g_w = &a;
    fn.gen(ca, a.m.base());
    g_w = &b;
    fn.run(cb, b.m.base(), 1.0f);
    ++per_state[st & 7];
    for (const Rec& rec : a.log)
      if (std::find(seen.begin(), seen.end(), rec.fn) == seen.end()) seen.push_back(rec.fn);
    Same(fn, a, b, ca, cb, "case", i, st);
  }
  std::printf("%s equivalence: %d cases; per state", fn.name, cases);
  for (int s : per_state) std::printf(" %d", s);
  std::printf("; %zu callees and methods reached\n", seen.size());
  EXPECT(seen.size() >= callees, "%s: only %zu callees and methods reached, want %zu", fn.name, seen.size(), callees);
}

// 2. at the setting 60: the port as the game calls it, with jittering frame times, in runs of 40 calls
inline void Original60(const Fn& fn) {
  hod::framestep::SetOriginalStepNow(true);
  std::mt19937 r(60607);
  World a, b;
  Setup(a, fn.consts, fn.nconsts);
  Setup(b, fn.consts, fn.nconsts);
  int calls = 0;
  for (int seq = 0; seq < 300 && g_fail < 10; ++seq) {
    fn.randomize(a, r);
    CopyRegions(b, a);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    for (int call = 0; call < 40 && g_fail < 10; ++call, ++calls) {
      for (World* w : {&a, &b}) w->log.clear(), w->saved.clear();
      PPCContext ca = Ctx(JitterDt(r));
      if (fn.args) fn.args(ca, r);
      PPCContext cb = ca;
      const u32 st = fn.state(a);
      g_w = &a;
      fn.gen(ca, a.m.base());
      g_w = &b;
      fn.hook(cb, b.m.base());
      Same(fn, a, b, ca, cb, "at 60, call", calls, st);
    }
  }
  hod::framestep::SetOriginalStepNow(false);
  std::printf("%s at 60: %d calls with jittering frame times equal\n", fn.name, calls);
}

// The player can change the frame rate while an object lives. A run at `from` FPS whose call `at` and later ones are
// at `to` FPS, for `secs` of game time; 60 runs the original step (the game's own tests), as the setting does. `call`
// makes one call and gets its dt and the time after it; it returns false to stop. For every `at` of the run: `each`
// starts one.
struct Switch {
  int from, to, at;
  double slow() const { return 1.0 / std::min({from, to, 60}); }  // the longest call of the run or of 60 FPS
};
inline void RunSwitched(const Switch& s, double secs, const std::function<bool(float, double)>& call) {
  double t = 0;
  for (int i = 0; t < secs - 1e-9; ++i) {
    const int fps = i < s.at ? s.from : s.to;
    hod::framestep::SetOriginalStepNow(fps == 60);
    t += 1.0 / fps;
    if (!call(1.0f / static_cast<float>(fps), t)) break;
  }
  hod::framestep::SetOriginalStepNow(false);
}
inline int EverySwitch(double secs, const std::function<void(const Switch&)>& each) {
  int runs = 0;
  for (auto [from, to] : {std::pair{120, 60}, {30, 60}, {60, 120}, {144, 60}})
    for (int at = 0; at <= static_cast<int>(secs * from) && g_fail < 10; ++at, ++runs) each({from, to, at});
  return runs;
}
// the alpha a call put on a sprite (vt+140, the colour in r4), or -1
inline int AlphaSet(const World& w) {
  for (const Rec& r : w.log)
    if (r.fn == kSlot + 140) return static_cast<int>(r.a[1] & 0xFF);
  return -1;
}

inline bool Near(double a, double b, double tol) { return std::fabs(a - b) <= tol; }

}  // namespace objtest

inline PPCFunc* TestResolve(u32 guest) {
  return guest >= objtest::kSlot && guest < objtest::kSlot + 0x400 ? &objtest::Slot : nullptr;
}

// ---- the save / restore of the non-volatile registers (rN..r31 and lr)
#define OBJTEST_SAVE(n)                                                        \
  extern "C" REX_FUNC(__savegprlr_##n) { objtest::g_w->saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restgprlr_##n) {                                       \
    PPCContext s = objtest::g_w->saved.back();                                 \
    objtest::g_w->saved.pop_back();                                            \
    for (int i = n; i <= 31; ++i) objtest::GR(ctx, i) = objtest::GR(s, i);     \
    ctx.lr = s.r12.u64;                                                        \
  }
// ---- the save / restore of the non-volatile floats (fN..f31)
#define OBJTEST_SAVEF(n)                                                      \
  extern "C" REX_FUNC(__savefpr_##n) { objtest::g_w->saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restfpr_##n) {                                        \
    PPCContext s = objtest::g_w->saved.back();                                \
    objtest::g_w->saved.pop_back();                                           \
    for (int i = n; i <= 31; ++i) (&ctx.f0)[i] = (&s.f0)[i];                  \
  }
// a function that is only recorded
#define OBJTEST_FAKE(a) \
  extern "C" REX_FUNC(sub_##a) { objtest::Record(0x##a, ctx); }
