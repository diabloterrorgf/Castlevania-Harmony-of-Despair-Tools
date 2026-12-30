// openhod: the Dead Warrior's think port (src/hod/ports/fs_deadwarrior.cpp) against the game's generated original
// (gen/fs_deadwarrior.inc), and its rate (framestep.h).
//
// Every function the think calls is a fake that records its call (the arguments the game passes) and answers from the
// world's own random stream, so two worlds set up the same way give the same answers while their calls match.
//
// 1. Equivalence at frames = 1: random objects in every state and sub-state; gen_sub_82323778 on one memory, the
//    port's Run(..., 1.0f) on a copy; the object, the sprites, the globals, the call records and the registers the
//    caller sees (r1, r3, f1, lr, r13-r31, f14-f31) must be identical.
// 2. Rate: the hook (sub_82323778, frames = dt * 60) at 1/30, 1/60 and 1/120 for one second: gravity, the skid and
//    turn, the dust and leap rolls.
// 3. At the setting 60 (SetOriginalStep): the hook against the original over long runs with a jittering dt.
// 4. The setting changed in the middle: every state still ends.
#include "gen_harness.h"

#include <rex/ppc/fpu.h>
#include <rex/ppc/vmx.h>

#include <algorithm>
#include <cmath>
#include <random>
#include <string>

#include "../ports/fs_deadwarrior.h"
#include "../ports/framestep.h"

extern "C" REX_FUNC(sub_822400E0);
extern "C" REX_FUNC(sub_82240348);
extern "C" REX_FUNC(sub_8224F0F8);
extern "C" REX_FUNC(sub_82250AD8);
extern "C" REX_FUNC(sub_8225CEC0);
extern "C" REX_FUNC(sub_82324570);
extern "C" REX_FUNC(sub_823C2720);
extern "C" REX_FUNC(sub_82599310);
extern "C" REX_FUNC(sub_825C08C8);

using rex::f32;
using rex::f64;
// The codegen now calls the collision redirect target in place of the game's probe (harmonyrecomp_hodcollision.toml).
extern "C" REX_FUNC(HodWallProbeR_Enemy);
#include "gen/fs_deadwarrior.inc"

// the hook (fs_deadwarrior.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_82323778);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace dw = hod::fs_deadwarrior;

namespace {

constexpr u32 kObj = 0x40000000, kObjSize = 0x11000;
constexpr u32 kVt = 0x41000000, kObjVt = kVt, kSprVt = kVt + 0x400;
constexpr u32 kSpr = 0x42000000, kSprSize = 0x4000;
constexpr u32 kList264 = kSpr, kList248 = kSpr + 0x100, kSpriteA = kSpr + 0x1000, kSpriteB = kSpr + 0x2000,
              kInner = kSpr + 0x3000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000, kSp = kStack + 0xF000;
constexpr u32 kZeroPair = 0x82931880, kFloorCheck = 0x8291D918;
// fake method addresses
constexpr u32 kM68 = 0x83000000, kM180 = 0x83000010, kS4 = 0x83000020, kS32 = 0x83000030, kS112 = 0x83000040,
              kS116 = 0x83000050;
// the object's fields
constexpr u32 kState = 0xF3A4, kHome = 0xF584, kDir = 0xF58C, kDirY = 0xF590, kSub = 0xF594, kSpeed = 0xF598,
              kTimer = 0xF5A0, kCount = 0xF5A4;

// r0..r31 (the context keeps r3 first)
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
  u32 flip = 0;
  float px = 0, py = 0;
  u32 junk = 0;
};
World* g_w = nullptr;

u32 Draw() { return g_w->rng(); }

void Record(u32 fn, PPCContext& c, int nargs, int nf) {
  Rec r{};
  r.fn = fn;
  for (int i = 0; i < nargs; ++i) r.a[i] = GR(c, 3 + i).u64;
  for (int i = 0; i < nf; ++i) r.f[i] = (&c.f1)[i].u64;
  g_w->log.push_back(r);
}

void Fw(u32 a, float v) {
  u32 u;
  std::memcpy(&u, &v, 4);
  g_w->m.W32(a, u);
}
float Fr(const GuestMem& m, u32 a) {
  const u32 u = m.R32(a);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}

// fake methods
void M68(PPCContext& c, u8*) { Record(kM68, c, 2, 0); }
void M180(PPCContext& c, u8*) { Record(kM180, c, 1, 0); }
void S4(PPCContext& c, u8*) { Record(kS4, c, 2, 0); }
void S32(PPCContext& c, u8*) { Record(kS32, c, 2, 0); }
void S112(PPCContext& c, u8*) { Record(kS112, c, 2, 0); }
void S116(PPCContext& c, u8*) {
  Record(kS116, c, 1, 0);
  if (g_w->fixed) {
    c.r3.u64 = g_w->flip;
    return;
  }
  const u32 d = Draw() % 5;
  c.r3.u64 = d < 2 ? 0 : (d < 4 ? 2 : 1);
}

}  // namespace

PPCFunc* TestResolve(uint32_t guest) {
  switch (guest) {
    case kM68: return &M68;
    case kM180: return &M180;
    case kS4: return &S4;
    case kS32: return &S32;
    case kS112: return &S112;
    case kS116: return &S116;
    default: return nullptr;
  }
}

// ---- the game's functions the think calls (fakes)
extern "C" REX_FUNC(sub_822400E0) {  // its position into the buffer
  Record(0x822400E0, ctx, 4, 0);
  World& w = *g_w;
  float x = w.px, y = w.py;
  if (!w.fixed) {
    const float off[] = {-80.0f, -69.0f, 0.0f, 69.5f, 80.0f, 123.25f};
    x = Fr(w.m, kObj + kHome) + off[Draw() % 6];
    y = static_cast<float>(Draw() % 4000) * 0.37f - 300.0f;
  }
  Fw(ctx.r3.u32, x);
  Fw(ctx.r3.u32 + 4, y);
  // volatile registers it leaves behind (the think passes r5-r7 on to sub_8224F0F8 untouched)
  ctx.r5.u64 = 0x5550000 + (++w.junk);
  ctx.r6.u64 = 0x6660000 + w.junk;
  ctx.r7.u64 = 0x7770000 + w.junk;
}
extern "C" REX_FUNC(sub_82240348) {  // airborne
  Record(0x82240348, ctx, 3, 0);
  ctx.r3.u64 = g_w->fixed ? (g_w->airborne ? 1 : 0) : (Draw() % 2 ? 0x100 | (Draw() % 2) : 0);
}
extern "C" REX_FUNC(sub_8224F0F8) {
  Record(0x8224F0F8, ctx, 6, 3);
  ctx.r3.u64 = g_w->fixed ? 0 : (Draw() % 2) | 0x200;
}
extern "C" REX_FUNC(sub_82250AD8) { Record(0x82250AD8, ctx, 3, 0); }
extern "C" REX_FUNC(sub_8225CEC0) { Record(0x8225CEC0, ctx, 5, 1); }
extern "C" REX_FUNC(sub_82324570) { Record(0x82324570, ctx, 2, 1); }
extern "C" REX_FUNC(sub_823C2720) {
  Record(0x823C2720, ctx, 4, 0);
  ctx.r3.u64 = g_w->fixed ? 0 : static_cast<u64>(static_cast<i64>(static_cast<int>(Draw() % 3) - 1));
}
// The port calls the collision redirect's target (HodWallProbeR_Enemy) where the generated copy (made before
// the redirect) calls sub_823C2720: both reach the same fake.
extern "C" REX_FUNC(HodWallProbeR_Enemy) { sub_823C2720(ctx, base); }
extern "C" REX_FUNC(sub_82599310) { Record(0x82599310, ctx, 3, 0); }
extern "C" REX_FUNC(sub_825C08C8) {  // random in [r3, r4]
  Record(0x825C08C8, ctx, 3, 0);
  const u32 lo = ctx.r3.u32, hi = ctx.r4.u32;
  if (g_w->fixed) {
    ctx.r3.u64 = lo + 1;  // never the leap (0); the dust roll's answer does not matter for the counts
    return;
  }
  ctx.r3.u64 = (Draw() % 2) ? lo : lo + Draw() % (hi - lo + 1);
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
  w.m.Map(0x821BF000, 0x6000);
  w.m.Map(0x821D7000, 0x2000);
  w.m.Map(0x821F8000, 0x1000);
  w.m.Map(kZeroPair & ~0xFFFu, 0x1000);
  w.m.Map(kFloorCheck & ~0xFFFu, 0x1000);
  // the game's constants (default_image.bin)
  const struct {
    u32 a;
    float v;
  } k[] = {{0x82102FDC, 1.0f},   {0x821030C4, 0.0f},  {0x821030C8, -1.0f}, {0x821037D8, 0.1f},
           {0x82103B5C, 240.0f}, {0x82103D38, 0.2f},  {0x821BF80C, 12.0f}, {0x821BFA40, 0.05f},
           {0x821C0324, 48.0f},  {0x821C4464, 100.0f}, {0x821D7AA4, 200.0f}, {0x821D82C0, -300.0f},
           {0x821D8780, -100.0f}, {0x821D8F38, 2.0f}};
  for (const auto& c : k) PutF(w, c.a, c.v);
  const struct {
    u32 a;
    float v;
  } vec[] = {{0x821F8C40, 200.0f}, {0x821F8D80, 240.0f}, {0x821F8B30, 70.0f}, {0x821F8B40, 50.0f},
             {0x821F8A10, 5.0f}};
  for (const auto& c : vec)
    for (int i = 0; i < 4; ++i) PutF(w, c.a + 4 * i, c.v);
  // vtables, sprite lists, sprites
  w.m.W32(kObj + 0, kObjVt);
  w.m.W32(kObjVt + 68, kM68);
  w.m.W32(kObjVt + 180, kM180);
  w.m.W32(kSprVt + 4, kS4);
  w.m.W32(kSprVt + 32, kS32);
  w.m.W32(kSprVt + 112, kS112);
  w.m.W32(kSprVt + 116, kS116);
  w.m.W32(kList264, kSpriteA);
  w.m.W32(kList248, kSpriteB);
  w.m.W32(kSpriteA, kSprVt);
  w.m.W32(kSpriteB, kSprVt);
  w.m.W32(kSpriteA + 4, kInner);
  w.m.W32(kObj + 264, kList264);
  w.m.W32(kObj + 268, kList264 + 4);
  w.m.W32(kObj + 248, kList248);
  w.m.W32(kObj + 252, kList248 + 4);
}

float Pick(std::mt19937& r, std::initializer_list<float> v) { return v.begin()[r() % v.size()]; }

// a random object (both worlds get the same bytes)
void Randomize(World& w, std::mt19937& r) {
  const u32 st[] = {0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 5, 5, 6, 7, 0xFFFFFFFF};
  w.m.W32(kObj + kState, st[r() % 16]);
  w.m.W32(kObj + kSub, r() % 4 == 0 ? r() % 6 : r() % 3);
  PutF(w, kObj + kTimer, Pick(r, {-0.01f, 0.0f, 0.01f, 0.03f, 0.049f, 0.05f, 0.06f, 0.0999f, 0.15f, 0.19f, 0.21f,
                                  1.98f, 2.1f, static_cast<float>(r() % 1000) / 333.0f}));
  PutF(w, kObj + kSpeed, Pick(r, {0.0f, 12.0f, 6.0f, 240.0f, 228.0f, 250.0f, -5.0f, 192.0f, 200.0f, 239.9f,
                                  static_cast<float>(r() % 3000) / 11.0f - 20.0f}));
  PutF(w, kObj + kDir, Pick(r, {1.0f, -1.0f, 0.75f}));
  PutF(w, kObj + kDirY, Pick(r, {0.0f, -0.5f, 0.25f, static_cast<float>(r() % 100) / 37.0f}));
  PutF(w, kObj + 120, Pick(r, {1.0f, -1.0f, 2.5f, -0.0f}));
  PutF(w, kObj + kHome, static_cast<float>(r() % 2000) * 0.5f);
  PutF(w, kObj + kHome + 4, static_cast<float>(r() % 2000) * 0.25f);
  PutF(w, kObj + 96, static_cast<float>(r() % 2000) * 0.5f);
  PutF(w, kObj + 100, static_cast<float>(r() % 2000) * 0.5f);
  PutF(w, kObj + 128, static_cast<float>(static_cast<int>(r() % 600) - 300));
  PutF(w, kObj + 132, static_cast<float>(static_cast<int>(r() % 800) - 400) * 0.75f);
  PutF(w, kObj + 288, 3.5f);
  w.m.W32(kObj + 4, r());
  w.m.W8(kObj + 21, 1);
  for (u32 o = 0xF5B9; o <= 0xF5BB; ++o) w.m.W8(kObj + o, r() % 2);
  w.m.W32(kObj + kCount, r() % 4 == 0 ? r() : r() % 10);
  w.m.W32(kInner + 20, r() % 26);
  w.m.W32(kObj + 268, kList264 + 4 * (r() % 2));
  w.m.W32(kObj + 252, kList248 + 4 * (r() % 2));
  w.m.W32(kFloorCheck, r() % 2);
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
  std::mt19937 r(12345);
  World a, b;
  Setup(a);
  Setup(b);
  const int kCases = 200000;
  int done = 0;
  std::vector<int> per_state(8, 0);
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
    PPCContext ca = Ctx(dt), cb = Ctx(dt);
    g_w = &a;
    gen_sub_82323778(ca, a.m.base());
    g_w = &b;
    dw::Run(cb, b.m.base(), 1.0f);
    ++done;
    ++per_state[st < 7 ? st : 7];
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
        EXPECT(false, "case %d (state %u): call %zu differs: game %08X port %08X", i, st, j, a.log[j].fn,
               b.log[j].fn);
        break;
      }
    EXPECT(SameRegs(ca, cb, why), "case %d (state %u): register %s differs", i, st, why.c_str());
  }
  std::printf("equivalence: %d cases (states 0-6/other: %d %d %d %d %d %d %d %d), %zu of the 9 callees + 6 methods "
              "reached\n",
              done, per_state[0], per_state[1], per_state[2], per_state[3], per_state[4], per_state[5],
              per_state[6], per_state[7], fn_seen.size());
  EXPECT(fn_seen.size() == 15, "only %zu callees reached", fn_seen.size());
}

// ---- 2. the rate
struct RateRun {
  float vy = 0, y = 0, ymin = 0, x = 0, vx = 0, speed_max = 0;
  int dust = 0, leaps = 0, turns = 0, calls = 0;
  u32 state = 0;
  float back_at = -1;  // when it walked again
};

RateRun Rate(int fps, u32 state, u32 sub, bool airborne, float vy0, float timer0 = 0.0f) {
  World w;
  Setup(w);
  g_w = &w;
  w.fixed = true;
  w.airborne = airborne;
  w.flip = 0;
  w.m.W32(kObj + kState, state);
  w.m.W32(kObj + kSub, sub);
  PutF(w, kObj + kTimer, timer0);
  PutF(w, kObj + kDir, 1.0f);
  PutF(w, kObj + kDirY, 0.0f);
  PutF(w, kObj + kHome, 0.0f);
  PutF(w, kObj + 128, 0.0f);
  PutF(w, kObj + 132, vy0);
  w.m.W32(kInner + 20, 5);
  RateRun out;
  const float dt = 1.0f / static_cast<float>(fps);
  float t = 0;
  for (int i = 0; i < fps; ++i) {
    PPCContext c = Ctx(dt);
    w.log.clear();
    sub_82323778(c, w.m.base());
    t += dt;
    for (const Rec& rec : w.log) {
      if (rec.fn == 0x825C08C8 && rec.a[0] == 2) ++out.dust;
      if (rec.fn == 0x825C08C8 && rec.a[0] == 0) ++out.leaps;
      if (rec.fn == 0x8225CEC0 && rec.a[1] == 1) ++out.turns;
    }
    // sub_82241F10 after the think: position += velocity * dt
    out.vx = Fr(w.m, kObj + 128);
    out.vy = Fr(w.m, kObj + 132);
    out.x += out.vx * dt;
    out.y += out.vy * dt;
    out.ymin = std::min(out.ymin, out.y);
    out.speed_max = std::max(out.speed_max, std::fabs(out.vx));
    if (out.back_at < 0 && state == 2 && w.m.R32(kObj + kState) == 1) out.back_at = t;
    ++out.calls;
  }
  out.state = w.m.R32(kObj + kState);
  return out;
}

void RateChecks() {
  // gravity (state 4: the tail only), airborne from vy = -300 (the leap's jump)
  const RateRun g60 = Rate(60, 4, 0, true, -300.0f);
  for (int fps : {30, 120}) {
    const RateRun g = Rate(fps, 4, 0, true, -300.0f);
    std::printf("gravity %3d FPS: vy after 1 s %.4f (60: %.4f), apex %.3f px (60: %.3f), y at 1 s %.3f\n", fps, g.vy,
                g60.vy, g.ymin, g60.ymin, g.y);
    EXPECT(std::fabs(g.vy - g60.vy) < 1e-3f, "%d FPS: vy %.4f, 60 FPS %.4f", fps, g.vy, g60.vy);
    // the arc: the same speeds, integrated by vy * dt (semi-implicit Euler: off by 300 * dt / 2 px per second)
    EXPECT(std::fabs(g.ymin - g60.ymin) <= 2.6f, "%d FPS: apex %.3f, 60 FPS %.3f", fps, g.ymin, g60.ymin);
  }
  // in the air in a state that writes vy anew at every call: the game's 5 is the speed itself, so it sinks 5 px/s at any
  // rate (death, the skid, the run back up, the leap's run up)
  const struct {
    const char* name;
    u32 state, sub;
  } anew[] = {{"death", 5, 1}, {"skid", 2, 1}, {"run back up", 2, 2}, {"leap's run up", 3, 0}};
  for (const auto& a : anew) {
    for (int fps : {30, 60, 120, 240}) {
      World w;
      Setup(w);
      g_w = &w;
      w.fixed = true;
      w.airborne = true;
      w.flip = 0;
      w.m.W32(kObj + kState, a.state);
      w.m.W32(kObj + kSub, a.sub);
      PutF(w, kObj + kTimer, 0.0f);
      PutF(w, kObj + kSpeed, a.sub == 2 ? 48.0f : 192.0f);
      PutF(w, kObj + kDir, 1.0f);
      PutF(w, kObj + kDirY, 0.0f);
      PutF(w, kObj + 128, 0.0f);
      PutF(w, kObj + 132, -40.0f);  // (what it had before counts for nothing)
      w.m.W32(kInner + 20, 5);
      for (int i = 0; i < 2 * fps / 30; ++i) {  // two 30ths of a second: every one of them is still in its state
        PPCContext c = Ctx(1.0f / static_cast<float>(fps));
        sub_82323778(c, w.m.base());
        EXPECT(Fr(w.m, kObj + 132) == 5.0f, "%s in the air, %d FPS, call %d: vy %.4f, 60 FPS 5", a.name, fps, i,
               Fr(w.m, kObj + 132));
      }
    }
  }
  // the skid, the turn and the run back up (state 2 from its start)
  const RateRun s60 = Rate(60, 2, 0, false, 0.0f);
  std::printf("skid     60 FPS: %d dust rolls, %d turn, walking again at %.4f s, x %.3f px, max speed %.1f\n",
              s60.dust, s60.turns, s60.back_at, s60.x, s60.speed_max);
  EXPECT(s60.dust == 21 && s60.turns == 1 && s60.state == 1, "60 FPS: dust %d turns %d state %u", s60.dust,
         s60.turns, s60.state);
  for (int fps : {30, 120}) {
    const RateRun s = Rate(fps, 2, 0, false, 0.0f);
    std::printf("skid    %3d FPS: %d dust rolls, %d turn, walking again at %.4f s, x %.3f px, max speed %.1f\n", fps,
                s.dust, s.turns, s.back_at, s.x, s.speed_max);
    EXPECT(s.dust == s60.dust, "%d FPS: %d dust rolls, 60 FPS %d", fps, s.dust, s60.dust);
    EXPECT(s.turns == 1 && s.state == 1, "%d FPS: turns %d state %u", fps, s.turns, s.state);
    EXPECT(std::fabs(s.back_at - s60.back_at) <= 2.0f / 30.0f + 1e-4f, "%d FPS: walking again at %.4f, 60 FPS %.4f",
           fps, s.back_at, s60.back_at);
    // each of its four one-call hops (skid start, the turn, the last run-up call, back to walking) lasts a frame, so
    // off 60 each may end up to one 60 FPS frame later or earlier: at most 4 x 240 px/s x 1/60 s apart
    EXPECT(std::fabs(s.x - s60.x) <= 16.0f, "%d FPS: x %.3f, 60 FPS %.3f", fps, s.x, s60.x);
    EXPECT(s.speed_max <= 240.0f, "%d FPS: speed %.1f over 240", fps, s.speed_max);
  }
  // the leap roll: once per 60 FPS frame while walking (the walk timer starts at 1/240 s, so no call lands on a frame
  // boundary, where the float sum of the dts decides which call gets the roll)
  const RateRun w60 = Rate(60, 1, 0, false, 0.0f, 1.0f / 240.0f);
  for (int fps : {30, 120}) {
    const RateRun w = Rate(fps, 1, 0, false, 0.0f, 1.0f / 240.0f);
    std::printf("walk    %3d FPS: %d leap rolls (60: %d), x %.3f px (60: %.3f)\n", fps, w.leaps, w60.leaps, w.x,
                w60.x);
    EXPECT(w.leaps == w60.leaps, "%d FPS: %d leap rolls, 60 FPS %d", fps, w.leaps, w60.leaps);
  }
  EXPECT(w60.leaps == 60, "60 FPS: %d leap rolls", w60.leaps);
  // SkidRolls: one a call at 60; off 60 the calls tile the skid frames 0..20 (each call from its own speed up to the
  // speed it stores), so a whole skid rolls 21 times at any rate, 59.94 Hz and odd rates included
  EXPECT(dw::SkidRolls(123.0f, 111.0f, 1.0f) == 1, "SkidRolls at 60");
  EXPECT(dw::SkidRolls(240.0f, 216.0f, 2.0f) == 2 && dw::SkidRolls(216.0f, 192.0f, 2.0f) == 2 &&
             dw::SkidRolls(0.0f, 0.0f, 2.0f) == 1,
         "SkidRolls at 30");
  EXPECT(dw::SkidRolls(240.0f, 234.0f, 0.5f) == 1 && dw::SkidRolls(234.0f, 228.0f, 0.5f) == 0, "SkidRolls at 120");
  for (double hz : {24.0, 30.0, 40.0, 45.0, 50.0, 59.94, 60.06, 72.0, 90.0, 119.88, 120.0, 144.0, 165.0, 240.0, 360.0}) {
    const float frames = static_cast<float>(60.0 / hz);
    float speed = 240.0f;
    int rolls = 0;
    for (int call = 0; call < 10000; ++call) {
      const float next = hod::framestep::Approach(speed, 0.0f, hod::framestep::Step(12.0f, frames));
      rolls += dw::SkidRolls(speed, next, frames);
      if (speed <= 0.0f) break;  // the stopping call turns round
      speed = next;
    }
    EXPECT(rolls == 21, "%.2f Hz: a whole skid rolls %d times, want 21", hz, rolls);
  }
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
    a.m.W32(kObj + kSub, r() % 3);  // only sub-states that go on
    b.m.CopyFrom(a.m);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    a.junk = b.junk = 0;
    for (int i = 0; i < kCallsEach && g_fail == 0; ++i) {
      const double dt = JitterDt(r);
      const u32 frame = r() % 26;  // its animation moves on
      for (World* w : {&a, &b}) w->m.W32(kInner + 20, frame);
      const u32 st = a.m.R32(kObj + kState), sub = a.m.R32(kObj + kSub);
      ++per_state[st < 9 ? st : 9];
      a.log.clear();
      b.log.clear();
      PPCContext ca = Ctx(dt), cb = Ctx(dt);
      g_w = &a;
      gen_sub_82323778(ca, a.m.base());
      g_w = &b;
      sub_82323778(cb, b.m.base());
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
// scaled step; the skid with its turn and the leap must still end, about when they end at 60.
void SwitchChecks() {
  std::mt19937 r(4242);
  World w;
  Setup(w);
  w.fixed = true;
  w.m.W32(kInner + 20, 5);
  float skid_lo = 99, skid_hi = 0, leap_lo = 99, leap_hi = 0, vmax = 0;
  for (int run = 0; run < 2000; ++run) {
    const bool leap = run % 2 != 0;
    w.m.W32(kObj + kState, leap ? 3 : 2);
    w.m.W32(kObj + kSub, leap ? 1 : 0);
    PutF(w, kObj + kTimer, 0.0f);
    PutF(w, kObj + kDir, 1.0f);
    PutF(w, kObj + kDirY, 0.0f);
    w.m.W32(kObj + kCount, 0);
    const float other = r() % 2 ? 1.0f / 30.0f : 1.0f / 120.0f;
    bool original = r() % 2 != 0;
    float t = 0, y = 0;
    while (t < 5.0f && w.m.R32(kObj + kState) != 1) {
      if (r() % 8 == 0) original = !original;
      hod::framestep::SetOriginalStepNow(original);
      const float dt = original ? 1.0f / 60.0f : other;
      w.airborne = leap && y < 0;
      g_w = &w;
      w.log.clear();
      PPCContext c = Ctx(dt);
      sub_82323778(c, w.m.base());
      t += dt;
      y = std::min(0.0f, y + Fr(w.m, kObj + 132) * dt);
      if (!leap) vmax = std::max(vmax, std::fabs(Fr(w.m, kObj + 128)));
    }
    EXPECT(w.m.R32(kObj + kState) == 1, "switching, run %d: the %s never ended", run, leap ? "leap" : "skid");
    (leap ? leap_lo : skid_lo) = std::min(leap ? leap_lo : skid_lo, t);
    (leap ? leap_hi : skid_hi) = std::max(leap ? leap_hi : skid_hi, t);
    if (g_fail > 10) break;
  }
  hod::framestep::SetOriginalStepNow(false);
  std::printf("switching 60 <-> 30/120: skid and turn %.3f..%.3f s, leap %.3f..%.3f s, top skid speed %.1f\n", skid_lo,
              skid_hi, leap_lo, leap_hi, vmax);
  EXPECT(skid_hi - skid_lo < 0.2f && leap_hi - leap_lo < 0.2f && vmax < 288.0f, "switching: too far from 60");
}

}  // namespace

int main() {
  gen_harness::g_resolve = &TestResolve;
  Equivalence();
  RateChecks();
  AtSetting60();
  SwitchChecks();
  if (g_fail) {
    std::printf("FAILED: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: fs_deadwarrior\n");
  return 0;
}
