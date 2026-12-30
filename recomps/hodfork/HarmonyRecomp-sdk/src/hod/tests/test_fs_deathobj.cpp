// openhod: Death's sickle port (src/hod/ports/fs_deathobj.cpp) against the game's generated original
// (gen/fs_deathobj.inc), and its rate (framestep.h).
//
// Every function the update calls is a fake that records its call (the arguments the game passes, and the vec2 a
// pointer argument points at) and answers from the world's own random stream, so two worlds set up the same way give
// the same answers while their calls match. The fakes also leave junk in the volatile registers the game does not keep
// across them (r3-r6, r8, f0, f2; not r7 / f8 / f9, which the game reads back after sub_822D2870 and sub_82454930).
//
// 1. Equivalence at frames = 1: random objects in every state; gen_sub_824EBD50 on one memory, the port's
//    Run(..., 1.0f) on a copy; the object, the sprites, the call records and the registers the caller sees (r1, r3, f1,
//    lr, r13-r31, f14-f31) must be identical.
// 2. Rate: the hook (sub_824EBD50, frames = dt * 60) at 1/30, 1/60 and 1/120: the speed, the turn and the sweep.
// 3. At the setting 60 (framestep::SetOriginalStep): the hook over long sequences with a jittering dt does what the
//    game's does, call by call; and the setting changing during the flight.
#include "gen_harness.h"

#include <rex/ppc/fpu.h>
#include <rex/ppc/vmx.h>

#include <algorithm>
#include <cmath>
#include <random>
#include <string>

#include "../ports/fs_deathobj.h"
#include "../ports/framestep.h"

extern "C" REX_FUNC(sub_822329C8);
extern "C" REX_FUNC(sub_82232BA0);
extern "C" REX_FUNC(sub_8225CEC0);
extern "C" REX_FUNC(sub_822D2870);
extern "C" REX_FUNC(sub_82454930);
extern "C" REX_FUNC(sub_824EC420);
extern "C" REX_FUNC(sub_824EC618);
extern "C" REX_FUNC(sub_824EC708);
extern "C" REX_FUNC(sub_82599310);
extern "C" REX_FUNC(sub_825C0D50);

using rex::f32;
using rex::f64;
#include "gen/fs_deathobj.inc"

// the hook (fs_deathobj.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_824EBD50);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace dob = hod::fs_deathobj;

namespace {

constexpr u32 kObj = 0x40000000, kObjSize = 0x1000;
constexpr u32 kVt = 0x41000000, kSprVt = kVt, kChildVt = kVt + 0x400;
constexpr u32 kSpr = 0x42000000, kSprSize = 0x3000;
constexpr u32 kList = kSpr, kSprite = kSpr + 0x1000, kChild = kSpr + 0x2000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000, kSp = kStack + 0xF000;
// fake method addresses
constexpr u32 kS100 = 0x83000000, kC24 = 0x83000010, kC36 = 0x83000020;
// the object's fields
constexpr u32 kAngle = 376, kState = 384, kHold = 388, kTimer = 392, kTurnTime = 396, kGate = 400, kSweep = 404,
              kSpeed = 408, kSide = 412, kHandle = 416;

PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
const PPCRegister& GR(const PPCContext& c, int n) { return GR(const_cast<PPCContext&>(c), n); }

struct Rec {
  u32 fn;
  u64 a[8];
  u64 f[2];
  u32 m[4];  // the vec2s at pointer arguments
  bool operator==(const Rec& o) const {
    return fn == o.fn && std::memcmp(a, o.a, sizeof a) == 0 && std::memcmp(f, o.f, sizeof f) == 0 &&
           std::memcmp(m, o.m, sizeof m) == 0;
  }
};

struct World {
  GuestMem m;
  std::mt19937 rng;
  std::vector<Rec> log;
  bool fixed = false;  // the rate runs: fixed answers instead of the stream
  float target = 0.0f;
  u32 junk = 0;
  bool calm = false;  // no NaN angles (the sequences: one would stay for good)
};
World* g_w = nullptr;

u32 Draw() { return g_w->rng(); }

float Fr(const GuestMem& m, u32 a) {
  const u32 u = m.R32(a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void Fw(u32 a, float v) {
  u32 u;
  std::memcpy(&u, &v, 4);
  g_w->m.W32(a, u);
}

Rec& Record(u32 fn, PPCContext& c, int nargs, int nf) {
  Rec r{};
  r.fn = fn;
  for (int i = 0; i < nargs; ++i) r.a[i] = GR(c, 3 + i).u64;
  for (int i = 0; i < nf; ++i) r.f[i] = (&c.f1)[i].u64;
  g_w->log.push_back(r);
  return g_w->log.back();
}
void Vec(Rec& r, int slot, u32 p) {
  r.m[slot * 2] = g_w->m.R32(p);
  r.m[slot * 2 + 1] = g_w->m.R32(p + 4);
}
// what a callee leaves in the volatile registers
void Junk(PPCContext& c, bool r3, bool f1) {
  const u32 j = ++g_w->junk;
  if (r3) c.r3.u64 = 0x3330000 + j;
  c.r4.u64 = 0x4440000 + j;
  c.r5.u64 = 0x5550000 + j;
  c.r6.u64 = 0x6660000 + j;
  c.r8.u64 = 0x8880000 + j;
  c.f0.f64 = 1e6 + j;
  c.f2.f64 = 2e6 + j;
  if (f1) c.f1.f64 = 3e6 + j;
}

float RandF(float lo, float hi) { return lo + (hi - lo) * static_cast<float>(Draw() % 100001) / 100000.0f; }

// fake methods
void S100(PPCContext& c, u8*) {  // the sprite's angle
  Record(kS100, c, 4, 1);
  Junk(c, true, true);
}
void C24(PPCContext& c, u8*) {  // the child's position
  Vec(Record(kC24, c, 2, 0), 0, c.r4.u32);
  Junk(c, true, true);
}
void C36(PPCContext& c, u8*) {  // the child's angle
  Record(kC36, c, 1, 1);
  Junk(c, true, true);
}

}  // namespace

PPCFunc* TestResolve(uint32_t guest) {
  switch (guest) {
    case kS100: return &S100;
    case kC24: return &C24;
    case kC36: return &C36;
    default: return nullptr;
  }
}

// ---- the game's functions the update calls (fakes)
extern "C" REX_FUNC(sub_822329C8) {  // let the child go
  Rec& r = Record(0x822329C8, ctx, 1, 0);
  r.m[0] = g_w->m.R32(ctx.r3.u32);
  Junk(ctx, true, true);
}
extern "C" REX_FUNC(sub_82232BA0) {  // the child by its handle
  Rec& r = Record(0x82232BA0, ctx, 1, 0);
  r.m[0] = g_w->m.R32(ctx.r3.u32);
  Junk(ctx, false, true);
  ctx.r3.u64 = kChild;
}
extern "C" REX_FUNC(sub_8225CEC0) {
  Record(0x8225CEC0, ctx, 5, 1);
  Junk(ctx, true, true);
}
extern "C" REX_FUNC(sub_822D2870) {  // sin (a leaf: keeps r7, f8, f9)
  Record(0x822D2870, ctx, 0, 1);
  ctx.f1.f64 = std::sin(ctx.f1.f64);
  ctx.f0.f64 = 7e6 + (++g_w->junk);
}
extern "C" REX_FUNC(sub_82454930) {  // (out, in): in normalized into out; r3 = out
  Rec& r = Record(0x82454930, ctx, 2, 0);
  Vec(r, 0, ctx.r4.u32);
  const u32 out = ctx.r3.u32;
  const float x = Fr(g_w->m, ctx.r4.u32), y = Fr(g_w->m, ctx.r4.u32 + 4);
  const float l = std::sqrt(x * x + y * y);
  Fw(out, l > 0 ? x / l : x);
  Fw(out + 4, l > 0 ? y / l : y);
  Junk(ctx, false, true);
}
extern "C" REX_FUNC(sub_824EC420) {  // the child
  Record(0x824EC420, ctx, 1, 0);
  g_w->m.W32(kObj + kHandle, g_w->fixed ? 7 : (Draw() % 3 == 0 ? 0xFFFFFFFFu : Draw() % 50));
  Junk(ctx, true, true);
}
extern "C" REX_FUNC(sub_824EC618) {  // (obj, out, to): the direction to a point
  Rec& r = Record(0x824EC618, ctx, 3, 0);
  Vec(r, 0, ctx.r5.u32);
  const float dx = Fr(g_w->m, ctx.r5.u32) - Fr(g_w->m, kObj + 44);
  const float dy = Fr(g_w->m, ctx.r5.u32 + 4) - Fr(g_w->m, kObj + 48);
  const float l = std::sqrt(dx * dx + dy * dy);
  Fw(ctx.r4.u32, l > 0 ? dx / l : 1.0f);
  Fw(ctx.r4.u32 + 4, l > 0 ? dy / l : 0.0f);
  Junk(ctx, true, true);
}
extern "C" REX_FUNC(sub_824EC708) {  // (out, obj): the point it turns toward
  Record(0x824EC708, ctx, 2, 0);
  Fw(ctx.r3.u32, g_w->fixed ? 500.0f : RandF(-400, 400));
  Fw(ctx.r3.u32 + 4, g_w->fixed ? 100.0f : RandF(-400, 400));
  Junk(ctx, true, true);
}
extern "C" REX_FUNC(sub_82599310) {
  Record(0x82599310, ctx, 3, 0);
  Junk(ctx, true, true);
}
extern "C" REX_FUNC(sub_825C0D50) {  // v1 = the angle from b to a
  Rec& r = Record(0x825C0D50, ctx, 2, 0);
  Vec(r, 0, ctx.r3.u32);
  Vec(r, 1, ctx.r4.u32);
  float ang;
  if (g_w->fixed) {
    ang = g_w->target;
  } else {
    const float ax = Fr(g_w->m, ctx.r3.u32), ay = Fr(g_w->m, ctx.r3.u32 + 4);
    const float bx = Fr(g_w->m, ctx.r4.u32), by = Fr(g_w->m, ctx.r4.u32 + 4);
    ang = std::atan2(ax * by - ay * bx, ax * bx + ay * by);
    const u32 d = Draw() % 12;
    if (d == 0 && !g_w->calm) ang = std::nanf("");  // the snap branch (every compare false)
    if (d == 1) ang = RandF(-3.2f, 3.2f);
  }
  for (int i = 0; i < 4; ++i) ctx.v1.f32[i] = ang + static_cast<float>(i) * 0.25f;  // lanes 1-3 unused
  ctx.v1.f32[3] = ang;                                                                // guest element 0
  Junk(ctx, true, true);
}

namespace {

void PutF(World& w, u32 a, float v) {
  u32 u;
  std::memcpy(&u, &v, 4);
  w.m.W32(a, u);
}

void Setup(World& w) {
  w.m.Map(kObj, kObjSize);
  w.m.Map(kVt, 0x1000);
  w.m.Map(kSpr, kSprSize);
  w.m.Map(kStack, kStackSize);
  w.m.Map(0x82102000, 0x2000);
  w.m.Map(0x821BD000, 0x24000);
  w.m.Map(0x821F8000, 0x1000);
  w.m.Map(0x828FF000, 0x1000);
  // the game's constants (default_image.bin)
  const struct {
    u32 a;
    float v;
  } k[] = {{0x82102FDC, 1.0f},          {0x821030C4, 0.0f},         {0x821BD5BC, 6.0f},
           {0x821C2CB4, 0.02f},          {0x821CBB0C, 512.0f},       {0x821C63C0, 2.8f},
           {0x821D8700, 5.0f},          {0x821D8F38, 2.0f},       {0x821DF71C, 1.5707963705062866f},
           {0x821E0058, 2.1991147994995117f}, {0x821E005C, -2.1991147994995117f},
           {0x828FFF64, 0.009424778632819653f}, {0x828FFF68, 0.03141592815518379f},
           {0x828FFF6C, 0.006283185910433531f}};
  for (const auto& c : k) PutF(w, c.a, c.v);
  for (int i = 0; i < 4; ++i) {
    PutF(w, 0x821F8AD0 + 4 * i, 0.0f);
    PutF(w, 0x821F8AB0 + 4 * i, 1.0f);
  }
  w.m.W32(kSprite, kSprVt);
  w.m.W32(kSprVt + 100, kS100);
  w.m.W32(kChild, kChildVt);
  w.m.W32(kChildVt + 24, kC24);
  w.m.W32(kChildVt + 36, kC36);
  w.m.W32(kList, kSprite);
  w.m.W32(kObj + 216, kList);
}

float Pick(std::mt19937& r, std::initializer_list<float> v) { return v.begin()[r() % v.size()]; }

void Randomize(World& w, std::mt19937& r) {
  const u32 st[] = {0, 1, 2, 2, 3, 3, 3, 3, 3, 3, 4, 5, 6, 0xFFFFFFFF};
  w.m.W32(kObj + kState, st[r() % 14]);
  auto rf = [&](float lo, float hi) { return lo + (hi - lo) * static_cast<float>(r() % 100001) / 100000.0f; };
  PutF(w, kObj + 44, rf(-500, 500));
  PutF(w, kObj + 48, rf(-500, 500));
  PutF(w, kObj + 60, rf(-1, 1));
  PutF(w, kObj + 64, rf(-1, 1));
  PutF(w, kObj + 68, rf(-9, 9));
  PutF(w, kObj + 72, rf(-9, 9));
  PutF(w, kObj + 360, rf(-500, 500));
  PutF(w, kObj + 364, rf(-500, 500));
  PutF(w, kObj + kAngle, Pick(r, {0.0f, 2.19f, 2.2f, -2.19f, -2.2f, 3.0f, -3.0f, rf(-3.2f, 3.2f), rf(-3.2f, 3.2f)}));
  PutF(w, kObj + kHold, Pick(r, {0.0f, 0.01f, 0.016f, 0.02f, -0.5f, 0.5f, rf(-1, 1)}));
  PutF(w, kObj + kTimer, Pick(r, {0.0f, 4.98f, 4.99f, 5.0f, 2.78f, 2.79f, 2.8f, rf(0, 5.5f)}));
  PutF(w, kObj + kTurnTime, Pick(r, {0.0f, 0.99f, 1.0f, 1.01f, rf(0, 2)}));
  PutF(w, kObj + kGate, Pick(r, {0.0f, 0.0034f, 0.0035f, 0.004f, 0.0167f, -0.01f, 0.5f}));
  PutF(w, kObj + kSweep, Pick(r, {0.0f, 0.1f, rf(0, 2)}));
  PutF(w, kObj + kSpeed, Pick(r, {2.0f, 0.0f, 505.0f, 506.0f, 507.0f, 512.0f, rf(-44, 512)}));
  w.m.W8(kObj + kSide, static_cast<u8>(r() % 3 == 0 ? r() : r() % 2));
  w.m.W32(kObj + kHandle, r() % 3 == 0 ? 0xFFFFFFFFu : r() % 50);
  w.m.W8(kObj + 23, 0);
  w.m.W8(kSprite + 73, static_cast<u8>(r() % 2));
  w.m.W8(kSprite + 74, static_cast<u8>(r() % 2));
}

double PickDt(std::mt19937& r) {
  const double d[] = {static_cast<double>(1.0f / 60.0f), 1.0 / 59.94, static_cast<double>(1.0f / 30.0f), 0.02,
                      2.0 / 59.94, static_cast<double>(1.0f / 120.0f)};
  return d[r() % 6];
}

PPCContext Ctx(double dt) {
  PPCContext c = NewContext(kSp);
  c.r3.u64 = kObj;
  c.f1.f64 = dt;
  c.lr = 0x82200000;
  for (int i = 13; i <= 31; ++i) GR(c, i).u64 = 0x1300000000ull + i;
  for (int i = 14; i <= 31; ++i) (&c.f0)[i].f64 = 1000.0 + i;
  c.fpscr.InitHost();
  return c;
}

bool SameRegs(const PPCContext& a, const PPCContext& b, std::string& why) {
  if (a.r1.u64 != b.r1.u64) return why = "r1", false;
  if (a.r3.u64 != b.r3.u64) return why = "r3", false;
  if (a.f1.u64 != b.f1.u64) return why = "f1", false;
  if (a.lr != b.lr) return why = "lr", false;
  for (int i = 13; i <= 31; ++i)
    if (GR(a, i).u64 != GR(b, i).u64) return why = "r" + std::to_string(i), false;
  for (int i = 14; i <= 31; ++i)
    if ((&a.f0)[i].u64 != (&b.f0)[i].u64) return why = "f" + std::to_string(i), false;
  return true;
}

// ---- 1. equivalence at frames = 1
void Equivalence() {
  std::mt19937 r(24680);
  World a, b;
  Setup(a);
  Setup(b);
  const int kCases = 300000;
  int done = 0, turns = 0, sweeps = 0, snaps = 0, caps = 0, ends = 0;
  std::vector<int> per_state(7, 0);
  std::vector<u32> fn_seen;
  for (int i = 0; i < kCases && g_fail < 10; ++i) {
    g_w = &a;
    Randomize(a, r);
    b.m.CopyFrom(a.m);
    const u32 seed = r();
    const double dt = PickDt(r);
    a.rng.seed(seed);
    b.rng.seed(seed);
    a.log.clear();
    b.log.clear();
    a.junk = b.junk = 0;
    const u32 st = a.m.R32(kObj + kState);
    const float sweep0 = Fr(a.m, kObj + kSweep), speed0 = Fr(a.m, kObj + kSpeed);
    PPCContext ca = Ctx(dt), cb = Ctx(dt);
    g_w = &a;
    gen_sub_824EBD50(ca, a.m.base());
    g_w = &b;
    dob::Run(cb, b.m.base(), 1.0f);
    ++done;
    ++per_state[st < 6 ? st : 6];
    for (const Rec& rec : a.log) {
      if (std::find(fn_seen.begin(), fn_seen.end(), rec.fn) == fn_seen.end()) fn_seen.push_back(rec.fn);
      if (rec.fn == 0x822D2870) ++turns;
    }
    if (st == 3) {
      if (Fr(a.m, kObj + kSweep) != sweep0) ++sweeps;
      if (Fr(a.m, kObj + kSpeed) == 512.0f && speed0 != 512.0f) ++caps;
      if (a.m.R32(kObj + kState) == 4) ++ends;
      // a NaN target makes every compare false: the game stores the target (the snap branch; the angles it starts
      // from are never NaN)
      if (std::isnan(Fr(a.m, kObj + kAngle))) ++snaps;
    }
    std::string why;
    u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
    EXPECT(d == 0, "case %d (state %u): memory differs at %08X (+%X): game %08X port %08X", i, st, d, d - kObj,
           a.m.R32(d & ~3u), b.m.R32(d & ~3u));
    EXPECT(a.log.size() == b.log.size(), "case %d (state %u): %zu calls in the game, %zu in the port", i, st,
           a.log.size(), b.log.size());
    for (size_t j = 0; j < a.log.size() && j < b.log.size(); ++j)
      if (!(a.log[j] == b.log[j])) {
        EXPECT(false, "case %d (state %u): call %zu differs: game %08X port %08X", i, st, j, a.log[j].fn,
               b.log[j].fn);
        break;
      }
    EXPECT(SameRegs(ca, cb, why), "case %d (state %u): register %s differs", i, st, why.c_str());
  }
  std::printf("equivalence: %d cases (states 0-5/other: %d %d %d %d %d %d %d); turns %d, sweeps %d, snaps %d, speed "
              "caps %d, ends %d; %zu of the 10 callees + 3 methods reached\n",
              done, per_state[0], per_state[1], per_state[2], per_state[3], per_state[4], per_state[5], per_state[6],
              turns, sweeps, snaps, caps, ends, fn_seen.size());
  EXPECT(fn_seen.size() == 13, "only %zu callees reached", fn_seen.size());
  EXPECT(sweeps > 100 && snaps > 100 && caps > 100 && ends > 100, "a branch was not reached");
}

// ---- 2. the rate
struct RateRun {
  float speed_1s = 0, angle_1s = 0, angle_end = 0, end_at = -1;
  float x = 0, y = 0;  // its path (position += velocity * dt, as the engine moves it)
  float x_1s = 0, y_1s = 0;
};

RateRun Rate(int fps, float angle0, u8 side, float hold, float target) {
  World w;
  Setup(w);
  g_w = &w;
  w.fixed = true;
  w.target = target;
  w.m.W32(kObj + kState, 3);
  PutF(w, kObj + kSpeed, 2.0f);
  PutF(w, kObj + kAngle, angle0);
  PutF(w, kObj + kHold, hold);
  PutF(w, kObj + 60, std::sin(angle0));
  PutF(w, kObj + 64, std::cos(angle0));
  w.m.W8(kObj + kSide, side);
  w.m.W32(kObj + kHandle, 7);
  RateRun out;
  const float dt = 1.0f / static_cast<float>(fps);
  float t = 0;
  for (int i = 0; i < fps * 8; ++i) {
    PPCContext c = Ctx(dt);
    w.log.clear();
    sub_824EBD50(c, w.m.base());
    t += dt;
    out.x += Fr(w.m, kObj + 68) * dt;
    out.y += Fr(w.m, kObj + 72) * dt;
    if (i + 1 == fps) {
      out.speed_1s = Fr(w.m, kObj + kSpeed);
      out.angle_1s = Fr(w.m, kObj + kAngle);
      out.x_1s = out.x;
      out.y_1s = out.y;
    }
    if (out.end_at < 0 && w.m.R32(kObj + kState) == 4) {
      out.end_at = t;
      out.angle_end = Fr(w.m, kObj + kAngle);
      break;
    }
  }
  return out;
}

void RateChecks() {
  struct Case {
    const char* name;
    float angle0;
    u8 side;
    float hold, target;
  } cases[] = {
      {"turn       ", 0.3f, 1, 0.5f, 0.0f},   // a turn (under 0.7 pi at 1 s; the sweep later)
      {"turn+sweep ", 1.9f, 1, 0.5f, 0.0f},   // passes 0.7 pi after ~32 frames, then the sweep
      {"left sweep ", -1.9f, 0, 0.25f, 0.0f}, // the other side
      {"snap       ", 0.3f, 1, 0.5f, 1.0f},   // onto the target's angle in the early window (thr = the step)
      {"late snap  ", 0.3f, 1, 0.5f, 2.0f},   // onto it after 1 s of turning (thr = 0.01 pi)
  };
  // the gate: 30 steps a second of game time at any rate, steady or not
  for (double hz : {30.0, 40.0, 50.0, 59.94, 60.06, 72.0, 90.0, 119.88, 120.0, 144.0, 165.0, 240.0}) {
    const float dt = static_cast<float>(1.0 / hz);
    float gate = 0.0f;
    int steps = 0;
    const int calls = static_cast<int>(std::lround(hz * 10.0));
    for (int i = 0; i < calls; ++i) {
      gate = static_cast<float>(static_cast<double>(gate) + dt);
      const int n = dob::GateSteps(gate);
      steps += n;
      gate -= static_cast<float>(n) * (2.0f / 60.0f);
    }
    EXPECT(std::abs(steps - 300) <= 1, "%.2f Hz: %d speed steps in 10 s, want 300", hz, steps);
  }
  {
    std::mt19937 jr(99);
    float gate = 0.0f, time = 0.0f;
    int steps = 0;
    while (time < 10.0f) {
      const float dt = static_cast<float>(1.0 / 60.0 + (static_cast<double>(jr() % 1001) - 500.0) * 1e-5);
      time += dt;
      gate = static_cast<float>(static_cast<double>(gate) + dt);
      const int n = dob::GateSteps(gate);
      steps += n;
      gate -= static_cast<float>(n) * (2.0f / 60.0f);
    }
    EXPECT(std::abs(steps - 300) <= 1, "jittered 60 FPS: %d speed steps in 10 s, want 300", steps);
  }
  for (const Case& cs : cases) {
    const RateRun r60 = Rate(60, cs.angle0, cs.side, cs.hold, cs.target);
    std::printf("%s 60 FPS: speed at 1 s %.3f, angle at 1 s %.5f, ends at %.4f s at angle %.5f, path at 1 s (%.2f, "
                "%.2f)\n",
                cs.name, r60.speed_1s, r60.angle_1s, r60.end_at, r60.angle_end, r60.x_1s, r60.y_1s);
    EXPECT(r60.speed_1s == 182.0f, "60 FPS: speed %.3f, want 182 (2 + 30 x 6)", r60.speed_1s);
    for (int fps : {30, 120}) {
      const RateRun r = Rate(fps, cs.angle0, cs.side, cs.hold, cs.target);
      std::printf("%s %3d FPS: speed at 1 s %.3f, angle at 1 s %.5f, ends at %.4f s at angle %.5f, path at 1 s "
                  "(%.2f, %.2f)\n",
                  cs.name, fps, r.speed_1s, r.angle_1s, r.end_at, r.angle_end, r.x_1s, r.y_1s);
      EXPECT(std::fabs(r.speed_1s - r60.speed_1s) < 1e-3f, "%d FPS: speed %.3f, 60 FPS %.3f", fps, r.speed_1s,
             r60.speed_1s);
      // the angle: 0.003 pi per 60 FPS frame, and in the sweep 0.002 pi per 60 FPS frame since it passed 0.7 pi; the
      // hold's end (a seconds timer) and the 0.7 pi pass each land on a call, so at 30 FPS each may come one 60 FPS
      // frame early or late: up to two steps (2 x 0.003 pi) apart
      EXPECT(std::fabs(r.angle_1s - r60.angle_1s) <= 0.019f, "%d FPS: angle at 1 s %.5f, 60 FPS %.5f", fps,
             r.angle_1s, r60.angle_1s);
      // the end: the hold's 0.5 s and the turn's 5 s are seconds timers (float sums of dt), each ending on a call
      EXPECT(std::fabs(r.end_at - r60.end_at) <= 2.0f / 30.0f + 1e-4f, "%d FPS: ends at %.4f, 60 FPS %.4f", fps,
             r.end_at, r60.end_at);
      EXPECT(std::fabs(r.angle_end - r60.angle_end) <= 0.02f, "%d FPS: end angle %.5f, 60 FPS %.5f", fps,
             r.angle_end, r60.angle_end);
      // the path: the same velocities; the speed's steps and the hold's end land on calls (one frame each)
      const float dist = std::hypot(r.x_1s - r60.x_1s, r.y_1s - r60.y_1s);
      EXPECT(dist <= 6.0f, "%d FPS: path at 1 s %.2f px from 60 FPS", fps, dist);
    }
  }
}

// ---- 3. at the setting 60
// a frame time as a 60 Hz game measures it: 1/130 .. 2/59.94, some exactly 1/59.94, 1/30 or 2/59.94
float JitterDt(std::mt19937& r) {
  switch (r() % 8) {
    case 0: return static_cast<float>(1.0 / 59.94);
    case 1: return 1.0f / 30.0f;
    case 2: return static_cast<float>(2.0 / 59.94);
    default: return static_cast<float>(1.0 / 130.0 + (2.0 / 59.94 - 1.0 / 130.0) * (r() % 10001) / 10000.0);
  }
}

// a run whose frame rate setting changes now and then: the call's frame time, with the step set to match
float SwitchingDt(std::mt19937& r, int& fps) {
  if (r() % 8 == 0) fps = r() % 2 ? 60 : (r() % 2 ? 30 : 120);
  hod::framestep::SetOriginalStepNow(fps == 60);
  return 1.0f / static_cast<float>(fps);
}

// The hook against the game's, over sequences of calls on one sickle (it appears, waits, flies, turns, ends; then a new
// one); every second sequence starts where the scaled step left it (a gate and an angle between steps).
void Original60() {
  std::mt19937 r(60601);
  World a, b;
  Setup(a);
  Setup(b);
  a.calm = b.calm = true;
  int calls = 0, sweeps = 0, caps = 0;
  int entered[6] = {};
  for (int seq = 0; seq < 400 && g_fail < 10; ++seq) {
    g_w = &a;
    Randomize(a, r);
    a.rng.seed(r());
    if (seq % 2) {
      hod::framestep::SetOriginalStepNow(false);
      const float dt = seq % 4 == 1 ? 1.0f / 120.0f : 1.0f / 144.0f;
      for (int n = 1 + r() % 200; n > 0; --n) {
        PPCContext c = Ctx(dt);
        sub_824EBD50(c, a.m.base());
      }
    }
    hod::framestep::SetOriginalStepNow(true);
    b.m.CopyFrom(a.m);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    a.junk = b.junk = 0;
    u32 last = 0xFFFFFFFF;
    for (int call = 0; call < 900 && g_fail < 10; ++call) {
      u32 st = a.m.R32(kObj + kState);
      const bool fresh = st >= 5 && last >= 5;  // removed: a new one
      if (fresh) st = 0;
      const u32 flags = r(), side = r() % 2;
      const float hold = static_cast<float>(r() % 1000) * 0.001f;
      for (World* w : {&a, &b}) {
        if (fresh) {
          for (u32 o = kAngle; o < kHandle; o += 4) w->m.W32(kObj + o, 0);
          w->m.W32(kObj + kHandle, 0xFFFFFFFFu);
          w->m.W8(kObj + kSide, static_cast<u8>(side));
          PutF(*w, kObj + kHold, hold);
        }
        w->m.W8(kSprite + 73, flags % 8 != 0);
        w->m.W8(kSprite + 74, flags / 8 % 8 != 0);
        w->log.clear();
      }
      if (st != last && st < 6) ++entered[st];
      last = st;
      const float sweep0 = Fr(a.m, kObj + kSweep), speed0 = Fr(a.m, kObj + kSpeed);
      const float dt = JitterDt(r);
      PPCContext ca = Ctx(dt), cb = Ctx(dt);
      g_w = &a;
      gen_sub_824EBD50(ca, a.m.base());
      g_w = &b;
      sub_824EBD50(cb, b.m.base());
      ++calls;
      if (st == 3 && Fr(a.m, kObj + kSweep) != sweep0) ++sweeps;
      if (Fr(a.m, kObj + kSpeed) == 512.0f && speed0 != 512.0f) ++caps;
      std::string why;
      u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
      if (!d) d = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
      EXPECT(d == 0, "at 60, run %d call %d (state %u): memory differs at %08X (+%X): game %08X port %08X", seq, call,
             st, d, d - kObj, a.m.R32(d & ~3u), b.m.R32(d & ~3u));
      EXPECT(a.log == b.log, "at 60, run %d call %d (state %u): the calls differ (%zu in the game, %zu in the port)",
             seq, call, st, a.log.size(), b.log.size());
      EXPECT(SameRegs(ca, cb, why), "at 60, run %d call %d (state %u): register %s differs", seq, call, st,
             why.c_str());
      for (World* w : {&a, &b})  // the engine moves it
        for (u32 o : {0u, 4u}) PutF(*w, kObj + 44 + o, Fr(w->m, kObj + 44 + o) + Fr(w->m, kObj + 68 + o) * dt);
    }
  }
  std::printf("at 60: %d calls equal; states 0-5 entered %d %d %d %d %d %d; sweep calls %d, speed caps %d\n", calls,
              entered[0], entered[1], entered[2], entered[3], entered[4], entered[5], sweeps, caps);
  for (int n : entered) EXPECT(n > 50, "at 60: a state entered only %d times", n);
  EXPECT(sweeps > 1000 && caps > 50, "at 60: a branch was not reached");
}

// The setting changing 60 <-> 30 / 120 during the flight: it still ends after the hold and 5 s of turning, at about the
// speed and the angle of a steady 60.
void SwitchInTheMiddle() {
  hod::framestep::SetOriginalStepNow(false);
  const RateRun r60 = Rate(60, 1.9f, 1, 0.5f, 0.0f);
  std::mt19937 r(60603);
  World w;
  Setup(w);
  w.fixed = true;
  float lo = 1e9f, hi = 0, off = 0, speed_lo = 1e9f, speed_hi = 0;
  for (int run = 0; run < 500; ++run) {
    g_w = &w;
    Randomize(w, r);
    w.target = 0.0f;
    w.m.W32(kObj + kState, 3);
    for (u32 o : {kTimer, kTurnTime, kGate, kSweep}) PutF(w, kObj + o, 0.0f);
    PutF(w, kObj + kSpeed, 2.0f);
    PutF(w, kObj + kAngle, 1.9f);
    PutF(w, kObj + kHold, 0.5f);
    w.m.W8(kObj + kSide, 1);
    int fps = 60;
    float t = 0, speed = 0;
    while (t < 10.0f && w.m.R32(kObj + kState) == 3) {
      const float dt = SwitchingDt(r, fps);
      PPCContext c = Ctx(dt);
      w.log.clear();
      sub_824EBD50(c, w.m.base());
      t += dt;
      if (t <= 1.0f) speed = Fr(w.m, kObj + kSpeed);
    }
    lo = std::min(lo, t);
    hi = std::max(hi, t);
    speed_lo = std::min(speed_lo, speed);
    speed_hi = std::max(speed_hi, speed);
    off = std::max(off, std::fabs(Fr(w.m, kObj + kAngle) - r60.angle_end));
  }
  std::printf("switching 60 / 30 / 120: ends after %.3f to %.3f s (60: %.3f), speed at 1 s %.0f to %.0f (60: %.0f), end "
              "angle up to %.4f off\n", lo, hi, r60.end_at, speed_lo, speed_hi, r60.speed_1s, off);
  EXPECT(lo > r60.end_at - 0.1f && hi < r60.end_at + 0.1f, "switching: ended after %.3f to %.3f s", lo, hi);
  EXPECT(speed_lo > 130.0f && speed_hi < 235.0f, "switching: speed at 1 s %.1f to %.1f", speed_lo, speed_hi);
  EXPECT(off < 0.06f, "switching: end angle %.4f off", off);
}

}  // namespace

int main() {
  gen_harness::g_resolve = &TestResolve;
  Equivalence();
  RateChecks();
  Original60();
  SwitchInTheMiddle();
  hod::framestep::SetOriginalStepNow(false);
  if (g_fail) {
    std::printf("FAILED: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: fs_deathobj\n");
  return 0;
}
