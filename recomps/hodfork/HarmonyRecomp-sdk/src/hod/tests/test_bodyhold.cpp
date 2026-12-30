// openhod: attack_speed and the first frame a motion holds (features.h behaviour_body_rate on 82449C30;
// B-fork-attack-speed-alucard-charged-freeze). The game's own functions in the game's own order on fake guest memory:
// each frame the player's update 824470B8 (its busy question 8244D340 included), the step after it 824474D8 (it counts the
// hold down) and the draw's 82449C30, which takes the hold over from the module; and Alucard's module enters the charged
// sword special (his state 39, 830150C8). So the test has what a stand-in for 82449C30 hid: the hold is set one frame
// before the special counts as an attack.
#include "gen_harness.h"

#include <algorithm>
#include <atomic>
#include <cmath>

// ---- the game's functions
#define GPRLR(n)                                                                                                 \
  extern "C" REX_FUNC(__savegprlr_##n) {                                                                         \
    PPCRegister* const r[] = {&ctx.r27, &ctx.r28, &ctx.r29, &ctx.r30, &ctx.r31};                                 \
    for (int i = n; i < 32; ++i) REX_STORE_U64(ctx.r1.u32 - 8 * (33 - i), r[i - 27]->u64);                       \
  }                                                                                                              \
  extern "C" REX_FUNC(__restgprlr_##n) {                                                                         \
    PPCRegister* const r[] = {&ctx.r27, &ctx.r28, &ctx.r29, &ctx.r30, &ctx.r31};                                 \
    for (int i = n; i < 32; ++i) r[i - 27]->u64 = REX_LOAD_U64(ctx.r1.u32 - 8 * (33 - i));                       \
  }
GPRLR(27)
GPRLR(28)
#undef GPRLR
// what they call and this test does not need: nothing happens, the answer is 0
#define NOTHING(name) \
  extern "C" REX_FUNC(name) { (void)base; ctx.r3.u64 = 0; }
NOTHING(sub_82227480) NOTHING(sub_8224AE48) NOTHING(sub_823D4098) NOTHING(sub_823D71F8) NOTHING(sub_8243F6D0)
NOTHING(sub_82448100) NOTHING(sub_82448A58) NOTHING(sub_82448C70) NOTHING(sub_8244A350) NOTHING(sub_8244B018)
NOTHING(sub_8244CE88) NOTHING(sub_8244D6E8) NOTHING(sub_8244DB98) NOTHING(sub_8244E608) NOTHING(sub_8244EAB0)
NOTHING(sub_8244ECE0) NOTHING(sub_82450860) NOTHING(sub_82450C88) NOTHING(sub_82450FA8) NOTHING(sub_82452F48)
NOTHING(sub_82453918) NOTHING(sub_82453960) NOTHING(sub_82453A90) NOTHING(sub_824553F0) NOTHING(sub_824556B8)
NOTHING(sub_82455910) NOTHING(sub_82455AD0) NOTHING(sub_82458448) NOTHING(sub_8245A1E8) NOTHING(sub_82463A68)
NOTHING(sub_82464870) NOTHING(sub_825FC588) NOTHING(sub_8301CA60)
#undef NOTHING
extern "C" {
REX_FUNC(sub_82447D40);   // the module's update (below)
REX_FUNC(sub_8301CC38);   // the module asks for its weapon (below)
REX_FUNC(sub_8244A250) { (void)base; ctx.r3.u64 = ctx.r4.u32 & 0xFF; }   // a motion's animation
}
inline void HodHook_player_net_pre(PPCRegister&) {}   // (our hooks inside 824470B8: the online position)
inline void HodHook_player_net_nudge(PPCRegister&) {}
#include "gen/weapon_hold.inc"
#include "gen/weapon_hold_alucard.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;

// ---- what the cut functions of features.h call
static double g_k = 1;
namespace hub {
struct Next {
  void operator()(void* c, uint8_t* b) const { gen_sub_82449C30(*static_cast<PPCContext*>(c), b); }
};
}  // namespace hub
namespace gc {
static uint32_t rd(uint8_t* base, uint32_t a) { return REX_LOAD_U32(a); }
static float rdf(uint8_t* base, uint32_t a) {
  const uint32_t v = REX_LOAD_U32(a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
static void wrf(uint8_t* base, uint32_t a, float f) {
  uint32_t v;
  std::memcpy(&v, &f, 4);
  REX_STORE_U32(a, v);
}
static uint32_t player_of(uint8_t* b, uint32_t o) { return o ? rd(b, o + 2340) : 0; }
}  // namespace gc
namespace hubcore {
static bool block_ok(uint8_t*, uint32_t a, uint32_t) { return a != 0; }
static uint8_t rd8(uint8_t* b, uint32_t a) { return b[a]; }
}  // namespace hubcore
namespace charhost {
struct Template {};
static int action_state(const Template&) { return 53; }
}  // namespace charhost
static uint64_t reg(void* c, int) { return static_cast<PPCContext*>(c)->r3.u64; }
static double behaviour_attack_k(uint32_t) { return g_k; }
static const ::charhost::Template* behaviour_tmpl_quiet(uint8_t*, uint32_t) { return nullptr; }
#include "test_bodyhold_cut.inc"

namespace {
constexpr u32 kEntity = 0x40000000, kCtrl = 0x40010000, kState = 0x40011000, kStats = 0x40012000, kSprite = 0x40013000,
              kVt = 0x40014000, kItems = 0x40016000, kItem = 0x40017000, kItemVt = 0x40018000, kManager = 0x40019000,
              kTable = 0x4001A000, kStack = 0x4FFF0000, kFn = 0x50000000, kItemHandle = 0x00010004;
constexpr float kHold = 0.7f;
bool g_enter, g_weapon;   // the special starts in this update; its weapon is in use
enum Fake : u32 { kZero, kField, kFieldF = kField + 0x1000, kBusySet = kFieldF + 0x1000, kNone, kDone };
u32 g_field;

extern "C" {
REX_FUNC(f_zero) { (void)base; ctx.r3.u64 = 0; ctx.f1.f64 = 0; }
REX_FUNC(f_word) { ctx.r3.u64 = REX_LOAD_U32(ctx.r3.u32 + g_field); }
REX_FUNC(f_byte) { ctx.r3.u64 = REX_LOAD_U8(ctx.r3.u32 + g_field); }
REX_FUNC(f_float) { ctx.f1.f64 = gc::rdf(base, ctx.r3.u32 + g_field); }
REX_FUNC(f_restarted) { REX_STORE_U8(ctx.r3.u32 + 7, 0); }   // entry 221: the request is taken
REX_FUNC(f_busy) { REX_STORE_U8(ctx.r3.u32 + 597, ctx.r4.u8); }   // entry 113
REX_FUNC(f_none) { (void)base; ctx.r3.s64 = -1; }
REX_FUNC(f_weapon_done) { (void)base; ctx.r3.u64 = g_weapon ? 0 : 1; }   // the weapon's entry 21
}
PPCFunc* Resolve(u32 g) {   // the module's entries by their byte offset, each the plain getter it is in all modules
  if (g == kFn + 0x2000) return &f_weapon_done;
  switch (g - kFn) {
    case 872: g_field = 584; return &f_word;    // 218 the motion
    case 880: g_field = 7; return &f_byte;      // 220 start it again
    case 884: return &f_restarted;
    case 904: g_field = 12; return &f_float;    // 226 the rate
    case 912: g_field = 36; return &f_float;    // 228 the hold
    case 452: return &f_busy;
    case 1112: return &f_none;                  // 278 no voice left
  }
  return &f_zero;
}
}  // namespace

extern "C" REX_FUNC(sub_82447D40) {
  (void)ctx;
  if (!g_enter) return;
  g_enter = false;
  PPCContext c = NewContext(kStack - 0x4000);
  c.r3.u64 = kState;
  REX_STORE_U32(kCtrl + 572, 39);
  gen_sub_830150C8(c, base);
}
extern "C" REX_FUNC(sub_8301CC38) { (void)ctx; (void)base; g_weapon = true; }

namespace {
struct Shown {
  double body = 0, sword = 0;   // seconds the body's motion and the sword's swing stand still
  bool late = false;            // the hold was set before the special counted as an attack
  double rate = 0;              // the body's rate after it
};
// The special, from the update that enters it on. hook: 82449C30 through behaviour_body_rate
Shown Special(double k, bool hook, double fps, u32 motion_before = 2) {
  GuestMem m;
  m.Map(kEntity, 0x20000);
  m.Map(kStack - 0x8000, 0x9000);
  for (u32 a : {0x82102000u, 0x82103000u, 0x821CA000u, 0x821CB000u, 0x8291D000u, 0x83002000u, 0x83003000u}) m.Map(a, 0x1000);
  u8* b = m.base();
  gc::wrf(b, 0x82100000 + 12252, 1.0f);        // 82449C30's rates: 1 at +0, 0 at +232
  gc::wrf(b, 0x83000000 + 8684, 1.0f);         // the module's: 1, the hold, 0, -1
  gc::wrf(b, 0x83000000 + 8684 - 128, kHold);
  gc::wrf(b, 0x83000000 + 11632 + 4, -1.0f);
  m.W32(0x821D0000 - 23312, 0), m.W32(0x821D0000 - 23312 + 4, 1);   // 8244D340's two weapon slots
  m.W32(0x82920000 - 9744, kManager);
  m.W32(kManager + 172, kTable);
  m.W32(kTable + ((kItemHandle << 4) & 0xFFFF0), kItemHandle);
  m.W32(kTable + ((kItemHandle << 4) & 0xFFFF0) + 4, kItem);
  m.W32(kItems + 80, kItemHandle);
  m.W32(kItem, kItemVt), m.W32(kItemVt + 84, kFn + 0x2000);
  for (u32 i = 0; i < 0x480; i += 4) m.W32(kVt + i, kFn + i);
  m.W32(kEntity + 44, kSprite);
  m.W32(kEntity + 56, motion_before);
  m.W32(kEntity + 2340, kCtrl);
  m.W8(kEntity + 2321, 1);
  m.W32(kEntity + 2352, 1);        // this PC's player
  m.W32(kEntity + 2476, 6);
  m.W32(kEntity + 2504, kItems);
  m.W32(kCtrl, kVt);
  m.W32(kCtrl + 364, 8);           // the special
  m.W32(kCtrl + 584, motion_before);
  m.W32(kCtrl + 608, 6);           // no attack
  gc::wrf(b, kCtrl + 12, 1.0f);
  m.W32(kState + 4, kCtrl), m.W32(kState + 8, kStats);

  g_k = k, g_weapon = false, g_enter = false;
  const double dt = 1 / fps;
  const auto call = [&](PPCFunc* f) {
    PPCContext c = NewContext(kStack);
    c.r3.u64 = kEntity, c.f1.f64 = dt;
    f(c, b);
  };
  Shown out;
  double sword = -1;   // what the swing still waits (its own update, 8246FEB0: k x faster while he attacks)
  bool body = false;
  for (int i = 0; i < 400; ++i) {
    if (i == 5) g_enter = true;
    call(&gen_sub_824470B8);
    if (sword > 0) sword -= dt * (behaviour_attacking(b, kCtrl) ? k : 1), out.sword += dt;
    if (g_weapon && sword == -1) sword = kHold;
    call(&gen_sub_824474D8);
    PPCContext c = NewContext(kStack);
    c.r3.u64 = kEntity;
    if (hook) behaviour_body_rate(hub::Next{}, &c, b);
    else gen_sub_82449C30(c, b);
    const float rate = gc::rdf(b, kSprite + 32);
    if (i == 5) out.late = gc::rdf(b, kEntity + 84) == kHold && !behaviour_attacking(b, kCtrl), body = true;
    if (body && rate == 0) out.body += dt;
    if (body && rate > 0) body = false, out.rate = rate;
  }
  return out;
}
}  // namespace

int main() {
  gen_harness::g_resolve = &Resolve;
  for (double fps : {60.0, 120.0}) {
    const double frame = 1 / fps;
    const Shown native = Special(1, false, fps);
    EXPECT(native.late, "the special counts as an attack at once: the test does not show the fault");
    EXPECT(std::fabs(native.body - kHold) <= 1.5 * frame && native.rate == 1, "the game's own: %.3f s", native.body);
    EXPECT(Special(2, false, fps).body == native.body, "without the hook");
    for (double k : {0.5, 0.75, 1.0, 1.25, 1.5, 2.0}) {
      const Shown r = Special(k, true, fps);
      EXPECT(std::fabs(r.body - kHold / k) <= 2.5 * frame, "%g fps, speed %g: the body waits %.3f s, not %.3f", fps, k, r.body, kHold / k);
      EXPECT(std::fabs(r.body - r.sword) <= 2.5 * frame, "%g fps, speed %g: the body waits %.3f s, the sword %.3f", fps, k, r.body, r.sword);
      EXPECT(r.rate == static_cast<float>(k), "speed %g: the body goes on at %g", k, r.rate);
    }
  }
  std::printf("test_bodyhold: %s\n", g_fail ? "FAILED" : "ok");
  return g_fail ? 1 : 0;
}
