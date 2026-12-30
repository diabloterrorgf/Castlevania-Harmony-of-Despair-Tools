// openhod: the Peeping Eye's think and aim ports (src/hod/ports/fs_peepingeye.cpp) against the game's generated
// originals (gen/fs_peepingeye.inc), and their rate (framestep.h).
//
// Every function the two call is a fake that records its call (the arguments the game passes) and answers from the
// world's own random stream, so two worlds set up the same way give the same answers while their calls match. Some
// fakes also leave a new f1 behind, as a real callee may (the think stores f1 after some calls).
//
// 1. Equivalence at frames = 1: random objects in every state and sub-state; gen_sub_822CC4A8 / gen_sub_822CD778 on
//    one memory, the port's Run / RunAim(..., 1.0f) on a copy; the object, the sprites and parts, the call records
//    and the registers the caller sees (r1, r3, f1, lr, r13-r31, f14-f31) must be identical.
// 2. Rate: the hooks (sub_822CC4A8 with frames = dt x 60, sub_822CD778 with AimFrames(f1)) at 1/30, 1/60 and 1/120:
//    the hit's speed and phase and its end, the blink rolls (states 2 and 3), the dying bursts and their end, the aim's
//    turn.
// 3. At the setting 60 (framestep::SetOriginalStep): the hooks over long sequences with a jittering dt do what the
//    game's do, call by call; and the setting changing in the middle of a timed state does not keep it from ending.
#include "gen_harness.h"

#include <rex/ppc/fpu.h>
#include <rex/ppc/vmx.h>

#include <algorithm>
#include <cmath>
#include <initializer_list>
#include <random>
#include <string>

#include "../ports/fs_peepingeye.h"
#include "../ports/framestep.h"

extern "C" REX_FUNC(__savegprlr_20);
extern "C" REX_FUNC(__restgprlr_20);
extern "C" REX_FUNC(__savegprlr_25);
extern "C" REX_FUNC(__restgprlr_25);
extern "C" REX_FUNC(sub_822400E0);
extern "C" REX_FUNC(sub_82240348);
extern "C" REX_FUNC(sub_82242960);
extern "C" REX_FUNC(sub_8224EEB8);
extern "C" REX_FUNC(sub_8225CEC0);
extern "C" REX_FUNC(sub_82271ED0);
extern "C" REX_FUNC(sub_822CD6D8);
extern "C" REX_FUNC(sub_822CE5B0);
extern "C" REX_FUNC(sub_82454930);
extern "C" REX_FUNC(sub_825C0408);
extern "C" REX_FUNC(sub_825C08C8);
extern "C" REX_FUNC(sub_825C0958);
extern "C" REX_FUNC(sub_82755380);
extern "C" REX_FUNC(sub_82755460);

using rex::f32;
using rex::f64;
#include "gen/fs_peepingeye.inc"

// the hooks (fs_peepingeye.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_822CC4A8);
extern "C" REX_FUNC(sub_822CD778);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace pe = hod::fs_peepingeye;

namespace {

constexpr u32 kObj = 0x40000000, kObjSize = 0x11000;
constexpr u32 kVt = 0x41000000, kPartVt = kVt + 0x400;
constexpr u32 kSpr = 0x42000000, kSprSize = 0x8000;
constexpr u32 kList264 = kSpr, kList248 = kSpr + 0x100, kSprite = kSpr + 0x1000, kPart = kSpr + 0x4000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000, kSp = kStack + 0xF000;
// fake method addresses
constexpr u32 kO68 = 0x83000000, kO180 = 0x83000010, kO184 = 0x83000020, kO188 = 0x83000030, kO192 = 0x83000040,
              kP32 = 0x83000100, kP120 = 0x83000110, kP124 = 0x83000120, kP176 = 0x83000130;
// the object's fields
constexpr u32 kState = 0xF3A4, kClock = 0xF434, kSub = 0xF420, kSpeed = 0xF44C, kAccel = 0xF450, kPhase = 0xF440,
              kAngle = 0xF460, kFlash = 0xF428, kFlashT = 0xF464;

PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
const PPCRegister& GR(const PPCContext& c, int n) { return GR(const_cast<PPCContext&>(c), n); }

struct Rec {
  u32 fn;
  u64 a[10];
  u64 f[4];
  bool operator==(const Rec& o) const {
    return fn == o.fn && std::memcmp(a, o.a, sizeof a) == 0 && std::memcmp(f, o.f, sizeof f) == 0;
  }
};

struct World {
  GuestMem m;
  std::mt19937 rng;
  std::vector<Rec> log;
  bool fixed = false;  // the rate runs: fixed answers instead of the stream
  double atan_answer = 1.0;
  u32 junk = 0;
};
World* g_w = nullptr;

u32 Draw() { return g_w->rng(); }

// records the call: r3.. in `regs`, f1..f(nf)
Rec& Record(u32 fn, PPCContext& c, std::initializer_list<int> regs, int nf) {
  Rec r{};
  r.fn = fn;
  int i = 0;
  for (int n : regs) r.a[i++] = GR(c, n).u64;
  for (int k = 0; k < nf; ++k) r.f[k] = (&c.f1)[k].u64;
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
// a callee leaving a new f1
void NewF1(PPCContext& c) {
  if (g_w->fixed) return;
  if (Draw() % 3 == 0) c.f1.f64 = static_cast<double>(static_cast<int>(Draw() % 200) - 100) * 0.0625 + 1e-9;
}
void Junk(PPCContext& c) {  // a callee clobbering volatile registers
  if (g_w->fixed) return;
  ++g_w->junk;
  c.r5.u64 = 0x5550000 + g_w->junk;
  c.r6.u64 = 0x6660000 + g_w->junk;
  c.r9.u64 = 0x9990000 + g_w->junk;
  c.f2.f64 = 222.0 + g_w->junk;
}

// fake methods
void O68(PPCContext& c, u8*) { Record(kO68, c, {3, 4}, 0); }
void O180(PPCContext& c, u8*) { Record(kO180, c, {3}, 1); NewF1(c); }
void O184(PPCContext& c, u8*) { Record(kO184, c, {3}, 1); NewF1(c); }
void O188(PPCContext& c, u8*) { Record(kO188, c, {3}, 1); Junk(c); }
void O192(PPCContext& c, u8*) { Record(kO192, c, {3, 4, 5, 6, 7, 8, 9, 10}, 0); NewF1(c); }
void P32(PPCContext& c, u8*) { Record(kP32, c, {3, 4}, 0); }
void P120(PPCContext& c, u8*) { Record(kP120, c, {3}, 1); NewF1(c); }
void P124(PPCContext& c, u8*) {
  Record(kP124, c, {3}, 0);
  c.f1.f64 = g_w->fixed ? 0.5 : static_cast<double>(Draw() % 10000) * 0.001234;
}
void P176(PPCContext& c, u8*) { Record(kP176, c, {3, 4}, 0); Junk(c); }

}  // namespace

PPCFunc* TestResolve(uint32_t guest) {
  switch (guest) {
    case kO68: return &O68;
    case kO180: return &O180;
    case kO184: return &O184;
    case kO188: return &O188;
    case kO192: return &O192;
    case kP32: return &P32;
    case kP120: return &P120;
    case kP124: return &P124;
    case kP176: return &P176;
    default: return nullptr;
  }
}

// ---- the register save helpers: the game's own (copies)
extern "C" REX_FUNC(__savegprlr_20) { gen___savegprlr_20(ctx, base); }
extern "C" REX_FUNC(__restgprlr_20) { gen___restgprlr_20(ctx, base); }
extern "C" REX_FUNC(__savegprlr_25) { gen___savegprlr_25(ctx, base); }
extern "C" REX_FUNC(__restgprlr_25) { gen___restgprlr_25(ctx, base); }

// ---- the game's functions (fakes)
extern "C" REX_FUNC(sub_822400E0) {  // its point into the buffer
  Record(0x822400E0, ctx, {3, 4, 5, 6}, 0);
  World& w = *g_w;
  float x = 300.0f, y = 200.0f;
  if (!w.fixed) {
    x = static_cast<float>(Draw() % 4000) * 0.37f - 300.0f;
    y = static_cast<float>(Draw() % 4000) * 0.29f - 300.0f;
  }
  PutF(w, ctx.r3.u32, x);
  PutF(w, ctx.r3.u32 + 4, y);
  Junk(ctx);
}
extern "C" REX_FUNC(sub_82240348) {  // airborne
  Record(0x82240348, ctx, {3, 4, 5}, 0);
  ctx.r3.u64 = g_w->fixed ? 0 : (Draw() % 2 ? 0x100 | (Draw() % 2) : 0);
}
extern "C" REX_FUNC(sub_82242960) { Record(0x82242960, ctx, {3}, 0); NewF1(ctx); }
extern "C" REX_FUNC(sub_8224EEB8) {  // a player in the box
  Record(0x8224EEB8, ctx, {3, 4, 9}, 4);
  ctx.r3.u64 = g_w->fixed ? 0x200 : (Draw() % 3 == 0 ? 1 : 0x200);
}
extern "C" REX_FUNC(sub_8225CEC0) { Record(0x8225CEC0, ctx, {3, 4, 5, 6, 7}, 1); NewF1(ctx); }
extern "C" REX_FUNC(sub_82271ED0) {
  Rec& r = Record(0x82271ED0, ctx, {3, 4, 5, 6}, 0);
  r.a[8] = g_w->m.R32(ctx.r4.u32);
  r.a[9] = g_w->m.R32(ctx.r4.u32 + 4);
  NewF1(ctx);
}
extern "C" REX_FUNC(sub_822CD6D8) { Record(0x822CD6D8, ctx, {3}, 1); NewF1(ctx); }
extern "C" REX_FUNC(sub_822CE5B0) { Record(0x822CE5B0, ctx, {3}, 1); NewF1(ctx); }
extern "C" REX_FUNC(sub_82454930) {  // (out, in): unit
  Rec& r = Record(0x82454930, ctx, {3, 4}, 0);
  World& w = *g_w;
  const u32 dx = w.m.R32(ctx.r4.u32), dy = w.m.R32(ctx.r4.u32 + 4);
  r.a[8] = dx;
  r.a[9] = dy;
  float x, y;
  std::memcpy(&x, &dx, 4);
  std::memcpy(&y, &dy, 4);
  const float len = std::sqrt(x * x + y * y);
  if (len > 0) {
    x /= len;
    y /= len;
  }
  PutF(w, ctx.r3.u32, x);
  PutF(w, ctx.r3.u32 + 4, y);
}
extern "C" REX_FUNC(sub_825C0408) {  // atan2
  Record(0x825C0408, ctx, {}, 2);
  World& w = *g_w;
  if (w.fixed) {
    ctx.f1.f64 = w.atan_answer;
    return;
  }
  const double cur = Fr(w.m, kObj + kAngle);
  const double d[] = {0.0, 0.01, -0.01, 0.0499, 0.05, 0.0501, -0.05, 0.07, -0.07, 0.3, -1.2, 3.1, -3.1, 3.2, -3.2,
                      6.0, -6.0, 0.97, -0.97, 1.0, 1.04};
  const u32 k = Draw() % 23;
  if (k < 21)
    ctx.f1.f64 = cur + d[k] + (Draw() % 2 ? 1e-9 : 0.0);
  else if (k == 21)
    ctx.f1.f64 = std::atan2(ctx.f1.f64, ctx.f2.f64);
  else
    ctx.f1.f64 = std::nan("");
}
extern "C" REX_FUNC(sub_825C08C8) {  // a random int in [r3, r4)
  Record(0x825C08C8, ctx, {3, 4, 5}, 0);
  if (g_w->fixed) {
    ctx.r3.u64 = 7;  // never 0: no blink
    return;
  }
  const u32 d = Draw() % 4;
  ctx.r3.u64 = d == 0 ? 0 : (d == 1 ? 0x100000000ull : 1 + Draw() % 199);  // the second: zero in the low word
}
extern "C" REX_FUNC(sub_825C0958) {  // a random float in [f1, f2]
  Record(0x825C0958, ctx, {5}, 2);
  const double lo = ctx.f1.f64, hi = ctx.f2.f64;
  ctx.f1.f64 = g_w->fixed ? lo : lo + (hi - lo) * (static_cast<double>(Draw() % 100000) / 99999.0);
}
extern "C" REX_FUNC(sub_82755380) { Record(0x82755380, ctx, {}, 1); ctx.f1.f64 = std::cos(ctx.f1.f64); }
extern "C" REX_FUNC(sub_82755460) { Record(0x82755460, ctx, {}, 1); ctx.f1.f64 = std::sin(ctx.f1.f64); }

namespace {

void Setup(World& w) {
  w.m.Map(kObj, kObjSize);
  w.m.Map(kVt, 0x1000);
  w.m.Map(kSpr, kSprSize);
  w.m.Map(kStack, kStackSize);
  w.m.Map(0x820F4000, 0x5000);
  w.m.Map(0x82102000, 0x2000);
  w.m.Map(0x821BD000, 0x8000);
  w.m.Map(0x821C6000, 0x5000);
  w.m.Map(0x821D7000, 0x9000);
  w.m.Map(0x821F8000, 0x1000);
  w.m.Map(0x828F6000, 0x1000);
  w.m.Map(0x8291F000, 0x1000);
  // the game's constants (default_image.bin)
  const struct {
    u32 a;
    float v;
  } k[] = {{0x821C3000, 60.0f},  {0x821BF80C, 12.0f},   {0x821C1240, 0.3f},     {0x821C4468, 150.0f},
           {0x821BDD38, 16.0f},  {0x82103D38, 0.2f},    {0x821030C4, 0.0f},     {0x82103530, 3.14159274f},
           {0x821037D8, 0.1f},   {0x821D87BC, 7.0f},    {0x821D8F54, -5.0f},    {0x821D8F38, 2.0f},
           {0x821D7AA4, 200.0f}, {0x821DC080, -150.0f}, {0x821DE404, 0.001f},   {0x821D82C0, -300.0f},
           {0x820F8CDC, 20.0f},  {0x820F4E74, 1000.0f}, {0x828F6454, 0.001f},   {0x8291FC1C, 10000.0f},
           {0x8291FC4C, 25000.0f}, {0x821CA2AC, 3.5f},  {0x821C67C8, 1.5f},     {0x82102FDC, 1.0f},
           {0x821DF74C, -3.14159274f}, {0x821BFA40, 0.05f}};
  for (const auto& c : k) PutF(w, c.a, c.v);
  // vtables, lists, sprites, parts
  w.m.W32(kVt + 68, kO68);
  w.m.W32(kVt + 180, kO180);
  w.m.W32(kVt + 184, kO184);
  w.m.W32(kVt + 188, kO188);
  w.m.W32(kVt + 192, kO192);
  w.m.W32(kPartVt + 32, kP32);
  w.m.W32(kPartVt + 120, kP120);
  w.m.W32(kPartVt + 124, kP124);
  w.m.W32(kPartVt + 176, kP176);
  w.m.W32(kObj, kVt);
  for (u32 i = 0; i < 4; ++i) {
    w.m.W32(kList264 + 4 * i, kSprite + 0x100 * i);
    w.m.W32(kSprite + 0x100 * i, kPartVt);
  }
  for (u32 i = 0; i < 10; ++i) {
    w.m.W32(kList248 + 4 * i, kPart + 0x100 * i);
    w.m.W32(kPart + 0x100 * i, kPartVt);
  }
  w.m.W32(kObj + 264, kList264);
  w.m.W32(kObj + 248, kList248);
  w.m.W32(kObj + 268, kList264 + 4);
  w.m.W32(kObj + 252, kList248 + 32);
}

float Pick(std::mt19937& r, std::initializer_list<float> v) { return v.begin()[r() % v.size()]; }
float RandF(std::mt19937& r, float lo, float hi) {
  return lo + (hi - lo) * static_cast<float>(r() % 100000) / 99999.0f;
}

// a random object (both worlds get the same bytes)
void Randomize(World& w, std::mt19937& r) {
  // the burst table (obj + (n + 5198) x 12, +4 / +6 halves) and the fields around it
  for (u32 a = 0xF3A8; a < 0xF480; a += 4) w.m.W32(kObj + a, (r() & 0x00FF00FFu) ^ (r() % 2 ? 0xFF00FF00u : 0));
  const u32 st[] = {0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 0xFFFFFFFF};
  w.m.W32(kObj + kState, st[r() % 18]);
  const u32 subs[] = {0, 1, 1, 1, 2, 3, 4, 0xFFFFFFFF};
  w.m.W32(kObj + kSub, subs[r() % 8]);
  PutF(w, kObj + kClock, Pick(r, {-6.0f, -0.5f, 0.0f, 0.25f, 0.5f, 4.99f, 5.0f, 9.5f, 34.0f, 34.25f, 34.5f, 35.0f,
                                  35.2f, 39.9f, 40.0f, 40.5f, 41.0f, 100.0f, RandF(r, -2.0f, 45.0f)}));
  PutF(w, kObj + kSpeed, Pick(r, {200.0f, 25.0f, 20.0f, 20.5f, 19.0f, 0.0f, -3.0f, RandF(r, -50.0f, 250.0f)}));
  PutF(w, kObj + kAccel, Pick(r, {-5.0f, 2.0f, 0.0f, RandF(r, -10.0f, 10.0f)}));
  PutF(w, kObj + kPhase, Pick(r, {0.0f, 11.9f, 12.0f, 12.1f, RandF(r, 0.0f, 13.0f)}));
  PutF(w, kObj + kFlashT, Pick(r, {0.0f, 15.0f, 15.9f, 16.0f, 17.0f, RandF(r, 0.0f, 20.0f)}));
  PutF(w, kObj + kAngle, RandF(r, -4.0f, 4.0f));
  for (u32 a : {0xF404u, 0xF408u, 0xF410u, 0xF414u, 0xF418u, 0xF41Cu}) PutF(w, kObj + a, RandF(r, -500.0f, 500.0f));
  if (r() % 8 == 0) PutF(w, kObj + 0xF418, Fr(w.m, kObj + 0xF410));
  w.m.W32(kObj + 0xF42C, Pick(r, {0, 1, 2, 7}) == 0 ? 0 : static_cast<u32>(r() % 4));
  w.m.W8(kObj + kFlash, r() % 2);
  w.m.W8(kObj + 0xF430, r() % 2);
  w.m.W8(kObj + 0xF431, r() % 2);
  w.m.W8(kObj + 0xF432, r() % 3 == 0);
  w.m.W8(kObj + 0xF469, r() % 4 == 0);
  PutF(w, kObj + 436, RandF(r, -1.0f, 1.0f));
  PutF(w, kObj + 440, RandF(r, -1.0f, 1.0f));
  PutF(w, kObj + 88, Pick(r, {0.0f, 3.0f, -700.0f, RandF(r, -2000.0f, 9000.0f)}));
  PutF(w, kObj + 92, Pick(r, {0.0f, 5.5f, RandF(r, -2000.0f, 9000.0f)}));
  PutF(w, kObj + 128, 77.0f);
  PutF(w, kObj + 132, -77.0f);
  w.m.W32(kObj + 4, r());
  w.m.W32(kObj + 44, r());
  w.m.W8(kObj + 21, 1);
  for (u32 a : {285u, 293u}) w.m.W8(kObj + a, 1);
  for (u32 a : {424u, 428u, 432u}) w.m.W32(kObj + a, 9);
  for (u32 i = 0; i < 4; ++i) {
    w.m.W8(kSprite + 0x100 * i + 73, r() % 2);
    w.m.W8(kSprite + 0x100 * i + 74, r() % 2);
    w.m.W32(kSprite + 0x100 * i + 76, 0xABCD);
  }
  const u32 nspr[] = {0, 1, 1, 2, 3};
  w.m.W32(kObj + 268, kList264 + 4 * nspr[r() % 5]);
  const u32 nparts[] = {1, 3, 6, 7, 8, 8};
  w.m.W32(kObj + 252, kList248 + 4 * nparts[r() % 6]);
  w.atan_answer = 1.0;
}

double PickDt(std::mt19937& r) {
  const double d[] = {static_cast<double>(1.0f / 60.0f), 1.0 / 59.94, static_cast<double>(1.0f / 30.0f), 0.02,
                      2.0 / 59.94, static_cast<double>(1.0f / 120.0f)};
  return d[r() % 6];
}

PPCContext Ctx(double f1) {
  PPCContext c = NewContext(kSp);
  c.r3.u64 = kObj;
  c.f1.f64 = f1;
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
  if (a.f1.u64 != b.f1.u64) {
    std::snprintf(buf, sizeof buf, "f1 %.9g / %.9g", a.f1.f64, b.f1.f64);
    return why = buf, false;
  }
  if (a.lr != b.lr) return why = "lr", false;
  for (int i = 13; i <= 31; ++i)
    if (GR(a, i).u64 != GR(b, i).u64) return why = "r" + std::to_string(i), false;
  for (int i = 14; i <= 31; ++i)
    if ((&a.f0)[i].u64 != (&b.f0)[i].u64) return why = "f" + std::to_string(i), false;
  return true;
}

void Compare(int i, const char* what, u32 st, u32 sub, World& a, World& b, PPCContext& ca, PPCContext& cb) {
  std::string why;
  u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
  if (!d) d = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
  EXPECT(d == 0, "%s case %d (state %u sub %u): memory differs at %08X (+%X): game %08X port %08X", what, i, st, sub,
         d, d - kObj, a.m.R32(d & ~3u), b.m.R32(d & ~3u));
  EXPECT(a.log.size() == b.log.size(), "%s case %d (state %u sub %u): %zu calls in the game, %zu in the port", what, i,
         st, sub, a.log.size(), b.log.size());
  for (size_t j = 0; j < a.log.size() && j < b.log.size(); ++j)
    if (!(a.log[j] == b.log[j])) {
      const Rec &x = a.log[j], &y = b.log[j];
      EXPECT(false,
             "%s case %d (state %u sub %u): call %zu differs: game %08X (%llX %llX %llX %llX f %llX %llX) port %08X "
             "(%llX %llX %llX %llX f %llX %llX)",
             what, i, st, sub, j, x.fn, (unsigned long long)x.a[0], (unsigned long long)x.a[1],
             (unsigned long long)x.a[2], (unsigned long long)x.a[3], (unsigned long long)x.f[0],
             (unsigned long long)x.f[1], y.fn, (unsigned long long)y.a[0], (unsigned long long)y.a[1],
             (unsigned long long)y.a[2], (unsigned long long)y.a[3], (unsigned long long)y.f[0],
             (unsigned long long)y.f[1]);
      break;
    }
  EXPECT(SameRegs(ca, cb, why), "%s case %d (state %u sub %u): register %s differs", what, i, st, sub, why.c_str());
}

// ---- 1. equivalence at frames = 1
void Equivalence() {
  std::mt19937 r(13579);
  World a, b;
  Setup(a);
  Setup(b);
  const int kCases = 300000;
  std::vector<int> per_state(7, 0);
  std::vector<u32> fn_seen;
  int blinks = 0, hit_ends = 0, dying_ends = 0, bursts = 0, wakes = 0;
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
    const u32 st = a.m.R32(kObj + kState), sub = a.m.R32(kObj + kSub);
    PPCContext ca = Ctx(dt), cb = Ctx(dt);
    g_w = &a;
    gen_sub_822CC4A8(ca, a.m.base());
    g_w = &b;
    pe::Run(cb, b.m.base(), 1.0f);
    ++per_state[st < 6 ? st : 6];
    if ((st == 2 || st == 3) && a.m.R32(kSprite + 76) == 1) ++blinks;
    if (st == 4 && sub == 1 && a.m.R32(kObj + kState) == 3) ++hit_ends;
    if (st == 5 && sub == 1 && a.m.R32(kObj + kSub) == 2) ++dying_ends;
    if (st == 1 && sub == 1 && a.m.R32(kObj + kSub) == 2) ++wakes;
    for (const Rec& rec : a.log) {
      if (rec.fn == kO192) ++bursts;
      if (std::find(fn_seen.begin(), fn_seen.end(), rec.fn) == fn_seen.end()) fn_seen.push_back(rec.fn);
    }
    Compare(i, "think", st, sub, a, b, ca, cb);
  }
  std::printf("think equivalence: %d cases (states 0-5/other: %d %d %d %d %d %d %d), %zu of the 21 callees and "
              "methods reached; blinks %d, hit ends %d, dying ends %d, bursts %d, wakes %d\n",
              kCases, per_state[0], per_state[1], per_state[2], per_state[3], per_state[4], per_state[5],
              per_state[6], fn_seen.size(), blinks, hit_ends, dying_ends, bursts, wakes);
  EXPECT(fn_seen.size() == 21, "only %zu callees reached", fn_seen.size());
  EXPECT(blinks > 0 && hit_ends > 0 && dying_ends > 0 && bursts > 0 && wakes > 0, "a branch not reached");

  // the aim
  int snaps = 0, steps = 0, seams = 0;
  const int kAimCases = 200000;
  for (int i = 0; i < kAimCases && g_fail < 10; ++i) {
    g_w = &a;
    Randomize(a, r);
    b.m.CopyFrom(a.m);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    a.log.clear();
    b.log.clear();
    a.junk = b.junk = 0;
    const double f1 = PickDt(r);
    const float before = Fr(a.m, kObj + kAngle);
    PPCContext ca = Ctx(f1), cb = Ctx(f1);
    g_w = &a;
    gen_sub_822CD778(ca, a.m.base());
    g_w = &b;
    pe::RunAim(cb, b.m.base(), 1.0f);
    const float after = Fr(a.m, kObj + kAngle);
    const double d = std::fabs(static_cast<double>(after) - before);
    if (std::fabs(d - 0.05) < 1e-6) ++steps;
    else if (d > 3.0) ++seams;
    else if (after != before) ++snaps;
    Compare(i, "aim", 0, 0, a, b, ca, cb);
  }
  std::printf("aim equivalence: %d cases; turns %d, snaps %d, seam snaps %d\n", kAimCases, steps, snaps, seams);
  EXPECT(steps > 0 && snaps > 0 && seams > 0, "an aim branch not reached");
}

// ---- 2. the rate
struct RateRun {
  float speed = 0, phase = 0, clock = 0;
  int rolls = 0, bursts = 0;
  float changed_at = -1;  // when the state or sub-state first changed
};

RateRun RateThink(int fps, float seconds, u32 state, u32 sub, float clock0) {
  World w;
  Setup(w);
  g_w = &w;
  w.fixed = true;
  w.m.W32(kObj + kState, state);
  w.m.W32(kObj + kSub, sub);
  PutF(w, kObj + kClock, clock0);
  PutF(w, kObj + kSpeed, 200.0f);
  PutF(w, kObj + kAccel, 0.0f);
  PutF(w, kObj + kPhase, 0.0f);
  PutF(w, kObj + 436, 1.0f);
  PutF(w, kObj + 440, 0.0f);
  w.m.W32(kObj + 268, kList264 + 4);
  w.m.W32(kObj + 252, kList248 + 32);
  RateRun out;
  const float dt = 1.0f / static_cast<float>(fps);
  const int n = static_cast<int>(std::lround(seconds * fps));
  float t = 0;
  for (int i = 0; i < n; ++i) {
    PPCContext c = Ctx(dt);
    w.log.clear();
    sub_822CC4A8(c, w.m.base());
    t += dt;
    for (const Rec& rec : w.log) {
      if (rec.fn == 0x825C08C8 && rec.a[0] == 0 && rec.a[1] == 200) ++out.rolls;
      if (rec.fn == kO192) ++out.bursts;
    }
    if (out.changed_at < 0 && (w.m.R32(kObj + kState) != state || w.m.R32(kObj + kSub) != sub)) {
      out.changed_at = t;
      out.speed = Fr(w.m, kObj + kSpeed);
      break;
    }
  }
  if (out.changed_at < 0) out.speed = Fr(w.m, kObj + kSpeed);
  out.phase = Fr(w.m, kObj + kPhase);
  out.clock = Fr(w.m, kObj + kClock);
  return out;
}

float RateAim(int fps, float seconds, double target) {
  World w;
  Setup(w);
  g_w = &w;
  w.fixed = true;
  w.atan_answer = target;
  PutF(w, kObj + kAngle, 0.0f);
  const float dt = 1.0f / static_cast<float>(fps);
  const int n = static_cast<int>(std::lround(seconds * fps));
  for (int i = 0; i < n; ++i) {
    PPCContext c = Ctx(dt);
    w.log.clear();
    sub_822CD778(c, w.m.base());
  }
  return Fr(w.m, kObj + kAngle);
}

void RateChecks() {
  // the hit (state 4 sub 1): speed 200 - 5 a frame, phase 0.3 a frame; back to state 3 at 20 (36 frames, 0.6 s)
  const RateRun h60 = RateThink(60, 0.5f, 4, 1, 0.0f);
  const RateRun e60 = RateThink(60, 1.0f, 4, 1, 0.0f);
  EXPECT(std::fabs(h60.speed - 50.0f) < 1e-3f && std::fabs(h60.phase - 9.0f) < 1e-3f, "60 FPS: speed %.4f phase %.4f",
         h60.speed, h60.phase);
  EXPECT(std::fabs(e60.changed_at - 0.6f) < 1e-3f, "60 FPS: hit ended at %.4f", e60.changed_at);
  for (int fps : {30, 120}) {
    const RateRun h = RateThink(fps, 0.5f, 4, 1, 0.0f);
    const RateRun e = RateThink(fps, 1.0f, 4, 1, 0.0f);
    std::printf("hit     %3d FPS: speed after 0.5 s %.4f (60: %.4f), phase %.4f (60: %.4f), ended at %.4f s (60: "
                "%.4f)\n", fps, h.speed, h60.speed, h.phase, h60.phase, e.changed_at, e60.changed_at);
    EXPECT(std::fabs(h.speed - h60.speed) < 1e-3f, "%d FPS: speed %.4f, 60 FPS %.4f", fps, h.speed, h60.speed);
    EXPECT(std::fabs(h.phase - h60.phase) < 1e-3f, "%d FPS: phase %.4f, 60 FPS %.4f", fps, h.phase, h60.phase);
    EXPECT(std::fabs(e.changed_at - e60.changed_at) < 1e-3f, "%d FPS: hit ended at %.4f, 60 FPS %.4f", fps,
           e.changed_at, e60.changed_at);
  }
  // the blink rolls: state 3 (seconds clock from 1/240 s) and state 2 (frames clock from 0.25): one a 60 FPS frame
  for (u32 st : {3u, 2u}) {
    const float c0 = st == 3 ? 1.0f / 240.0f : 0.25f;
    const RateRun b60 = RateThink(60, 1.0f, st, 1, c0);
    EXPECT(b60.rolls == 60, "60 FPS state %u: %d rolls", st, b60.rolls);
    for (int fps : {30, 120}) {
      const RateRun bb = RateThink(fps, 1.0f, st, 1, c0);
      std::printf("blink   %3d FPS state %u: %d rolls in 1 s (60: %d)\n", fps, st, bb.rolls, b60.rolls);
      EXPECT(bb.rolls == b60.rolls, "%d FPS state %u: %d rolls, 60 FPS %d", fps, st, bb.rolls, b60.rolls);
    }
  }
  // the dying bursts (state 5 sub 1, frames clock from 0.25 and from 0): one a 60 FPS frame, the end past 35 frames
  for (float c0 : {0.25f, 0.0f}) {
    const RateRun d60 = RateThink(60, 1.0f, 5, 1, c0);
    for (int fps : {30, 120}) {
      const RateRun d = RateThink(fps, 1.0f, 5, 1, c0);
      std::printf("dying   %3d FPS (clock from %.2f): %d bursts (60: %d), sub 2 at %.4f s (60: %.4f)\n", fps, c0,
                  d.bursts, d60.bursts, d.changed_at, d60.changed_at);
      EXPECT(d.bursts == d60.bursts, "%d FPS: %d bursts, 60 FPS %d", fps, d.bursts, d60.bursts);
      EXPECT(d.changed_at > 0 && std::fabs(d.changed_at - d60.changed_at) <= 1.0f / 60.0f + 1e-4f,
             "%d FPS: dying ended at %.4f, 60 FPS %.4f", fps, d.changed_at, d60.changed_at);
    }
  }
  // the aim: 0 -> 2.9 rad at 0.05 a frame: 1.5 after 0.5 s, there after 1 s
  const float a60 = RateAim(60, 0.5f, 2.9), f60 = RateAim(60, 1.0f, 2.9);
  EXPECT(std::fabs(a60 - 1.5f) < 1e-4f && f60 == 2.9f, "60 FPS: aim %.5f after 0.5 s, %.5f after 1 s", a60, f60);
  for (int fps : {30, 120}) {
    const float a = RateAim(fps, 0.5f, 2.9), f = RateAim(fps, 1.0f, 2.9);
    std::printf("aim     %3d FPS: angle after 0.5 s %.5f (60: %.5f), after 1 s %.5f (60: %.5f)\n", fps, a, a60, f,
                f60);
    EXPECT(std::fabs(a - a60) < 1e-4f, "%d FPS: aim %.5f, 60 FPS %.5f", fps, a, a60);
    EXPECT(f == f60, "%d FPS: aim %.5f after 1 s, 60 FPS %.5f", fps, f, f60);
  }
  EXPECT(pe::AimFrames(1.0 / 60.0) == 1.0f && pe::AimFrames(0.0) == 1.0f && pe::AimFrames(-1.0) == 1.0f &&
             pe::AimFrames(3.0) == 1.0f && pe::AimFrames(std::nan("")) == 1.0f &&
             std::fabs(pe::AimFrames(1.0 / 120.0) - 0.5f) < 1e-6f,
         "AimFrames");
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

// The think through its hook against the game's, over sequences of calls on one eye; every second one starts where the
// scaled step left it (fractional counters).
void Original60Think() {
  std::mt19937 r(60601);
  World a, b;
  Setup(a);
  Setup(b);
  int calls = 0, longest_hit = 0, longest_dying = 0;
  int entered[6] = {};
  for (int seq = 0; seq < 500 && g_fail < 10; ++seq) {
    g_w = &a;
    Randomize(a, r);
    a.rng.seed(r());
    if (seq % 2) {
      hod::framestep::SetOriginalStepNow(false);
      const float dt = seq % 4 == 1 ? 1.0f / 120.0f : 1.0f / 144.0f;
      for (int n = 1 + r() % 60; n > 0; --n) {
        PPCContext c = Ctx(dt);
        sub_822CC4A8(c, a.m.base());
      }
    }
    hod::framestep::SetOriginalStepNow(true);
    b.m.CopyFrom(a.m);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    a.junk = b.junk = 0;
    u32 last = 0xFFFFFFFF;
    int stay = 0;
    for (int call = 0; call < 400 && g_fail < 10; ++call) {
      u32 st = a.m.R32(kObj + kState), sub = a.m.R32(kObj + kSub);
      const u32 subs[] = {1, 4, 2, 2, 2, 2};
      const u32 ev = r() % 300;
      if (st > 5 || (st > 0 && sub >= subs[st])) st = sub = 0;  // removed: a new one
      else if (ev < 2) st = 4, sub = 0;                         // hit
      else if (ev == 2) st = 5, sub = 0;                        // killed
      const u32 place = r() % 4, flags = r(), flash = r() % 40;
      for (World* w : {&a, &b}) {
        w->m.W32(kObj + kState, st);
        w->m.W32(kObj + kSub, sub);
        if (st == 0) w->m.W32(kObj + 0xF42C, place);
        if (flash == 0) w->m.W8(kObj + kFlash, 1);
        for (u32 i = 0; i < 4; ++i) {  // the sprites' animations end now and then
          w->m.W8(kSprite + 0x100 * i + 73, (flags >> (4 * i)) % 4 != 0);
          w->m.W8(kSprite + 0x100 * i + 74, (flags >> (4 * i + 16)) % 8 != 0);
        }
        w->log.clear();
      }
      const u32 key = st * 16 + sub;
      stay = key == last ? stay + 1 : 1;
      if (key != last) ++entered[st];
      last = key;
      if (key == 0x41) longest_hit = std::max(longest_hit, stay);
      if (key == 0x51) longest_dying = std::max(longest_dying, stay);
      const float dt = JitterDt(r);
      PPCContext ca = Ctx(dt), cb = Ctx(dt);
      g_w = &a;
      gen_sub_822CC4A8(ca, a.m.base());
      g_w = &b;
      sub_822CC4A8(cb, b.m.base());
      ++calls;
      Compare(seq * 1000 + call, "think at 60", st, sub, a, b, ca, cb);
    }
  }
  std::printf("at 60, think: %d calls equal; states 0-5 entered %d %d %d %d %d %d; longest hit %d calls, dying %d\n",
              calls, entered[0], entered[1], entered[2], entered[3], entered[4], entered[5], longest_hit,
              longest_dying);
  for (int n : entered) EXPECT(n > 50, "at 60: a state entered only %d times", n);
  // the speed goes from at most 250 to 20 by 5 a call; the clock from -6 to past 35 by at least 60/130 a call
  EXPECT(longest_hit > 20 && longest_hit <= 50, "at 60: a hit of %d calls", longest_hit);
  EXPECT(longest_dying > 20 && longest_dying <= 95, "at 60: %d calls of dying", longest_dying);
}

// The aim the same way: half the runs with a target that holds still for 80 calls, half with the random answers.
void Original60Aim() {
  std::mt19937 r(60602);
  World a, b;
  Setup(a);
  Setup(b);
  int calls = 0, held = 0;
  for (int seq = 0; seq < 400 && g_fail < 10; ++seq) {
    g_w = &a;
    Randomize(a, r);
    a.rng.seed(r());
    a.fixed = b.fixed = seq % 2 == 0;
    a.atan_answer = RandF(r, -3.14f, 3.14f);
    if (seq % 4 < 2) {
      hod::framestep::SetOriginalStepNow(false);
      for (int n = 1 + r() % 60; n > 0; --n) {
        PPCContext c = Ctx(1.0f / 144.0f);
        sub_822CD778(c, a.m.base());
      }
    }
    hod::framestep::SetOriginalStepNow(true);
    if (std::isnan(Fr(a.m, kObj + kAngle))) PutF(a, kObj + kAngle, 0.7f);
    b.m.CopyFrom(a.m);
    const u32 seed = r();
    a.rng.seed(seed);
    b.rng.seed(seed);
    a.junk = b.junk = 0;
    for (int call = 0; call < 400 && g_fail < 10; ++call) {
      if (call % 80 == 0) a.atan_answer = b.atan_answer = RandF(r, -3.14f, 3.14f);
      a.log.clear();
      b.log.clear();
      const float dt = JitterDt(r);
      PPCContext ca = Ctx(dt), cb = Ctx(dt);
      g_w = &a;
      gen_sub_822CD778(ca, a.m.base());
      g_w = &b;
      sub_822CD778(cb, b.m.base());
      ++calls;
      Compare(seq * 1000 + call, "aim at 60", 0, 0, a, b, ca, cb);
      const float ang = Fr(a.m, kObj + kAngle);
      if (a.fixed && call % 80 == 79) {  // (the last 0.05 can stay open by a rounding, in the game too)
        ++held;
        EXPECT(std::fabs(ang - a.atan_answer) < 0.0501, "at 60: the aim at %.5f, its target %.5f", ang,
               a.atan_answer);
      }
      if (std::isnan(ang))
        for (World* w : {&a, &b}) PutF(*w, kObj + kAngle, 0.7f);
    }
  }
  std::printf("at 60, aim: %d calls equal; %d held targets reached\n", calls, held);
}

// The setting changing 60 <-> 30 / 120 in the middle of a hit and of dying: both still end after about 36 frames.
void SwitchInTheMiddle() {
  std::mt19937 r(60603);
  World w;
  Setup(w);
  w.fixed = true;
  for (u32 st : {4u, 5u}) {
    float lo = 1e9f, hi = 0;
    for (int run = 0; run < 2000; ++run) {
      g_w = &w;
      Randomize(w, r);
      w.m.W32(kObj + kState, st);
      w.m.W32(kObj + kSub, 1);
      PutF(w, kObj + kSpeed, 200.0f);
      PutF(w, kObj + kClock, 0.0f);
      w.m.W32(kObj + 268, kList264 + 4);
      int fps = 60;
      float t = 0;
      while (t < 3.0f && w.m.R32(kObj + kState) == st && w.m.R32(kObj + kSub) == 1) {
        const float dt = SwitchingDt(r, fps);
        PPCContext c = Ctx(dt);
        w.log.clear();
        sub_822CC4A8(c, w.m.base());
        t += dt;
      }
      lo = std::min(lo, t * 60.0f);
      hi = std::max(hi, t * 60.0f);
    }
    std::printf("switching 60 / 30 / 120: state %u ends after %.1f to %.1f frames\n", st, lo, hi);
    EXPECT(lo >= 34.0f && hi <= 38.5f, "switching: state %u ended after %.1f to %.1f frames", st, lo, hi);
  }
}

}  // namespace

int main() {
  gen_harness::g_resolve = &TestResolve;
  Equivalence();
  RateChecks();
  Original60Think();
  Original60Aim();
  SwitchInTheMiddle();
  hod::framestep::SetOriginalStepNow(false);
  if (g_fail) {
    std::printf("FAILED: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: fs_peepingeye\n");
  return 0;
}
