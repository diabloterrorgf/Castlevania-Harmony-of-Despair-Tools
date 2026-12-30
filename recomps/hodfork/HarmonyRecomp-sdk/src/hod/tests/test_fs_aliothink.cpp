// openhod: Aliorumnas's think port (src/hod/ports/fs_aliothink.cpp) against the game's generated original
// (gen/fs_aliothink.inc), and its rate (framestep.h).
//
// Every function the think calls is a fake that records its call (the arguments the game passes, and the bytes of the
// buffers it is handed) and answers from the world's own random stream, so two worlds set up the same way give the
// same answers while their calls match. The position fake also leaves junk in r5-r7, so a port that set a register the
// game leaves alone (or the reverse) shows up in the next call's record.
//
// 1. Equivalence at frames = 1: random objects in every state and sub-state, online and offline; gen_sub_82332338 on
//    one memory, the port's Run(..., 1.0f) on a copy; the object, the lists and sprites, the cast object, the call
//    records and the registers the caller sees (r1, r3, f1, lr, r13-r31, f14-f31) must be identical.
// 2. Rate: the hook (sub_82332338, frames = dt * 60) at 1/30, 1/60 and 1/120: the death fade (and when it ends), the
//    attack's speed ramp and its slow-down, the hover's attack rolls (exact count).
#include "gen_harness.h"

#include <rex/ppc/fpu.h>
#include <rex/ppc/vmx.h>

#include <algorithm>
#include <cmath>
#include <random>
#include <set>
#include <string>

#include "../ports/framestep.h"
#include "../ports/fs_aliothink.h"

#define FAKES(X)                                                                                                      \
  X(sub_82232BA0) X(sub_822400E0) X(sub_82242A88) X(sub_8224EEB8) X(sub_8224F0F8) X(sub_82250AD8) X(sub_8225CEC0)    \
  X(sub_82271ED0) X(sub_82334420) X(sub_82334698) X(sub_82334790) X(sub_82334A50) X(sub_82334FB8) X(sub_82335718)    \
  X(sub_823357C0) X(sub_82340028) X(sub_823C2D80) X(sub_8243F6D0) X(sub_82440E68) X(sub_82440F20) X(sub_82441518)    \
  X(sub_82441B00) X(sub_82441F48) X(sub_82454930) X(sub_825993B0) X(sub_825C08C8) X(sub_825C0958) X(sub_82755380)    \
  X(sub_82755460)
#define DECL(n) extern "C" REX_FUNC(n);
FAKES(DECL)
#undef DECL

using rex::f32;
using rex::f64;
// The codegen now calls the collision redirect target in place of the game's probe (harmonyrecomp_hodcollision.toml).
extern "C" REX_FUNC(HodFloorProbe_Enemy);
#include "gen/fs_aliothink.inc"

// the hook (fs_aliothink.cpp built with HOD_PORT_TEST)
extern "C" REX_FUNC(sub_82332338);

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace at = hod::fs_aliothink;

namespace {

constexpr u32 kObj = 0x40000000, kObjSize = 0x11000;
constexpr u32 kVt = 0x41000000, kObjVt = kVt, kSprVt = kVt + 0x400, kCastVt = kVt + 0x800;
constexpr u32 kSpr = 0x42000000, kSprSize = 0x8000;
constexpr u32 kList264 = kSpr, kList248 = kSpr + 0x100;
constexpr u32 kSprites = kSpr + 0x1000;  // sprite i at + 0x100 * i, its inner at + 0x80
constexpr u32 kParts = kSpr + 0x2000;    // part i at + 0x40 * i
constexpr u32 kCast = 0x43000000, kCastSize = 0x1000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000, kSp = kStack + 0xF000;
constexpr u32 kZeroPair = 0x82931880, kFloorCheck = 0x8291D918;
// fake method addresses
constexpr u32 kM4 = 0x83000000, kM32 = 0x83000010, kM112 = 0x83000020, kM116 = 0x83000030, kM140 = 0x83000040,
              kM68 = 0x83000050, kM20 = 0x83000060;
// the object's fields
constexpr u32 kState = 0xF470, kPoint = 0xF47C, kSub = 0xF494, kTimer = 0xF498, kSpeed = 0xF4A4, kFade = 0xF4AC;

PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
const PPCRegister& GR(const PPCContext& c, int n) { return GR(const_cast<PPCContext&>(c), n); }

struct Rec {
  u32 fn;
  u64 a[8];
  u64 f[4];
  u32 m[4];  // words of a buffer the callee is handed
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
  float fixed_dx = 50.0f;
  u32 junk = 0;
};
World* g_w = nullptr;

u32 Draw() { return g_w->rng(); }

Rec& Record(u32 fn, PPCContext& c, int nargs, int nf, u32 mem = 0, int nm = 0) {
  Rec r{};
  r.fn = fn;
  for (int i = 0; i < nargs; ++i) r.a[i] = GR(c, 3 + i).u64;
  for (int i = 0; i < nf; ++i) r.f[i] = (&c.f1)[i].u64;
  for (int i = 0; i < nm; ++i) r.m[i] = g_w->m.R32(mem + 4 * i);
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
// a byte answer with junk above it (the game tests the low byte)
u64 Bool(u32 p) { return (Draw() % p == 0 ? 1u : 0u) | (Draw() % 2 ? 0x100u : 0u); }

// fake methods
void M4(PPCContext& c, u8*) { Record(kM4, c, 2, 0); }
void M32(PPCContext& c, u8*) { Record(kM32, c, 2, 0); }
void M112(PPCContext& c, u8*) { Record(kM112, c, 2, 0); }
void M140(PPCContext& c, u8*) { Record(kM140, c, 2, 0); }
void M68(PPCContext& c, u8*) { Record(kM68, c, 2, 0); }
void M20(PPCContext& c, u8*) { Record(kM20, c, 1, 0); }
void M116(PPCContext& c, u8*) {  // the flip
  Record(kM116, c, 1, 0);
  if (g_w->fixed) {
    c.r3.u64 = 1;
    return;
  }
  const u64 v[] = {0, 2, 1, 0x100000000ull, 0x100000002ull, 3};
  c.r3.u64 = v[Draw() % 6];
}

}  // namespace

PPCFunc* TestResolve(uint32_t guest) {
  switch (guest) {
    case kM4: return &M4;
    case kM32: return &M32;
    case kM112: return &M112;
    case kM116: return &M116;
    case kM140: return &M140;
    case kM68: return &M68;
    case kM20: return &M20;
    default: return nullptr;
  }
}

// ---- the game's functions the think calls (fakes)
extern "C" REX_FUNC(sub_82232BA0) {  // the cast object of a handle
  Record(0x82232BA0, ctx, 1, 0, ctx.r3.u32, 1);
  ctx.r3.u64 = g_w->fixed ? 0 : (Draw() % 4 == 0 ? 0x100000000ull : kCast);
}
extern "C" REX_FUNC(sub_822400E0) {  // its position into the buffer
  Record(0x822400E0, ctx, 4, 0);
  World& w = *g_w;
  float x = 100.0f, y = 50.0f;
  if (!w.fixed) {
    const float off[] = {-80.0f, -1.0f, 0.0f, 0.5f, 80.0f, 123.25f, -0.0f};
    x = Fr(w.m, kObj + 0xF474) + off[Draw() % 7];
    y = static_cast<float>(Draw() % 4000) * 0.37f - 300.0f;
  }
  PutF(w, ctx.r3.u32, x);
  PutF(w, ctx.r3.u32 + 4, y);
  ctx.r5.u64 = 0x5550000 + (++w.junk);
  ctx.r6.u64 = 0x6660000 + w.junk;
  ctx.r7.u64 = 0x7770000 + w.junk;
}
extern "C" REX_FUNC(sub_82242A88) { Record(0x82242A88, ctx, 2, 0); }
extern "C" REX_FUNC(sub_8224EEB8) {  // the target within a box
  // its arguments: r3, r4, r9, f1-f4 (it writes r8 before any read and never reads r5-r7)
  Rec& r = Record(0x8224EEB8, ctx, 2, 4, ctx.r3.u32, 2);
  r.a[2] = ctx.r9.u64;
  ctx.r3.u64 = g_w->fixed ? 0 : Bool(2);
}
extern "C" REX_FUNC(sub_8224F0F8) {  // the target within reach
  Record(0x8224F0F8, ctx, 6, 3, ctx.r3.u32, 2);
  ctx.r3.u64 = g_w->fixed ? 0 : Bool(2);
}
extern "C" REX_FUNC(sub_82250AD8) { Record(0x82250AD8, ctx, 3, 0); }
extern "C" REX_FUNC(sub_8225CEC0) { Record(0x8225CEC0, ctx, 5, 1); }
extern "C" REX_FUNC(sub_82271ED0) { Record(0x82271ED0, ctx, 4, 0, ctx.r4.u32, 2); }
extern "C" REX_FUNC(sub_82334420) { Record(0x82334420, ctx, 1, 0); }
extern "C" REX_FUNC(sub_82334698) {
  Record(0x82334698, ctx, 1, 0);
  ctx.r3.u64 = g_w->fixed ? 0 : (Draw() % 4) | (Draw() % 2 ? 0x500000000ull : 0);
}
extern "C" REX_FUNC(sub_82334790) {
  Record(0x82334790, ctx, 1, 0);
  ctx.r3.u64 = g_w->fixed ? 0 : Bool(2);
}
extern "C" REX_FUNC(sub_82334A50) {
  Record(0x82334A50, ctx, 1, 0);
  const u64 v[] = {0, 1, 7, 0x100000007ull};
  ctx.r3.u64 = g_w->fixed ? 0 : v[Draw() % 4];
}
extern "C" REX_FUNC(sub_82334FB8) { Record(0x82334FB8, ctx, 2, 0, ctx.r4.u32, 2); }
extern "C" REX_FUNC(sub_82335718) { Record(0x82335718, ctx, 2, 0); }
extern "C" REX_FUNC(sub_823357C0) { Record(0x823357C0, ctx, 2, 0); }
extern "C" REX_FUNC(sub_82340028) {  // (out, from, to): a vector; r3 = out
  Rec& r = Record(0x82340028, ctx, 3, 0, ctx.r4.u32, 2);
  World& w = *g_w;
  r.m[2] = w.m.R32(ctx.r5.u32);
  r.m[3] = w.m.R32(ctx.r5.u32 + 4);
  float x = w.fixed_dx, y = 0.0f;
  if (!w.fixed) {
    const float v[] = {0.0f, -0.0f, 3.0f, -7.5f, 9.99f, 12.0f, 1e-40f, 250.0f};
    x = v[Draw() % 8];
    y = v[Draw() % 8];
  }
  PutF(w, ctx.r3.u32, x);
  PutF(w, ctx.r3.u32 + 4, y);
}
// the floor at a point: the gen copy calls sub_823C2D80 (generated before the redirect), the port the redirect target
// harmonyrecomp_hodcollision.toml names; both reach this fake under one record id
extern "C" REX_FUNC(HodFloorProbe_Enemy);
extern "C" REX_FUNC(sub_823C2D80) { HodFloorProbe_Enemy(ctx, base); }
extern "C" REX_FUNC(HodFloorProbe_Enemy) {
  Record(0x823C2D80, ctx, 4, 0);
  const u64 v[] = {0, 5, 0xFFFFFFFFull, 0x80000000ull, 0x100000000ull};
  ctx.r3.u64 = g_w->fixed ? 0 : v[Draw() % 5];
}
extern "C" REX_FUNC(sub_8243F6D0) {  // online
  Record(0x8243F6D0, ctx, 0, 0);
  ctx.r3.u64 = g_w->fixed ? 0 : Bool(2);
}
extern "C" REX_FUNC(sub_82440E68) {
  Record(0x82440E68, ctx, 2, 0);
  ctx.r3.u64 = 0x1234500 + Draw() % 300;
  ctx.r4.u64 = 0x4440000 + Draw() % 7;
}
extern "C" REX_FUNC(sub_82440F20) {  // the net clock
  Record(0x82440F20, ctx, 0, 0);
  ctx.f1.f64 = static_cast<double>(Draw() % 100000) * 0.0013 + (Draw() % 2 ? 1e9 : 0.0);
}
extern "C" REX_FUNC(sub_82441518) {  // the message (r4 may be what sub_82440E68 left: read it only in the object)
  const u32 m = ctx.r4.u32;
  Record(0x82441518, ctx, 4, 0, m, m >= kObj && m < kObj + kObjSize - 12 ? 3 : 0);
}
extern "C" REX_FUNC(sub_82441B00) {
  Record(0x82441B00, ctx, 0, 0);
  ctx.r3.u64 = Bool(2);
}
extern "C" REX_FUNC(sub_82441F48) {
  Record(0x82441F48, ctx, 0, 0);
  ctx.r3.u64 = Bool(2);
}
extern "C" REX_FUNC(sub_82454930) {  // (out, in): a unit vector
  Record(0x82454930, ctx, 2, 0, ctx.r4.u32, 2);
  World& w = *g_w;
  float x = 1.0f, y = 0.0f;
  if (!w.fixed) {
    const float a = static_cast<float>(Draw() % 628) * 0.01f;
    x = std::cos(a);
    y = std::sin(a);
  }
  PutF(w, ctx.r3.u32, x);
  PutF(w, ctx.r3.u32 + 4, y);
}
extern "C" REX_FUNC(sub_825993B0) { Record(0x825993B0, ctx, 3, 0); }
extern "C" REX_FUNC(sub_825C08C8) {  // random in [r3, r4]
  Record(0x825C08C8, ctx, 3, 0);
  const u32 lo = ctx.r3.u32, hi = ctx.r4.u32;
  if (g_w->fixed) {
    ctx.r3.u64 = lo + 1;  // never 0: no attack
    return;
  }
  ctx.r3.u64 = (Draw() % 2) ? lo : lo + Draw() % (hi - lo + 1);
}
extern "C" REX_FUNC(sub_825C0958) {  // random in [f1, f2]
  Record(0x825C0958, ctx, 3, 2);
  const double lo = ctx.f1.f64, hi = ctx.f2.f64;
  ctx.f1.f64 = g_w->fixed ? 0.5 : lo + (hi - lo) * static_cast<double>(Draw() % 1000) / 999.0;
}
extern "C" REX_FUNC(sub_82755380) {
  Record(0x82755380, ctx, 0, 1);
  ctx.f1.f64 = std::sin(ctx.f1.f64);
}
extern "C" REX_FUNC(sub_82755460) {
  Record(0x82755460, ctx, 0, 1);
  ctx.f1.f64 = std::cos(ctx.f1.f64);
}

namespace {

void Setup(World& w) {
  w.m.Map(kObj, kObjSize);
  w.m.Map(kVt, 0x1000);
  w.m.Map(kSpr, kSprSize);
  w.m.Map(kCast, kCastSize);
  w.m.Map(kStack, kStackSize);
  w.m.Map(0x820F4000, 0x1000);
  w.m.Map(0x82102000, 0x2000);
  w.m.Map(0x821BD000, 0xA000);
  w.m.Map(0x821D7000, 0x9000);
  w.m.Map(0x821F8000, 0x2000);
  w.m.Map(kZeroPair & ~0xFFFu, 0x1000);
  w.m.Map(kFloorCheck & ~0xFFFu, 0x1000);
  // the game's constants (default_image.bin)
  const struct {
    u32 a;
    float v;
  } k[] = {{0x82102FDC, 1.0f},   {0x821030C8, -1.0f},  {0x821030C4, 0.0f},     {0x82103838, 0.5f},
           {0x82103B00, 10.0f},  {0x821BE748, 3.0f},   {0x821C070C, 4.0f},     {0x821C06C4, 0.4f},
           {0x821C67C8, 1.5f},   {0x821BD494, 25.0f},  {0x821BFA40, 0.05f},    {0x821BFA84, 30.0f},
           {0x821C4444, -50.0f}, {0x821C4464, 100.0f}, {0x821C0694, -200.0f},  {0x821C1240, 0.3f},
           {0x821D7AA4, 200.0f}, {0x821DDF30, 255.0f}, {0x821DE7D8, 102.0f},   {0x820F4E74, 1000.0f},
           {0x821DF71C, 0x1.921fb6p+0f}};
  for (const auto& c : k) PutF(w, c.a, c.v);
  const struct {
    u32 a;
    float v;
  } v4[] = {{0x821F8C30, -30.0f}, {0x821F8B20, 1.5f}, {0x821F8F10, 100.0f}, {0x821F89D0, 10.0f},
            {0x821F9790, 0.15f}};
  for (const auto& c : v4)
    for (int i = 0; i < 4; ++i) PutF(w, c.a + 4 * i, c.v);
  // vtables, lists, sprites, parts
  w.m.W32(kObj, kObjVt);
  w.m.W32(kObjVt + 68, kM68);
  w.m.W32(kSprVt + 4, kM4);
  w.m.W32(kSprVt + 32, kM32);
  w.m.W32(kSprVt + 112, kM112);
  w.m.W32(kSprVt + 116, kM116);
  w.m.W32(kSprVt + 140, kM140);
  w.m.W32(kCastVt + 20, kM20);
  w.m.W32(kCast, kCastVt);
  for (u32 i = 0; i < 16; ++i) {
    const u32 s = kSprites + 0x100 * i, p = kParts + 0x40 * i;
    w.m.W32(kList264 + 4 * i, s);
    w.m.W32(s, kSprVt);
    w.m.W32(s + 4, s + 0x80);
    w.m.W32(kList248 + 4 * i, p);
    w.m.W32(p, kSprVt);
  }
  w.m.W32(kObj + 264, kList264);
  w.m.W32(kObj + 268, kList264 + 12);
  w.m.W32(kObj + 248, kList248);
  w.m.W32(kObj + 252, kList248 + 40);
}

float Pick(std::mt19937& r, std::initializer_list<float> v) { return v.begin()[r() % v.size()]; }

// a random object (both worlds get the same bytes)
void Randomize(World& w, std::mt19937& r) {
  const u32 st[] = {0, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 4, 4, 4, 4, 4, 4, 5, 6, 6, 6, 7, 8, 0xFFFFFFFF};
  w.m.W32(kObj + kState, st[r() % 24]);
  const u32 subs[] = {0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 6, 0xFFFFFFFF};
  w.m.W32(kObj + kSub, subs[r() % 12]);
  PutF(w, kObj + kTimer, Pick(r, {0.0f, 0.4f, 0.5f, 0.51f, 0.99f, 1.0f, 1.01f, 1.49f, 1.5f, 1.51f, 3.0f,
                                  static_cast<float>(r() % 1000) / 333.0f}));
  PutF(w, kObj + kSpeed, Pick(r, {0.0f, 1.0f, -1.0f, 1.2f, 1.45f, 1.5f, -1.3f, 3.0f, 29.99f, 30.0f, 31.0f, -0.75f,
                                  static_cast<float>(static_cast<int>(r() % 700) - 100) / 13.0f}));
  PutF(w, kObj + kFade, Pick(r, {0.0f, 100.0f, 250.0f, 251.0f, 251.5f, 255.0f, 260.0f,
                                 static_cast<float>(r() % 3000) / 10.0f}));
  PutF(w, kObj + 96, static_cast<float>(r() % 2000) * 0.5f);
  PutF(w, kObj + 100, static_cast<float>(r() % 2000) * 0.5f);
  PutF(w, kObj + kPoint, static_cast<float>(r() % 2000) * 0.25f - 100.0f);
  PutF(w, kObj + kPoint + 4, static_cast<float>(r() % 2000) * 0.25f - 100.0f);
  PutF(w, kObj + 0xF484, Pick(r, {0.0f, 3.0f, -7.0f, 0.6f}));
  PutF(w, kObj + 0xF488, Pick(r, {0.0f, 4.0f, 9.0f, -0.8f}));
  PutF(w, kObj + 128, static_cast<float>(static_cast<int>(r() % 600) - 300));
  PutF(w, kObj + 132, static_cast<float>(static_cast<int>(r() % 800) - 400) * 0.75f);
  PutF(w, kObj + 0xF4B0, 17.0f);
  w.m.W32(kObj + 4, r());
  {
    const u32 id = r();
    w.m.W8(kObj + 552, static_cast<u8>(id >> 8));
    w.m.W8(kObj + 553, static_cast<u8>(id));
  }
  w.m.W32(kObj + 0xF49C, r() % 5);              // spawned
  w.m.W32(kObj + 0xF4BC, r() % 4);              // kind
  w.m.W32(kObj + 0xF4CC, 9);                    // spawn kind
  w.m.W32(kObj + 0xF4D4, 0x5000 + r() % 9);     // cast handle
  w.m.W32(kObj + 0xF4FC, r() % 3 == 0 ? 0 : 7 + r() % 2);
  w.m.W32(kObj + 0xF504, r() % 2);
  for (u32 a : {0xF4B4u, 0xF4B5u, 0xF4B6u, 0xF4B7u, 0xF4B8u, 0xF4CAu, 0xF4D0u, 0xF4F8u, 0xF4F9u, 0xF4FAu, 0xF4FBu})
    w.m.W8(kObj + a, r() % 2 ? 1 : 0);
  w.m.W8(kObj + 21, 1);
  // the cast object
  w.m.W32(kCast + 1648, r() % 6);
  w.m.W32(kCast + 1668, r() % 3 == 0 ? 0 : (r() % 2 ? 7 : 8));
  w.m.W8(kCast + 1636, r() % 2);
  // sprites and parts
  for (u32 i = 0; i < 4; ++i) {
    const u32 s = kSprites + 0x100 * i;
    w.m.W8(s + 74, r() % 3 == 0 ? 1 : 0);
    w.m.W32(s + 76, 0xABCD);
    const u32 frames[] = {0, 19, 20, 21, 24, 25, 26, 59, 60, 61, 100};
    w.m.W32(s + 0x80 + 20, r() % 4 == 0 ? r() % 130 : frames[r() % 11]);
  }
  const int nspr[] = {0, 1, 2, 3, 3, 3};
  w.m.W32(kObj + 268, kList264 + 4 * nspr[r() % 6]);
  const int nparts[] = {0, 1, 2, 3, 4, 9, 10, 12, 10, 12};
  w.m.W32(kObj + 252, kList248 + 4 * nparts[r() % 10]);
  w.m.W32(kFloorCheck, r() % 2 ? 0x1234 : 0);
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
  std::mt19937 r(13579);
  World a, b;
  Setup(a);
  Setup(b);
  const int kCases = 400000;
  int done = 0;
  std::vector<int> per_state(9, 0);
  std::vector<u32> fn_seen;
  int attacks = 0, faded = 0, casts_sent = 0, no_fade = 0, to_sub2 = 0, slowed = 0;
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
    gen_sub_82332338(ca, a.m.base());
    g_w = &b;
    at::Run(cb, b.m.base(), 1.0f);
    ++done;
    ++per_state[st < 8 ? st : 8];
    const u32 st2 = a.m.R32(kObj + kState), sub2 = a.m.R32(kObj + kSub);
    if (st == 1 && st2 == 2) ++attacks;
    if (st == 6 && st2 == 7) ++faded;
    if (st == 2 && sub == 1 && sub2 == 2) ++to_sub2;
    if (st == 2 && sub == 2 && sub2 == 3) ++slowed;
    bool fade_called = false;
    for (const Rec& rec : a.log) {
      if (std::find(fn_seen.begin(), fn_seen.end(), rec.fn) == fn_seen.end()) fn_seen.push_back(rec.fn);
      if (rec.fn == 0x82441518) ++casts_sent;
      if (rec.fn == 0x82334420) fade_called = true;
    }
    if (!fade_called) ++no_fade;
    std::string why;
    u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, kCast, kCastSize);
    if (!d) d = GuestMem::FirstDiff(a.m, b.m, kZeroPair & ~0xFFFu, 0x1000);
    EXPECT(d == 0, "case %d (state %u sub %u): memory differs at %08X (+%X): game %08X port %08X", i, st, sub, d,
           d - kObj, a.m.R32(d & ~3u), b.m.R32(d & ~3u));
    EXPECT(a.log.size() == b.log.size(), "case %d (state %u sub %u): %zu calls in the game, %zu in the port", i, st,
           sub, a.log.size(), b.log.size());
    for (size_t j = 0; j < a.log.size() && j < b.log.size(); ++j)
      if (!(a.log[j] == b.log[j])) {
        const Rec &x = a.log[j], &y = b.log[j];
        EXPECT(false,
               "case %d (state %u sub %u): call %zu differs: game %08X (%llX %llX %llX %llX %llX %llX f %llX %llX "
               "m %X %X) port %08X (%llX %llX %llX %llX %llX %llX f %llX %llX m %X %X)",
               i, st, sub, j, x.fn, (unsigned long long)x.a[0], (unsigned long long)x.a[1],
               (unsigned long long)x.a[2], (unsigned long long)x.a[3], (unsigned long long)x.a[4],
               (unsigned long long)x.a[5], (unsigned long long)x.f[0], (unsigned long long)x.f[1], x.m[0], x.m[1],
               y.fn, (unsigned long long)y.a[0], (unsigned long long)y.a[1], (unsigned long long)y.a[2],
               (unsigned long long)y.a[3], (unsigned long long)y.a[4], (unsigned long long)y.a[5],
               (unsigned long long)y.f[0], (unsigned long long)y.f[1], y.m[0], y.m[1]);
        break;
      }
    EXPECT(SameRegs(ca, cb, why), "case %d (state %u sub %u): register %s differs", i, st, sub, why.c_str());
  }
  std::printf("equivalence: %d cases (states 0-7/other: %d %d %d %d %d %d %d %d %d), %zu of the 29 callees + 7 "
              "methods reached; hover attacks %d, death fades ended %d, net messages %d, returns without the fade %d, "
              "attack arrivals %d, slow-downs ended %d\n",
              done, per_state[0], per_state[1], per_state[2], per_state[3], per_state[4], per_state[5],
              per_state[6], per_state[7], per_state[8], fn_seen.size(), attacks, faded, casts_sent, no_fade, to_sub2,
              slowed);
  EXPECT(fn_seen.size() == 36, "only %zu callees reached", fn_seen.size());
  EXPECT(attacks > 0 && faded > 0 && casts_sent > 0 && no_fade > 0 && to_sub2 > 0 && slowed > 0,
         "a branch not reached");
}

// ---- 2. the rate
struct RateRun {
  float speed = 0, fade = 0;
  int rolls = 0;
  float changed_at = -1;  // when the state or sub-state first changed
  u32 state = 0, sub = 0;
};

RateRun Rate(int fps, float seconds, u32 state, u32 sub, float speed0, float timer0 = 0.0f) {
  World w;
  Setup(w);
  g_w = &w;
  w.fixed = true;
  w.m.W32(kObj + kState, state);
  w.m.W32(kObj + kSub, sub);
  PutF(w, kObj + kTimer, timer0);
  PutF(w, kObj + kSpeed, speed0);
  PutF(w, kObj + kFade, 0.0f);
  w.m.W8(kObj + 0xF4B4, 1);
  w.m.W8(kObj + 0xF4CA, 1);
  for (u32 i = 0; i < 4; ++i) w.m.W8(kSprites + 0x100 * i + 74, 1);
  RateRun out;
  const float dt = 1.0f / static_cast<float>(fps);
  const int n = static_cast<int>(std::lround(seconds * fps));
  float t = 0;
  for (int i = 0; i < n; ++i) {
    PPCContext c = Ctx(dt);
    w.log.clear();
    sub_82332338(c, w.m.base());
    t += dt;
    for (const Rec& rec : w.log)
      if (rec.fn == 0x825C08C8 && rec.a[0] == 0 && rec.a[1] == 80) ++out.rolls;
    if (out.changed_at < 0 && (w.m.R32(kObj + kState) != state || w.m.R32(kObj + kSub) != sub)) out.changed_at = t;
  }
  out.speed = Fr(w.m, kObj + kSpeed);
  out.fade = Fr(w.m, kObj + kFade);
  out.state = w.m.R32(kObj + kState);
  out.sub = w.m.R32(kObj + kSub);
  return out;
}

void RateChecks() {
  const float kFrame = 1.0f / 60.0f + 1e-4f;
  // the death fade (state 6 sub 1): += 4 a frame; 120 after 0.5 s, gone (state 7) after 64 frames
  {
    const RateRun f60 = Rate(60, 0.5f, 6, 1, 0.0f), d60 = Rate(60, 1.5f, 6, 1, 0.0f);
    EXPECT(std::fabs(f60.fade - 120.0f) < 1e-3f && d60.state == 7 && std::fabs(d60.changed_at - 64.0f / 60.0f) < 1e-3f,
           "60 FPS: fade %.3f, state %u at %.4f", f60.fade, d60.state, d60.changed_at);
    for (int fps : {30, 120}) {
      const RateRun f = Rate(fps, 0.5f, 6, 1, 0.0f), d = Rate(fps, 1.5f, 6, 1, 0.0f);
      std::printf("death fade  %3d FPS: fade after 0.5 s %.4f (60: %.4f), gone at %.4f s (60: %.4f)\n", fps, f.fade,
                  f60.fade, d.changed_at, d60.changed_at);
      EXPECT(std::fabs(f.fade - f60.fade) < 1e-3f, "%d FPS: fade %.4f, 60 FPS %.4f", fps, f.fade, f60.fade);
      EXPECT(d.state == 7 && std::fabs(d.changed_at - d60.changed_at) <= kFrame, "%d FPS: gone at %.4f, 60 FPS %.4f",
             fps, d.changed_at, d60.changed_at);
    }
  }
  // the attack's flight (state 2 sub 1, the point 50 px away): speed += 0.05 a frame; 0.6 after 0.2 s, 1.5 (the cap)
  // after 0.6 s
  {
    const RateRun s60 = Rate(60, 0.2f, 2, 1, 0.0f), c60 = Rate(60, 0.6f, 2, 1, 0.0f);
    EXPECT(std::fabs(s60.speed - 0.6f) < 1e-4f && c60.speed == 1.5f && s60.sub == 1, "60 FPS: speed %.5f / %.5f",
           s60.speed, c60.speed);
    for (int fps : {30, 120}) {
      const RateRun s = Rate(fps, 0.2f, 2, 1, 0.0f), c = Rate(fps, 0.6f, 2, 1, 0.0f);
      std::printf("attack ramp %3d FPS: speed after 0.2 s %.5f (60: %.5f), after 0.6 s %.5f (60: %.5f)\n", fps,
                  s.speed, s60.speed, c.speed, c60.speed);
      EXPECT(std::fabs(s.speed - s60.speed) < 1e-4f, "%d FPS: speed %.5f, 60 FPS %.5f", fps, s.speed, s60.speed);
      EXPECT(c.speed == 1.5f, "%d FPS: speed %.5f at the cap", fps, c.speed);
    }
  }
  // the slow-down (state 2 sub 2) from 10 and from -10: -= / += 0.5 a frame into [-1, 1], then sub-state 3
  for (float v0 : {10.0f, -10.0f}) {
    const RateRun s60 = Rate(60, 0.5f, 2, 2, v0);
    EXPECT(std::fabs(s60.changed_at - 19.0f / 60.0f) < 1e-3f, "60 FPS: slowed at %.4f", s60.changed_at);
    for (int fps : {30, 120}) {
      const RateRun s = Rate(fps, 0.5f, 2, 2, v0);
      std::printf("slow-down   %3d FPS (from %+.0f): in the window at %.4f s (60: %.4f)\n", fps, v0, s.changed_at,
                  s60.changed_at);
      EXPECT(s.changed_at > 0 && std::fabs(s.changed_at - s60.changed_at) <= kFrame, "%d FPS: slowed at %.4f, 60 %.4f",
             fps, s.changed_at, s60.changed_at);
    }
  }
  // the hover's attack rolls (state 1; the timer starts at 1/240 s, so no call lands on a frame boundary): one a frame
  {
    const RateRun h60 = Rate(60, 1.0f, 1, 0, 0.0f, 1.0f / 240.0f);
    EXPECT(h60.rolls == 60 && h60.state == 1, "60 FPS: %d rolls, state %u", h60.rolls, h60.state);
    for (int fps : {30, 120}) {
      const RateRun h = Rate(fps, 1.0f, 1, 0, 0.0f, 1.0f / 240.0f);
      std::printf("hover rolls %3d FPS: %d in 1 s (60: %d), speed %.4f (60: %.4f)\n", fps, h.rolls, h60.rolls,
                  h.speed, h60.speed);
      EXPECT(h.rolls == h60.rolls, "%d FPS: %d rolls, 60 FPS %d", fps, h.rolls, h60.rolls);
      EXPECT(std::fabs(h.speed - h60.speed) < 1e-3f, "%d FPS: speed %.4f, 60 FPS %.4f", fps, h.speed, h60.speed);
    }
  }
}

// a measured frame time at the setting 60: jitter from 1/130 s to the game's cap, some exactly 59.94 Hz or 30 Hz
double JitterDt(std::mt19937& r) {
  const u32 k = r() % 6;
  if (k == 0) return 1.0 / 59.94;
  if (k == 1) return static_cast<double>(1.0f / 30.0f);
  const double lo = 1.0 / 130.0, hi = 2.0 / 59.94;
  return static_cast<double>(static_cast<float>(lo + (hi - lo) * (r() % 100001) / 100000.0));
}

// what the rest of the game does to the object between two calls
void Restart(World& w, std::mt19937& r) {
  const u32 st[] = {0, 1, 2, 2, 3, 4, 4, 6};
  w.m.W32(kObj + kState, st[r() % 8]);
  w.m.W32(kObj + kSub, 0);
  PutF(w, kObj + kTimer, 0.0f);
}
void Around(World& w, std::mt19937& r) {
  const u32 st = w.m.R32(kObj + kState), k = r(), s1 = kSprites + 0x100;
  if (k % 8 == 0) w.m.W8(s1 + 74, w.m.R8(s1 + 74) ? 0 : 1);          // the animation ends / a new one runs
  w.m.W32(s1 + 0x80 + 20, (w.m.R32(s1 + 0x80 + 20) + 1) % 130);      // its frame
  if (k % 11 == 1) w.m.W32(kCast + 1648, (k >> 8) % 6);              // the cast object
  if (k % 53 == 2) w.m.W8(kObj + 0xF4B6 + (k >> 8) % 3, (k >> 12) % 2);
  if (k % 61 == 3) w.m.W8(kObj + 0xF4F9 + (k >> 8) % 3, 1);          // a net answer
  if (k % 331 == 4) {                                                // dead
    w.m.W32(kObj + kState, 6);
    w.m.W32(kObj + kSub, 0);
  }
  if (k % 397 == 5 || ((st == 5 || st >= 7) && k % 5 == 0)) Restart(w, r);
}

// The same call on both worlds, the game's own code and the hook; false at the first difference.
bool SameCall(World& a, World& b, double dt, int seq, int call) {
  const u32 st = a.m.R32(kObj + kState), sub = a.m.R32(kObj + kSub);
  const int failed = g_fail;
  a.log.clear();
  b.log.clear();
  PPCContext ca = Ctx(dt), cb = Ctx(dt);
  g_w = &a;
  gen_sub_82332338(ca, a.m.base());
  g_w = &b;
  sub_82332338(cb, b.m.base());
  const u32 d = [&] {
    u32 x = GuestMem::FirstDiff(a.m, b.m, kObj, kObjSize);
    if (!x) x = GuestMem::FirstDiff(a.m, b.m, kSpr, kSprSize);
    if (!x) x = GuestMem::FirstDiff(a.m, b.m, kCast, kCastSize);
    if (!x) x = GuestMem::FirstDiff(a.m, b.m, kZeroPair & ~0xFFFu, 0x1000);
    return x;
  }();
  EXPECT(d == 0, "at 60: sequence %d call %d (dt %.5f, state %u sub %u): memory differs at %08X (+%X): game %08X port %08X",
         seq, call, dt, st, sub, d, d - kObj, a.m.R32(d & ~3u), b.m.R32(d & ~3u));
  EXPECT(a.log == b.log, "at 60: sequence %d call %d (dt %.5f, state %u sub %u): the calls differ (%zu / %zu)", seq, call,
         dt, st, sub, a.log.size(), b.log.size());
  std::string why;
  EXPECT(SameRegs(ca, cb, why), "at 60: sequence %d call %d (dt %.5f, state %u sub %u): register %s differs", seq, call,
         dt, st, sub, why.c_str());
  return g_fail == failed;
}

// ---- 3. at the setting 60 (SetOriginalStep): the hook against the game's own code over long runs of one object, with a
// jittering frame time. Every third run starts from an object the scaled step (30 or 120 FPS) has left.
void At60() {
  std::mt19937 r(606060);
  World a, b;
  Setup(a);
  Setup(b);
  std::set<std::pair<u32, u32>> seen;
  int calls = 0, changes = 0;
  const int kRuns = 240, kCalls = 500;
  for (int seq = 0; seq < kRuns && g_fail < 10; ++seq) {
    Randomize(a, r);
    Restart(a, r);
    a.rng.seed(r());
    a.junk = b.junk = 0;
    if (seq % 3 == 0) {  // the player changes the frame rate setting to 60 in the middle
      const double dt = seq % 2 ? static_cast<double>(1.0f / 30.0f) : static_cast<double>(1.0f / 120.0f);
      hod::framestep::SetOriginalStepNow(false);
      g_w = &a;
      for (int i = 5 + static_cast<int>(r() % 60); i > 0; --i) {
        Around(a, r);
        PPCContext c = Ctx(dt);
        sub_82332338(c, a.m.base());
      }
    }
    b.m.CopyFrom(a.m);
    b.rng = a.rng;
    b.junk = a.junk;
    hod::framestep::SetOriginalStepNow(true);
    for (int i = 0; i < kCalls; ++i) {
      std::mt19937 same = r;  // the same changes around it in both worlds
      Around(a, r);
      Around(b, same);
      const std::pair<u32, u32> at{a.m.R32(kObj + kState), a.m.R32(kObj + kSub)};
      seen.insert(at);
      if (!SameCall(a, b, JitterDt(r), seq, i)) break;
      ++calls;
      if (at != std::pair<u32, u32>{a.m.R32(kObj + kState), a.m.R32(kObj + kSub)}) ++changes;
    }
  }
  hod::framestep::SetOriginalStepNow(false);
  std::printf("at 60: %d calls in %d runs the same as the game's, %zu state / sub-state pairs, %d changes of state\n",
              calls, kRuns, seen.size(), changes);
  EXPECT(seen.size() >= 16 && changes > 2000, "at 60: only %zu pairs, %d changes", seen.size(), changes);
}

// The setting changed between 60 and 30 / 120 in the middle of a state, after each number of calls: the state still ends,
// at most 3 frames of 60 FPS off.
void SwitchChecks() {
  struct {
    u32 st, sub;
    float speed;
    const char* what;
  } const k[] = {{6, 1, 0.0f, "death fade"}, {2, 2, 10.0f, "slow-down"}, {2, 2, -9.75f, "slow-down -"}};
  for (const auto& c : k)
    for (int fps : {30, 120}) {
      auto run = [&](int at, bool first_60) {  // the seconds the sub-state lasts; `at`: the call the setting changes at
        static World w;
        static bool ready = (Setup(w), true);
        (void)ready;
        g_w = &w;
        w.fixed = true;
        w.m.W32(kObj + kState, c.st);
        w.m.W32(kObj + kSub, c.sub);
        PutF(w, kObj + kTimer, 0.0f);
        PutF(w, kObj + kSpeed, c.speed);
        PutF(w, kObj + kFade, 0.0f);
        float t = 0;
        for (int i = 0; i < 2000; ++i) {
          if (w.m.R32(kObj + kState) != c.st || w.m.R32(kObj + kSub) != c.sub) return t;
          const bool sixty = (i < at) == first_60;
          hod::framestep::SetOriginalStepNow(sixty);
          const float dt = 1.0f / static_cast<float>(sixty ? 60 : fps);
          PPCContext x = Ctx(dt);
          w.log.clear();
          sub_82332338(x, w.m.base());
          t += dt;
        }
        return 1e9f;
      };
      const float t60 = run(1 << 30, true);
      float worst = 0;
      for (int at = 0; at < 130; ++at)
        for (bool first_60 : {true, false}) worst = std::max(worst, std::fabs(run(at, first_60) - t60));
      std::printf("switch 60 / %3d FPS: %-11s %.4f s at 60, at most %.4f s off\n", fps, c.what, t60, worst);
      EXPECT(worst <= 3.0f / 60.0f + 1e-3f, "switch 60 / %d FPS: %s off by %.4f s", fps, c.what, worst);
    }
  hod::framestep::SetOriginalStepNow(false);
}

}  // namespace

int main() {
  gen_harness::g_resolve = &TestResolve;
  Equivalence();
  RateChecks();
  At60();
  SwitchChecks();
  if (g_fail) {
    std::printf("FAILED: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: fs_aliothink\n");
  return 0;
}
