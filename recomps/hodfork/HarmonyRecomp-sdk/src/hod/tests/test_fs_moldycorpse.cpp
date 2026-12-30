// openhod: the Moldy Corpse's think port (src/hod/ports/fs_moldycorpse.cpp) against the game's generated original
// (gen/fs_moldycorpse.inc), and its rate (framestep.h).
//
// Every function the think calls is a fake that records its call (the arguments the game passes) and answers from the
// world's own random stream, so two worlds set up the same way give the same answers while their calls match. Some
// fakes also leave a new f1 behind, as a real callee may: the think stores f1 after some calls.
//
// 1. Equivalence at frames = 1: random objects in every state and sub-state; gen_sub_8232ED70 on one memory, the
//    port's Run(..., 1.0f) on a copy; the object, the sprites, the globals, the call records and the registers the
//    caller sees (r1, r3, f1, lr, r13-r31, f14-f31) must be identical.
// 2. Rate: the hook (sub_8232ED70, frames = dt * 60) at 1/30, 1/60 and 1/120: gravity, the walk speed and its rolls,
//    the death fade, the rise's hold.
// 3. At the setting 60 (SetOriginalStep): the hook against the original over long runs with a jittering dt.
// 4. The setting changed in the middle: every state still ends.
#include "gen_harness.h"

#include <rex/ppc/fpu.h>
#include <rex/ppc/vmx.h>

#include <algorithm>
#include <cmath>
#include <random>
#include <string>

#include "../ports/framestep.h"
#include "../ports/fs_moldycorpse.h"

extern "C" REX_FUNC(sub_822400E0);
extern "C" REX_FUNC(sub_82240348);
extern "C" REX_FUNC(sub_82242A88);
extern "C" REX_FUNC(sub_82250AD8);
extern "C" REX_FUNC(sub_8225CEC0);
extern "C" REX_FUNC(sub_8232FA00);
extern "C" REX_FUNC(sub_8232FF80);
extern "C" REX_FUNC(sub_82330848);
extern "C" REX_FUNC(sub_82330B90);
extern "C" REX_FUNC(sub_82454930);
extern "C" REX_FUNC(sub_825993B0);
extern "C" REX_FUNC(sub_825C08C8);

using rex::f32;
using rex::f64;
#include "gen/fs_moldycorpse.inc"

// the hook (fs_moldycorpse.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_8232ED70);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace mc = hod::fs_moldycorpse;

namespace {

constexpr u32 kObj = 0x40000000, kObjSize = 0x11000;
constexpr u32 kVt = 0x41000000, kSprVt = kVt + 0x400;
constexpr u32 kSpr = 0x42000000, kSprSize = 0x4000;
constexpr u32 kList264 = kSpr, kList248 = kSpr + 0x100, kSpriteA = kSpr + 0x1000, kPart = kSpr + 0x2000,
              kInner = kSpr + 0x3000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000, kSp = kStack + 0xF000;
constexpr u32 kZeroPair = 0x82931880;
// fake method addresses
constexpr u32 kP120 = 0x83000000, kS32 = 0x83000010, kS116 = 0x83000020, kS140 = 0x83000030;
// the object's fields
constexpr u32 kState = 0xF3A4, kDirCopy = 0xF4D0, kSub = 0xF4D8, kSpeedOut = 0xF4DC, kSpeed = 0xF4E0,
              kTimer = 0xF4E4, kDir = 0xF4E8, kCount = 0xF4EC, kFade = 0xF4F0;

PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
const PPCRegister& GR(const PPCContext& c, int n) { return GR(const_cast<PPCContext&>(c), n); }

struct Rec {
  u32 fn;
  u64 a[8];
  u64 f[3];
  bool operator==(const Rec& o) const {
    return fn == o.fn && std::memcmp(a, o.a, sizeof a) == 0 && std::memcmp(f, o.f, sizeof f) == 0;
  }
};

struct World {
  GuestMem m;
  std::mt19937 rng;
  std::vector<Rec> log;
  // the rate runs: fixed answers instead of the stream
  bool fixed = false;
  bool airborne = false;
  u32 junk = 0;
};
World* g_w = nullptr;

u32 Draw() { return g_w->rng(); }

Rec& Record(u32 fn, PPCContext& c, int nargs, int nf) {
  Rec r{};
  r.fn = fn;
  for (int i = 0; i < nargs; ++i) r.a[i] = GR(c, 3 + i).u64;
  for (int i = 0; i < nf; ++i) r.f[i] = (&c.f1)[i].u64;
  g_w->log.push_back(r);
  return g_w->log.back();
}

float Fr(const GuestMem& m, u32 a) {
  const u32 u = m.R32(a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void PutF(World& w, u32 a, float v) {
  u32 u;
  std::memcpy(&u, &v, 4);
  w.m.W32(a, u);
}
// a callee leaving a new f1 (the think stores f1 after some calls)
void NewF1(PPCContext& c) {
  if (g_w->fixed) return;
  if (Draw() % 3 == 0) c.f1.f64 = static_cast<double>(static_cast<int>(Draw() % 200) - 100) * 0.0625;
}

// fake methods
void P120(PPCContext& c, u8*) { Record(kP120, c, 1, 1); }
void S32(PPCContext& c, u8*) { Record(kS32, c, 2, 0); }
void S140(PPCContext& c, u8*) { Record(kS140, c, 2, 0); }
void S116(PPCContext& c, u8*) {
  Record(kS116, c, 1, 0);
  NewF1(c);
  if (g_w->fixed) {
    c.r3.u64 = 2;
    return;
  }
  const u32 d = Draw() % 5;
  c.r3.u64 = d < 2 ? 0 : (d < 4 ? 2 : 0x100000000ull);  // the last: zero in the low word the game tests
}

}  // namespace

PPCFunc* TestResolve(uint32_t guest) {
  switch (guest) {
    case kP120: return &P120;
    case kS32: return &S32;
    case kS116: return &S116;
    case kS140: return &S140;
    default: return nullptr;
  }
}

// ---- the game's functions the think calls (fakes)
extern "C" REX_FUNC(sub_822400E0) {  // its position into the buffer
  Record(0x822400E0, ctx, 4, 0);
  World& w = *g_w;
  float x = 100.0f, y = 50.0f;
  if (!w.fixed) {
    const float off[] = {-80.0f, -1.0f, 0.0f, 0.5f, 80.0f, 123.25f};
    x = Fr(w.m, kObj + 0xF4C8) + off[Draw() % 6];
    y = static_cast<float>(Draw() % 4000) * 0.37f - 300.0f;
  }
  PutF(w, ctx.r3.u32, x);
  PutF(w, ctx.r3.u32 + 4, y);
  ctx.r5.u64 = 0x5550000 + (++w.junk);
  ctx.r6.u64 = 0x6660000 + w.junk;
  ctx.r7.u64 = 0x7770000 + w.junk;
}
extern "C" REX_FUNC(sub_82240348) {  // airborne
  Record(0x82240348, ctx, 3, 0);
  ctx.r3.u64 = g_w->fixed ? (g_w->airborne ? 1 : 0) : (Draw() % 2 ? 0x100 | (Draw() % 2) : 0);
}
extern "C" REX_FUNC(sub_82242A88) { Record(0x82242A88, ctx, 2, 0); }
extern "C" REX_FUNC(sub_82250AD8) { Record(0x82250AD8, ctx, 3, 0); }
extern "C" REX_FUNC(sub_8225CEC0) {
  Record(0x8225CEC0, ctx, 5, 1);
  NewF1(ctx);
}
extern "C" REX_FUNC(sub_8232FA00) { Record(0x8232FA00, ctx, 2, 1); }
extern "C" REX_FUNC(sub_8232FF80) { Record(0x8232FF80, ctx, 2, 1); }
// the parts' ports (test_fs_moldypart.cpp): recorded as the game's functions, only ever off one frame, with the call's own
float g_part_frames = 0;
int g_part_calls = 0;
namespace hod::fs_moldypart {
void Run(PPCContext& ctx, uint8_t*, float frames) {
  EXPECT(frames != 1.0f && frames == g_part_frames, "a part's port at %.4f frames, the call's %.4f", frames, g_part_frames);
  ++g_part_calls;
  Record(0x8232FA00, ctx, 2, 1);
}
void RunThrow(PPCContext& ctx, uint8_t*, float frames) {
  EXPECT(frames != 1.0f && frames == g_part_frames, "a thrown part's port at %.4f frames, the call's %.4f", frames,
         g_part_frames);
  ++g_part_calls;
  Record(0x8232FF80, ctx, 2, 1);
}
}  // namespace hod::fs_moldypart
extern "C" REX_FUNC(sub_82330848) {  // the player in range
  Record(0x82330848, ctx, 1, 2);
  ctx.r3.u64 = g_w->fixed ? 0 : (Draw() % 2) | 0x400;
}
extern "C" REX_FUNC(sub_82330B90) {  // floor ahead
  Record(0x82330B90, ctx, 2, 0);
  ctx.r3.u64 = g_w->fixed ? 1 : (Draw() % 2) | 0x800;
}
extern "C" REX_FUNC(sub_82454930) {  // (out, in): a 2-vector from (dx, dy)
  Rec& r = Record(0x82454930, ctx, 2, 0);
  World& w = *g_w;
  const u32 dx = w.m.R32(ctx.r4.u32), dy = w.m.R32(ctx.r4.u32 + 4);
  r.a[2] = dx;
  r.a[3] = dy;
  float x;
  std::memcpy(&x, &dx, 4);
  if (!w.fixed) {
    const u32 d = Draw() % 5;
    if (d == 0) x = 0.0f;
    if (d == 1) x = -0.0f;
    if (d == 2) x = x * 0.5f;
  }
  PutF(w, ctx.r3.u32, x);
  w.m.W32(ctx.r3.u32 + 4, dy);
}
extern "C" REX_FUNC(sub_825993B0) { Record(0x825993B0, ctx, 3, 0); }
extern "C" REX_FUNC(sub_825C08C8) {  // random in [r3, r4]
  Record(0x825C08C8, ctx, 3, 0);
  const u32 lo = ctx.r3.u32, hi = ctx.r4.u32;
  if (g_w->fixed) {
    ctx.r3.u64 = lo + 1;  // never 0: no turn and no attack
    return;
  }
  ctx.r3.u64 = (Draw() % 2) ? lo : lo + Draw() % (hi - lo + 1);
}

namespace {

void Setup(World& w) {
  w.m.Map(kObj, kObjSize);
  w.m.Map(kVt, 0x1000);
  w.m.Map(kSpr, kSprSize);
  w.m.Map(kStack, kStackSize);
  w.m.Map(0x82102000, 0x2000);
  w.m.Map(0x821BE000, 0x7000);
  w.m.Map(0x821D7000, 0x7000);
  w.m.Map(0x821F8000, 0x1000);
  w.m.Map(kZeroPair & ~0xFFFu, 0x1000);
  // the game's constants (default_image.bin)
  const struct {
    u32 a;
    float v;
  } k[] = {{0x82102FDC, 1.0f},   {0x821030C8, -1.0f},  {0x821030C4, 0.0f},   {0x82103B00, 10.0f},
           {0x821BE748, 3.0f},   {0x821C4464, 100.0f}, {0x821C0694, -200.0f}, {0x821D7AA4, 200.0f},
           {0x821C497C, 0.8f},   {0x821D8780, -100.0f}, {0x821DDF30, 255.0f},
           {0x821C0328, 8.0f}};
  for (const auto& c : k) PutF(w, c.a, c.v);
  for (int i = 0; i < 4; ++i) {
    PutF(w, 0x821F8A10 + 4 * i, 5.0f);
    PutF(w, 0x821F89D0 + 4 * i, 10.0f);
  }
  // vtables, lists, sprites
  w.m.W32(kSprVt + 32, kS32);
  w.m.W32(kSprVt + 116, kS116);
  w.m.W32(kSprVt + 120, kP120);
  w.m.W32(kSprVt + 140, kS140);
  w.m.W32(kList264, kSpriteA);
  for (u32 i = 0; i < 8; ++i) w.m.W32(kList248 + 4 * i, kPart);
  w.m.W32(kSpriteA, kSprVt);
  w.m.W32(kPart, kSprVt);
  w.m.W32(kSpriteA + 4, kInner);
  w.m.W32(kObj + 264, kList264);
  w.m.W32(kObj + 268, kList264 + 4);
  w.m.W32(kObj + 248, kList248);
  w.m.W32(kObj + 252, kList248 + 24);
}

float Pick(std::mt19937& r, std::initializer_list<float> v) { return v.begin()[r() % v.size()]; }

// a random object (both worlds get the same bytes)
void Randomize(World& w, std::mt19937& r) {
  const u32 st[] = {0, 1, 2, 2, 2, 3, 3, 4, 4, 4, 4, 5, 5, 6, 6, 7, 8, 8, 8, 9, 0xFFFFFFFF};
  w.m.W32(kObj + kState, st[r() % 21]);
  const u32 subs[] = {0, 1, 1, 2, 2, 3, 4, 5, 0xFFFFFFFF};
  w.m.W32(kObj + kSub, subs[r() % 9]);
  PutF(w, kObj + kTimer, Pick(r, {-0.01f, 0.0f, 0.01f, 0.5f, 0.99f, 0.999f, 1.0f, 1.01f, 2.5f,
                                  static_cast<float>(r() % 1000) / 333.0f}));
  PutF(w, kObj + kSpeed, Pick(r, {0.0f, 3.0f, 12.0f, 57.0f, -5.0f, static_cast<float>(r() % 3000) / 11.0f}));
  PutF(w, kObj + kSpeedOut, 77.0f);
  PutF(w, kObj + kDir, Pick(r, {1.0f, -1.0f, 0.0f}));
  PutF(w, kObj + kDirCopy, Pick(r, {1.0f, -1.0f, 0.5f}));
  PutF(w, kObj + kDirCopy + 4, Pick(r, {0.0f, 2.0f}));
  PutF(w, kObj + kFade, Pick(r, {0.0f, 100.0f, 246.0f, 247.0f, 247.5f, 250.0f, 254.9f, 255.0f, 256.0f, 300.0f,
                                 static_cast<float>(r() % 3000) / 10.0f}));
  const u32 counts[] = {0, 1, 2, 3, 7, 0xFFFFFFFF, 0x80000000u};
  w.m.W32(kObj + kCount, counts[r() % 7]);
  PutF(w, kObj + 96, static_cast<float>(r() % 2000) * 0.5f);
  PutF(w, kObj + 100, static_cast<float>(r() % 2000) * 0.5f);
  PutF(w, kObj + 0xF4C8, 1.0f);
  PutF(w, kObj + 128, static_cast<float>(static_cast<int>(r() % 600) - 300));
  PutF(w, kObj + 132, static_cast<float>(static_cast<int>(r() % 800) - 400) * 0.75f);
  w.m.W32(kObj + 4, r());
  w.m.W8(kObj + 285, 0);
  w.m.W8(kObj + 0xF4FC, 0);
  w.m.W8(kSpriteA + 74, r() % 3 == 0 ? 1 : 0);
  w.m.W32(kSpriteA + 76, 0xABCD);
  const u32 frames[] = {0, 5, 10, 11, 18, 19, 34, 35, 50, 51, 64, 65, 100, 101, 120};
  w.m.W32(kInner + 20, r() % 4 == 0 ? r() % 130 : frames[r() % 15]);
  w.m.W32(kObj + 268, kList264 + 4 * (r() % 2));
  const int nparts[] = {0, 3, 5, 6, 8, -1};
  w.m.W32(kObj + 252, kList248 + 4 * nparts[r() % 6]);
  PutF(w, kZeroPair, Pick(r, {0.0f, 1.5f}));
  PutF(w, kZeroPair + 4, Pick(r, {0.0f, -2.5f}));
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
  char buf[128];
  if (a.r1.u64 != b.r1.u64) return why = "r1", false;
  if (a.r3.u64 != b.r3.u64) {
    std::snprintf(buf, sizeof buf, "r3 %llX / %llX", (unsigned long long)a.r3.u64, (unsigned long long)b.r3.u64);
    return why = buf, false;
  }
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
  int done = 0;
  std::vector<int> per_state(10, 0);
  std::vector<u32> fn_seen;
  int turns = 0, attacks = 0, holds = 0, faded = 0;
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
    PPCContext ca = Ctx(dt), cb = Ctx(dt);
    g_w = &a;
    gen_sub_8232ED70(ca, a.m.base());
    g_w = &b;
    mc::Run(cb, b.m.base(), 1.0f);
    ++done;
    ++per_state[st < 9 ? st : 9];
    const u32 st2 = a.m.R32(kObj + kState);
    if (st == 4 && st2 == 5) ++turns;
    if (st == 4 && st2 == 6) ++attacks;
    if (st == 2 && a.m.R32(kObj + kSub) == 3) ++holds;
    if (st == 8 && st2 == 9) ++faded;
    for (const Rec& rec : a.log)
      if (std::find(fn_seen.begin(), fn_seen.end(), rec.fn) == fn_seen.end()) fn_seen.push_back(rec.fn);
    std::string why;
    u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, kZeroPair & ~0xFFFu, 0x1000);
    EXPECT(d == 0, "case %d (state %u sub %u): memory differs at %08X (+%X): game %08X port %08X", i, st,
           a.m.R32(kObj + kSub), d, d - kObj, a.m.R32(d & ~3u), b.m.R32(d & ~3u));
    EXPECT(a.log.size() == b.log.size(), "case %d (state %u): %zu calls in the game, %zu in the port", i, st,
           a.log.size(), b.log.size());
    for (size_t j = 0; j < a.log.size() && j < b.log.size(); ++j)
      if (!(a.log[j] == b.log[j])) {
        const Rec &x = a.log[j], &y = b.log[j];
        EXPECT(false,
               "case %d (state %u sub %u): call %zu differs: game %08X (%llX %llX %llX %llX f %llX %llX) port %08X "
               "(%llX %llX %llX %llX f %llX %llX)",
               i, st, b.m.R32(kObj + kSub), j, x.fn, (unsigned long long)x.a[0], (unsigned long long)x.a[1],
               (unsigned long long)x.a[2], (unsigned long long)x.a[3], (unsigned long long)x.f[0],
               (unsigned long long)x.f[1], y.fn, (unsigned long long)y.a[0], (unsigned long long)y.a[1],
               (unsigned long long)y.a[2], (unsigned long long)y.a[3], (unsigned long long)y.f[0],
               (unsigned long long)y.f[1]);
        break;
      }
    EXPECT(SameRegs(ca, cb, why), "case %d (state %u): register %s differs", i, st, why.c_str());
  }
  std::printf("equivalence: %d cases (states 0-8/other: %d %d %d %d %d %d %d %d %d %d), %zu of the 12 callees + 4 "
              "methods reached; walk turns %d, attacks %d, rise holds ended %d, fades ended %d\n",
              done, per_state[0], per_state[1], per_state[2], per_state[3], per_state[4], per_state[5],
              per_state[6], per_state[7], per_state[8], per_state[9], fn_seen.size(), turns, attacks, holds, faded);
  EXPECT(fn_seen.size() == 16, "only %zu callees reached", fn_seen.size());
  EXPECT(turns > 0 && attacks > 0 && holds > 0 && faded > 0, "a branch not reached");
}

// ---- 2. the rate
struct RateRun {
  float vy = 0, speed = 0, vx = 0, fade = 0;
  int rolls = 0, calls = 0;
  float state_at = -1;  // when the state (or sub-state) first changed
  u32 state = 0;
};

RateRun Rate(int fps, float seconds, u32 state, u32 sub, bool airborne, float vy0, u32 frame, float timer0 = 0.0f) {
  World w;
  Setup(w);
  g_w = &w;
  w.fixed = true;
  w.airborne = airborne;
  w.m.W32(kObj + kState, state);
  w.m.W32(kObj + kSub, sub);
  PutF(w, kObj + kTimer, timer0);
  PutF(w, kObj + kSpeed, 0.0f);
  PutF(w, kObj + kFade, 0.0f);
  w.m.W32(kObj + kCount, 0);
  PutF(w, kObj + 128, 0.0f);
  PutF(w, kObj + 132, vy0);
  w.m.W32(kInner + 20, frame);
  w.m.W8(kSpriteA + 74, 0);
  RateRun out;
  const float dt = 1.0f / static_cast<float>(fps);
  const int n = static_cast<int>(std::lround(seconds * fps));
  float t = 0;
  for (int i = 0; i < n; ++i) {
    PPCContext c = Ctx(dt);
    w.log.clear();
    g_part_frames = hod::framestep::Frames(dt);
    sub_8232ED70(c, w.m.base());
    t += dt;
    for (const Rec& rec : w.log)
      if (rec.fn == 0x825C08C8 && rec.a[0] == 0 && rec.a[1] == 100) ++out.rolls;
    if (out.state_at < 0 && (w.m.R32(kObj + kState) != state || w.m.R32(kObj + kSub) != sub)) out.state_at = t;
    ++out.calls;
  }
  out.vx = Fr(w.m, kObj + 128);
  out.vy = Fr(w.m, kObj + 132);
  out.speed = Fr(w.m, kObj + kSpeed);
  out.fade = Fr(w.m, kObj + kFade);
  out.state = w.m.R32(kObj + kState);
  return out;
}

void RateChecks() {
  // gravity (state 7: the tail only), airborne from vy = -280 (at 60: +5 a frame, 20 after 1 s)
  const RateRun g60 = Rate(60, 1.0f, 7, 0, true, -280.0f, 5);
  EXPECT(std::fabs(g60.vy - 20.0f) < 1e-3f, "60 FPS: vy %.4f", g60.vy);
  for (int fps : {30, 120}) {
    const RateRun g = Rate(fps, 1.0f, 7, 0, true, -280.0f, 5);
    std::printf("gravity %3d FPS: vy after 1 s %.4f (60: %.4f)\n", fps, g.vy, g60.vy);
    EXPECT(std::fabs(g.vy - g60.vy) < 1e-3f, "%d FPS: vy %.4f, 60 FPS %.4f", fps, g.vy, g60.vy);
  }
  // the walk (state 4 sub 1, animation frame 5: no speed reset): speed += 3 a frame, two rolls a frame (the walk
  // timer starts at 1/240 s, so no call lands on a frame boundary)
  const RateRun w60 = Rate(60, 1.0f, 4, 1, false, 0.0f, 5, 1.0f / 240.0f);
  EXPECT(w60.rolls == 120 && std::fabs(w60.speed - 180.0f) < 1e-3f, "60 FPS: %d rolls, speed %.3f", w60.rolls,
         w60.speed);
  for (int fps : {30, 120}) {
    const RateRun w = Rate(fps, 1.0f, 4, 1, false, 0.0f, 5, 1.0f / 240.0f);
    std::printf("walk    %3d FPS: speed after 1 s %.4f (60: %.4f), vx %.4f (60: %.4f), %d rolls (60: %d)\n", fps,
                w.speed, w60.speed, w.vx, w60.vx, w.rolls, w60.rolls);
    EXPECT(std::fabs(w.speed - w60.speed) < 1e-3f, "%d FPS: speed %.4f, 60 FPS %.4f", fps, w.speed, w60.speed);
    EXPECT(std::fabs(w.vx - w60.vx) < 1e-3f, "%d FPS: vx %.4f, 60 FPS %.4f", fps, w.vx, w60.vx);
    EXPECT(w.rolls == w60.rolls, "%d FPS: %d rolls, 60 FPS %d", fps, w.rolls, w60.rolls);
  }
  // the death fade (state 8 sub 1, animation frame 105): fade += 8 a frame; after 0.5 s 240, gone at 32 frames
  const RateRun f60 = Rate(60, 0.5f, 8, 1, false, 0.0f, 105);
  const RateRun d60 = Rate(60, 1.0f, 8, 1, false, 0.0f, 105);
  EXPECT(std::fabs(f60.fade - 240.0f) < 1e-3f && d60.state == 9, "60 FPS: fade %.3f, state %u", f60.fade, d60.state);
  for (int fps : {30, 120}) {
    const RateRun f = Rate(fps, 0.5f, 8, 1, false, 0.0f, 105);
    const RateRun d = Rate(fps, 1.0f, 8, 1, false, 0.0f, 105);
    std::printf("fade    %3d FPS: fade after 0.5 s %.4f (60: %.4f), faded out at %.4f s (60: %.4f)\n", fps, f.fade,
                f60.fade, d.state_at, d60.state_at);
    EXPECT(std::fabs(f.fade - f60.fade) < 1e-3f, "%d FPS: fade %.4f, 60 FPS %.4f", fps, f.fade, f60.fade);
    EXPECT(d.state == 9 && std::fabs(d.state_at - d60.state_at) <= 1.0f / 60.0f + 1e-4f,
           "%d FPS: faded out at %.4f, 60 FPS %.4f", fps, d.state_at, d60.state_at);
  }
  // the rise's hold (state 2 sub 2): three frames at 60, an integer counter (HoldStep)
  const RateRun h60 = Rate(60, 0.25f, 2, 2, false, 0.0f, 5);
  for (int fps : {30, 120}) {
    const RateRun h = Rate(fps, 0.25f, 2, 2, false, 0.0f, 5);
    std::printf("hold    %3d FPS: ended at %.4f s (60: %.4f)\n", fps, h.state_at, h60.state_at);
    EXPECT(h.state_at > 0 && std::fabs(h.state_at - h60.state_at) <= 2.0f / 60.0f + 1e-4f,
           "%d FPS: hold ended at %.4f, 60 FPS %.4f", fps, h.state_at, h60.state_at);
  }
  EXPECT(std::fabs(h60.state_at - 3.0f / 60.0f) < 1e-4f, "60 FPS: hold ended at %.4f", h60.state_at);
  EXPECT(mc::HoldStep(1.0f) == 1 && mc::HoldStep(0.5f) == 1 && mc::HoldStep(2.0f) == 2 && mc::HoldStep(2.002f) == 2,
         "HoldStep");
}

// A jittering frame time: 1/59.94 s, 1/30 s or anything from 1/130 to 2/59.94 s.
float JitterDt(std::mt19937& r) {
  const u32 k = r() % 4;
  if (k == 0) return 1.0f / 59.94f;
  if (k == 1) return 1.0f / 30.0f;
  return 1.0f / 130.0f + static_cast<float>(r() % 10001) * ((2.0f / 59.94f - 1.0f / 130.0f) / 10000.0f);
}

// ---- 3. at the setting 60: the hook (not Run) against the game's copy, long runs of calls on one object
void AtSetting60() {
  hod::framestep::SetOriginalStepNow(true);
  std::mt19937 r(606060);
  World a, b;
  Setup(a);
  Setup(b);
  const int kStarts = 150, kCallsEach = 400;
  int calls = 0, moved = 0;
  std::vector<int> per_state(10, 0);
  for (int s = 0; s < kStarts && g_fail == 0; ++s) {
    g_w = &a;
    Randomize(a, r);
    a.m.W32(kObj + kSub, r() % 4);  // only sub-states that go on
    b.m.CopyFrom(a.m);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    a.junk = b.junk = 0;
    for (int i = 0; i < kCallsEach && g_fail == 0; ++i) {
      const double dt = JitterDt(r);
      const u32 frame = r() % 130, busy = r() % 3 == 0;  // its animation moves on
      for (World* w : {&a, &b}) {
        w->m.W32(kInner + 20, frame);
        w->m.W8(kSpriteA + 74, static_cast<u8>(busy));
      }
      const u32 st = a.m.R32(kObj + kState), sub = a.m.R32(kObj + kSub);
      ++per_state[st < 9 ? st : 9];
      a.log.clear();
      b.log.clear();
      PPCContext ca = Ctx(dt), cb = Ctx(dt);
      g_w = &a;
      gen_sub_8232ED70(ca, a.m.base());
      g_w = &b;
      sub_8232ED70(cb, b.m.base());
      ++calls;
      moved += a.m.R32(kObj + kState) != st || a.m.R32(kObj + kSub) != sub;
      u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
      if (!d) d = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
      if (!d) d = GuestMem::FirstDiff(a.m, b.m, kZeroPair & ~0xFFFu, 0x1000);
      std::string why;
      EXPECT(d == 0, "setting 60, start %d call %d (state %u sub %u, dt %.6f): memory differs at +%X: game %08X port %08X",
             s, i, st, sub, dt, d - kObj, a.m.R32(d & ~3u), b.m.R32(d & ~3u));
      EXPECT(a.log == b.log, "setting 60, start %d call %d (state %u sub %u, dt %.6f): the calls differ", s, i, st, sub, dt);
      EXPECT(SameRegs(ca, cb, why), "setting 60, start %d call %d (state %u): register %s differs", s, i, st, why.c_str());
    }
  }
  hod::framestep::SetOriginalStepNow(false);
  std::printf("setting 60: %d calls in runs of %d, jittering dt, the hook and the game identical; calls per state "
              "0-8/other: %d %d %d %d %d %d %d %d %d %d, %d state or sub-state changes\n",
              calls, kCallsEach, per_state[0], per_state[1], per_state[2], per_state[3], per_state[4], per_state[5],
              per_state[6], per_state[7], per_state[8], per_state[9], moved);
}

// ---- 4. the player changes the setting in the middle of a stage: the mode flips at random calls between 60 and the
// scaled step; the rise's hold and the death fade must still end, about when they end at 60.
void SwitchChecks() {
  std::mt19937 r(4242);
  World w;
  Setup(w);
  w.fixed = true;
  w.m.W8(kSpriteA + 74, 0);
  w.m.W32(kInner + 20, 105);
  float lo[2] = {99, 99}, hi[2] = {0, 0};
  for (int run = 0; run < 2000; ++run) {
    const int fade = run % 2;
    const u32 state = fade ? 8 : 2, sub = fade ? 1 : 2;
    w.m.W32(kObj + kState, state);
    w.m.W32(kObj + kSub, sub);
    w.m.W32(kObj + kCount, 0);
    PutF(w, kObj + kFade, 0.0f);
    const float other = r() % 2 ? 1.0f / 30.0f : 1.0f / 120.0f;
    bool original = r() % 2 != 0;
    float t = 0;
    while (t < 5.0f && w.m.R32(kObj + kState) == state && w.m.R32(kObj + kSub) == sub) {
      if (r() % 3 == 0) original = !original;
      hod::framestep::SetOriginalStepNow(original);
      const float dt = original ? 1.0f / 60.0f : other;
      g_w = &w;
      w.log.clear();
      PPCContext c = Ctx(dt);
      g_part_frames = hod::framestep::Frames(dt);
      sub_8232ED70(c, w.m.base());
      t += dt;
    }
    EXPECT(t < 5.0f, "switching, run %d: the %s never ended", run, fade ? "fade" : "hold");
    lo[fade] = std::min(lo[fade], t);
    hi[fade] = std::max(hi[fade], t);
    if (g_fail > 10) break;
  }
  hod::framestep::SetOriginalStepNow(false);
  std::printf("switching 60 <-> 30/120: hold %.3f..%.3f s, fade %.3f..%.3f s\n", lo[0], hi[0], lo[1], hi[1]);
  EXPECT(hi[0] <= 0.1f && lo[1] > 0.5f && hi[1] < 0.6f, "switching: too far from 60");
}

}  // namespace

int main() {
  gen_harness::g_resolve = &TestResolve;
  Equivalence();
  RateChecks();
  AtSetting60();
  SwitchChecks();
  std::printf("the parts' ports: %d calls off one frame\n", g_part_calls);
  EXPECT(g_part_calls > 100, "the parts' ports ran %d times", g_part_calls);
  if (g_fail) {
    std::printf("FAILED: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: fs_moldycorpse\n");
  return 0;
}
