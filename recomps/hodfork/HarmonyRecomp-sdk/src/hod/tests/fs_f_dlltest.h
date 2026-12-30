// openhod: what the tests of the fixed-step copy-ports inside the game's DLLs share (test_fs_f_dllshots.cpp,
// test_fs_f_dllenemies.cpp), on top of fs_objtest.h: a world with one module's constants, fakes of the object's methods, the
// two checks against the game's generated original, and flights at any frame rate, with the rate switched at any call,
// whose every word is checked against the original's own flight at 60 FPS.
//
// How a word is checked: at each time both flights reach, it has to lie between the smallest and largest value it has in
// the 60 FPS flight within one call (of the slower rate) before or after, give or take a small rounding. So a value that
// moves may be up to a call early or late, and one that moves twice as fast fails. Words that are not floats have to be
// one of the 60 FPS flight's values in that time.
#pragma once

#include "fs_objtest.h"

#include <map>

namespace dlltest {
using namespace objtest;

constexpr u32 kSlots = 0x620;       // the methods' slots, and four functions the objects keep a pointer to
constexpr u32 kFnMap = kSlot + 0x600, kFnRandInt = kSlot + 0x604, kFnRandFloat = kSlot + 0x608;
constexpr u32 kPart = kAux + 0x100;  // the object's drawn part

inline std::map<u32, u64> g_answers;  // the flights: what a method answers (0 without a row)
inline u32 g_roll = 1;                // ... what the whole random number is

inline u32 Offset(const PPCContext& c) { return c.ctr.u32 - kSlot; }
inline void DSlot(PPCContext& c, u8*) {
  Record(c.ctr.u32, c);
  const u32 off = Offset(c);
  if (off == 1232 || off == 0x608) {  // a random float from f1 to f2
    const double lo = c.f1.f64, hi = c.f2.f64;
    c.f1.f64 = static_cast<float>(lo + (hi - lo) * (g_w->fixed ? 0.5 : Draw() % 1001 / 1000.0));
  } else if (off == 1228) {  // random(r4, r5)
    c.r3.u64 = g_w->fixed ? g_roll : Draw() % 3 ? 0 : Draw() % std::max(1u, c.r5.u32);
  } else if (off == 800 || off == 1096) {
    c.f1.f64 = g_w->fixed ? 2.0 : Draw() % 100 / 8.0;
    c.r3.u64 = 0;
  } else if (off == 1304) {
    c.r3.s64 = g_w->fixed ? -1 : Draw() % 2 ? -1 : static_cast<i64>(Draw() % 50);
  } else if (off == 456) {
    c.r3.u64 = g_w->fixed ? 0 : Draw() % 12;
  } else if (g_w->fixed) {
    const auto it = g_answers.find(off);
    c.r3.u64 = it == g_answers.end() ? 0 : it->second;
  } else {
    c.r3.u64 = Draw() % 3 ? Draw() & ~0xFFu : Draw();
  }
}
inline PPCFunc* DResolve(u32 guest) { return guest >= kSlot && guest < kSlot + kSlots ? &DSlot : nullptr; }

struct Port {
  const char* name;
  const Const* consts;
  size_t nconsts;
  PPCFunc* gen;
  void (*run)(PPCContext&, uint8_t*, float);
  PPCFunc* hook;
  u32 state;                                             // where its state is
  u32 pos, vel;                                          // where its position and velocity are
  u32 words;                                             // the object's size in bytes
  std::vector<u32> ints;                                 // its words that are no floats
  std::function<void(World&, std::mt19937&)> randomize;  // over random fields: what has to be sane
};

// (a constant of a movable module's image lies where the module does; the others' modules never move)
template <class C>
u32 At(const C& c) {
  return c.a - 0x8BF00000u < 0x80000u ? c.a + rex_moved_by : c.a;
}
inline void DSetup(World& w, const Port& p) {
  const u32 page = At(p.consts[0]) & ~0xFFFu;
  w.m.Map(page, 0x1000);
  // the words around the constants: no number, so a read of one that is not in the list shows
  for (u32 o = 0xC00; o < 0xE00; o += 4) w.m.W32(page + o, 0x7FC00000);
  for (size_t i = 0; i < p.nconsts; ++i) {
    w.m.Map(At(p.consts[i]) & ~0xFFFu, 0x1000);
    w.m.W32(At(p.consts[i]), p.consts[i].v);
  }
  w.m.Map(kObj, kObjSize);
  w.m.Map(kVt, 0x1000);
  w.m.Map(kAux, kAuxSize);
  w.m.Map(kStack, kStackSize);
  for (u32 i = 0; i < kSlots; i += 4) w.m.W32(kVt + i, kSlot + i);
  w.m.W32(kObj, kVt);
}
inline void Copy(World& to, const World& from) {
  for (auto [a, n] : {std::pair{kObj, kObjSize}, {kAux, kAuxSize}, {kStack, kStackSize}})
    std::memcpy(to.m.At(a), from.m.At(a), n);
}
inline void SameAs(const Port& p, World& a, World& b, PPCContext& ca, PPCContext& cb, const char* what, int i, u32 st) {
  u32 d = 0;
  for (auto [x, n] : {std::pair{kObj, kObjSize}, {kAux, kAuxSize}, {kStack, kStackSize}, {At(p.consts[0]) & ~0xFFFu, 0x1000u}})
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, x, n);
  EXPECT(d == 0, "%s %s %d (state %u): memory differs at %08X: game %08X port %08X", p.name, what, i, st, d,
         a.m.R32(d & ~3u), b.m.R32(d & ~3u));
  EXPECT(a.log == b.log, "%s %s %d (state %u): the calls differ (%zu, %zu)", p.name, what, i, st, a.log.size(), b.log.size());
  const std::string why = RegDiff(ca, cb);
  EXPECT(why.empty(), "%s %s %d (state %u): %s differs", p.name, what, i, st, why.c_str());
}
inline void RandomObject(World& w, const Port& p, std::mt19937& r) {
  for (u32 o = 0; o < p.words; o += 4) Fw(w.m, kObj + o, RandomField(r));
  for (u32 o = 0; o < kAuxSize; o += 4) Fw(w.m, kAux + o, RandomField(r));
  w.m.W32(kObj, kVt);
  p.randomize(w, r);
}

// 1. frames = 1 on random objects; 2. the port as the module calls it at the setting 60, with jittering frame times, in
// runs of 40 calls
inline void Equal(const Port& p, int cases, size_t callees) {
  std::mt19937 r(97531);
  World a, b;
  DSetup(a, p);
  DSetup(b, p);
  std::map<u32, int> states;
  std::vector<u32> seen;
  const auto one = [&](bool hook, const char* what, int i, double dt) {
    for (World* w : {&a, &b}) w->log.clear(), w->saved.clear();
    const u32 st = a.m.R32(kObj + p.state);
    PPCContext ca = Ctx(dt), cb = ca;
    g_w = &a;
    p.gen(ca, a.m.base());
    g_w = &b;
    if (hook) p.hook(cb, b.m.base());
    else p.run(cb, b.m.base(), 1.0f);
    ++states[st];
    for (const Rec& rec : a.log)
      if (std::find(seen.begin(), seen.end(), rec.fn) == seen.end()) seen.push_back(rec.fn);
    SameAs(p, a, b, ca, cb, what, i, st);
  };
  const auto fresh = [&] {
    RandomObject(a, p, r);
    Copy(b, a);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
  };
  for (int i = 0; i < cases && g_fail < 60; ++i) fresh(), one(false, "case", i, PickDt(r));
  hod::framestep::SetOriginalStepNow(true);
  int calls = 0;
  for (int seq = 0; seq < 400 && g_fail < 60; ++seq) {
    fresh();
    for (int c = 0; c < 40 && g_fail < 60; ++c) one(true, "at 60, call", calls++, JitterDt(r));
  }
  hod::framestep::SetOriginalStepNow(false);
  std::printf("%s: %d random objects and %d calls at 60 equal; per state", p.name, cases, calls);
  for (auto [s, n] : states) std::printf(" %u:%d", s, n);
  std::printf("; %zu callees and methods reached\n", seen.size());
  EXPECT(seen.size() >= callees, "%s: only %zu callees reached, want %zu", p.name, seen.size(), callees);
}

// ---- flights
struct Flight {
  const char* what;
  double secs;
  std::function<void(World&)> start;
  std::map<u32, double> extra;  // (offset, how much further off a word may be, for a reason the test gives)
  std::map<u32, u64> answers;
  u32 blink = 0;  // the byte that flips, to count its flips
};
struct Path {
  std::vector<double> t;
  std::vector<std::vector<u32>> obj;
  int flips = 0;
};
inline Path Fly(const Port& p, const Flight& f, const Switch& s, double more = 0) {
  static World w;  // (one address space for all flights)
  static const Port* mapped = nullptr;
  if (mapped != &p) DSetup(w, p), mapped = &p;
  std::memset(w.m.At(kObj), 0, kObjSize);
  std::memset(w.m.At(kAux), 0, kAuxSize);
  w.m.W32(kObj, kVt);
  w.fixed = true;
  g_answers = f.answers;
  g_w = &w;
  f.start(w);
  Path out;
  u8 last = f.blink ? w.m.R8(kObj + f.blink) : 0;
  const auto keep = [&](double t) {
    std::vector<u32> v(p.words / 4);
    for (u32 i = 0; i < v.size(); ++i) v[i] = w.m.R32(kObj + 4 * i);
    out.t.push_back(t);
    out.obj.push_back(std::move(v));
  };
  keep(0);
  RunSwitched(s, f.secs + more, [&](float dt, double t) {
    w.log.clear();
    w.saved.clear();
    for (u32 k : {0u, 4u}) Fw(w.m, kObj + p.pos + k, Fr(w.m, kObj + p.pos + k) + Fr(w.m, kObj + p.vel + k) * dt);
    PPCContext c = Ctx(dt);
    p.hook(c, w.m.base());
    if (f.blink) {
      const u8 now = w.m.R8(kObj + f.blink);
      out.flips += now != last && t < f.secs + 1e-9;
      last = now;
    }
    keep(t);
    return true;
  });
  return out;
}
inline float AsFloat(u32 u) {
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
inline void Against(const Port& p, const Flight& f, const Path& base, const Path& run, const Switch& s, double& worst) {
  char who[160];
  std::snprintf(who, sizeof who, "%s, %s, %d>%d FPS at call %d", p.name, f.what, s.from, s.to, s.at);
  const int before = g_fail;
  const double lag = s.slow() + 1e-6;
  for (size_t i = 0; i < run.t.size(); ++i) {
    if (run.t[i] < 1.0 / 60 - 1e-6) continue;  // (what the start leaves out, the first call sets)
    for (u32 k = 0; k < p.words / 4; ++k) {
      const bool is_int = std::find(p.ints.begin(), p.ints.end(), 4 * k) != p.ints.end();
      // (which way round the blink is at a time is chance: its flips are counted)
      const u32 mask = f.blink == 4 * k ? 0x00FFFFFFu : 0xFFFFFFFFu;
      const u32 have = run.obj[i][k];
      bool ok = false;
      double lo = 1e30, hi = -1e30;
      const size_t from = static_cast<size_t>(std::max(0.0, std::floor((run.t[i] - lag) * 60 + 1e-3)));
      for (size_t j = from; j < base.t.size() && base.t[j] <= run.t[i] + lag + 1.0 / 60; ++j) {
        ok = ok || (base.obj[j][k] & mask) == (have & mask);
        lo = std::min(lo, static_cast<double>(AsFloat(base.obj[j][k])));
        hi = std::max(hi, static_cast<double>(AsFloat(base.obj[j][k])));
      }
      if (ok) continue;
      const double v = AsFloat(have), off = std::max(lo - v, v - hi);
      const auto e = f.extra.find(4 * k);
      const double tol = 2e-3 + 1e-4 * std::fabs(v) + (e == f.extra.end() ? 0 : e->second);
      if (!is_int && e != f.extra.end()) worst = std::max(worst, off / e->second);
      EXPECT(!is_int && off <= tol, "%s: +%u at %.4f s is %g (%08X), 60 FPS has %g to %g", who, 4 * k, run.t[i], v, have, lo, hi);
      if (g_fail > before) return;  // (one failure a flight says enough)
    }
  }
  if (f.blink && s.at == 0) {
    const double want = base.flips * std::min(1.0, s.to / 60.0);
    EXPECT(std::fabs(run.flips - want) <= 2, "%s: %d flips, want %g", who, run.flips, want);
  }
}
// the flight at 30, 90, 120, 144 and 240 FPS and with the rate switched at every call
inline void Rates(const Port& p, const Flight& f) {
  const int before = g_fail;
  const Path base = Fly(p, f, {60, 60, 0}, 0.1);  // (longer: the runs' last call may end after it)
  double worst = 0;
  for (int fps : {30, 90, 120, 144, 240}) {
    const Switch s{fps, fps, 0};
    Against(p, f, base, Fly(p, f, s), s, worst);
  }
  if (g_fail > before) {
    std::printf("%s, %s: FAIL\n", p.name, f.what);
    return;
  }
  const int runs = EverySwitch(f.secs, [&](const Switch& s) { if (g_fail == before) Against(p, f, base, Fly(p, f, s), s, worst); });
  std::printf("%s, %s: 5 rates and %d switched flights like 60 FPS (%.2f of the given room used)\n", p.name, f.what, runs, worst);
}

inline int Finish(const char* what) {
  std::printf(g_fail ? "FAIL: %s: %d failures\n" : "PASS: %s\n", what, g_fail);
  return g_fail ? 1 : 0;
}

}  // namespace dlltest
