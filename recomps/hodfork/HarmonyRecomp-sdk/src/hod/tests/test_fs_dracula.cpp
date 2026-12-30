// openhod: Dracula's orb and flame ports (src/hod/ports/fs_dracula.cpp) against the game's generated originals
// (gen/fs_dracula.inc), and their rate (framestep.h).
//
// Every function the updates call is a fake that records its call (the arguments the game passes, and the buffers
// they point at) and answers from the world's own random stream, so two worlds set up the same way give the same
// answers while their calls match.
//
// 1. Equivalence at frames = 1: random orbs and flames in every state; gen_sub_X on one memory, the port's Run(...,
//    1.0f) on a copy; the object, the sprites, the allocated objects, the call records and the registers the caller
//    sees (r1, r3, f1, lr, r13-r31, f14-f31) must be identical.
// 2. Rate: the hooks (frames = dt * 60) at 1/30, 1/60 and 1/120, and with jittered dt and at 59.94 Hz: the orb's
//    acceleration and speed, the flame's scale, speed, fade and trail puffs (the puff count exact).
// 3. At the setting 60 (framestep::SetOriginalStep): the hooks over long sequences with a jittering dt do what the
//    game's do, call by call; and the setting changing in the middle.
#include "gen_harness.h"

#include <rex/ppc/fpu.h>
#include <rex/ppc/vmx.h>

#include <algorithm>
#include <cmath>
#include <functional>
#include <random>
#include <string>

#include "../ports/fs_dracula.h"
#include "../ports/framestep.h"

extern "C" REX_FUNC(sub_82228780);
extern "C" REX_FUNC(sub_822328E8);
extern "C" REX_FUNC(sub_822329C8);
extern "C" REX_FUNC(sub_82233840);
extern "C" REX_FUNC(sub_822338E0);
extern "C" REX_FUNC(sub_8225CEC0);
extern "C" REX_FUNC(sub_822D2870);
extern "C" REX_FUNC(sub_823C3150);
extern "C" REX_FUNC(sub_824C4258);
extern "C" REX_FUNC(sub_824C4368);
extern "C" REX_FUNC(sub_824C4900);
extern "C" REX_FUNC(sub_824D3CB8);
extern "C" REX_FUNC(sub_82591790);
extern "C" REX_FUNC(sub_825C0958);
extern "C" REX_FUNC(sub_825FC4B0);

using rex::f32;
using rex::f64;
#include "gen/fs_dracula.inc"

// the hooks (fs_dracula.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_824BEE18);
extern "C" REX_FUNC(sub_824C3610);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace dr = hod::fs_dracula;

namespace {

constexpr u32 kObj = 0x40000000, kObjSize = 0x1000;
constexpr u32 kVt = 0x41000000, kSprVt = kVt, kPartVt = kVt + 0x400, kEffVt = kVt + 0x800;
constexpr u32 kSpr = 0x42000000, kSprSize = 0x4000;
constexpr u32 kList = kSpr, kSpriteA = kSpr + 0x1000, kSpriteB = kSpr + 0x2000, kXObj = kSpr + 0x3000;
constexpr u32 kPool = 0x50000000, kPoolSize = 0x10000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000, kSp = kStack + 0xF000;
constexpr u32 kGlowVt = 0x821EB500;
constexpr u32 kHeapPtr = 0x828F57A8, kMap = 0x8291D918, kZeroPair = 0x82931880;
// fake method addresses
constexpr u32 kM = 0x83000000;
enum : u32 {
  kS32 = kM + 0x00, kS80 = kM + 0x10, kS124 = kM + 0x20, kS140 = kM + 0x30, kS152 = kM + 0x40,
  kP0 = kM + 0x50, kP24 = kM + 0x60, kP32 = kM + 0x70, kP56 = kM + 0x80,
  kG0 = kM + 0x90, kG40 = kM + 0xA0, kG56 = kM + 0xB0, kE0 = kM + 0xC0,
};

PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
const PPCRegister& GR(const PPCContext& c, int n) { return GR(const_cast<PPCContext&>(c), n); }

struct Rec {
  u32 fn;
  u64 a[8];
  u64 f[3];
  u32 d[6];
  bool operator==(const Rec& o) const {
    return fn == o.fn && std::memcmp(a, o.a, sizeof a) == 0 && std::memcmp(f, o.f, sizeof f) == 0 &&
           std::memcmp(d, o.d, sizeof d) == 0;
  }
};

struct World {
  GuestMem m;
  std::mt19937 rng;
  std::vector<Rec> log;
  u32 pool = 0;
  bool fixed = false;  // the rate runs: fixed answers
};
World* g_w = nullptr;

u32 Draw() { return g_w->rng(); }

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

// Records r3.. (the registers named by `regs`, a list of register numbers), f1..f(nf), and `nd` words at `dp`.
Rec& Record(u32 fn, PPCContext& c, std::initializer_list<int> regs, int nf, u32 dp = 0, int nd = 0) {
  Rec r{};
  r.fn = fn;
  int i = 0;
  for (int n : regs) r.a[i++] = GR(c, n).u64;
  for (int k = 0; k < nf; ++k) r.f[k] = (&c.f1)[k].u64;
  for (int k = 0; k < nd; ++k) r.d[k] = g_w->m.R32(dp + 4 * k);
  g_w->log.push_back(r);
  return g_w->log.back();
}

// fake methods
void S32(PPCContext& c, u8*) { Record(kS32, c, {3, 4}, 0); }
void S80(PPCContext& c, u8*) { Record(kS80, c, {3}, 1); }
void S124(PPCContext& c, u8*) {
  Record(kS124, c, {3}, 0);
  c.f1.f64 = g_w->fixed ? 3.0 : static_cast<double>(static_cast<float>(Draw() % 1000) * 0.01f);
}
void S140(PPCContext& c, u8*) { Record(kS140, c, {3, 4}, 0); }
void S152(PPCContext& c, u8*) {
  Record(kS152, c, {3}, 0);
  c.r3.u64 = kXObj;
}
void P0(PPCContext& c, u8*) { Record(kP0, c, {3, 4}, 0); }
void P24(PPCContext& c, u8*) { Record(kP24, c, {3, 4}, 0, c.r4.u32, 2); }
void P32(PPCContext& c, u8*) { Record(kP32, c, {3, 4}, 0, c.r4.u32, 2); }
void P56(PPCContext& c, u8*) { Record(kP56, c, {3, 4}, 0); }
void G0(PPCContext& c, u8*) { Record(kG0, c, {3, 4}, 0); }
void G40(PPCContext& c, u8*) { Record(kG40, c, {3}, 1); }
void G56(PPCContext& c, u8*) { Record(kG56, c, {3, 4}, 0); }
void E0(PPCContext& c, u8*) { Record(kE0, c, {3, 4}, 0); }

}  // namespace

PPCFunc* TestResolve(uint32_t guest) {
  switch (guest) {
    case kS32: return &S32;
    case kS80: return &S80;
    case kS124: return &S124;
    case kS140: return &S140;
    case kS152: return &S152;
    case kP0: return &P0;
    case kP24: return &P24;
    case kP32: return &P32;
    case kP56: return &P56;
    case kG0: return &G0;
    case kG40: return &G40;
    case kG56: return &G56;
    case kE0: return &E0;
    default: return nullptr;
  }
}

// ---- the game's functions the updates call (fakes)
extern "C" REX_FUNC(sub_82228780) {
  Record(0x82228780, ctx, {3, 4}, 1, ctx.r4.u32, 5);
  if (!g_w->fixed && Draw() % 4 == 0) {
    ctx.r3.u64 = 0;
    return;
  }
  g_w->m.W32(ctx.r3.u32, kEffVt);
}
extern "C" REX_FUNC(sub_822328E8) {
  Record(0x822328E8, ctx, {3, 4}, 0);
  const u32 h = g_w->fixed ? 7 : (Draw() % 3 == 0 ? 0xFFFFFFFFu : Draw() % 1000);
  g_w->m.W32(ctx.r3.u32, h);
}
extern "C" REX_FUNC(sub_822329C8) { Record(0x822329C8, ctx, {3}, 0, ctx.r3.u32, 1); }
extern "C" REX_FUNC(sub_82233840) {
  Record(0x82233840, ctx, {3, 4}, 1);
  if (!g_w->fixed && Draw() % 4 == 0) {
    ctx.r3.u64 = 0;
    return;
  }
  g_w->m.W32(ctx.r3.u32, kPartVt);
}
extern "C" REX_FUNC(sub_822338E0) { Record(0x822338E0, ctx, {3, 4, 6}, 1); }
extern "C" REX_FUNC(sub_8225CEC0) { Record(0x8225CEC0, ctx, {3, 4, 5, 6, 7}, 1); }
extern "C" REX_FUNC(sub_822D2870) {
  Record(0x822D2870, ctx, {}, 1);
  ctx.f1.f64 = static_cast<double>(static_cast<float>(std::sin(ctx.f1.f64)));
}
extern "C" REX_FUNC(sub_823C3150) {
  Record(0x823C3150, ctx, {3, 4, 5}, 0);
  ctx.r3.u64 = g_w->fixed ? 0 : Draw();
}
extern "C" REX_FUNC(sub_824C4258) { Record(0x824C4258, ctx, {3, 4}, 0, ctx.r4.u32, 2); }
extern "C" REX_FUNC(sub_824C4368) { Record(0x824C4368, ctx, {3, 4}, 0, ctx.r4.u32, 2); }
extern "C" REX_FUNC(sub_824C4900) {
  Record(0x824C4900, ctx, {3, 4}, 0, ctx.r3.u32, 2);
  const float d = Fr(g_w->m, ctx.r4.u32);
  World& w = *g_w;
  PutF(w, ctx.r3.u32, Fr(w.m, ctx.r3.u32) / d);
  PutF(w, ctx.r3.u32 + 4, Fr(w.m, ctx.r3.u32 + 4) / d);
}
extern "C" REX_FUNC(sub_824D3CB8) {  // out = a + b; leaves r5, changes f11
  World& w = *g_w;
  Rec& r = Record(0x824D3CB8, ctx, {3, 4, 5}, 0, ctx.r4.u32, 2);
  r.d[2] = w.m.R32(ctx.r5.u32);
  r.d[3] = w.m.R32(ctx.r5.u32 + 4);
  const float x = Fr(w.m, ctx.r4.u32) + Fr(w.m, ctx.r5.u32);
  const float y = Fr(w.m, ctx.r4.u32 + 4) + Fr(w.m, ctx.r5.u32 + 4);
  PutF(w, ctx.r3.u32, x);
  PutF(w, ctx.r3.u32 + 4, y);
  ctx.f11.f64 = w.fixed ? 64.0 : static_cast<double>(static_cast<float>(Draw() % 100) + 0.5f);
}
extern "C" REX_FUNC(sub_82591790) { Record(0x82591790, ctx, {3}, 0); }
extern "C" REX_FUNC(sub_825C0958) {  // a random float in [f1, f2]
  Record(0x825C0958, ctx, {5}, 2);
  const double u = g_w->fixed ? 0.5 : static_cast<double>(Draw() % 1001) / 1000.0;
  ctx.f1.f64 = static_cast<double>(static_cast<float>(ctx.f1.f64 + (ctx.f2.f64 - ctx.f1.f64) * u));
}
extern "C" REX_FUNC(sub_825FC4B0) {
  Record(0x825FC4B0, ctx, {3, 4, 5}, 0);
  World& w = *g_w;
  if ((!w.fixed && Draw() % 5 == 0) || w.pool + ctx.r4.u32 + 16 > kPoolSize || (w.fixed && ctx.r4.u32 == 140)) {
    ctx.r3.u64 = 0;  // (the rate runs make no sparks: their pool would run out)
    return;
  }
  ctx.r3.u64 = kPool + w.pool;
  w.pool += (ctx.r4.u32 + 15) & ~15u;
}

namespace {

void Setup(World& w) {
  w.m.Map(kObj, kObjSize);
  w.m.Map(kVt, 0x1000);
  w.m.Map(kSpr, kSprSize);
  w.m.Map(kPool, kPoolSize);
  w.m.Map(kStack, kStackSize);
  for (u32 p : {0x820F8000u, 0x82102000u, 0x82103000u, 0x821BD000u, 0x821BE000u, 0x821BF000u, 0x821C0000u,
                0x821C4000u, 0x821C6000u, 0x821CB000u, 0x821D6000u, 0x821D8000u, 0x821DD000u, 0x821DE000u,
                0x821DF000u, 0x821EB000u, 0x821F8000u, 0x828F5000u, 0x8291D000u, 0x8292A000u, 0x82931000u})
    w.m.Map(p, 0x1000);
  // the game's constants (default_image.bin)
  const struct {
    u32 a;
    float v;
  } k[] = {{0x821D8700, 5.0f},      {0x821030C4, 0.0f},        {0x821030C8, -1.0f},     {0x820F8CDC, 20.0f},
           {0x82103B00, 10.0f},     {0x821BE748, 3.0f},        {0x821BE488, 160.0f},    {0x82102FDC, 1.0f},
           {0x821C0328, 8.0f},      {0x821BDD38, 16.0f},       {0x821D8780, -100.0f},   {0x82103BC8, 0.7f},
           {0x821037D8, 0.1f},      {0x821DF74C, -3.14159274f}, {0x821DF71C, 1.57079637f}, {0x82103530, 3.14159274f},
           {0x821D8F34, 40.0f},     {0x821DE404, 0.001f},      {0x821C67C8, 1.5f},      {0x821BFA40, 0.05f},
           {0x8292A6E4, 25000.0f},  {0x82103B5C, 240.0f},      {0x82103838, 0.5f},      {0x821DF724, 65535.0f},
           {0x821C4464, 100.0f},    {0x821DDF30, 255.0f},      {0x821CB36C, -16.0f},    {0x821D6C94, 64.0f},
           {0x821D89E8, -0.5f}};
  for (const auto& c : k) PutF(w, c.a, c.v);
  for (int i = 0; i < 4; ++i) {
    PutF(w, 0x821F8AD0 + 4 * i, 0.0f);
    PutF(w, 0x821F8AF0 + 4 * i, 64.0f);
  }
  w.m.W32(kHeapPtr, 0x12345678);
  for (u32 o = 0; o < 0x100; o += 4) w.m.W32(kSprVt + o, 0xDEAD0000 + o);
  w.m.W32(kSprVt + 32, kS32);
  w.m.W32(kSprVt + 80, kS80);
  w.m.W32(kSprVt + 124, kS124);
  w.m.W32(kSprVt + 140, kS140);
  w.m.W32(kSprVt + 152, kS152);
  w.m.W32(kPartVt + 0, kP0);
  w.m.W32(kPartVt + 24, kP24);
  w.m.W32(kPartVt + 32, kP32);
  w.m.W32(kPartVt + 56, kP56);
  w.m.W32(kEffVt + 0, kE0);
  w.m.W32(kGlowVt + 0, kG0);
  w.m.W32(kGlowVt + 40, kG40);
  w.m.W32(kGlowVt + 56, kG56);
  w.m.W32(kList, kSpriteA);
  w.m.W32(kList + 4, kSpriteB);
  w.m.W32(kSpriteA, kSprVt);
  w.m.W32(kSpriteB, kSprVt);
  w.m.W32(kObj + 216, kList);
}

float Pick(std::mt19937& r, std::initializer_list<float> v) { return v.begin()[r() % v.size()]; }
float Rnd(std::mt19937& r, float lo, float hi) { return lo + (hi - lo) * static_cast<float>(r() % 10001) / 10000.0f; }

void Common(World& w, std::mt19937& r) {
  for (u32 o = 0; o < kObjSize; o += 4) w.m.W32(kObj + o, 0);
  w.m.W32(kObj + 216, kList);
  w.m.W32(kObj + 4, r());
  w.m.W32(kObj + 6, r());  // (+6 is the low half of +4's word and a u16 of its own)
  PutF(w, kObj + 44, Rnd(r, -500, 3000));
  PutF(w, kObj + 48, Rnd(r, -500, 2000));
  w.m.W32(kMap, r() % 3 ? 0x60000000 + (r() % 64) : 0);
  PutF(w, kZeroPair, Pick(r, {0.0f, 1.5f}));
  PutF(w, kZeroPair + 4, Pick(r, {0.0f, -2.5f}));
  w.m.W8(kSpriteB + 73, r() % 3 == 0);
  w.pool = 0;
}

void RandomizeOrb(World& w, std::mt19937& r) {
  Common(w, r);
  const u32 st[] = {0, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 5, 9};
  w.m.W32(kObj + 364, st[r() % 13]);
  PutF(w, kObj + 356, Rnd(r, -500, 3000));
  PutF(w, kObj + 360, Rnd(r, -500, 2000));
  w.m.W32(kObj + 368, Pick(r, {0, 1, 2}) == 0 ? 0 : r() % 4);
  PutF(w, kObj + 372, Pick(r, {0.0f, 1.0f, 2.99f, 3.0f, 2.995f, Rnd(r, 0, 4)}));
  PutF(w, kObj + 376, Pick(r, {1.0f, -1.0f}));
  PutF(w, kObj + 380, Pick(r, {10.0f, 300.0f, 910.0f, -5.0f, 2.5f, Rnd(r, -100, 1000)}));
  PutF(w, kObj + 384, Pick(r, {0.0f, 40.0f, 159.9f, 160.0f, 3.0f, 0.01f, Rnd(r, 0, 170)}));
  PutF(w, kObj + 392, Pick(r, {1.0f, 0.01f, -0.01f, 0.0f, 0.016f, Rnd(r, -0.1f, 1)}));
  PutF(w, kObj + 396, Rnd(r, -0.5f, 1.5f));
  w.m.W32(kObj + 480, r() % 3 == 0 ? 0xFFFFFFFFu : r() % 100);
  w.m.W32(kObj + 324, Pick(r, {15, 16, 31}));
  w.m.W32(kObj + 304, r());
  for (u32 i = 0; i < 10; ++i) {
    w.m.W8(kObj + 400 + 8 * i, r() % 2);
    PutF(w, kObj + 404 + 8 * i, Pick(r, {-0.01f, 0.0f, 0.005f, 0.3f, Rnd(r, -0.05f, 1)}));
  }
}

void RandomizeFlame(World& w, std::mt19937& r) {
  Common(w, r);
  const u32 st[] = {0, 0, 1, 1, 2, 2, 2, 2, 2, 3, 4, 7};
  w.m.W32(kObj + 380, st[r() % 12]);
  w.m.W32(kObj + 412, r() % 2 ? 0 : r() % 5);
  PutF(w, kObj + 408, Pick(r, {0.0f, 0.5f, 0.95f, 1.0f, 1.05f, Rnd(r, 0, 1.2f)}));
  PutF(w, kObj + 404, Pick(r, {0.0f, 254.5f, 255.0f, 255.5f, 300.0f, Rnd(r, 0, 300)}));
  PutF(w, kObj + 388, Pick(r, {0.0f, 0.005f, 0.01f, 0.02f, 1.49f, 1.5f, 1.51f, 9.99f, 10.0f, 10.01f,
                               Rnd(r, 0, 12)}));
  PutF(w, kObj + 396, Pick(r, {10.0f, 230.0f, 240.0f, 250.0f, Rnd(r, 0, 260)}));
  PutF(w, kObj + 400, Pick(r, {10.0f, 5.0f, -3.0f}));
  PutF(w, kObj + 356, Pick(r, {1.0f, -1.0f, Rnd(r, -80, 80)}));
  PutF(w, kObj + 360, Pick(r, {0.0f, Rnd(r, -80, 80)}));
  PutF(w, kObj + 364, Rnd(r, -500, 3000));
  PutF(w, kObj + 368, Rnd(r, -500, 2000));
  PutF(w, kObj + 372, Rnd(r, -500, 3000));
  PutF(w, kObj + 376, Pick(r, {Fr(w.m, kObj + 48), Rnd(r, -500, 2000)}));
  w.m.W32(kObj + 424, r() % 4 ? r() % 7 : (r() % 2 ? 0xFFFFFFFFu : r()));
  w.m.W32(kObj + 428, r() % 4);
  w.m.W8(kObj + 432, r() % 3);
  w.m.W8(kObj + 434, r() % 2);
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
  for (int i = 4; i <= 31; ++i) GR(c, i).u64 = 0x1300000000ull + i;
  for (int i = 2; i <= 31; ++i) (&c.f0)[i].f64 = 1000.0 + i;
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
void Equivalence(const char* name, u32 state_off, void (*randomize)(World&, std::mt19937&), PPCFunc* gen,
                 void (*port)(PPCContext&, uint8_t*, float), size_t want_fns) {
  std::mt19937 r(12345);
  World a, b;
  Setup(a);
  Setup(b);
  const int kCases = 200000;
  std::vector<int> per_state(10, 0);
  std::vector<u32> fn_seen;
  int i = 0;
  for (; i < kCases && g_fail < 10; ++i) {
    g_w = &a;
    randomize(a, r);
    b.m.CopyFrom(a.m);
    b.pool = a.pool;
    const u32 seed = r();
    const double dt = PickDt(r);
    a.rng.seed(seed);
    b.rng.seed(seed);
    a.log.clear();
    b.log.clear();
    const u32 st = a.m.R32(kObj + state_off);
    PPCContext ca = Ctx(dt), cb = Ctx(dt);
    g_w = &a;
    gen(ca, a.m.base());
    g_w = &b;
    port(cb, b.m.base(), 1.0f);
    ++per_state[st < 9 ? st : 9];
    for (const Rec& rec : a.log)
      if (std::find(fn_seen.begin(), fn_seen.end(), rec.fn) == fn_seen.end()) fn_seen.push_back(rec.fn);
    std::string why;
    u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, kPool, kPoolSize);
    EXPECT(d == 0, "%s case %d (state %u): memory differs at %08X: game %08X port %08X", name, i, st, d,
           a.m.R32(d & ~3u), b.m.R32(d & ~3u));
    EXPECT(a.log.size() == b.log.size(), "%s case %d (state %u): %zu calls in the game, %zu in the port", name, i,
           st, a.log.size(), b.log.size());
    for (size_t j = 0; j < a.log.size() && j < b.log.size(); ++j)
      if (!(a.log[j] == b.log[j])) {
        EXPECT(false, "%s case %d (state %u): call %zu differs: game %08X port %08X", name, i, st, j, a.log[j].fn,
               b.log[j].fn);
        break;
      }
    EXPECT(SameRegs(ca, cb, why), "%s case %d (state %u): register %s differs", name, i, st, why.c_str());
  }
  std::printf("equivalence %s: %d cases (states 0-8/other:", name, i);
  for (int n : per_state) std::printf(" %d", n);
  std::printf("), %zu callees and methods reached\n", fn_seen.size());
  EXPECT(fn_seen.size() == want_fns, "%s: %zu callees reached, want %zu", name, fn_seen.size(), want_fns);
}

// ---- 2. the rate
// dt sequences covering `secs` seconds: steady 1/fps, or jittered (+-10%), or 59.94 Hz; the last step lands on secs.
std::vector<float> Dts(int fps, double secs, bool jitter, u32 seed = 1) {
  std::vector<float> v;
  std::mt19937 r(seed);
  if (fps > 0 && !jitter) {
    for (int i = 0; i < static_cast<int>(std::lround(fps * secs)); ++i) v.push_back(1.0f / static_cast<float>(fps));
    return v;
  }
  const double base = fps > 0 ? 1.0 / fps : 1.0 / 59.94;
  double left = secs;
  while (left > 1e-9) {
    double dt = base;
    if (jitter) dt *= 1.0 + (static_cast<double>(r() % 2001) / 1000.0 - 1.0) * 0.1;
    if (left < dt * 1.5) dt = left;
    v.push_back(static_cast<float>(dt));
    left -= static_cast<float>(dt);
  }
  return v;
}

struct OrbRun {
  float accel = 0, speed_half = 0, stop_at = -1;
  u32 state = 0;
};

OrbRun RunOrbRate(const std::vector<float>& dts, u32 state, float accel0, float speed0) {
  World w;
  Setup(w);
  g_w = &w;
  w.fixed = true;
  std::mt19937 r(1);
  Common(w, r);
  w.m.W32(kMap, 0);
  w.m.W8(kSpriteB + 73, 0);
  w.m.W32(kObj + 364, state);
  PutF(w, kObj + 372, 0.0f);
  PutF(w, kObj + 376, 1.0f);
  PutF(w, kObj + 380, accel0);
  PutF(w, kObj + 384, speed0);
  PutF(w, kObj + 392, 1.0f);
  w.m.W32(kObj + 480, 0xFFFFFFFFu);
  for (u32 i = 0; i < 10; ++i) {
    w.m.W8(kObj + 400 + 8 * i, 1);
    PutF(w, kObj + 404 + 8 * i, 0.5f);
  }
  OrbRun out;
  float t = 0;
  for (float dt : dts) {
    PPCContext c = Ctx(dt);
    w.log.clear();
    w.pool = 0;
    sub_824BEE18(c, w.m.base());
    t += dt;
    if (out.speed_half == 0 && t >= 0.5f - 1e-4f) out.speed_half = Fr(w.m, kObj + 384);
    if (out.stop_at < 0 && Fr(w.m, kObj + 384) == 0.0f) out.stop_at = t;
  }
  out.accel = Fr(w.m, kObj + 380);
  out.state = w.m.R32(kObj + 364);
  return out;
}

struct FlameRun {
  int puffs = 0;
  float scale_at = -1, speed_at = -1, fade = 0, x = 0;
  u32 state = 0;
};

FlameRun RunFlameRate(const std::vector<float>& dts) {
  World w;
  Setup(w);
  g_w = &w;
  w.fixed = true;
  std::mt19937 r(1);
  Common(w, r);
  w.m.W32(kObj + 380, 2);
  w.m.W32(kObj + 412, 1);
  PutF(w, kObj + 356, 1.0f);
  PutF(w, kObj + 360, 0.0f);
  PutF(w, kObj + 388, 1.0f / 240.0f);  // off the frame and centisecond edges (see the trail check)
  PutF(w, kObj + 396, 10.0f);
  PutF(w, kObj + 400, 10.0f);
  w.m.W8(kObj + 434, 1);
  FlameRun out;
  float t = 0;
  for (float dt : dts) {
    PPCContext c = Ctx(dt);
    w.log.clear();
    sub_824C3610(c, w.m.base());
    t += dt;
    for (const Rec& rec : w.log)
      if (rec.fn == 0x824C4258) ++out.puffs;
    if (out.scale_at < 0 && Fr(w.m, kObj + 408) >= 0.9999f) out.scale_at = t;
    if (out.speed_at < 0 && Fr(w.m, kObj + 396) >= 240.0f) out.speed_at = t;
    out.x += Fr(w.m, kObj + 68) * dt;  // the mover after the update: position += velocity * dt
  }
  out.fade = Fr(w.m, kObj + 404);
  out.state = w.m.R32(kObj + 380);
  return out;
}

void RateChecks() {
  // the orb in flight from its launch values (accel 10, speed 40) for 1 s
  const OrbRun o60 = RunOrbRate(Dts(60, 1.0, false), 2, 10.0f, 40.0f);
  EXPECT(std::fabs(o60.accel - 310.0f) < 1e-3f, "orb 60 FPS: accel %.4f, want 310", o60.accel);
  for (int fps : {30, 120}) {
    const OrbRun o = RunOrbRate(Dts(fps, 1.0, false), 2, 10.0f, 40.0f);
    std::printf("orb flight %3d FPS: accel after 1 s %.4f (60: %.4f), speed at 0.5 s %.3f (60: %.3f)\n", fps,
                o.accel, o60.accel, o.speed_half, o60.speed_half);
    EXPECT(std::fabs(o.accel - o60.accel) < 1e-2f, "orb %d FPS: accel %.4f, 60 FPS %.4f", fps, o.accel, o60.accel);
    // speed = the sum of accel * dt: the per-call sums differ by about accel'/2 * dt (300 / 2 / 60 = 2.5 at 30 FPS)
    EXPECT(std::fabs(o.speed_half - o60.speed_half) < 2.5f, "orb %d FPS: speed %.3f, 60 FPS %.3f", fps,
           o.speed_half, o60.speed_half);
  }
  // the orb stopping (state 3) from accel 910, speed 160, for 0.9 s
  const OrbRun s60 = RunOrbRate(Dts(60, 0.9, false), 3, 910.0f, 160.0f);
  for (int fps : {30, 120}) {
    const OrbRun s = RunOrbRate(Dts(fps, 0.9, false), 3, 910.0f, 160.0f);
    std::printf("orb stop   %3d FPS: accel after 0.9 s %.4f (60: %.4f), stopped at %.4f s (60: %.4f)\n", fps,
                s.accel, s60.accel, s.stop_at, s60.stop_at);
    EXPECT(std::fabs(s.accel - s60.accel) < 1e-2f, "orb stop %d FPS: accel %.4f, 60 FPS %.4f", fps, s.accel,
           s60.accel);
    EXPECT(std::fabs(s.stop_at - s60.stop_at) <= 1.0f / 30.0f + 1e-4f, "orb stop %d FPS: stopped at %.4f, 60 %.4f",
           fps, s.stop_at, s60.stop_at);
  }
  // the flame burning for 2 s
  const FlameRun f60 = RunFlameRate(Dts(60, 2.0, false));
  std::printf("flame 60 FPS: %d puffs, scale 1 at %.4f s, speed 240 at %.4f s, fade %.3f, x %.2f px\n", f60.puffs,
              f60.scale_at, f60.speed_at, f60.fade, f60.x);
  EXPECT(f60.puffs == 60, "flame 60 FPS: %d puffs, want 60", f60.puffs);
  struct Case {
    const char* name;
    std::vector<float> dts;
  };
  std::vector<Case> cases = {{"30 FPS", Dts(30, 2.0, false)},
                             {"120 FPS", Dts(120, 2.0, false)},
                             {"59.94 Hz", Dts(0, 2.0, false)},
                             {"60 +-10%", Dts(60, 2.0, true, 7)},
                             {"120 +-10%", Dts(120, 2.0, true, 8)},
                             {"30 +-10%", Dts(30, 2.0, true, 9)},
                             {"90 +-10%", Dts(90, 2.0, true, 10)}};
  for (const Case& c : cases) {
    const FlameRun f = RunFlameRate(c.dts);
    std::printf("flame %-9s: %d puffs, scale 1 at %.4f s, speed 240 at %.4f s, fade %.3f, x %.2f px (%zu calls)\n",
                c.name, f.puffs, f.scale_at, f.speed_at, f.fade, f.x, c.dts.size());
    EXPECT(f.puffs == f60.puffs, "flame %s: %d puffs, 60 FPS %d", c.name, f.puffs, f60.puffs);
    EXPECT(std::fabs(f.scale_at - f60.scale_at) <= 1.0f / 30.0f + 4e-3f, "flame %s: scale 1 at %.4f, 60 FPS %.4f",
           c.name, f.scale_at, f60.scale_at);
    EXPECT(std::fabs(f.speed_at - f60.speed_at) <= 1.0f / 30.0f + 4e-3f, "flame %s: speed 240 at %.4f, 60 FPS %.4f",
           c.name, f.speed_at, f60.speed_at);
    // the fade counts 1 a frame after 1.5 s: within the one call that straddles 1.5 s
    EXPECT(std::fabs(f.fade - f60.fade) <= 2.5f, "flame %s: fade %.3f, 60 FPS %.3f", c.name, f.fade, f60.fade);
    // its travel: the speed ramp (10 -> 240 over 23 frames) and the velocity's one-call lag, at most a frame off
    EXPECT(std::fabs(f.x - f60.x) <= 240.0f / 30.0f, "flame %s: x %.2f, 60 FPS %.2f", c.name, f.x, f60.x);
    EXPECT(f.state == 2, "flame %s: state %u", c.name, f.state);
  }
  // FlameTrailFrame is the game's test
  EXPECT(dr::FlameTrailFrame(0.0f, 100.0f) && !dr::FlameTrailFrame(0.015f, 100.0f) &&
             dr::FlameTrailFrame(0.025f, 100.0f),
         "FlameTrailFrame");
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

// The hooks against the game's, over sequences of calls on one orb or flame (started, flown, faded, removed; then a new
// one); every second sequence starts where the scaled step left it.
void Original60(const char* name, u32 state_off, void (*randomize)(World&, std::mt19937&), PPCFunc* gen, PPCFunc* hook) {
  std::mt19937 r(60601);
  World a, b;
  Setup(a);
  Setup(b);
  const bool flame = state_off == 380;
  int calls = 0, stay = 0, longest[5] = {}, entered[5] = {};
  for (int seq = 0; seq < 300 && g_fail < 10; ++seq) {
    g_w = &a;
    randomize(a, r);
    a.rng.seed(r());
    if (seq % 2) {
      hod::framestep::SetOriginalStepNow(false);
      const float dt = seq % 4 == 1 ? 1.0f / 120.0f : 1.0f / 144.0f;
      for (int n = 1 + r() % 200; n > 0; --n) {
        PPCContext c = Ctx(dt);
        a.pool = 0;
        hook(c, a.m.base());
      }
    }
    hod::framestep::SetOriginalStepNow(true);
    b.m.CopyFrom(a.m);
    u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    u32 last = 0xFFFFFFFF;
    for (int call = 0; call < 800 && g_fail < 10; ++call) {
      if (last >= 4 && last != 0xFFFFFFFF) {  // removed: a new one, from its start
        g_w = &a;
        randomize(a, r);
        a.m.W32(kObj + state_off, 0);
        if (flame) {
          for (u32 o : {388u, 404u, 408u, 432u}) a.m.W32(kObj + o, 0);
        }
        b.m.CopyFrom(a.m);
      }
      const u32 st = a.m.R32(kObj + state_off);
      const u32 ready = r() % 4, burst = r() % 2000;
      for (World* w : {&a, &b}) {
        w->m.W8(kSpriteB + 73, ready != 0);             // the orb's start animation
        if (flame && burst == 0) w->m.W8(kObj + 432, 1);  // the flame hits something
        w->pool = 0;
        w->log.clear();
      }
      stay = st == last ? stay + 1 : 1;
      if (st < 5) {
        if (st != last) ++entered[st];
        longest[st] = std::max(longest[st], stay);
      }
      last = st;
      const float dt = JitterDt(r);
      PPCContext ca = Ctx(dt), cb = Ctx(dt);
      g_w = &a;
      gen(ca, a.m.base());
      g_w = &b;
      hook(cb, b.m.base());
      ++calls;
      std::string why;
      u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
      if (!d) d = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
      if (!d) d = GuestMem::FirstDiff(a.m, b.m, kPool, kPoolSize);
      EXPECT(d == 0, "%s at 60, run %d call %d (state %u): memory differs at %08X: game %08X port %08X", name, seq, call,
             st, d, a.m.R32(d & ~3u), b.m.R32(d & ~3u));
      EXPECT(a.log == b.log, "%s at 60, run %d call %d (state %u): the calls differ (%zu in the game, %zu in the port)",
             name, seq, call, st, a.log.size(), b.log.size());
      EXPECT(SameRegs(ca, cb, why), "%s at 60, run %d call %d (state %u): register %s differs", name, seq, call, st,
             why.c_str());
      for (World* w : {&a, &b})  // the engine moves it
        for (u32 o : {0u, 4u}) PutF(*w, kObj + 44 + o, Fr(w->m, kObj + 44 + o) + Fr(w->m, kObj + 68 + o) * dt);
    }
  }
  std::printf("at 60, %s: %d calls equal; states 0-4 entered %d %d %d %d %d, longest %d %d %d %d %d calls\n", name, calls,
              entered[0], entered[1], entered[2], entered[3], entered[4], longest[0], longest[1], longest[2], longest[3],
              longest[4]);
  for (int i = 0; i < 5; ++i)
    EXPECT(entered[i] > 20 || (flame && i == 1), "%s at 60: state %d entered %d times", name, i, entered[i]);
  // the flame burns 1.5 s (at most 195 calls), then fades by 1 a call from 255 to below 0
  if (flame) EXPECT(longest[2] <= 195 + 258, "at 60: a flame of %d calls", longest[2]);
}

// The setting changing 60 <-> 30 / 120 in the middle: the orb still stops after 4 s, the flame after 1.5 s and 256
// frames.
void SwitchInTheMiddle() {
  std::mt19937 r(60603);
  World w;
  Setup(w);
  w.fixed = true;
  for (bool flame : {false, true}) {
    const u32 state_off = flame ? 380 : 364;
    const float want = flame ? 1.5f + 256.0f / 60.0f : 4.0f;
    float lo = 1e9f, hi = 0, most = 0;
    for (int run = 0; run < 500; ++run) {
      g_w = &w;
      (flame ? RandomizeFlame : RandomizeOrb)(w, r);
      w.m.W32(kObj + state_off, 0);
      w.m.W8(kSpriteB + 73, 0);
      PutF(w, kObj + (flame ? 396 : 384), 0.0f);
      if (flame)
        for (u32 o : {388u, 404u, 408u, 432u}) w.m.W32(kObj + o, 0);
      int fps = 60;
      float t = 0;
      while (t < 15.0f && w.m.R32(kObj + state_off) != 4) {
        const float dt = SwitchingDt(r, fps);
        PPCContext c = Ctx(dt);
        w.log.clear();
        w.pool = 0;
        (flame ? sub_824C3610 : sub_824BEE18)(c, w.m.base());
        t += dt;
        most = std::max(most, Fr(w.m, kObj + (flame ? 396 : 384)));
      }
      lo = std::min(lo, t);
      hi = std::max(hi, t);
    }
    std::printf("switching 60 / 30 / 120: the %s ends after %.3f to %.3f s (want %.3f), top speed %.1f\n",
                flame ? "flame" : "orb", lo, hi, want, most);
    EXPECT(lo > want - 0.1f && hi < want + 0.15f, "switching: ended after %.3f to %.3f s, want %.3f", lo, hi, want);
    // (the game's own step may pass the flame's 240 by less than one step, for one call)
    EXPECT(most <= (flame ? 250.0f : 160.0f), "switching: speed %.1f", most);
  }
}

}  // namespace

int main() {
  gen_harness::g_resolve = &TestResolve;
  // orb: 10 functions (822328E8, 822329C8, 82233840, 822338E0, 8225CEC0, 822D2870, 823C3150, 82591790, 825C0958,
  // 825FC4B0) + 11 methods (sprite 32, 80, 124, 152; spark 0, 24, 32, 56; glow 0, 40, 56)
  Equivalence("orb", 364, &RandomizeOrb, &gen_sub_824BEE18, &dr::RunOrb, 21);
  // flame: 825FC4B0, 82228780, 822328E8, 823C3150, 824C4258, 824C4368, 824C4900, 824D3CB8, S32, S80, S140, E0
  Equivalence("flame", 380, &RandomizeFlame, &gen_sub_824C3610, &dr::RunFlame, 12);
  RateChecks();
  Original60("orb", 364, &RandomizeOrb, &gen_sub_824BEE18, &sub_824BEE18);
  Original60("flame", 380, &RandomizeFlame, &gen_sub_824C3610, &sub_824C3610);
  SwitchInTheMiddle();
  hod::framestep::SetOriginalStepNow(false);
  if (g_fail) {
    std::printf("FAILED: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: fs_dracula\n");
  return 0;
}
