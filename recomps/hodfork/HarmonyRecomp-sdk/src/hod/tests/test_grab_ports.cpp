// OpenHoD: the game functions that know a held or thrown enemy (src/hod/grab/grab_ports.cpp, ports/grab_think.inc,
// ports/lr_base_update.inc), against the game's generated originals (gen/grab_ports.inc).
//
// 1. Nobody grabs: the base think and the base update on the same random enemy give the same memory (stack included),
//    the same registers and the same calls as the originals. The same with another enemy held (the step says no).
// 2. This enemy held: the update makes no call after the pending damage; the think makes neither the class's think nor
//    the collision, and still places the sprites and asks the touch query.
// 3. The shape registration and the hit, the two routed functions: passed on untouched with nobody held or no strike;
//    a held enemy's shapes cannot hurt, a refused hit is answered as a repeated one.
// 4. Brauner's waiting state (gen/grab_brauner.inc, the game's own): in the air he falls through the floor; put down by a
//    grab he keeps his height; on a floor, in its first step and for every other Brauner it is the game's, bit for bit.
// 5. The Puppet Master's chooser (gen/grab_puppet.inc, the game's own): above 3/4 health he never flies to a maiden; put
//    down by a grab he does, once for each he picks; never grabbed it is the game's, bit for bit.
//
// Every callee is a fake: it notes its registers and leaves deterministic garbage in the volatile ones. Memory is
// filled with addresses inside it, so whatever the code follows stays mapped.
#include "gen_harness.h"

#include <random>
#include <string>
#include <vector>

#include "../grab/grab_game.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
using rex::ppc::simd::kVectorMaskL;

namespace {
constexpr u32 kImage = 0x82000000, kImageSize = 0xA00000;
constexpr u32 kHeap = 0x40000000, kHeapSize = 0x40000;   // the enemy, then the soup
constexpr u32 kObj = kHeap + 0x1000, kSoup = kHeap + 0x20000;
constexpr u32 kEnemyVt = 0x82800000, kPartVt = 0x82801000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x20000;

struct Note {
  u32 id;
  u64 r[8];
  u64 f1;
  bool operator==(const Note&) const = default;
};
std::vector<Note> g_calls;
u32 g_seed = 0;
bool g_think_false = false;   // 82242798 (art loading) answers no

void Fake(u32 id, PPCContext& ctx, bool pointer = false) {
  Note n{id, {ctx.r3.u64, ctx.r4.u64, ctx.r5.u64, ctx.r6.u64, ctx.r7.u64, ctx.r8.u64, ctx.r9.u64, ctx.r10.u64}, ctx.f1.u64};
  g_calls.push_back(n);
  std::mt19937 g(g_seed + static_cast<u32>(g_calls.size()) * 7919);
  for (PPCRegister* r : {&ctx.r4, &ctx.r5, &ctx.r6, &ctx.r7, &ctx.r8, &ctx.r9, &ctx.r10, &ctx.r11, &ctx.r12}) r->u64 = g();
  for (PPCRegister* f : {&ctx.f0, &ctx.f1, &ctx.f13}) f->f64 = static_cast<float>(g() % 1000) / 8;
  ctx.r3.u64 = pointer ? (g() % 4 ? kSoup + (g() % 0x3000) * 4 : 0) : g() % 2;
}
void Indirect(PPCContext& ctx, u8*) { Fake(ctx.ctr.u32, ctx); }
PPCFunc* Resolve(u32) { return &Indirect; }
bool Called(u32 id) {
  for (const Note& n : g_calls)
    if (n.id == id) return true;
  return false;
}
}  // namespace

extern "C" {
#define FAKE(a) REX_FUNC(sub_##a) { Fake(0x##a, ctx); }
#define FAKE_P(a) REX_FUNC(sub_##a) { Fake(0x##a, ctx, true); if (!ctx.r3.u32) ctx.r3.u64 = kSoup; }
FAKE(822438F0) FAKE(82243EA8) FAKE(823C5098) FAKE(825A8088) FAKE(82232AB0) FAKE(82232C78)
FAKE_P(822328E8) FAKE_P(82232BA0) FAKE_P(8222C8F8)
// (the think's loop counts in r8 and r9 across this one: the game's leaves them alone)
REX_FUNC(sub_8224AE48) {
  const u64 r8 = ctx.r8.u64, r9 = ctx.r9.u64;
  Fake(0x8224AE48, ctx);
  ctx.r8.u64 = r8, ctx.r9.u64 = r9;
}
REX_FUNC(sub_825FC4B0) { Fake(0x825FC4B0, ctx, true); }
REX_FUNC(sub_82242798) {
  Fake(0x82242798, ctx);
  if (g_think_false) ctx.r3.u64 = 0;
}
REX_FUNC(__savegprlr_25) {} REX_FUNC(__savegprlr_26) {} REX_FUNC(__restgprlr_25) {} REX_FUNC(__restgprlr_26) {}
REX_FUNC(__imp__sub_823C4C40) { Fake(0x823C4C40, ctx); ctx.r3.u64 = 5; }
static bool g_repeated = false;   // the game answers the hit as a repeated one
REX_FUNC(__imp__sub_82246DF0) {
  const u32 pair = ctx.r5.u32;
  Fake(0x82246DF0, ctx);
  if (g_repeated) base[pair + 13] = 1;
}
static bool g_air = false;   // no floor right under him
REX_FUNC(sub_82240348) {   // (the caller goes on with the frame time in f1)
  const f64 f1 = ctx.f1.f64;
  Fake(0x82240348, ctx);
  ctx.r3.u64 = g_air, ctx.f1.f64 = f1;
}
FAKE(82242A88) FAKE(82441B00) FAKE(82441F48) FAKE(822B9C70) FAKE(82270530) FAKE(825C08C8)
REX_FUNC(sub_8225CEC0) {   // (the caller goes on with the 0 in f1)
  const f64 f1 = ctx.f1.f64;
  Fake(0x8225CEC0, ctx);
  ctx.f1.f64 = f1;
}
REX_FUNC(sub_8243F6D0) { Fake(0x8243F6D0, ctx); ctx.r3.u64 = 0; }
REX_FUNC(__savegprlr_27) {} REX_FUNC(__restgprlr_27) {}
REX_FUNC(openhod_port_sub_823C4C40);
REX_FUNC(openhod_port_sub_82246DF0);
REX_FUNC(sub_822417E0);
REX_FUNC(sub_8226B218);
REX_FUNC(sub_822AF728);
REX_FUNC(__savegprlr_21) {} REX_FUNC(__restgprlr_21) {}
// (the chooser: the frame time stays in its own registers; no online, nobody dead, no box beside the maiden)
static u32 g_pick = 0;       // the maiden 822B5A28 picks
static i32 g_doll = -1;      // the doll that reaches it (822B5D48)
REX_FUNC(sub_8245CF08) { Fake(0x8245CF08, ctx); ctx.r3.u64 = 0; }
REX_FUNC(sub_822B5810) { Fake(0x822B5810, ctx); ctx.r3.u64 = 0; }
REX_FUNC(sub_822B5A28) { Fake(0x822B5A28, ctx); ctx.r3.u64 = g_pick; }
REX_FUNC(sub_822B5D48) { Fake(0x822B5D48, ctx); ctx.r3.s64 = g_doll; }
REX_FUNC(sub_82395468) { Fake(0x82395468, ctx); ctx.r3.u64 = 0; }
REX_FUNC(sub_822AFBD8) {   // (his state setter, offline)
  const u32 obj = ctx.r3.u32, state = ctx.r4.u32;
  Fake(0x822AFBD8, ctx);
  REX_STORE_U32(obj + 0xF3A8, state);
  REX_STORE_U8(obj + 0xF3B8, 0);
}
REX_FUNC(sub_82340028) {   // (a difference of two points)
  const u32 to = ctx.r3.u32;
  Fake(0x82340028, ctx);
  REX_STORE_U32(to, 0x42C80000), REX_STORE_U32(to + 4, 0);
  ctx.r3.u64 = to;
}
FAKE(822B82E8) FAKE(825C0958)
REX_FUNC(sub_82223348) { Fake(0x82223348, ctx); ctx.r3.u64 = kSoup; }
}
void HodHook_enemy_think_enter(PPCRegister& r) { g_calls.push_back({1, {r.u64}, 0}); }
void HodHook_enemy_ease(PPCRegister& r) { g_calls.push_back({2, {r.u64}, 0}); }
void HodHook_enemy_think_leave(PPCRegister& r) { g_calls.push_back({3, {r.u64}, 0}); }

#include "gen/grab_ports.inc"
#include "gen/grab_brauner.inc"
#include "gen/grab_puppet.inc"

extern "C" REX_FUNC(__imp__sub_82381638) {}   // (a candle's think: test_grab_script.cpp)
extern "C" REX_FUNC(__imp__sub_8226B218) { gen_sub_8226B218(ctx, base); }
extern "C" REX_FUNC(__imp__sub_822AF728) { gen_sub_822AF728(ctx, base); }

namespace hod::levelrules {
bool RuleBoss(u8*, u32) { return false; }
}
extern "C" REX_FUNC(port_update) {
#include "../ports/lr_base_update.inc"
}

// the game side's steps (grab_game.cpp needs the game): the answer is the test's
static bool g_step = false;
static int g_steps = 0;
namespace hod::grab {
bool HeldUpdateStep(PPCContext&, uint8_t*, uint32_t obj, double) { return ++g_steps, g_step && obj == kObj; }
bool HeldThinkStep(PPCContext&, uint8_t*, uint32_t obj, double) { return ++g_steps, g_step && obj == kObj; }
void PutDownStep(PPCContext&, uint8_t*, uint32_t) {}
bool ThingThinkStep(PPCContext&, uint8_t*, uint32_t, double) { return false; }
}  // namespace hod::grab

namespace {

void FillSoup(GuestMem& m, u32 at, u32 size, std::mt19937& g) {
  for (u32 a = at; a < at + size; a += 4) m.W32(a, kSoup + (g() % 0x3000) * 4);
}
void W32f(GuestMem& m, u32 a, float f) { m.W32(a, std::bit_cast<u32>(f)); }

void Enemy(GuestMem& m, std::mt19937& g) {
  FillSoup(m, kHeap, kHeapSize, g);
  m.W32(kObj, kEnemyVt), m.W32(kObj + 4, 0x12340001);
  for (u32 i = 0; i < 0x200; i += 4) m.W32(kEnemyVt + i, 0x83000000 + i), m.W32(kPartVt + i, 0x83001000 + i);
  const u32 parts = kHeap + 0x18000;
  for (u32 i = 0; i < 8; i++) m.W32(parts + 4 * i, parts + 0x100 + 0x80 * i), m.W32(parts + 0x100 + 0x80 * i, kPartVt);
  const u32 a = g() % 4, b = g() % 4;
  m.W32(kObj + 248, parts), m.W32(kObj + 252, parts + 4 * a);
  m.W32(kObj + 264, parts + 16), m.W32(kObj + 268, parts + 16 + 4 * b);
  const auto flag = [&](u32 at, u32 one_in) { m.W8(kObj + at, g() % one_in == 0); };
  m.W8(kObj + 278, g() % 16 != 0), m.W8(kObj + 279, g() % 4 != 0);
  flag(20, 4), flag(21, 4), flag(236, 4), flag(293, 2), flag(465, 2), flag(466, 4), flag(524, 2), flag(536, 2);
  flag(544, 4), flag(580, 2), flag(588, 2);
  for (u32 at : {88u, 92u, 152u, 168u, 172u, 176u, 180u, 528u, 532u, 540u, 576u})
    W32f(m, kObj + at, static_cast<float>(static_cast<int>(g() % 400) - 100) / 16);
  W32f(m, kObj + 62332, 10), W32f(m, kObj + 62336, 20);
  m.W32(kObj + 452, g() % 3 ? g() % 100 : 0xFFFFFFFF), m.W32(kObj + 468, g() % 2 ? g() % 4 : 0xFFFFFFFF);
}

struct World {
  GuestMem a, b;
  World() {
    for (GuestMem* m : {&a, &b}) m->Map(kImage, kImageSize), m->Map(kHeap, kHeapSize), m->Map(kStack, kStackSize);
    std::mt19937 g(1);
    FillSoup(a, kImage, kImageSize, g);
    W32f(a, 0x82102FDC, 1.0f), W32f(a, 0x82102FDC + 232, 0.0f);   // (12252 in 0x8210....: the floats 1 and 0)
    b.CopyFrom(a);
  }
};

PPCContext Ctx(std::mt19937& g) {
  PPCContext c = NewContext(kStack + kStackSize - 0x1000);
  for (PPCRegister* r : {&c.r14, &c.r20, &c.r25, &c.r26, &c.r27, &c.r28, &c.r29, &c.r30, &c.r31}) r->u64 = g();
  c.f30.f64 = 3, c.f31.f64 = 4;
  c.r3.u64 = kObj, c.f1.f64 = static_cast<float>(1.0 / 60), c.lr = 0x82001234;
  return c;
}

// n random enemies through both; the count of those whose class think ran (so the test reaches it)
int Same(World& w, PPCFunc* gen, PPCFunc* port, u32 slot, int n, const char* what) {
  int reached = 0;
  for (int i = 0; i < n; i++) {
    std::mt19937 g(1000 + i);
    Enemy(w.a, g);
    std::memset(w.a.base() + kStack, 0, kStackSize);
    std::memcpy(w.b.base() + kHeap, w.a.base() + kHeap, kHeapSize);
    std::memcpy(w.b.base() + kStack, w.a.base() + kStack, kStackSize);
    for (u32 vt : {kEnemyVt, kPartVt}) std::memcpy(w.b.base() + vt, w.a.base() + vt, 0x200);
    PPCContext ca = Ctx(g), cb = ca;
    g_seed = 5000 + i, g_think_false = i % 8 != 0;
    g_calls.clear();
    gen(ca, w.a.base());
    const std::vector<Note> want = g_calls;
    reached += Called(0x83000000 + slot);
    g_calls.clear();
    port(cb, w.b.base());
    EXPECT(g_calls == want, "%s %d: other calls (%zu, %zu)", what, i, g_calls.size(), want.size());
    EXPECT(!GuestMem::FirstDiff(w.a, w.b, kHeap, kHeapSize) && !GuestMem::FirstDiff(w.a, w.b, kStack, kStackSize),
           "%s %d: other memory", what, i);
    EXPECT(!std::memcmp(&ca, &cb, sizeof ca), "%s %d: other registers", what, i);
    if (g_fail > 10) return reached;
  }
  return reached;
}

// ---- 4. Brauner waits (think state 1) for `frames`: the state's call, then the base's move. How far he sank
constexpr u32 kBrauH = 0x12340001, kBrauStep = 0xF3A8, kBrauWait = 0xF47C, kBrauNext = 0xF3AC;
void Waits(GuestMem& m, float x, float y) {
  std::memset(m.base() + kObj, 0, 0x10000);
  m.W32(kObj + 4, kBrauH), m.W32(kObj + 0xF3A4, 1), m.W32(kObj + 264, kSoup), m.W32(kSoup, kSoup + 0x100);
  W32f(m, kObj + 88, x), W32f(m, kObj + 92, y), W32f(m, kObj + 128, 40), W32f(m, kObj + 132, 90);
  W32f(m, kObj + kBrauWait, 1.0f), m.W32(kObj + kBrauNext, 3);   // (online: the next move, a second ahead)
  W32f(m, 0x821C4464, 100), W32f(m, 0x821030C4, 0), m.W32(0x829395C8, 0), W32f(m, 0x829395C4, 0);
  m.W32(0x82931880, 0), m.W32(0x82931884, 0);
}
float Sank(GuestMem& m, PPCFunc* fn, int frames) {
  const auto f = [&](u32 a) { return std::bit_cast<float>(m.R32(a)); };
  const float from = f(kObj + 92), dt = 1.0f / 60;
  for (int i = 0; i < frames; i++) {
    PPCContext c = NewContext(kStack + kStackSize - 0x1000);
    c.r3.u64 = kObj, c.f1.f64 = dt, c.lr = 0x82001234;
    if (m.R32(kObj + 0xF3A4) == 1) fn(c, m.base());   // (his later states leave the speed as it is)
    W32f(m, kObj + 92, f(kObj + 92) + f(kObj + 132) * dt);
  }
  return f(kObj + 92) - from;
}
void BraunerWaits(World& w) {
  namespace gr = hod::grab;
  const auto speed = [&](const World& v) { return std::bit_cast<float>(v.b.R32(kObj + 132)); };
  gr::Clear();
  const auto same = [&](const char* what) {
    Waits(w.a, 1700, 724);
    std::memcpy(w.b.base() + kHeap, w.a.base() + kHeap, kHeapSize);
    Waits(w.b, 1700, 724);
    std::memset(w.a.base() + kStack, 0, kStackSize), std::memset(w.b.base() + kStack, 0, kStackSize);
    g_calls.clear();
    const float a = Sank(w.a, &gen_sub_8226B218, 90);
    const std::vector<Note> want = g_calls;
    g_calls.clear();
    const float b = Sank(w.b, &sub_8226B218, 90);
    EXPECT(a == b && g_calls == want && !GuestMem::FirstDiff(w.a, w.b, kHeap, kHeapSize), "%s: the game's (%g, %g)", what, a, b);
    return b;
  };
  g_seed = 1, g_air = false;
  EXPECT(same("on a floor") == 0, "on a floor he stays");
  g_air = true;
  const float fell = same("in the air, never grabbed");
  EXPECT(fell > 40 && speed(w) > 90, "the game's own: he falls and goes on falling: %g px, %g px/s", fell, speed(w));
  gr::PutDown(kBrauH + 1, kObj), gr::PutDown(kBrauH, kObj + 0x5000);
  EXPECT(same("another one was put down") == fell, "he falls");
  gr::PutDown(kBrauH, kObj);
  g_air = false;
  EXPECT(same("put down, on a floor") == 0, "he stays");
  g_air = true, Waits(w.b, 1700, 724);
  const float now = Sank(w.b, &sub_8226B218, 90);
  EXPECT(now == 0 && speed(w) == 0, "put down in the air: he keeps his height: %g px, %g px/s", now, speed(w));
  EXPECT(w.b.R32(kObj + 0xF3A4) == 3 && w.b.R32(kObj + kBrauStep) == 0, "and his next move begins");
  gr::Clear(), g_air = false;
}

// ---- 5. The Puppet Master chooses: full health, his last attack over, the iron maiden rolled (+0xF670 = 7)
constexpr u32 kPupH = 0x12340001, kMaidenH = 0x00000001, kMaiden2H = 0x00000002;
void Chooses(GuestMem& m, u32 maiden, u32 uses, float hp = 100) {
  std::memset(m.base() + kObj, 0, 0x10000);
  m.W32(kObj + 4, kPupH), m.W32(kObj + 0xF3A8, 3), m.W8(kObj + 0xF3B8, 1), m.W32(kObj + 0xF670, 7);
  W32f(m, kObj + 152, hp), W32f(m, kObj + 156, 100);
  m.W32(kObj + 0xF6FC, maiden), m.W32(kObj + 0xF710, uses);
  W32f(m, 0x82103380, 0.75f);   // (0x821030C4 + 700: the low health)
}
PPCContext Choose(GuestMem& m, PPCFunc* fn) {
  PPCContext c = NewContext(kStack + kStackSize - 0x1000);
  c.r3.u64 = kObj, c.f1.f64 = static_cast<float>(1.0 / 60), c.lr = 0x82001234;
  fn(c, m.base());
  return c;
}
void PuppetChooses(World& w) {
  namespace gr = hod::grab;
  gr::Clear();
  g_seed = 3, g_pick = kMaiden2H, g_doll = -1;
  const auto state = [&] { return w.b.R32(kObj + 0xF3A8); };
  const auto same = [&](u32 maiden, u32 uses, float hp, const char* what) {
    Chooses(w.a, maiden, uses, hp);
    std::memcpy(w.b.base() + kHeap, w.a.base() + kHeap, kHeapSize);
    Chooses(w.b, maiden, uses, hp);
    for (int i = 0; i < 5; i++) {
      std::memset(w.a.base() + kStack, 0, kStackSize), std::memset(w.b.base() + kStack, 0, kStackSize);
      g_calls.clear();
      const PPCContext a = Choose(w.a, &gen_sub_822AF728);
      const std::vector<Note> want = g_calls;
      g_calls.clear();
      const PPCContext b = Choose(w.b, &sub_822AF728);
      EXPECT(g_calls == want && !std::memcmp(&a, &b, sizeof a) && !GuestMem::FirstDiff(w.a, w.b, kHeap, kHeapSize),
             "%s, call %d: the game's", what, i);
    }
  };
  // never grabbed (and another one put down): the game's
  same(kMaidenH, 0, 100, "a maiden out of reach, full health");
  EXPECT(state() == 3, "the game's own: he waits for ever: state %u", state());
  same(kMaidenH, 0, 60, "a maiden out of reach, low health");
  EXPECT(state() == 5, "the game's own: with low health he flies: state %u", state());
  same(0, 0, 100, "no maiden yet"), same(kMaidenH, 2, 100, "a used one");
  gr::PutDown(kPupH + 1, kObj);
  same(kMaidenH, 0, 100, "another one was put down");
  EXPECT(state() == 3, "he waits");
  gr::Clear();
  // put down: the maiden he had is forgotten, one is picked, he flies to it, and no second time
  Chooses(w.b, kMaidenH, 2), gr::PutDown(kPupH, kObj);
  Choose(w.b, &sub_822AF728);
  EXPECT(state() == 3 && w.b.R32(kObj + 0xF6FC) == kMaiden2H && w.b.R32(kObj + 0xF710) == 0, "the next is picked: %u",
         w.b.R32(kObj + 0xF6FC));
  Choose(w.b, &sub_822AF728);
  EXPECT(state() == 5 && w.b.R8(kObj + 0xF595) == 1 && w.b.R8(kObj + 0xF594) == 0, "he flies to it; his health is not low: %u", state());
  w.b.W32(kObj + 0xF3A8, 3), w.b.W8(kObj + 0xF3B8, 1), g_doll = -1;
  Choose(w.b, &sub_822AF728);
  EXPECT(state() == 3 && w.b.R32(kObj + 0xF6FC) == kMaiden2H, "there: no second flight, the maiden kept: %u", state());
  // busy states and his defeat: the game's
  for (u32 s : {4u, 6u, 7u}) {
    Chooses(w.b, kMaidenH, 0), gr::PutDown(kPupH, kObj), gr::TakePutDown(kPupH, kObj), w.b.W32(kObj + 0xF3A8, s);
    Choose(w.b, &sub_822AF728);
    EXPECT(state() == 3 && !w.b.R8(kObj + 0xF595), "state %u ends as ever", s);
  }
  Chooses(w.b, kMaidenH, 0), gr::PutDown(kPupH, kObj), gr::TakePutDown(kPupH, kObj), w.b.W8(kObj + 0xF3C5, 1);
  Choose(w.b, &sub_822AF728);
  EXPECT(state() == 8, "beaten: %u", state());
  Chooses(w.b, kMaidenH, 0), gr::PutDown(kPupH, kObj), gr::TakePutDown(kPupH, kObj), w.b.W8(kObj + 0xF3B8, 0);
  Choose(w.b, &sub_822AF728);
  EXPECT(state() == 3 && !w.b.R8(kObj + 0xF595) && !w.b.R8(kObj + 0xF594), "not done yet: nothing");
  gr::Clear();
}

hod::grab::Entry Held(u32 enemy, u32 obj) {
  hod::grab::Entry e;
  e.enemy = enemy, e.obj = obj, e.player = 99;
  return e;
}

}  // namespace

int main() {
  namespace gr = hod::grab;
  gen_harness::g_resolve = &Resolve;
  World w;
  // 1. nobody held
  const int kRuns = 4000;
  EXPECT(!gr::Any(), "empty");
  int think = Same(w, &gen_sub_822417E0, &sub_822417E0, 0x70, kRuns, "think");
  int update = Same(w, &gen_sub_82241300, &port_update, 0x74, kRuns, "update");
  EXPECT(think > 500 && update > 500, "the class's think and move are reached: %d, %d", think, update);
  EXPECT(g_steps == 0, "nobody held: no step asked");
  std::printf("nobody held: %d thinks, %d updates the same (%d, %d with the class's own part)\n", kRuns, kRuns, think, update);
  // another one held: asked, still the same
  gr::Hold(Held(7, kObj + 0x5000));
  Same(w, &gen_sub_822417E0, &sub_822417E0, 0x70, kRuns / 4, "think beside a held one");
  Same(w, &gen_sub_82241300, &port_update, 0x74, kRuns / 4, "update beside a held one");
  EXPECT(g_steps > 0, "asked");
  // 2. this one held
  gr::Clear(), gr::Hold(Held(0x12340001, kObj));
  g_step = true;
  int stepped = 0, touched = 0, sprites = 0;
  for (int i = 0; i < 1000; i++) {
    std::mt19937 g(i);
    Enemy(w.a, g);
    g_think_false = true, g_steps = 0, g_calls.clear();
    PPCContext c = Ctx(g);
    sub_822417E0(c, w.a.base());
    stepped += g_steps;
    EXPECT(!g_steps || (!Called(0x83000070) && !Called(0x82243EA8) && !Called(2)), "held: no think, ease or collision");
    touched += g_steps && Called(0x823C5098), sprites += g_steps && Called(0x83001040);
    g_steps = 0, g_calls.clear();
    c = Ctx(g);
    port_update(c, w.a.base());
    EXPECT(!g_steps || (!Called(0x822438F0) && !Called(0x83000074) && !Called(0x8300006C)), "held: no status, move, extras");
  }
  EXPECT(stepped > 500 && touched > 50 && sprites > 300, "stepped %d, touch query %d, sprites %d", stepped, touched, sprites);
  // 3. the shape registration
  u8* b = w.a.base();
  std::mt19937 g(1);
  const auto reg = [&](u32 source, u32 flags, u32 owner = 1) {
    PPCContext c = Ctx(g);
    c.r4.u64 = flags, c.r6.u64 = source, c.r7.u64 = owner;
    g_calls.clear();
    openhod_port_sub_823C4C40(c, b);
    return std::pair<i32, u32>{c.r3.s32, g_calls.empty() ? 0 : static_cast<u32>(g_calls[0].r[1])};
  };
  EXPECT((reg(0x12340001, 0x40000009) == std::pair<i32, u32>{5, 0x40000008}), "held: can be hit, hurts nobody");
  EXPECT((reg(0x12340001, 0x40000001) == std::pair<i32, u32>{-1, 0}), "held: an attack only: no record");
  EXPECT((reg(0x555, 0x40000001, 0x12340001) == std::pair<i32, u32>{5, 0x40000001}), "its shot goes on");
  // the hit
  const u32 pair = kSoup, record = kSoup + 0x100;
  const auto hit = [&](u32 source, u32 r4) {
    w.a.W32(pair, record), w.a.W32(pair + 12, 0), w.a.W32(record + 16, source), w.a.W32(kObj + 4, 0x12340001);
    PPCContext c = Ctx(g);
    c.r4.u64 = r4, c.r5.u64 = pair;
    g_calls.clear();
    openhod_port_sub_82246DF0(c, b);
    const bool answered = w.a.R8(pair + 12) == 1 && w.a.R8(pair + 13) == 1 && w.a.R8(pair + 14) == 0;
    EXPECT(answered == g_calls.empty(), "a refused hit is answered, another is not touched");
    return !g_calls.empty();
  };
  EXPECT(hit(77, 1), "no strike noted");
  gr::ThrowArgs t;
  t.target_damage = 1;
  gr::Entry e;
  EXPECT(gr::Throw(99, t) == gr::Why::kOk && gr::Copy(0x12340001, kObj, &e) && gr::NoteFlight(77, e), "thrown");
  EXPECT(!hit(77, 1) && hit(77, 0) && hit(78, 1), "the flight's strike on its own enemy; no hit; another's strike");
  // what counts as taken: the contact is told once, and only when the game took HP
  const u32 hurt = kSoup + 0x200, other = kSoup + 0x300;   // (the other enemy's record and object)
  const auto taken = [&](u32 invulnerable, u32 flags, bool repeated) {
    gr::TakeEvents();
    w.a.W32(pair, record), w.a.W32(pair + 4, hurt), w.a.W32(pair + 12, 0), w.a.W32(record + 16, 77);
    w.a.W32(hurt + 4, flags), w.a.W32(other + 4, 0x12340002), w.a.W8(other + 545, static_cast<u8>(invulnerable));
    PPCContext c = Ctx(g);
    c.r3.u64 = other, c.r4.u64 = 1, c.r5.u64 = pair;
    g_repeated = repeated, g_calls.clear();
    openhod_port_sub_82246DF0(c, b);
    g_repeated = false;
    EXPECT(!g_calls.empty(), "the game is asked");
    return gr::TakeEvents().size();
  };
  EXPECT(!taken(1, 0x40000008, false), "an invulnerable one");
  EXPECT(!taken(0, 0x40000018, false) && !taken(0, 0x40000010, false) && !taken(0, 0x40000000, false), "a shield; no hurt shape");
  EXPECT(!taken(0, 0x40000008, true), "a repeated hit");
  EXPECT(taken(0, 0x40000009, false) == 1, "taken");
  EXPECT(gr::RefuseHit(77, 0x12340002), "and once only");
  gr::Clear();
  EXPECT((reg(0x12340001, 0x40000009) == std::pair<i32, u32>{5, 0x40000009}), "over: untouched");
  BraunerWaits(w);
  PuppetChooses(w);
  if (g_fail) return std::printf("test_grab_ports: %d FAILED\n", g_fail), 1;
  std::printf("test_grab_ports: OK\n");
  return 0;
}
