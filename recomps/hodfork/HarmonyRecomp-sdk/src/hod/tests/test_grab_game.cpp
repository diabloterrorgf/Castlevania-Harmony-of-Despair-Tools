// openhod: enemies held and thrown by a player, the game side (src/hod/grab/grab_game.cpp) on a fake guest memory: the
// drain through the stage hooks, the enemy's own step, and what each end gives back. No game, no game files.
//
// The stage is an open field: the floor's top row at kFloorY, and from kWallX on (when the test sets it) one wall. The
// probes answer as the game's do (grab.h Probe) and leave garbage in the registers, so a call that does not put them
// back shows.
#include "gen_harness.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <random>
#include <string>
#include <vector>

#include "../../online/game/game.h"
#include "../api/model/model.h"
#include "../api/model/model_game.h"
#include "../bus.h"
#include "../scriptenemy/standins.h"
#include "../grab/grab_game.h"
#include "../grab/grab_switch.h"
#include "../spawn/spawn.h"

namespace gr = hod::grab;
namespace model = hod::api::model;
using gen_harness::GuestMem;

namespace {

constexpr u32 kImage = 0x82000000, kImageSize = 0xA00000, kHeap = 0x40000000, kHeapSize = 0x100000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x20000;
constexpr u32 kEm = kHeap, kTable = kHeap + 0x1000, kChars = kHeap + 0x2000, kSeats = kHeap + 0x2100;
constexpr u32 kMgr = kHeap + 0x2200, kList = kHeap + 0x2300, kWorld = kHeap + 0x2400, kMap = kHeap + 0x2500;
constexpr u32 kTask = kHeap + 0x2600, kBlock = kHeap + 0x2700;
constexpr u32 kPlayer = kHeap + 0x10000, kCtrl = kHeap + 0x11000, kStats = kHeap + 0x12000, kInput = kHeap + 0x12100;
constexpr u32 kEnemy = kHeap + 0x20000, kEnemy2 = kHeap + 0x40000, kRecord = kHeap + 0x60000;
constexpr u32 kParts = kHeap + 0x61000, kPartObjs = kHeap + 0x62000;
constexpr u32 kPlayerH = 0x00010003, kEnemyH = 0x00020005, kEnemy2H = 0x00020006;
constexpr u32 kZombi = 0x821E55F0, kOferia = 0x821E4AE0, kFuHe = 0x821E2FF8, kSakyu = 0x821E4CF0;   // (clonesai_gen.inc)
constexpr u32 kAsyu = 0x821E1CD8;   // Astarte: a boss class opened for grabbing, her extras go on while held
constexpr u32 kDeath = 0x821E2C68;  // Death: the same, and his net point record
constexpr u32 kBrau = 0x821E1F38;   // Brauner: the same, his net point in his object, refused in his intro
constexpr u32 kDeathAt = 0x83005C00, kExtrasAt = 0x83006C00;
constexpr int kFloorY = 736;   // the floor's first solid row
constexpr double kDt = 1.0 / 60;

GuestMem* g_mem = nullptr;
std::vector<std::string> g_log;
std::string g_word;          // the test grab's value (empty: off)
bool g_online = false;
bool g_group = false;   // in a group, but in no room
int g_wall_x = 1 << 20;      // the wall's first solid column
bool g_pit = false;          // no floor
std::vector<u32> g_deaths;   // the class's death: its r3
float g_hp_at_death = -1;
std::vector<u32> g_extras;   // the class's extras (vt+0x6C): its r3
double g_extras_dt = 0;

float F(u32 a) { return std::bit_cast<float>(g_mem->R32(a)); }
void W(u32 a, float v) { g_mem->W32(a, std::bit_cast<u32>(v)); }
void W16(u32 a, u16 v) { g_mem->W8(a, v >> 8), g_mem->W8(a + 1, v & 0xFF); }

void Garbage(PPCContext& ctx) {
  for (PPCRegister* r : {&ctx.r4, &ctx.r5, &ctx.r6, &ctx.r7, &ctx.r8, &ctx.r9, &ctx.r10, &ctx.r11, &ctx.r12, &ctx.ctr})
    r->u64 = 0xDEADBEEFDEADBEEFull;
  ctx.f0.f64 = ctx.f1.f64 = ctx.f13.f64 = -12345;
}
void Answer(PPCContext& ctx, int v) { Garbage(ctx), ctx.r3.s64 = v; }
void Death(PPCContext& ctx, u8*) {
  g_deaths.push_back(ctx.r3.u32);
  g_hp_at_death = F(ctx.r3.u32 + 152);
  Garbage(ctx);
}
// A box asks for its hits (823C4E00): the record, what for, and its answer area
struct Ask {
  u32 record, what;
  bool zeroed;
};
std::vector<Ask> g_asks;
u32 g_hit_record = 0;        // this one is hit
bool g_ask_kills = false;
void AskHits(PPCContext& ctx, u8*) {
  Ask a{ctx.r4.u32, ctx.r5.u32, true};
  for (u32 k = 0; k < 16; k += 4) a.zeroed = a.zeroed && g_mem->R32(ctx.r3.u32 + k) == 0;
  for (u32 k = 0; k < 16; k += 4) g_mem->W32(ctx.r3.u32 + k, 0x77777777);
  g_asks.push_back(a);
  const bool hit = a.record == g_hit_record;
  if (g_ask_kills) g_mem->W8(kEnemy + 466, 1);
  Garbage(ctx);
  ctx.r3.u64 = hit;
}
std::vector<u32> g_calls;    // a class's own call while held (ClassRule::held_call): the function asked for
u32 g_called = 0;
double g_dt = kDt;           // the frame time it is to get
void OwnCall(PPCContext& ctx, u8*) {
  EXPECT(ctx.r3.u32 == kEnemy && ctx.f1.f64 == g_dt, "its own call: r3 and the frame time");
  g_calls.push_back(ctx.ctr.u32);
  Garbage(ctx);
}
// Astarte's extras as her net decode does it: a place and a speed of the host's choice
void Extras(PPCContext& ctx, u8*) {
  g_extras.push_back(ctx.r3.u32);
  g_extras_dt = ctx.f1.f64;
  W(ctx.r3.u32 + 88, 1000), W(ctx.r3.u32 + 92, 100), W(ctx.r3.u32 + 128, 64);
  Garbage(ctx);
}

void Nought(PPCContext& ctx, u8*) { ctx.r3.u64 = 0; }
std::vector<std::pair<float, float>> g_drawn, g_boxes;   // where a jointed body is drawn, and its hit boxes' points

}  // namespace

int g_ceiling_y = -(1 << 20);   // its last solid row
extern "C" {
// (r3 x, r4 y: the push out of the solid, the game's signs)
REX_FUNC(HodFloorProbe_Enemy) {
  const int y = ctx.r4.s32;
  Answer(ctx, !g_pit && y >= kFloorY ? -(y - kFloorY + 1) : 0);
}
REX_FUNC(HodCeilProbe_Enemy) {
  const int y = ctx.r4.s32;
  Answer(ctx, !g_pit && y >= kFloorY ? 16 : y <= g_ceiling_y ? g_ceiling_y - y + 1 : 0);
}
REX_FUNC(HodWallProbeL_Enemy) { Answer(ctx, 0); }
REX_FUNC(HodWallProbeR_Enemy) {
  const int x = ctx.r3.s32;
  Answer(ctx, x >= g_wall_x ? -(x - g_wall_x + 1) : 0);
}
// (the model's own functions, gen/grab_model.inc: its pose stands still here)
REX_FUNC(sub_823CFFC8) {}
REX_FUNC(sub_823D1070) {}
REX_FUNC(__savegprlr_27) {} REX_FUNC(__savegprlr_28) {} REX_FUNC(__restgprlr_27) {} REX_FUNC(__restgprlr_28) {}
#include "gen/grab_model.inc"
// (the drawing of a jointed model and the hit boxes of its classes, gen/grab_bodies.inc: what they are given is noted)
#define KEEP(a) REX_FUNC(sub_##a) {}
#define NOUGHT(a) REX_FUNC(sub_##a) { ctx.r3.u64 = 0; }
KEEP(8222ADA8) NOUGHT(82242798) KEEP(82268290) KEEP(8228DEF0) KEEP(8236E4F8) NOUGHT(823CF090) NOUGHT(823CF310)
KEEP(823D1660) KEEP(823D1938) NOUGHT(823D4098) KEEP(82472DC8) KEEP(824B96F8) KEEP(824F6238) KEEP(82523E48) KEEP(825FC588)
KEEP(82615010) KEEP(82615080) NOUGHT(826151C0)
REX_FUNC(sub_822AA6E0) { ctx.f1.f64 = 0; }
REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = kHeap + 0x7F000; }
REX_FUNC(sub_82303278) { g_mem->W32(ctx.r3.u32, 0), g_mem->W32(ctx.r3.u32 + 4, 0); }
REX_FUNC(sub_824D3CB8) {
  const u32 to = ctx.r3.u32, a = ctx.r4.u32, b = ctx.r5.u32;
  const float x = F(a) + F(b), y = F(a + 4) + F(b + 4);
  W(to, x), W(to + 4, y);
}
REX_FUNC(sub_823CF748) { gen_sub_823CF748(ctx, base); }
REX_FUNC(rexshim_memcpy) {}
REX_FUNC(HodOffscreen_Part) { g_drawn.push_back({static_cast<float>(ctx.r5.s32), static_cast<float>(ctx.r6.s32)}); }
REX_FUNC(sub_823C3150) { g_boxes.push_back({static_cast<float>(ctx.r4.s32), static_cast<float>(ctx.r5.s32)}), ctx.r3.u64 = 1; }
REX_FUNC(sub_823C4C40) {
  for (u32 k : {8u, 16u}) g_boxes.push_back({F(ctx.r3.u32 + k), F(ctx.r3.u32 + k + 4)});
  ctx.r3.u64 = 5;
}
#define REGS(n) REX_FUNC(__savegprlr_##n) {} REX_FUNC(__restgprlr_##n) {}
REGS(14) REGS(15) REGS(16) REGS(18)
REX_FUNC(__savefpr_24) {} REX_FUNC(__restfpr_24) {}
#include "gen/grab_bodies.inc"
}

namespace hod::grab::test {
uint8_t* Base() { return g_mem ? g_mem->base() : nullptr; }
void LogSink(const std::string& line) { g_log.push_back(line); }
const std::string* TestGrabWord() { return g_word.empty() ? nullptr : &g_word; }
PPCFunc* FindFunction(uint32_t guest) { 
  if (guest == 0x823C4E00) return &AskHits;
  if (guest == 0x822AAA68 || guest == 0x8228D320 || guest == 0x823106A0) return &OwnCall;
  return guest == kDeathAt ? &Death : guest == kExtrasAt ? &Extras : nullptr;
}
}  // namespace hod::grab::test
namespace hod::api::model {
const Model& Live() {
  static const FastGuestMem mem(&::hod::grab::test::Base);
  static const Model m(&mem);
  return m;
}
const Model& LiveFast() { return Live(); }
}  // namespace hod::api::model
namespace online::game {
bool ApiInGroup() { return g_online || g_group; }
int RoomRole() { return g_online ? 2 : 0; }
}
namespace online::vnet {
uint32_t SelfAddress() { return g_online || g_group ? 0x0A000002 : 0; }
}

namespace {

void Entity(u32 handle, u32 obj) {
  const u32 at = kTable + 16 * (handle & 0xFFFF);
  g_mem->W32(at, handle), g_mem->W32(at + 4, obj);
}

// A standing enemy with the points of a walker, 2 sprites that play (forward, backward)
void Enemy(u32 obj, u32 handle, u32 vtable, float x, float y) {
  std::memset(g_mem->base() + obj, 0, 0x10000);
  g_mem->W32(obj, vtable), g_mem->W32(obj + 4, handle), g_mem->W32(obj + 8, 4);
  g_mem->W32(vtable + 0x5C, kDeathAt), g_mem->W32(vtable + 0x6C, kExtrasAt);
  W(obj + 88, x), W(obj + 92, y), W(obj + 128, 30), W(obj + 132, -7), W(obj + 152, 50);
  g_mem->W32(obj + 192, kRecord);
  g_mem->W8(obj + 278, 1), g_mem->W8(obj + 279, 1), g_mem->W8(obj + 285, 1);
  W(obj + 304, 0), W(obj + 308, -40), g_mem->W32(obj + 424, 1);                              // head
  for (int i = 0; i < 3; i++) W(obj + 320 + 8 * i, 10), W(obj + 324 + 8 * i, -36.0f + 16 * i);   // wall
  g_mem->W32(obj + 428, 3);
  W(obj + 400, 0), W(obj + 404, -1), g_mem->W32(obj + 432, 1);   // feet (the row above the floor's first)
  g_mem->W32(obj + 452, 3);
  g_mem->W32(obj + 260 + 4, kParts), g_mem->W32(obj + 260 + 8, kParts + 8);
  g_mem->W32(kParts, kPartObjs), g_mem->W32(kParts + 4, kPartObjs + 0x100);
  g_mem->W32(kPartObjs + 76, 1), g_mem->W32(kPartObjs + 0x100 + 76, 2);
  Entity(handle, obj);
}

void Raise(hod::HookId id) {
  PPCRegister r3{};
  r3.u64 = kTask;
  PPCRegister* regs[] = {&r3};
  hod::bus::Raise(id, regs, 1);
}
void Drain() { Raise(hod::HookId::StageUpdate); }

// The world anew, in a playing stage: the player at 300 on the floor facing right, a zombi at 400
void Reset() {
  std::memset(g_mem->base() + kHeap, 0, kHeapSize);
  g_mem->W32(0x8291D9F0, kEm), g_mem->W32(kEm + 0xAC, kTable), g_mem->W32(kEm + 0xB0, kTable + 16 * 16);
  g_mem->W32(0x8291D968, kChars), g_mem->W32(kChars + 0x14, kSeats), g_mem->W32(kSeats, kPlayerH);
  g_mem->W32(0x8291D8F4, kMgr), g_mem->W32(kMgr + 20, kList), g_mem->W32(kMgr + 24, kList + 8);
  g_mem->W32(kList, kEnemy2H), g_mem->W32(kList + 4, kEnemyH);   // (the second: not there unless a test makes it)
  g_mem->W32(0x8291D918, kWorld), g_mem->W32(kWorld + 0x10, kMap), W16(kMap + 4, 100), W16(kMap + 6, 50);
  g_mem->W32(kTask + 72, kBlock), g_mem->W32(kBlock + 32, 11);
  g_mem->W32(kPlayer + 4, kPlayerH), g_mem->W32(kPlayer + 8, 2);
  W(kPlayer + 0x8D4, 300), W(kPlayer + 0x8D8, 700), W(kPlayer + 0x98C, 36);   // (the feet at 736)
  g_mem->W32(kPlayer + 0x924, kCtrl), g_mem->W32(kPlayer + 0x930, 1);
  g_mem->W32(kCtrl + 0x58, kStats), g_mem->W32(kCtrl + 0x2C0, kInput), W(kStats + 4, 100);
  Entity(kPlayerH, kPlayer);
  std::memcpy(g_mem->base() + kRecord + 0x50, "zombi", 6);
  Enemy(kEnemy, kEnemyH, kZombi, 400, static_cast<float>(kFloorY));
  g_word.clear(), g_online = g_group = false, g_wall_x = 1 << 20, g_ceiling_y = -(1 << 20), g_pit = false, g_deaths.clear(), g_hp_at_death = -1;
  g_extras.clear(), g_extras_dt = 0, g_asks.clear(), g_hit_record = 0, g_ask_kills = false, g_calls.clear(), g_dt = kDt;
  Raise(hod::HookId::StageLeave), Raise(hod::HookId::StageEnter);
  g_log.clear();
}

// The enemy's think with the registers of a caller; every register must come back
bool Think(u32 obj = kEnemy, double dt = kDt) {
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x1000);
  std::mt19937 g(7);
  for (PPCRegister* r : {&c.r3, &c.r4, &c.r5, &c.r9, &c.r14, &c.r28, &c.r31, &c.ctr}) r->u64 = g();
  c.f1.f64 = dt, c.f31.f64 = 4, c.lr = 0x82001234;
  const PPCContext before = c;
  const bool held = gr::HeldThink(c, g_mem->base(), obj, dt);
  EXPECT(c.r1.u64 == before.r1.u64 && c.r3.u64 == before.r3.u64 && c.r4.u64 == before.r4.u64 && c.r5.u64 == before.r5.u64 &&
             c.r9.u64 == before.r9.u64 && c.r31.u64 == before.r31.u64 && c.ctr.u64 == before.ctr.u64 &&
             c.f1.f64 == before.f1.f64 && c.lr == before.lr,
         "the think's registers come back");
  return held;
}
// The enemy's update with the registers of a caller; every register must come back
bool Update(u32 obj = kEnemy, double dt = kDt) {
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x1000);
  std::mt19937 g(9);
  for (PPCRegister* r : {&c.r3, &c.r4, &c.r5, &c.r9, &c.r14, &c.r28, &c.r31, &c.ctr}) r->u64 = g();
  c.f1.f64 = 3, c.f30.f64 = dt, c.f31.f64 = 4, c.lr = 0x82001234;
  const PPCContext before = c;
  const bool held = gr::HeldUpdate(c, g_mem->base(), obj, dt);
  EXPECT(c.r1.u64 == before.r1.u64 && c.r3.u64 == before.r3.u64 && c.r31.u64 == before.r31.u64 && c.ctr.u64 == before.ctr.u64 &&
             c.f1.f64 == before.f1.f64 && c.f30.f64 == before.f30.f64 && c.lr == before.lr,
         "the update's registers come back");
  return held;
}
bool Logged(const char* part) {
  for (const std::string& s : g_log)
    if (s.find(part) != std::string::npos) return true;
  return false;
}
bool Near(float a, float b, float by = 0.01f) { return std::fabs(a - b) <= by; }
gr::HoldArgs Carry() {
  gr::HoldArgs a;
  a.x = 20, a.y = -64;
  return a;
}
gr::Why Grab(const gr::HoldArgs& a = Carry()) { return gr::GrabEnemy(kPlayerH, kEnemyH, a); }
bool Plays() { return g_mem->R32(kPartObjs + 76) == 1 && g_mem->R32(kPartObjs + 0x100 + 76) == 2; }
bool Still() { return g_mem->R32(kPartObjs + 76) == 0 && g_mem->R32(kPartObjs + 0x100 + 76) == 0; }

void Refusals() {
  using gr::Why;
  Reset();
  Raise(hod::HookId::StageLeave);
  EXPECT(Grab() == Why::kNoStage, "no stage");
  const auto with = [&](auto&& change, Why want, const char* what) {
    Reset(), change();
    const Why w = Grab();
    EXPECT(w == want, "%s: %s", what, gr::WhyText(w));
    EXPECT(gr::Any() == (want == Why::kOk), "%s: the table", what);
  };
  with([] {}, Why::kOk, "a zombi");
  with([] { g_online = true; }, Why::kOnline, "online");
  with([] { g_mem->W32(kPlayer + 0x930, 0); }, Why::kNoPlayer, "another PC's player");
  with([] { W(kStats + 4, 0); }, Why::kNoPlayer, "a dead player");
  with([] { Entity(kEnemyH, 0); }, Why::kNotEnemy, "gone");
  with([] { g_mem->W32(kEnemy + 8, 2); }, Why::kNotEnemy, "no enemy entity");
  with([] { g_mem->W8(kEnemy + 236, 1); }, Why::kBoss, "the boss byte");
  with([] { std::memcpy(g_mem->base() + kRecord + 0x50, "asyu", 5); }, Why::kBoss, "a boss's record");
  with([] { g_mem->W32(kEnemy, 0x82123456); }, Why::kParts, "an unknown class");
  with([] { g_mem->W8(kEnemy + 279, 0); }, Why::kInactive, "not active");
  with([] { g_mem->W8(kEnemy + 466, 1); }, Why::kDying, "dying");
  with([] { g_mem->W8(kEnemy + 544, 1); }, Why::kStoned, "stoned");
  with([] { g_mem->W32(kEnemy + 452, 0xFFFFFFFF); }, Why::kHidden, "no body");
  const auto astarte = [] {
    g_mem->W32(kEnemy, kAsyu), g_mem->W8(kEnemy + 236, 1);
    std::memcpy(g_mem->base() + kRecord + 0x50, "asyu", 5);
  };
  with(astarte, Why::kOk, "Astarte: a boss opened (byte and name)");
  with([&] { astarte(), g_mem->W8(kEnemy + 466, 1); }, Why::kDying, "Astarte dying");
  with([] { g_mem->W32(kEnemy, kSakyu), g_mem->W32(kEnemy + 62488, kPlayer); }, Why::kBusy, "holding a player");
  with([] { g_mem->W32(kEnemy, kSakyu); }, Why::kOk, "the same one, hands free");
  EXPECT(Grab() == Why::kHeld, "held already");
}

gr::ThrowArgs Toss(float vx, float vy);

void Held() {
  Reset();
  const u32 hp = g_mem->R32(kEnemy + 152);
  EXPECT(!Update() && !Think(), "nobody held: the game's own");
  EXPECT(Grab() == gr::Why::kOk, "grab");
  EXPECT(Update() && !Update(kEnemy2) && g_extras.empty(), "the update: only the held one, no extras");
  EXPECT(Think(), "held: our step");
  EXPECT(Near(F(kEnemy + 88), 320) && Near(F(kEnemy + 92), 672), "from the feet, right: %g, %g", F(kEnemy + 88), F(kEnemy + 92));
  EXPECT(F(kEnemy + 128) == 0 && F(kEnemy + 132) == 0 && Still(), "no speed, its picture still");
  g_mem->W32(kCtrl + 0x250, 1), W(kPlayer + 0x8D4, 350);
  EXPECT(Think() && Near(F(kEnemy + 88), 330), "with the player, left: %g", F(kEnemy + 88));
  // into a wall: there with the player, let go at the last free spot
  g_mem->W32(kCtrl + 0x250, 0), W(kPlayer + 0x8D4, 400), g_wall_x = 415;
  EXPECT(Think() && Near(F(kEnemy + 88), 420), "in the wall: %g", F(kEnemy + 88));
  EXPECT(gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && !gr::Any(), "release");
  EXPECT(Near(F(kEnemy + 88), 330) && Near(F(kEnemy + 92), 672), "back to the free spot: %g, %g", F(kEnemy + 88), F(kEnemy + 92));
  EXPECT(Near(F(kEnemy + 128), 30) && F(kEnemy + 132) == 0 && Plays(), "its own speed (a walker falls from 0) and picture");
  EXPECT(g_mem->R32(kEnemy + 152) == hp && gr::ReleaseHeld(kPlayerH) == gr::Why::kNotHeld && !Think(), "its own again");
  // carried into a low passage, over the head and so in its ceiling: an enemy goes back to where it last fitted, a level's own thing
  // starts where its holder stands
  for (const bool thing : {false, true}) {
    hod::scriptenemy::g_is_object = thing ? +[](u32 s) { return s == kEnemy; } : nullptr;
    Reset(), Grab(), Think();
    W(kPlayer + 0x8D4, 700), g_ceiling_y = 680;
    EXPECT(Think() && gr::ReleaseHeld(kPlayerH) == gr::Why::kOk, "let go in the passage");
    if (thing) EXPECT(Near(F(kEnemy + 88), 700) && F(kEnemy + 92) > 700 && F(kEnemy + 92) <= kFloorY, "a thing: at its holder's feet (%g, %g)", F(kEnemy + 88), F(kEnemy + 92));
    else EXPECT(Near(F(kEnemy + 88), 320), "an enemy: where it last fitted (%g)", F(kEnemy + 88));
    Reset(), Grab(), Think();
    W(kPlayer + 0x8D4, 700), g_ceiling_y = 680, Think(), gr::Throw(kPlayerH, Toss(300, -120)), Think();
    if (thing) EXPECT(F(kEnemy + 88) > 700, "thrown it flies from there (%g)", F(kEnemy + 88));
  }
  hod::scriptenemy::g_is_object = nullptr;
  // a flyer keeps both speeds; without freeze its picture goes on
  Reset();
  g_mem->W8(kEnemy + 285, 0);
  gr::HoldArgs a = Carry();
  a.freeze = false;
  EXPECT(Grab(a) == gr::Why::kOk && Think() && Plays(), "no freeze");
  gr::ReleaseHeld(kPlayerH);
  EXPECT(Near(F(kEnemy + 128), 30) && Near(F(kEnemy + 132), -7), "a flyer's speed");
  // ride: it stays where it is
  Reset();
  a = Carry(), a.mode = gr::Mode::kRide;
  EXPECT(Grab(a) == gr::Why::kOk && Think() && Near(F(kEnemy + 88), 400) && Near(F(kEnemy + 92), kFloorY), "ride");
  // a stoned one gets its picture back from its own un-stone
  g_mem->W8(kEnemy + 544, 1);
  gr::ReleaseHeld(kPlayerH);
  EXPECT(Still(), "stoned: still");
}

gr::ThrowArgs Toss(float vx, float vy);

void Astarte() {
  // her extras go on while she is held or thrown (her net decode, her charm's hold); our step puts her place right
  Reset();
  g_mem->W32(kEnemy, kAsyu), g_mem->W8(kEnemy + 236, 1);
  g_mem->W32(kAsyu + 0x6C, kExtrasAt), g_mem->W32(kAsyu + 0x5C, kDeathAt);
  EXPECT(!Update() && g_extras.empty(), "not held: the game's update calls them");
  EXPECT(Grab() == gr::Why::kOk, "grab Astarte");
  EXPECT(Update() && g_extras.size() == 1 && g_extras[0] == kEnemy && g_extras_dt == kDt, "held: her extras ran, with dt");
  EXPECT(Think() && Near(F(kEnemy + 88), 320) && Near(F(kEnemy + 92), 672) && F(kEnemy + 128) == 0,
         "our step after them: in the hand, no speed: %g, %g", F(kEnemy + 88), F(kEnemy + 92));
  g_mem->W8(kEnemy + 279, 0);
  EXPECT(Update() && g_extras.size() == 1, "not active: no extras (as the base update)");
  g_mem->W8(kEnemy + 279, 1);
  EXPECT(gr::Throw(kPlayerH, Toss(300, -120)) == gr::Why::kOk, "throw her");
  int n = 0;
  while (Update() && Think() && n < 600) n++;
  EXPECT(n > 10 && n < 120 && Logged(": landed") && Near(F(kEnemy + 92), kFloorY, 1) && F(kEnemy + 88) > 400,
         "thrown with her extras each frame, she lands on the floor: %d, %g, %g", n, F(kEnemy + 88), F(kEnemy + 92));
  EXPECT(g_extras.size() == static_cast<size_t>(n + 2) && !gr::Any(), "extras each frame: %zu", g_extras.size());
  // a dying one: the game's own update (its death lets her holds go)
  Reset(), g_mem->W32(kEnemy, kAsyu), g_mem->W8(kEnemy + 236, 1), Grab(), g_mem->W8(kEnemy + 466, 1);
  EXPECT(!Update() && g_extras.empty(), "dying: the game's update");
}

// Death's net point record (in him, +0xFC34; online +0xFC54 points at it): +16 the start offset, +24 the end point his think eases him to on the guests
constexpr u32 kNetRec = kEnemy + 0xFC34, kStray = kHeap + 0x80000, kZeroPoint = 0x82931880, kNoPoint = 0x82931AC0;
constexpr float kNone = -12345.5f;   // (the test's "no point" constant)
void NetPoint(float fx, float fy, float tx, float ty) {
  W(kNetRec + 16, fx), W(kNetRec + 20, fy), W(kNetRec + 24, tx), W(kNetRec + 28, ty);
}
bool NoNetPoint() {
  return F(kNetRec + 16) == 0 && F(kNetRec + 20) == 0 && F(kNetRec + 24) == kNone && F(kNetRec + 28) == kNone;
}
void DeathHere() {
  g_mem->W32(kEnemy, kDeath), g_mem->W8(kEnemy + 236, 1), g_mem->W32(kEnemy + 0xFC54, kNetRec);
  g_mem->W32(kDeath + 0x6C, kExtrasAt), g_mem->W32(kDeath + 0x5C, kDeathAt);
  W(kZeroPoint, 0), W(kZeroPoint + 4, 0), W(kNoPoint, kNone), W(kNoPoint + 4, kNone);
  NetPoint(3, 4, 500, 600);   // (a move the host sent before the grab: ease to 500, 600)
}

void DeathBoss() {
  // no point from before the grab or during it pulls him back on a guest; his extras (the shots he asked for) go on
  Reset(), DeathHere();
  EXPECT(!Update() && g_extras.empty() && F(kNetRec + 24) == 500, "not held: the game's, his point kept");
  EXPECT(Grab() == gr::Why::kOk && NoNetPoint(), "grab Death: no point");
  EXPECT(Update() && g_extras.size() == 1 && g_extras[0] == kEnemy, "held: his extras ran");
  NetPoint(3, 4, 500, 600);   // (a message that comes while he is held)
  EXPECT(Think() && Near(F(kEnemy + 88), 320) && Near(F(kEnemy + 92), 672), "in the hand");
  EXPECT(gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && NoNetPoint() && Near(F(kEnemy + 88), 320), "let go: no point, there");
  // thrown: none when he lands
  Reset(), DeathHere();
  EXPECT(Grab() == gr::Why::kOk && gr::Throw(kPlayerH, Toss(300, -120)) == gr::Why::kOk, "throw him");
  NetPoint(3, 4, 500, 600);
  int n = 0;
  while (Update() && Think() && n < 600) n++;
  EXPECT(n > 10 && n < 120 && Logged(": landed") && NoNetPoint() && Near(F(kEnemy + 92), kFloorY, 1),
         "landed: no point: %d, %g", n, F(kEnemy + 92));
  EXPECT(g_extras.size() == static_cast<size_t>(n + 1), "his extras each frame: %zu", g_extras.size());
  // dying while held: the host's death point stays for his death
  Reset(), DeathHere(), Grab();
  NetPoint(0, 0, 700, 650), g_mem->W8(kEnemy + 466, 1);
  EXPECT(!Think() && !gr::Any() && F(kNetRec + 24) == 700, "dies: his death's point kept");
  // a copy of another PC's grab: the same at its start and its end
  Reset(), DeathHere(), g_online = true;
  const u32 s = gr::HoldCopy(kPlayerH, kEnemyH, Carry());
  EXPECT(s && NoNetPoint(), "a copy: no point");
  NetPoint(3, 4, 500, 600);
  gr::PutCopy(s, 450, 700), gr::EndGrab(s, gr::End::kLanded);
  EXPECT(!gr::Any() && NoNetPoint() && F(kEnemy + 88) == 450, "the holder's end: no point");
  // offline his constructor leaves the pointer unset (heap leftovers): nothing is written through it
  Reset(), DeathHere(), g_mem->W32(kEnemy + 0xFC54, kStray);
  for (u32 k = 0; k < 32; k += 4) g_mem->W32(kStray + k, 0x5A5A5A5A);
  EXPECT(Grab() == gr::Why::kOk && gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && NoNetPoint(), "stray pointer: grabbed");
  bool same = true;
  for (u32 k = 0; k < 32; k += 4) same = same && F(kStray + k) == std::bit_cast<float>(0x5A5A5A5Au);
  EXPECT(same, "stray pointer: nothing written there");
  // Astarte has none: her memory there is not touched
  Reset(), DeathHere(), g_mem->W32(kEnemy, kAsyu);
  EXPECT(Grab() == gr::Why::kOk && gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && F(kNetRec + 24) == 500, "not Astarte's");
}

// Brauner: the host's place of him (+0xF560) a guest snaps him to in state 1, and its start offset (+0xF3B8); his think's
// state (+0xF3A4, 0 his intro)
constexpr u32 kBrauState = 0xF3A4, kBrauTo = 0xF560, kBrauFrom = 0xF3B8;
void BrauPoint(float fx, float fy, float tx, float ty) {
  W(kEnemy + kBrauFrom, fx), W(kEnemy + kBrauFrom + 4, fy), W(kEnemy + kBrauTo, tx), W(kEnemy + kBrauTo + 4, ty);
}
bool BrauNoPoint() {
  return F(kEnemy + kBrauFrom) == 0 && F(kEnemy + kBrauFrom + 4) == 0 && F(kEnemy + kBrauTo) == kNone &&
         F(kEnemy + kBrauTo + 4) == kNone;
}
void BrauHere(u32 state = 2) {
  g_mem->W32(kEnemy, kBrau), g_mem->W8(kEnemy + 236, 1), g_mem->W32(kEnemy + kBrauState, state);
  g_mem->W32(kBrau + 0x6C, kExtrasAt), g_mem->W32(kBrau + 0x5C, kDeathAt);
  W(kZeroPoint, 0), W(kZeroPoint + 4, 0), W(kNoPoint, kNone), W(kNoPoint + 4, kNone);
  W(kEnemy + 0xF52C, 3281), W(kEnemy + 0xF530, 550);   // (his perch: not ours to change)
  BrauPoint(3, 4, 500, 600);   // (a move the host sent before the grab, from 500, 600)
}

void Brauner() {
  // his intro (state 0): not active, his point kept; once his fight has started, open with his boss byte
  Reset(), BrauHere(0);
  EXPECT(Grab() == gr::Why::kInactive && !gr::Any() && F(kEnemy + kBrauTo) == 500, "in his intro: not active");
  g_mem->W32(kEnemy + kBrauState, 1);
  EXPECT(!Update() && g_extras.empty() && F(kEnemy + kBrauTo) == 500, "not held: the game's, his point kept");
  EXPECT(Grab() == gr::Why::kOk && BrauNoPoint(), "grab Brauner: no point");
  EXPECT(Update() && g_extras.size() == 1 && g_extras[0] == kEnemy, "held: his extras ran (his net decode)");
  BrauPoint(3, 4, 500, 600);   // (a message that comes while he is held)
  EXPECT(Think() && Near(F(kEnemy + 88), 320) && Near(F(kEnemy + 92), 672), "in the hand");
  EXPECT(gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && BrauNoPoint() && Near(F(kEnemy + 88), 320), "let go: no point, there");
  EXPECT(F(kEnemy + 0xF52C) == 3281 && F(kEnemy + 0xF530) == 550 && g_mem->R32(kEnemy + kBrauState) == 1,
         "his perch and his state: his own");
  // thrown: none when he lands
  Reset(), BrauHere();
  EXPECT(Grab() == gr::Why::kOk && gr::Throw(kPlayerH, Toss(300, -120)) == gr::Why::kOk, "throw him");
  BrauPoint(3, 4, 500, 600);
  int n = 0;
  while (Update() && Think() && n < 600) n++;
  EXPECT(n > 10 && n < 120 && Logged(": landed") && BrauNoPoint() && Near(F(kEnemy + 92), kFloorY, 1),
         "landed: no point: %d, %g", n, F(kEnemy + 92));
  EXPECT(g_extras.size() == static_cast<size_t>(n + 1), "his extras each frame: %zu", g_extras.size());
  // dying while held: left as it is for his death
  Reset(), BrauHere(), Grab();
  BrauPoint(0, 0, 700, 650), g_mem->W8(kEnemy + 466, 1);
  EXPECT(!Think() && !gr::Any() && F(kEnemy + kBrauTo) == 700, "dies: his point kept");
  // a copy of another PC's grab: the same at its start and its end
  Reset(), BrauHere(), g_online = true;
  const u32 s = gr::HoldCopy(kPlayerH, kEnemyH, Carry());
  EXPECT(s && BrauNoPoint(), "a copy: no point");
  BrauPoint(3, 4, 500, 600);
  gr::PutCopy(s, 450, 700), gr::EndGrab(s, gr::End::kLanded);
  EXPECT(!gr::Any() && BrauNoPoint() && F(kEnemy + 88) == 450, "the holder's end: no point");
  // Death's record and Brauner's own words are not mixed up
  Reset(), DeathHere(), BrauPoint(3, 4, 500, 600);
  EXPECT(Grab() == gr::Why::kOk && gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && NoNetPoint() && F(kEnemy + kBrauTo) == 500,
         "Death: his record only");
  Reset(), BrauHere(), NetPoint(3, 4, 500, 600);
  EXPECT(Grab() == gr::Why::kOk && gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && BrauNoPoint() && F(kNetRec + 24) == 500,
         "Brauner: his words only");
  // put down: marked for his waiting state (grab_ports.cpp sub_8226B218) by every end but his death
  Reset(), BrauHere();
  EXPECT(!gr::AnyPutDown() && Grab() == gr::Why::kOk && !gr::AnyPutDown(), "held: not put down yet");
  EXPECT(gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && gr::WasPutDown(kEnemyH, kEnemy), "let go: put down");
  EXPECT(!gr::WasPutDown(kEnemyH + 1, kEnemy) && !gr::WasPutDown(kEnemyH, kEnemy + 0x10), "he alone");
  EXPECT((Drain(), gr::WasPutDown(kEnemyH, kEnemy)), "kept while he lives");
  Entity(kEnemyH, 0), Drain();
  EXPECT(!gr::AnyPutDown(), "gone: forgotten");
  Reset(), BrauHere();
  EXPECT(Grab() == gr::Why::kOk && gr::Throw(kPlayerH, Toss(300, -120)) == gr::Why::kOk, "throw him again");
  for (n = 0; Update() && Think() && n < 600;) n++;
  EXPECT(gr::WasPutDown(kEnemyH, kEnemy), "landed: put down");
  Reset(), BrauHere(), Grab(), g_mem->W8(kEnemy + 466, 1);
  EXPECT(!Think() && !gr::AnyPutDown(), "dies: not put down");
  Reset(), BrauHere(), g_online = true;
  const u32 s2 = gr::HoldCopy(kPlayerH, kEnemyH, Carry());
  gr::PutCopy(s2, 450, 700), gr::EndGrab(s2, gr::End::kLanded);
  EXPECT(gr::WasPutDown(kEnemyH, kEnemy), "the other PC's copy: put down there too");
  Reset(), BrauHere(), gr::PlaceEnemy(kEnemyH, 450, 700);
  EXPECT(gr::WasPutDown(kEnemyH, kEnemy), "only the end was heard of: put down too");
  Reset(), DeathHere(), Grab(), gr::ReleaseHeld(kPlayerH);
  EXPECT(!gr::AnyPutDown(), "Death does not fall by himself");
  // another class's state word is not an intro
  Reset(), DeathHere(), g_mem->W32(kEnemy + kBrauState, 0);
  EXPECT(Grab() == gr::Why::kOk, "Death with 0 there: open");
}

void ClassPoints() {
  // the places the two classes keep for their sprites move with them
  Reset();
  g_mem->W32(kEnemy, kOferia);
  W(kEnemy + 62376, 11), W(kEnemy + 62380, 12), W(kEnemy + 62376 + 28, 13), W(kEnemy + 62380 + 28, 14);
  EXPECT(Grab() == gr::Why::kOk && Think(), "oferia");
  EXPECT(Near(F(kEnemy + 62376), 11 - 80) && Near(F(kEnemy + 62380), 12 - 64), "its point of sprite 1");
  EXPECT(F(kEnemy + 62376 + 28) == 13 && F(kEnemy + 62380 + 28) == 14, "and no more than it has sprites");
  Reset();
  g_mem->W32(kEnemy, kFuHe);
  g_mem->W32(kEnemy + 248, kParts), g_mem->W32(kEnemy + 252, kParts + 8);
  for (int i = 0; i < 3; i++) W(kEnemy + 62660 + 36 * i, 100), W(kEnemy + 62664 + 36 * i, 200);
  EXPECT(Grab() == gr::Why::kOk && Think(), "fu_he");
  EXPECT(Near(F(kEnemy + 62660), 20) && Near(F(kEnemy + 62660 + 36), 20) && Near(F(kEnemy + 62664 + 36), 136), "both points");
  EXPECT(F(kEnemy + 62660 + 72) == 100, "not a third");
}

void HoldEnds() {
  const auto ends = [](auto&& change, const char* why, bool by_drain) {
    Reset();
    EXPECT(Grab() == gr::Why::kOk && Think(), "%s: held", why);
    change();
    if (by_drain) Drain();
    EXPECT(by_drain ? !gr::Any() : !Think() && !gr::Any(), "%s: over", why);
    EXPECT(Logged((std::string(": ") + why).c_str()), "%s: told", why);
  };
  ends([] { W(kStats + 4, 0); }, "player_died", false);
  EXPECT(Plays() && Near(F(kEnemy + 128), 30), "its own again");
  ends([] { Entity(kPlayerH, 0); }, "left", false);
  ends([] { g_mem->W8(kEnemy + 466, 1); }, "enemy_died", false);
  EXPECT(F(kEnemy + 128) == 0 && Plays(), "dying: no speed, its picture goes on");
  ends([] { g_mem->W8(kPlayer + 0x9A0, 1); }, "hurt", true);
  EXPECT(Plays() && Near(F(kEnemy + 128), 30) && Near(F(kEnemy + 88), 320), "hurt: its own again");
  ends([] { Entity(kEnemyH, 0); }, "enemy_died", true);
  ends([] { Entity(kEnemyH, kEnemy2); }, "enemy_died", true);   // (the slot is another's)
  // a dying one's update is the game's own
  Reset(), Grab(), g_mem->W8(kEnemy + 466, 1);
  EXPECT(!Update(), "dying: the game's update");
  // the hit lock held since before the grab is no hit
  Reset(), g_mem->W8(kPlayer + 0x9A0, 1), Grab(), Drain();
  EXPECT(gr::Any(), "an old hit lock");
  // the time
  Reset(), Grab();
  int n = 0;
  while (Think() && n < 1000) n++;
  EXPECT(n >= 298 && n <= 301 && Logged(": time"), "5 s: %d", n);
  // not in the playing state: nothing is drained; the stage's end empties the table and touches no object
  Reset(), Grab(), Think();
  g_mem->W32(kBlock + 32, 12), g_mem->W8(kPlayer + 0x9A0, 1), Drain();
  EXPECT(gr::Any(), "not playing: no drain");
  Raise(hod::HookId::StageLeave);
  EXPECT(!gr::Any() && Still() && gr::TakeEvents().empty(), "the stage's end");
}

gr::ThrowArgs Toss(float vx, float vy) {
  gr::ThrowArgs t;
  t.vx = vx, t.vy = vy;
  return t;
}

void Thrown() {
  // an arc onto the floor
  Reset(), Grab(), Think(), gr::TakeEvents();
  gr::ThrowArgs t = Toss(300, -120);
  t.throw_damage = 2, t.land_damage = {3, 4, 5};
  EXPECT(gr::Throw(kPlayerH, t) == gr::Why::kOk, "throw");
  int n = 0;
  while (Think() && n < 600) {
    n++;
    EXPECT(F(kEnemy + 128) == 0 && F(kEnemy + 132) == 0 && Still(), "in flight");
  }
  EXPECT(n > 10 && n < 120 && Logged(": landed"), "lands: %d", n);
  EXPECT(Near(F(kEnemy + 92), kFloorY, 1) && F(kEnemy + 88) > 400, "on the floor: %g, %g", F(kEnemy + 88), F(kEnemy + 92));
  EXPECT(Plays() && Near(F(kEnemy + 128), 30) && F(kEnemy + 132) == 0 && !gr::Any(), "its own again");
  std::vector<gr::Event> ev = gr::TakeEvents();
  EXPECT(ev.size() == 3 && ev[0].kind == gr::Event::Kind::kThrown && ev[0].damage == 2 &&
             ev[1].kind == gr::Event::Kind::kLand && ev[1].damage == 3 && ev[2].kind == gr::Event::Kind::kEnd,
         "its events: %zu", ev.size());
  // flat against a wall: flush with it
  Reset(), g_wall_x = 500, Grab(), Think();
  t = Toss(600, 0), t.gravity = 0;
  gr::Throw(kPlayerH, t);
  for (n = 0; Think() && n < 600; n++) {}
  EXPECT(Logged(": wall") && F(kEnemy + 88) + 10 <= 500 && F(kEnemy + 88) > 480, "at the wall: %g", F(kEnemy + 88));
  // it died in the air: the game's think from this frame
  Reset(), Grab(), Think(), gr::Throw(kPlayerH, Toss(100, -100)), Think();
  g_mem->W8(kEnemy + 466, 1);
  EXPECT(!Think() && Logged("enemy_died") && g_deaths.empty(), "shot down");
  // out of the stage: its class's death, once, with HP 0, and the game's think goes on
  Reset(), g_pit = true, Grab(), Think(), gr::Throw(kPlayerH, Toss(50, 0));
  for (n = 0; Think() && n < 600; n++) {}
  EXPECT(g_deaths == std::vector<u32>{kEnemy} && g_hp_at_death == 0 && !gr::Any() && Logged("enemy_died"), "the pit: %zu deaths",
         g_deaths.size());
  EXPECT(!Think() && g_deaths.size() == 1, "once");
  EXPECT(Plays() && F(kEnemy + 92) > 700, "where it fell: %g", F(kEnemy + 92));
}

void BodyFallback() {
  // without points of its own: from the rectangle; a broken one or broken points: the small default. Each lands.
  const auto lands = [](const char* what) {
    EXPECT(Grab() == gr::Why::kOk && Think() && gr::Throw(kPlayerH, Toss(60, 0)) == gr::Why::kOk, "%s", what);
    int n = 0;
    for (; Think() && n < 600; n++) {}
    EXPECT(Logged(": landed"), "%s: lands", what);
    return F(kEnemy + 92);
  };
  Reset();
  for (u32 at : {424u, 428u, 432u}) g_mem->W32(kEnemy + at, 0);
  for (int i = 0; i < 4; i++) g_mem->W32(kEnemy + 668 + 4 * i, static_cast<u32>(i == 0 ? -14 : i == 1 ? -30 : i == 2 ? 14 : 20));
  float y = lands("a rectangle");
  EXPECT(Near(y, kFloorY - 20, 2), "its bottom on the floor: %g", y);
  Reset();
  for (u32 at : {424u, 428u, 432u}) g_mem->W32(kEnemy + at, 0);
  g_mem->W32(kEnemy + 668, 0x7FFFFFFF), g_mem->W32(kEnemy + 676, 0x80000000);
  y = lands("no rectangle");
  EXPECT(Near(y, kFloorY - 12, 2), "the default: %g", y);
  Reset();
  g_mem->W32(kEnemy + 404, 0x7FC00000);   // (a NaN)
  lands("broken points");
  Reset();
  g_mem->W32(kEnemy + 428, 0xFFFFFFFF);   // (a count past its array)
  lands("a broken count");
}

// Online: the net rules answer and confirm; a copy of another PC's grab
gr::Why g_may = gr::Why::kOk;
u32 g_held = 0;
void Online() {
  using gr::Why;
  static const gr::Net net{[](u32) { return g_may; }, [](u32 serial, u32 enemy) { g_held = enemy == kEnemyH ? serial : 0; }};
  gr::SetNet(&net);
  Reset(), g_held = 0;
  EXPECT(Grab() == Why::kOk && !g_held && !gr::All()[0].pending, "offline the net rules are not asked");
  // in a group, but in no room (a refused join, Leave, a guest who plays alone): as offline, and nobody is asked or told
  Reset(), g_group = true, g_may = Why::kHeld, g_held = 0;
  EXPECT(gr::CheckEnemy(kEnemyH) == Why::kOk && Grab() == Why::kOk && !g_held && !gr::All()[0].pending, "in a group alone: held at once");
  EXPECT(Think() && Near(F(kEnemy + 88), 320) && !gr::TakeEvents().empty(), "it counts at once: its events come");
  gr::TakeNetEvents();
  gr::ReleaseHeld(kPlayerH), Think();
  EXPECT(!gr::Any(), "and let go");
  Reset(), g_online = true, g_may = Why::kHeld;
  EXPECT(Grab() == Why::kHeld && !gr::Any(), "refused by them");
  g_may = Why::kOk;
  EXPECT(gr::CheckEnemy(kEnemyH) == Why::kOk && Grab() == Why::kOk && g_held && gr::All()[0].pending, "held, waiting");
  EXPECT(gr::CheckEnemy(kEnemyH) == Why::kHeld, "in a hand");
  EXPECT(Think() && Near(F(kEnemy + 88), 320) && gr::TakeEvents().empty(), "in the hand at once, no event");
  gr::EndGrab(g_held, gr::End::kTaken);
  EXPECT(!gr::Any() && !Think() && Near(F(kEnemy + 128), 30) && Plays() && Logged(": taken"), "denied: its own again");

  // a copy: the holder is another PC's player, that is dead and hit here already
  Reset(), g_online = true;
  g_mem->W32(kPlayer + 0x930, 2), W(kStats + 4, 0);
  gr::HoldArgs a = Carry();
  a.time = 0.1f, a.grab_damage = 9;
  g_mem->W8(kEnemy + 279, 0);
  EXPECT(!gr::HoldCopy(kPlayerH, kEnemyH, a), "not active here yet");
  g_mem->W8(kEnemy + 279, 1);
  const u32 s = gr::HoldCopy(kPlayerH, kEnemyH, a);
  EXPECT(s && !gr::HoldCopy(kPlayerH, kEnemyH, a), "a copy, once");
  g_mem->W8(kPlayer + 0x9A0, 1), Drain();
  for (int i = 0; i < 60; i++) EXPECT(Think() && Still(), "it ends nothing by itself");
  EXPECT(Near(F(kEnemy + 88), 320), "in the other's hand");
  gr::Flight f;
  f.x = 400, f.y = 600, f.vx = 300, f.vy = -120, f.time_left = 2;
  EXPECT(gr::ThrowCopy(s, f, true), "thrown");
  for (int i = 0; i < 120; i++) EXPECT(Think(), "it waits for the end where it landed");
  const float x = F(kEnemy + 88);
  EXPECT(x > 430 && Near(F(kEnemy + 92), kFloorY, 1), "the same flight: %g", x);
  Think();
  EXPECT(F(kEnemy + 88) == x, "it lies still");
  gr::PutCopy(s, 500, 700), gr::EndGrab(s, gr::End::kLanded);
  EXPECT(!gr::Any() && F(kEnemy + 88) == 500 && F(kEnemy + 92) == 700 && Plays(), "put down where the holder says");
  for (const gr::Event& e : gr::TakeEvents()) EXPECT(e.remote && e.damage == 0, "no damage here");

  g_pit = true;   // below the stage: the holder's PC kills it
  f.y = 790;
  EXPECT(gr::HoldCopy(kPlayerH, kEnemyH, a) && gr::ThrowCopy(gr::All()[0].serial, f, true), "over a pit");
  for (int i = 0; i < 60; i++) Think();
  EXPECT(gr::Any() && g_deaths.empty(), "no kill of a copy");
  for (int i = 0; i < 400; i++) Think();
  EXPECT(!gr::Any() && Logged(": time"), "an end that never comes");
  Reset(), g_online = true;
  EXPECT(gr::HoldCopy(kPlayerH, kEnemyH, a) != 0, "again");
  g_mem->W8(kEnemy + 466, 1);
  EXPECT(!Think() && !gr::Any() && Logged("enemy_died"), "dies here");
  gr::PlaceEnemy(kEnemyH, 111, 222);
  EXPECT(F(kEnemy + 88) == 111 && F(kEnemy + 92) == 222, "placed");
  gr::SetNet(nullptr);
  Reset(), g_online = true;
  EXPECT(Grab() == Why::kOnline, "no net rules: not online");
  Reset(), g_group = true;
  EXPECT(Grab() == Why::kOk, "no net rules, in no room: as offline");
}

void Press(u32 buttons) { g_mem->W32(kInput, buttons), Drain(); }

void TestGrab() {
  constexpr u32 kLb = 0x200;
  Reset();
  Press(kLb), Press(0), Press(kLb);
  EXPECT(!gr::Any() && g_log.empty(), "off: the button does nothing, not a line");
  Reset(), g_word = "test";
  Enemy(kEnemy2, kEnemy2H, kZombi, 350, static_cast<float>(kFloorY));
  Press(kLb);
  gr::Entry e;
  EXPECT(gr::OfPlayer(kPlayerH, &e) && e.enemy == kEnemy2H, "the nearest one");
  Press(kLb), Think(kEnemy2);
  EXPECT(gr::OfPlayer(kPlayerH, &e) && e.state == gr::State::kHeld, "the button kept down is one press");
  Press(0), Press(kLb);
  EXPECT(gr::OfPlayer(kPlayerH, &e) && e.state == gr::State::kThrown && e.flight.vx == 600, "the second throws, right");
  EXPECT(Logged("grabbed") && Logged("thrown"), "told");
  // a press during the flight: the flying one is still the nearest, and refused; far off, the other one is taken
  Press(0), Press(kLb);
  EXPECT(Logged("refused zombi handle 00020006: held"), "the flying one");
  for (int i = 0; i < 12; i++) Think(kEnemy2);
  Press(0), Press(kLb);
  EXPECT(gr::OfPlayer(kPlayerH, &e) && e.state == gr::State::kHeld && e.enemy == kEnemyH, "the next one: %08X", e.enemy);
  Reset(), g_word = "ride release";
  Press(kLb);
  EXPECT(gr::OfPlayer(kPlayerH, &e) && e.hold.mode == gr::Mode::kRide, "ride");
  Press(0), Press(kLb);
  EXPECT(!gr::Any() && Logged(": released"), "release");
  Reset(), g_word = "test", W(kEnemy + 88, 900);
  Press(kLb);
  EXPECT(!gr::Any() && Logged("no enemy near"), "out of reach");
  Reset(), g_word = "test", g_mem->W8(kEnemy + 236, 1);
  Press(kLb);
  EXPECT(!gr::Any() && Logged("refused zombi handle 00020005: boss"), "a boss");
  // a dying enemy beside the player is passed over for a living one further off
  Reset(), g_word = "test";
  Enemy(kEnemy2, kEnemy2H, kZombi, 350, static_cast<float>(kFloorY)), g_mem->W8(kEnemy2 + 466, 1);
  Press(kLb);
  EXPECT(gr::OfPlayer(kPlayerH, &e) && e.enemy == kEnemyH && !Logged("refused"), "past a dying one: %08X", e.enemy);
}

}  // namespace

// The authors' switches (grab_switch.h) as the game side applies them: the type's row by the record's UUID, a
// placement's row by the stage, name and spot at the spawn's end (nearer wins), the stage enter forgets placements
void Switches() {
  using gr::Why;
  namespace sw = gr::sw;
  constexpr u32 kStageMgr = 0x8291D9C8, kStageNames = kHeap + 0x2800, kStageEntry = kHeap + 0x2900;
  constexpr u32 kStageText = kHeap + 0x2A00, kDiff = 0x82933588 + 4036;
  constexpr u32 kEnt = 0x821E3ED8;   // ("fixed": clonesai_gen.inc)
  const auto stage = [&] {   // (Reset clears the heap)
    g_mem->W32(kStageMgr, kStageNames), g_mem->W32(kStageNames + 12, 0);
    g_mem->W32(kStageNames + 0xCC, kStageNames + 0x40), g_mem->W32(kStageNames + 0xD0, kStageNames + 0x44);
    g_mem->W32(kStageNames + 0x40, kStageEntry), g_mem->W32(kStageEntry + 0x10, kStageText);
    std::memcpy(g_mem->base() + kStageText, "stage_t", 8);
  };
  hod::spawn::Record z;
  z.name = "zombi", z.has_uuid = true;
  for (int i = 0; i < 16; i++) z.uuid[i] = static_cast<uint8_t>(0xA0 + i);
  hod::spawn::SetRecords({z});
  std::string why;
  // the zombi type: no; the zombi placed at record x 800 (the spawn's 400), y 720: yes; on Hard only, at 900: no
  EXPECT(sw::Parse("kinds 1\ntype a0a1a2a3-a4a5-a6a7-a8a9-aaabacadaeaf no\nplace stage_t 800 720 zombi yes\n"
                   "place:h stage_t 900 720 zombi no\n",
                   &why, nullptr),
         "the rows: %s", why.c_str());
  Reset(), stage();
  EXPECT(Grab() == Why::kNotAllowed, "the type's no");
  gr::Info info;
  EXPECT(gr::InfoOf(kEnemy, &info) && info.allow == gr::Allow::kNo && info.why == Why::kNotAllowed, "hod.enemy_info says so");
  gr::Spawned(g_mem->base(), kRecord + 0x50, 400, 720, kEnemyH);
  EXPECT(Grab() == Why::kOk && Logged("can be grabbed: yes"), "the placement's yes over the type's no");
  EXPECT(gr::InfoOf(kEnemy, &info) && info.allow == gr::Allow::kYes, "hod.enemy_info: the placement's yes");
  Reset(), stage();
  EXPECT(Grab() == Why::kNotAllowed, "a new stage: the placement is forgotten (it spawns again to count)");
  gr::Spawned(g_mem->base(), kRecord + 0x50, 450, 720, kEnemyH);
  EXPECT(Grab() == Why::kNotAllowed, "a :h row on Normal: the type's no");
  g_mem->W8(kDiff, 1);
  gr::Spawned(g_mem->base(), kRecord + 0x50, 450, 720, kEnemyH);
  EXPECT(Grab() == Why::kNotAllowed && gr::InfoOf(kEnemy, &info) && info.allow == gr::Allow::kNo, "on Hard: its no");
  g_mem->W8(kDiff, 0);
  // fixed: the Ent class (no type row: its record has no UUID) opened by its placement's yes, not without it
  Reset(), stage();
  std::memcpy(g_mem->base() + kRecord + 0x50, "ent", 4);
  g_mem->W32(kEnemy, kEnt);
  EXPECT(Grab() == Why::kFixed, "the Ent: fixed by default");
  EXPECT(sw::Parse("kinds 1\nplace stage_t 800 720 ent yes\n", &why, nullptr), "the Ent's row");
  gr::Spawned(g_mem->base(), kRecord + 0x50, 400, 720, kEnemyH);
  EXPECT(Grab() == Why::kOk, "the Ent placed with yes: opened");
  // a boss refuses whatever the row says
  Reset(), stage();
  EXPECT(sw::Parse("kinds 1\nplace stage_t 800 720 zombi yes\n", &why, nullptr), "a yes row");
  g_mem->W8(kEnemy + 236, 1);
  gr::Spawned(g_mem->base(), kRecord + 0x50, 400, 720, kEnemyH);
  EXPECT(Grab() == Why::kBoss, "the boss byte: boss, a yes can't open it");
  sw::Clear();
  hod::spawn::SetRecords({});
  g_mem->W32(kStageMgr, 0);
}

// ---- the last bosses (OPENHOD_ENEMY_GRAB.md 6.1)
constexpr u32 kPuppet = 0x821E29E0, kGergoth = 0x821E2658, kMenace = 0x821E2748, kDracula = 0x821E1AE8;
constexpr u32 kFighter = 0x821E21A0, kDemon = 0x821E22E0, kDra3 = 0x821E2478;
// One ready to be grabbed: his fight goes on, his body shows, in `state`
void Boss(u32 vt, u32 state) {
  Reset();
  g_mem->W32(kEnemy, vt), g_mem->W8(kEnemy + 236, 1);
  g_mem->W32(vt + 0x6C, kExtrasAt), g_mem->W32(vt + 0x5C, kDeathAt);
  W(kZeroPoint, 0), W(kZeroPoint + 4, 0), W(kNoPoint, kNone), W(kNoPoint + 4, kNone);
  g_mem->W32(kEnemy + (vt == kPuppet ? 0xF3A8 : 0xF3A4), state);
  if (vt != kPuppet) g_mem->W32(kEnemy + 452, 0xFFFFFFFF);   // (their boxes are in lists of their own)
  if (vt == kPuppet) g_mem->W8(kEnemy + 0xF664, 1);
  if (vt == kGergoth) g_mem->W8(kEnemy + 0xF3C1, 1), g_mem->W8(kEnemy + 0xF41C, 1);
  if (vt == kMenace) g_mem->W8(kEnemy + 0xF424, 1);
  if (vt == kFighter) g_mem->W8(kEnemy + 0xF3F1, 255);
  if (vt == kDemon) g_mem->W8(kEnemy + 0xF3C4, 1);
  if (vt == kDra3) g_mem->W8(kEnemy + 0xF664, 1);
}
void BossStates() {
  using gr::Why;
  struct Row {
    u32 vt;
    const char* name;
    u32 states;
    std::vector<u32> intro, busy;
  };
  const Row rows[] = {{kPuppet, "puppet", 10, {4}, {7, 8, 9}},
                      {kGergoth, "gergoth", 18, {}, {6, 7, 8, 10, 11, 12, 13}},
                      {kMenace, "menace", 23, {12, 13}, {10, 11, 18, 19, 22}},
                      {kFighter, "dracula 1", 9, {8}, {7}},
                      {kDemon, "dracula 2", 8, {}, {5, 7}},
                      {kDra3, "dracula 3", 13, {0}, {3, 6, 7, 8, 9, 10, 12}}};
  const auto has = [](const std::vector<u32>& v, u32 x) { return std::find(v.begin(), v.end(), x) != v.end(); };
  for (const Row& r : rows) {
    for (u32 s = 0; s < r.states; s++) {
      Boss(r.vt, s);
      const Why want = has(r.intro, s) ? Why::kInactive : has(r.busy, s) ? Why::kBusy : Why::kOk, w = Grab();
      EXPECT(w == want, "%s, state %u: %s", r.name, s, gr::WhyText(w));
    }
    Boss(r.vt, 0xFFFFFFFF);
    EXPECT(Grab() == Why::kOk, "%s: a state word out of range is none of them", r.name);
  }
  const auto with = [&](u32 vt, u32 at, u8 v, Why want, const char* what) {
    Boss(vt, 1), g_mem->W8(kEnemy + at, v);
    const Why w = Grab();
    EXPECT(w == want, "%s: %s", what, gr::WhyText(w));
  };
  with(kPuppet, 0xF664, 0, Why::kInactive, "puppet: nobody in his room yet");
  Boss(kPuppet, 1), g_mem->W8(kEnemy + 0xF664, 0), g_mem->W8(kEnemy + 0xF665, 1);
  EXPECT(Grab() == Why::kInactive, "puppet: ready, but his fight has not begun");
  with(kGergoth, 0xF3C1, 0, Why::kInactive, "gergoth: his fall is not done");
  Boss(kGergoth, 1), g_mem->W32(kEnemy + 0xF3C0, 0xFF00FFFF);
  EXPECT(Grab() == Why::kInactive, "gergoth: the bytes beside it do not count");
  with(kGergoth, 0xF41C, 0, Why::kHidden, "gergoth: his model is not there yet");
  with(kMenace, 0xF424, 0, Why::kHidden, "menace: his model is not there yet");
  with(kMenace, 285, 0, Why::kBusy, "menace: a leap");
  with(kFighter, 0xF3F1, 254, Why::kHidden, "dracula 1: fading");
  with(kDemon, 0xF3C4, 0, Why::kHidden, "dracula 2: not there yet");
  with(kDra3, 0xF664, 0, Why::kHidden, "dracula 3: not there yet");
  with(kDracula, 0, 0x82, Why::kParts, "dracula's controller");
}
// The hand's height, a throw's landing, the pit, for all of them
void BossBodies() {
  const struct {
    u32 vt, state;
    float stand;
    bool keep;
  } rows[] = {{kPuppet, 3, 84, false}, {kGergoth, 0, 70, true}, {kMenace, 1, 409, true},
              {kFighter, 4, 73, true}, {kDemon, 0, 70, true},   {kDra3, 1, 70, false}};
  for (const auto& r : rows) {
    // (no points of their own yet: the row's; the walker's points of Reset's enemy are cleared)
    const auto boss = [&] {
      Boss(r.vt, r.state);
      for (u32 at : {424u, 428u, 432u}) g_mem->W32(kEnemy + at, 0);
    };
    boss();
    EXPECT(Grab() == gr::Why::kOk && Think(), "%08X: held", r.vt);
    EXPECT(Near(F(kEnemy + 92), kFloorY - 1 - r.stand) || (r.stand < 64 && Near(F(kEnemy + 92), 672)),
           "%08X: his feet over the floor in the hand: %g", r.vt, F(kEnemy + 92));
    gr::ReleaseHeld(kPlayerH);
    EXPECT(Near(F(kEnemy + 88), 320) && Near(F(kEnemy + 92), kFloorY - 1 - r.stand), "%08X: let go there: %g, %g", r.vt,
           F(kEnemy + 88), F(kEnemy + 92));
    // a hold high over the player stays as asked
    boss();
    gr::HoldArgs high = Carry();
    high.y = -200 - (r.stand > 200 ? 300.0f : 0.0f);
    EXPECT(Grab(high) == gr::Why::kOk && Think() && Near(F(kEnemy + 92), 736 + high.y), "%08X: held high: %g", r.vt, F(kEnemy + 92));
    EXPECT(gr::Throw(kPlayerH, Toss(300, -120)) == gr::Why::kOk, "%08X: throw", r.vt);
    int n = 0;
    while (Update() && Think() && n < 600) n++;
    EXPECT(n > 10 && n < 120 && Logged(": landed") && Near(F(kEnemy + 92), kFloorY - r.stand, 2.5f), "%08X: landed: %d, %g",
           r.vt, n, F(kEnemy + 92));
    // over a pit: some can't be let go or lost there
    boss();
    EXPECT(Grab() == gr::Why::kOk && Think(), "%08X: held again", r.vt);
    const float x = F(kEnemy + 88), y = F(kEnemy + 92);
    g_pit = true, W(kPlayer + 0x8D4, 500), Think();
    gr::ReleaseHeld(kPlayerH);
    EXPECT(Near(F(kEnemy + 88), r.keep ? x : 520), "%08X: let go over a pit: %g", r.vt, F(kEnemy + 88));
    g_pit = false, W(kPlayer + 0x8D4, 300), boss();
    EXPECT(Grab() == gr::Why::kOk && Think() && gr::Throw(kPlayerH, Toss(100, 0)) == gr::Why::kOk, "%08X: throw 2", r.vt);
    g_pit = true;
    for (n = 0; Update() && Think() && n < 600;) n++;
    EXPECT(!gr::Any() && g_deaths.empty() == r.keep, "%08X: thrown into a pit: %zu deaths", r.vt, g_deaths.size());
    if (r.keep) EXPECT(Near(F(kEnemy + 88), x) && Near(F(kEnemy + 92), y), "%08X: back: %g, %g", r.vt, F(kEnemy + 88), F(kEnemy + 92));
  }
  // their own points say it when they have some
  Boss(kGergoth, 0);
  for (u32 i = 0; i < 3; i++) W(kEnemy + 404 + 8 * i, 90);
  g_mem->W32(kEnemy + 432, 3);
  EXPECT(Grab() == gr::Why::kOk && Think() && Near(F(kEnemy + 92), kFloorY - 91), "gergoth's own feet: %g", F(kEnemy + 92));
  // Menace's lie far under him, as his model has them (822A6688): never with his feet in the floor, held, let go, thrown
  for (const float under : {386.0f, 409.0f, 498.0f}) {
    const auto menace = [&] {
      Boss(kMenace, 1), W(kEnemy + 92, kFloorY - 1 - under);
      g_mem->W32(kEnemy + 424, 0), g_mem->W32(kEnemy + 428, 0), g_mem->W32(kEnemy + 432, 3);
      for (u32 i = 0; i < 3; i++) W(kEnemy + 400 + 8 * i, i == 0 ? 0.0f : i == 1 ? 32.0f : -32.0f), W(kEnemy + 404 + 8 * i, under);
    };
    const auto stands = [&] { return Near(F(kEnemy + 92) + under, kFloorY - 1, 2.5f); };
    menace();
    EXPECT(Grab() == gr::Why::kOk && Think() && stands(), "menace held, feet %g: %g", under, F(kEnemy + 92));
    gr::ReleaseHeld(kPlayerH);
    EXPECT(stands() && Near(F(kEnemy + 88), 320), "menace let go, feet %g: %g", under, F(kEnemy + 92));
    menace(), Grab(), Think(), gr::Throw(kPlayerH, Toss(300, -120));
    int n = 0;
    while (Update() && Think() && n < 600) n++;
    EXPECT(Logged(": landed") && stands(), "menace thrown, feet %g: %d, %g", under, n, F(kEnemy + 92));
  }
  Boss(kMenace, 1), g_mem->W32(kEnemy + 432, 3);
  for (u32 i = 0; i < 3; i++) W(kEnemy + 404 + 8 * i, 5000);
  EXPECT(Grab() == gr::Why::kOk && Think() && Near(F(kEnemy + 92), kFloorY - 1 - 409), "no point so far away: %g", F(kEnemy + 92));
}
// Gergoth's think takes his place from his model's (root motion), in the frame his hold ends too: it is there with him
void GergothModel() {
  constexpr u32 kModel = kHeap + 0x72000;
  const auto boss = [&] {
    Boss(kGergoth, 0), g_mem->W32(kEnemy + 0xF418, kModel);
    W(kModel + 60, 400), W(kModel + 64, kFloorY), g_mem->W32(kModel + 24, 400), g_mem->W32(kModel + 28, kFloorY);
  };
  const auto with = [&] {
    return F(kModel + 60) == F(kEnemy + 88) && F(kModel + 64) == F(kEnemy + 92) &&
           std::abs(static_cast<i32>(g_mem->R32(kModel + 24)) - F(kEnemy + 88)) <= 1 &&
           std::abs(static_cast<i32>(g_mem->R32(kModel + 28)) - F(kEnemy + 92)) <= 1;
  };
  boss(), Grab(), Think(), gr::ReleaseHeld(kPlayerH);
  EXPECT(with() && F(kEnemy + 88) == 320, "let go: his model with him: %g, %g", F(kModel + 60), F(kModel + 64));
  boss(), Grab(), Think();
  const float x = F(kEnemy + 88), y = F(kEnemy + 92);
  gr::Throw(kPlayerH, Toss(100, 0)), g_pit = true;
  for (int n = 0; Update() && Think() && n < 600;) n++;
  EXPECT(with() && F(kModel + 60) == x && F(kModel + 64) == y, "back from a pit: his model too: %g, %g", F(kModel + 60), F(kModel + 64));
  boss(), gr::PlaceEnemy(kEnemyH, 450, 600);
  EXPECT(with() && F(kModel + 60) == 450, "only the end was heard of: his model too");
  boss(), g_mem->W32(kEnemy + 0xF418, 0), Grab(), Think();
  EXPECT(gr::ReleaseHeld(kPlayerH) == gr::Why::kOk, "no model: nothing");
  Boss(kMenace, 1), g_mem->W32(kEnemy + 0xF418, kModel), W(kModel + 60, 7), Grab(), Think(), gr::ReleaseHeld(kPlayerH);
  EXPECT(F(kModel + 60) == 7, "another class's word is no model");
}
// The model of Gergoth, Menace and the Ent by the game's own two functions: their draw moves it to them by whole pixels
// (823CEF60), their think takes their place from the pixel its planted foot stands on (823D0E48). Held and carried for
// long, they stay where they are let go
constexpr u32 kTreant = 0x821E3ED8;
struct ModelBoss {
  static constexpr u32 kModel = kHeap + 0x72000, kHead = kModel + 0x200, kRows = kModel + 0x300, kNodes = kModel + 0x400;
  static constexpr u32 kNode = kModel + 0x500, kDelta = kStack + 0x400;
  u32 vt, at;
  double dt = kDt;

  ModelBoss(u32 vtable, double step) : vt(vtable), at(vtable == kMenace ? 0xF3F8 : vtable == kGergoth ? 0xF418 : 0x13454), dt(step) {
    if (vt == kTreant) Reset(), g_mem->W32(kEnemy, vt), g_mem->W32(vt + 0x5C, kDeathAt);
    else Boss(vt, vt == kMenace ? 1 : 0);
    W(kEnemy + 92, 200), g_mem->W32(kEnemy + 428, 0), g_mem->W32(kEnemy + 432, 0);   // (a body as his row says it)
    g_mem->W32(kEnemy + at, kModel), g_mem->W32(kModel + 8, 3), W(kModel + 36, 1);
    g_mem->W32(kModel + 80, 0x60);   // (the foot is planted in x and y)
    g_mem->W32(kModel + 140, kHead), g_mem->W8(kHead + 38, 1), g_mem->W8(kHead + 42, 1);
    g_mem->W32(kModel + 148, kRows), g_mem->W8(kRows + 1, 5);
    g_mem->W32(kModel + 204, kNodes), g_mem->W32(kNodes, kNode), W(kNode + 4, 31.3f), W(kNode + 8, 64.7f);
    g_mem->W32(kModel + 24, 400), g_mem->W32(kModel + 28, 270);
    g_dt = dt;
    Step();
    g_log.clear();
  }
  static PPCContext Context() { return gen_harness::NewContext(kStack + kStackSize - 0x4000); }
  void Draw() {
    PPCContext c = Context();
    W(kDelta, F(kEnemy + 88) - F(kModel + 60)), W(kDelta + 4, F(kEnemy + 92) - F(kModel + 64));
    c.r3.u64 = kModel, c.r4.u64 = kDelta;
    gen_sub_823CEF60(c, g_mem->base());
  }
  // His own think: Menace's moves the model to him first, then both take the place the model's step gives
  void Step() {
    if (vt == kMenace) Draw();
    PPCContext c = Context();
    c.r3.u64 = kModel, c.f1.f64 = dt;
    gen_sub_823D0E48(c, g_mem->base());
    g_mem->W32(kEnemy + 88, g_mem->R32(kModel + 60)), g_mem->W32(kEnemy + 92, g_mem->R32(kModel + 64));
  }
  // One frame of the enemy; false: it was his own again
  bool Frame() {
    Update(kEnemy, dt);   // (a dying one: the game's own already, its think ends the grab)
    const bool held = Think(kEnemy, dt);
    if (!held) Step();
    Draw();
    return held;
  }
  // The player walks at vx, vy (px a second) for `time` s, the boss in the hand
  void Walk(float vx, float vy, double time) {
    g_mem->W32(kCtrl + 0x250, vx < 0);
    for (int n = static_cast<int>(time / dt); n > 0; n--) {
      W(kPlayer + 0x8D4, F(kPlayer + 0x8D4) + vx * static_cast<float>(dt));
      W(kPlayer + 0x8D8, F(kPlayer + 0x8D8) + vy * static_cast<float>(dt));
      Drain();
      EXPECT(Frame(), "in the hand");
    }
  }
};
// His place is a whole pixel's: half a pixel is what it can be off
bool Stays(float x, float y) { return Near(F(kEnemy + 88), x, 0.51f) && Near(F(kEnemy + 92), y, 0.51f); }

void ModelStays() {
  gr::HoldArgs a = Carry();
  a.time = 30;
  // (the Ent is grabbed only when its author allows it)
  const auto take = [](const gr::HoldArgs& how) { return gr::GrabEnemy(kPlayerH, kEnemyH, how, true); };
  for (u32 vt : {kGergoth, kMenace, kTreant})
    for (int fps : {30, 60, 120})
      for (float dir : {1.0f, -1.0f}) {
        const char* who = vt == kMenace ? "menace" : vt == kGergoth ? "gergoth" : "ent";
        const auto held = [&](double time) {
          ModelBoss b(vt, 1.0 / fps);
          W(kPlayer + 0x8D4, dir > 0 ? 200.0f : 1400.0f), W(kPlayer + 0x8D8, 650);
          EXPECT(take(a) == gr::Why::kOk, "%s: grab", who);
          b.Walk(dir * 100.7f, -10.3f, time);
          return b;
        };
        // let go, after a short and a long hold
        for (double time : {0.5, 10.0}) {
          ModelBoss b = held(time);
          const float x = F(kEnemy + 88), y = F(kEnemy + 92);
          gr::ReleaseHeld(kPlayerH), b.Frame();
          EXPECT(Stays(x, y), "%s, %d FPS, %g s to %g: let go at %g, %g, then at %g, %g", who, fps, time, dir, x, y,
                 F(kEnemy + 88), F(kEnemy + 92));
        }
        // the time is up: in his own think
        {
          gr::HoldArgs shorter = a;
          shorter.time = 3;
          ModelBoss b(vt, 1.0 / fps);
          take(shorter), b.Walk(dir * 100.7f, 0, 2.5);
          const float x = F(kEnemy + 88), y = F(kEnemy + 92);
          int n = 0;
          while (b.Frame() && n < 200) n++;
          EXPECT(n < 200 && Stays(x, y), "%s, %d FPS: time up at %g, %g, then at %g, %g", who, fps, x, y, F(kEnemy + 88), F(kEnemy + 92));
        }
        // let go in a wall: at the last free spot
        if (dir > 0) {
          ModelBoss b = held(3);
          g_wall_x = static_cast<int>(F(kEnemy + 88)) + 100;
          b.Walk(100.7f, 0, 2);
          EXPECT(F(kEnemy + 88) > static_cast<float>(g_wall_x), "%s: in the wall", who);
          gr::ReleaseHeld(kPlayerH);
          const float x = F(kEnemy + 88), y = F(kEnemy + 92);
          EXPECT(x <= static_cast<float>(g_wall_x - 10), "%s: the free spot %g", who, x);
          b.Frame();
          EXPECT(Stays(x, y), "%s, %d FPS, wall: at %g, %g, then at %g, %g", who, fps, x, y, F(kEnemy + 88), F(kEnemy + 92));
        }
        // thrown, and thrown into a pit
        for (bool pit : {false, true}) {
          if (pit && vt == kTreant) continue;   // (it dies there)
          ModelBoss b = held(3);
          gr::Throw(kPlayerH, Toss(dir * 333.3f, -77.7f)), g_pit = pit;
          int n = 0;
          while (Drain(), gr::Any() && n < 2000) {
            if (!(Update(kEnemy, b.dt) && Think(kEnemy, b.dt))) break;
            b.Draw(), n++;
          }
          const float x = F(kEnemy + 88), y = F(kEnemy + 92);
          b.Step();
          EXPECT(n > 5 && n < 2000 && !gr::Any() && Stays(x, y), "%s, %d FPS, thrown%s: %d frames, ends at %g, %g, then at %g, %g",
                 who, fps, pit ? " into a pit" : "", n, x, y, F(kEnemy + 88), F(kEnemy + 92));
        }
        // thrown down on the floor
        {
          ModelBoss b = held(3);
          g_log.clear(), gr::Throw(kPlayerH, Toss(dir * 133.3f, 77.7f));
          int n = 0;
          while (Drain(), Update(kEnemy, b.dt), Think(kEnemy, b.dt)) b.Draw(), n++;
          const float x = F(kEnemy + 88), y = F(kEnemy + 92);
          b.Step();
          EXPECT(Logged(": landed") && Stays(x, y), "%s, %d FPS, landed after %d frames at %g, %g, then at %g, %g", who, fps, n, x, y,
                 F(kEnemy + 88), F(kEnemy + 92));
        }
        // he dies in the hand: his own think of the next frame has him there
        {
          ModelBoss b = held(5);
          const float x = F(kEnemy + 88), y = F(kEnemy + 92);
          g_mem->W8(kEnemy + 466, 1);
          EXPECT(!b.Frame() && !gr::Any() && Stays(x, y), "%s, %d FPS, dies at %g, %g, then at %g, %g", who, fps, x, y, F(kEnemy + 88), F(kEnemy + 92));
        }
        // the other PC's copy, put where the holder's PC says; and only the end was heard of
        {
          ModelBoss b(vt, 1.0 / fps);
          const u32 s = gr::HoldCopy(kPlayerH, kEnemyH, a);
          EXPECT(s != 0, "%s: a copy", who);
          b.Walk(dir * 100.7f, 0, 4);
          gr::PutCopy(s, 777.4f, 301.6f), gr::EndGrab(s, gr::End::kReleased), b.Frame();
          EXPECT(Stays(777.4f, 301.6f), "%s, %d FPS, a copy: then at %g, %g", who, fps, F(kEnemy + 88), F(kEnemy + 92));
          gr::PlaceEnemy(kEnemyH, 512.9f, 288.9f), b.Frame();
          EXPECT(Stays(512.9f, 288.9f), "%s, placed: then at %g, %g", who, F(kEnemy + 88), F(kEnemy + 92));
        }
      }
}
// The classes with a jointed body, by the game's own drawing (823D01A0) and their own hit boxes (vt+0x9C): both go with
// the enemy, held, thrown and let go, on the other PC too
void BodyGoesWith() {
  constexpr u32 kModel = kHeap + 0x72000, kHead = kModel + 0x200, kRows = kModel + 0x300, kNodes = kModel + 0x400;
  constexpr u32 kNode = kModel + 0x500, kPose = kModel + 0x600, kOrder = kModel + 0x700, kSprite = kModel + 0x800;
  struct Row {
    const char* name;
    u32 vt, at;
    PPCFunc* boxes;
    float apart;
    u32 near_at;   // (the byte its think sets once a player is near)
  };
  const Row rows[] = {{"dullahan", 0x821E3DC0, 0xF4C0, &gen_sub_82307780, 0, 0},  {"troop", 0x821E5368, 0xF3A4, &gen_sub_82367268, 0, 0xF3C1},
                      {"frdm", 0x821E4188, 0xF3A8, &gen_sub_8231D330, -43.5f, 0xF3E9}, {"thdm", 0x821E5238, 0xF3A8, &gen_sub_8235FE98, -43.5f, 0xF3E9},
                      {"sedm", 0x821E4E30, 0xF3A8, &gen_sub_8234E800, -43.5f, 0xF3E9}, {"final", 0x821E3FB0, 0xF3E8, nullptr, 0, 0}};
  for (const Row& r : rows) {
    gen_harness::g_resolve = [](u32) -> PPCFunc* { return &Nought; };
    const auto start = [&] {
      Reset();
      g_mem->W32(kEnemy, r.vt), g_mem->W32(r.vt + 0x5C, kDeathAt), W(kEnemy + 92, 300);
      if (r.vt == 0x821E3DC0) g_mem->W8(kEnemy + 62377, 1), g_mem->W8(kEnemy + 0xF4BE, 1), g_mem->W32(kEnemy + 0xF3AC, 3);   // (he is there, and walks)
      if (r.vt == 0x821E3FB0) g_mem->W8(kEnemy + 0xF444, 1), g_mem->W32(kEnemy + 0xF448, 0x82310E58);
      g_mem->W32(kEnemy + r.at, kModel), g_mem->W32(kModel + 8, 3), W(kModel + 36, 1);
      W(kModel + 60, r.apart ? 402.5f : 400), W(kModel + 64, 300 + r.apart), g_mem->W32(kModel + 24, 400), g_mem->W32(kModel + 28, 320);
      g_mem->W32(kModel + 140, kHead), g_mem->W8(kHead + 38, 1), g_mem->W8(kHead + 40, 1), g_mem->W8(kHead + 42, 1);
      g_mem->W32(kModel + 144, kPose), g_mem->W32(kModel + 148, kRows), g_mem->W32(kModel + 160, kOrder);
      g_mem->W32(kModel + 204, kNodes), W(kNode + 4, 7), W(kNode + 8, 9), g_mem->W32(kNode + 24, kSprite);
      for (u32 k = 0; k < 32; k++) g_mem->W32(kNodes + 4 * k, kNode);   // (every joint of the body)
      g_mem->W32(kPartObjs, kModel + 0x900);   // (its first sprite has a class)
      if (r.vt == 0x821E3DC0) {
        W(kEnemy + 0xF45C, 410), W(kEnemy + 0xF460, 250);
        for (u32 k = 0; k < 24; k += 8) W(kEnemy + 0xF438 + k, 420.0f + k), W(kEnemy + 0xF43C + k, 260.0f + k);
      }
    };
    // Where all of it is, from the enemy's place
    const auto body = [&] {
      g_drawn.clear(), g_boxes.clear();
      PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x4000);
      c.r3.u64 = kModel;
      gen_sub_823D01A0(c, g_mem->base());
      c = gen_harness::NewContext(kStack + kStackSize - 0x4000);
      c.r3.u64 = kEnemy;
      if (r.boxes) r.boxes(c, g_mem->base());
      if (!r.near_at) g_mem->W32(kEnemy + 452, 0xFFFFFFFF);   // (Dullahan and the Final Guard have none when a grab looks)
      std::vector<std::pair<float, float>> all = g_drawn;
      EXPECT(g_drawn.size() == 1 && (!r.boxes || g_boxes.size() >= 3), "%s: drawn %zu, boxes %zu", r.name, g_drawn.size(), g_boxes.size());
      all.insert(all.end(), g_boxes.begin(), g_boxes.end());
      g_mem->W32(kPartObjs, kModel + 0x900);   // (its first sprite has a class)
      if (r.vt == 0x821E3DC0) {
        all.push_back({F(kEnemy + 0xF45C), F(kEnemy + 0xF460)});
        for (u32 k = 0; k < 24; k += 8) all.push_back({F(kEnemy + 0xF438 + k), F(kEnemy + 0xF43C + k)});
      }
      for (auto& [x, y] : all) x -= F(kEnemy + 88), y -= F(kEnemy + 92);
      return all;
    };
    start();
    const auto want = body();
    const auto with = [&](const char* when) {
      const auto now = body();
      bool same = now.size() == want.size();
      float off = 0;
      for (size_t i = 0; same && i < now.size(); i++)
        off = std::max({off, std::fabs(now[i].first - want[i].first), std::fabs(now[i].second - want[i].second)});
      EXPECT(same && off <= 1.01f, "%s, %s: its body is %g px off", r.name, when, off);   // (some are cut to whole pixels)
    };
    gr::HoldArgs a = Carry();
    a.time = 30;
    const auto walk = [&](double dt) {
      g_dt = dt;
      for (int n = 0; n < 200; n++) {
        W(kPlayer + 0x8D4, F(kPlayer + 0x8D4) + 2.37f), W(kPlayer + 0x8D8, F(kPlayer + 0x8D8) - 0.43f);
        Drain(), Update(kEnemy, dt);
        EXPECT(Think(kEnemy, dt), "%s: held", r.name);
        if (n % 50 == 0) with("held");
      }
    };
    const gr::Why why = Grab(a);
    EXPECT(why == gr::Why::kOk, "%s: grab: %s", r.name, gr::WhyText(why));
    walk(kDt), with("carried");
    EXPECT(gr::Throw(kPlayerH, Toss(300, -200)) == gr::Why::kOk, "%s: throw", r.name);
    for (int n = 0; Drain(), Update(), Think() && n < 600; n++)
      if (n % 10 == 0) with("thrown");
    EXPECT(!gr::Any(), "%s: the throw is over", r.name);
    with("landed");
    start(), Grab(a), walk(1.0 / 120), gr::ReleaseHeld(kPlayerH), with("let go");
    start(), Grab(a), walk(1.0 / 30), g_mem->W8(kEnemy + 466, 1), Update(), Think();
    g_mem->W8(kEnemy + 466, 0), with("dead in the hand");   // (the boxes of a dying one are none)
    // the other PC
    start();
    const u32 s = gr::HoldCopy(kPlayerH, kEnemyH, a);
    EXPECT(s != 0, "%s: a copy", r.name);
    walk(kDt), with("a copy");
    gr::PutCopy(s, 777.4f, 301.6f), gr::EndGrab(s, gr::End::kReleased), with("a copy let go");
    gr::PlaceEnemy(kEnemyH, 512.9f, 288.9f), with("placed");
    start(), g_mem->W32(kEnemy + r.at, 0);
    EXPECT(Grab(a) == gr::Why::kOk && (Drain(), Update(), Think()) && gr::ReleaseHeld(kPlayerH) == gr::Why::kOk, "%s: no model yet", r.name);
    // a player near: no body box, but it is no less there; held it has one again, so it can be hit; let go it is its own
    if (!r.near_at) continue;
    const auto boxes = [&] {
      PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x4000);
      c.r3.u64 = kEnemy;
      r.boxes(c, g_mem->base());
      return g_mem->R32(kEnemy + 452);
    };
    for (bool copy : {false, true}) {
      start(), g_mem->W8(kEnemy + r.near_at, 1);
      EXPECT(boxes() == 0xFFFFFFFF, "%s: near, no body box", r.name);
      const bool ok = copy ? gr::HoldCopy(kPlayerH, kEnemyH, Carry()) != 0 : Grab() == gr::Why::kOk;
      gr::Info info;
      EXPECT(gr::InfoOf(kEnemy, &info) && info.why == gr::Why::kHeld && gr::CheckEnemy(kEnemyH, false) == gr::Why::kHeld,
             "%s: near, grabbed: held at once, not %s", r.name, gr::WhyText(info.why));
      EXPECT(ok && boxes() == 5, "%s: near, grabbed%s: a body box %X", r.name, copy ? " on the other PC" : "", g_mem->R32(kEnemy + 452));
    }
    start(), g_mem->W32(kEnemy + 452, 0xFFFFFFFF);
    EXPECT(Grab() == gr::Why::kHidden, "%s: no box and nobody near: hidden", r.name);
  }
  for (auto [vt, at] : {std::pair{0x821E5158u, 0xF3D0u}, std::pair{0x821E3ED8u, 0x13450u}}) {   // (syoku, the Ent)
    Reset(), g_mem->W32(kEnemy, vt), g_mem->W32(kEnemy + 452, 0xFFFFFFFF), g_mem->W8(kEnemy + at, 1);
    EXPECT(gr::GrabEnemy(kPlayerH, kEnemyH, Carry(), true) == gr::Why::kOk && !g_mem->R8(kEnemy + at), "%X: near, grabbed", vt);
  }
  // Dullahan, the Final Guard, Glasya Labolas: never a body record when a grab looks, and there all the same
  const auto own = [](u32 vt) {
    Reset(), g_mem->W32(kEnemy, vt), g_mem->W32(kEnemy + 452, 0xFFFFFFFF);
    if (vt == 0x821E3DC0) g_mem->W8(kEnemy + 0xF3A9, 1), g_mem->W8(kEnemy + 0xF4BE, 1);
    if (vt == 0x821E3FB0) g_mem->W8(kEnemy + 0xF444, 1), g_mem->W32(kEnemy + 0xF448, 0x82310E58);
  };
  const auto refused = [&](u32 vt, u32 at, u32 state, gr::Why want) {
    own(vt), g_mem->W32(kEnemy + at, state);
    const gr::Why w = Grab();
    EXPECT(w == want, "%X in %X: %s", vt, state, gr::WhyText(w));
  };
  for (u32 s = 0; s < 14; s++)
    refused(0x821E3DC0, 0xF3AC, s, s <= 2 ? gr::Why::kInactive : s == 8 || s == 10 || s == 11 ? gr::Why::kBusy : gr::Why::kOk);
  for (u32 s = 0; s < 10; s++) refused(0x821E4238, 0xF3A4, s, s == 0 ? gr::Why::kInactive : s == 6 ? gr::Why::kBusy : gr::Why::kOk);
  for (u32 f : {0u, 0x82310AE0u, 0x82310BF8u, 0x82310D48u}) refused(0x821E3FB0, 0xF448, f, gr::Why::kInactive);
  for (u32 f : {0x82311708u, 0x82311E40u, 0x82312348u, 0x82312740u, 0x82312BC8u}) refused(0x821E3FB0, 0xF448, f, gr::Why::kBusy);
  for (u32 f : {0x82310E58u, 0x82311BC8u, 0x823110F0u, 0x823113E8u}) refused(0x821E3FB0, 0xF448, f, gr::Why::kOk);
  own(0x821E3DC0), g_mem->W32(kEnemy + 0xF3AC, 3), g_mem->W8(kEnemy + 0xF3A9, 0);
  EXPECT(Grab() == gr::Why::kHidden, "dullahan: not there yet");
  own(0x821E3DC0), g_mem->W32(kEnemy + 0xF3AC, 13), g_mem->W8(kEnemy + 0xF4BE, 0);
  EXPECT(Grab() == gr::Why::kInactive, "dullahan: asleep on a PC that doesn't decide for him");
  own(0x821E3FB0), g_mem->W8(kEnemy + 0xF444, 0);
  EXPECT(Grab() == gr::Why::kHidden, "final: not there yet");
  refused(0x821E4188, 0xF458, 5, gr::Why::kHidden);   // (the ice demon: no box and nobody near)
  g_mem->W32(kEnemy + 452, 3);
  EXPECT(Grab() == gr::Why::kBusy, "frdm: its shot is made");
  // its hits are asked each step of a hold; a host's choice from before it or during it is forgotten
  own(0x821E3FB0), Grab(), g_calls.clear(), Think(), Think();
  EXPECT(g_calls == std::vector<u32>(2, 0x823106A0), "final: its hits, %zu calls", g_calls.size());
  // (the choice it waits with keeps its flag, on the host its own leave to go on, and is for where its model's foot is now;
  // one not read yet is dropped)
  for (auto [vt, came, read, to, at] : {std::tuple{0x821E3DC0u, 0xF4F8u, 0xF4E4u, 0xF4E8u, 0xF4C0u}, std::tuple{0x821E3FB0u, 0xF3B4u, 0xF430u, 0xF434u, 0xF3E8u}})
    for (int how : {0, 1, 2}) {   // (this PC's grab, another's, only its end heard of)
      own(vt);
      g_mem->W32(kEnemy + at, kModel), g_mem->W32(kModel + 8, 3), W(kModel + 60, 400), W(kModel + 64, kFloorY);
      g_mem->W32(kModel + 24, 431), g_mem->W32(kModel + 28, kFloorY + 20);
      if (vt == 0x821E3DC0) g_mem->W32(kEnemy + 0xF3AC, 13);
      const auto choice = [&] { g_mem->W8(kEnemy + came, 1), g_mem->W8(kEnemy + read, 1), W(kEnemy + to, 431), W(kEnemy + to + 4, kFloorY + 20); };
      const auto here = [&] {
        return !g_mem->R8(kEnemy + came) && g_mem->R8(kEnemy + read) == 1 && Near(F(kEnemy + to), F(kEnemy + 88) + 31, 0.51f) &&
               Near(F(kEnemy + to + 4), F(kEnemy + 92) + 20, 0.51f);
      };
      choice();
      if (how == 2) {
        gr::PlaceEnemy(kEnemyH, 640.3f, 200.4f);
        EXPECT(F(kEnemy + 88) == 640.3f && here(), "%X: placed, its choice: %g, %g", vt, F(kEnemy + to), F(kEnemy + to + 4));
        continue;
      }
      const u32 s = how ? gr::HoldCopy(kPlayerH, kEnemyH, Carry()) : 0;
      EXPECT((how ? s != 0 : Grab() == gr::Why::kOk) && here(), "%X: a choice from before the hold", vt);
      Think(), choice();
      if (how) gr::EndGrab(s, gr::End::kReleased);
      else gr::ReleaseHeld(kPlayerH);
      EXPECT(F(kEnemy + 88) == 320 && here(), "%X: let go, its choice: %g, %g", vt, F(kEnemy + to), F(kEnemy + to + 4));
    }
  // frank's is its own place; succ's is dropped as it came
  Reset(), g_mem->W32(kEnemy, 0x821E40A8), W(kEnemy + 0xF454, 999), W(kEnemy + 0xF458, 111), g_mem->W8(kEnemy + 0xF3B4, 1);
  Grab(), Think(), gr::ReleaseHeld(kPlayerH);
  EXPECT(F(kEnemy + 0xF454) == F(kEnemy + 88) && F(kEnemy + 0xF458) == F(kEnemy + 92) && !g_mem->R8(kEnemy + 0xF3B4), "frank: %g, %g",
         F(kEnemy + 0xF454), F(kEnemy + 0xF458));
  Reset(), g_mem->W32(kEnemy, 0x821E5090), Grab(), Think(), g_mem->W8(kEnemy + 0xF3DC, 1), gr::ReleaseHeld(kPlayerH);
  EXPECT(!g_mem->R8(kEnemy + 0xF3DC), "succ: a place of the host's");
  // put down while it waits for a choice nobody will make: online it goes back to where one is made; with one, or offline, not
  for (bool online : {true, false})
    for (bool has : {false, true}) {
      const bool goes = online && !has;
      own(0x821E3DC0), g_mem->W32(kEnemy + 0xF3AC, 13), g_mem->W32(kEnemy + 0xF3B4, 1), g_mem->W8(kEnemy + 0xF4E4, has);
      const u32 s = gr::HoldCopy(kPlayerH, kEnemyH, Carry());
      Think(), g_online = online, gr::EndGrab(s, gr::End::kReleased);
      EXPECT(g_mem->R8(kEnemy + 0xF3A8) == 1, "dullahan: awake for good");
      EXPECT(s && g_mem->R32(kEnemy + 0xF3AC) == (goes ? 12u : 13u) && g_mem->R32(kEnemy + 0xF3B4) == (goes ? 0u : 1u), "dullahan, online %d, a choice %d: %u",
             online, has, g_mem->R32(kEnemy + 0xF3AC));
      own(0x821E3FB0), g_mem->W8(kEnemy + 0xF430, has);
      const u32 s2 = gr::HoldCopy(kPlayerH, kEnemyH, Carry());
      Think(), g_online = online, gr::EndGrab(s2, gr::End::kReleased);
      EXPECT(s2 && g_mem->R8(kEnemy + 0xF44C) == (goes ? 1 : 0), "final, online %d, a choice %d", online, has);
    }
  // (another PC's grab, his entrance not over here: it is still to come)
  own(0x821E3DC0), g_mem->W32(kEnemy + 0xF3AC, 13), g_mem->W32(kEnemy + 0xF3B4, 1), g_mem->W8(kEnemy + 0xF4BE, 0);
  const u32 early = gr::HoldCopy(kPlayerH, kEnemyH, Carry());
  Think(), g_online = true, gr::EndGrab(early, gr::End::kReleased), g_online = false;
  EXPECT(early && g_mem->R32(kEnemy + 0xF3AC) == 1 && !g_mem->R32(kEnemy + 0xF3B4), "dullahan, before his entrance: %u", g_mem->R32(kEnemy + 0xF3AC));
  // the Final Guard's room is the one it is put down in (cell (20, 40) of the map)
  own(0x821E3FB0), g_mem->W8(kEnemy + 0xF3F9, 9), Grab(), Think();
  g_mem->W32(kWorld + 0x14, kHeap + 0xA0000), W16(kHeap + 0xA0000 + 2 * (40 * 100 + 20), 0x0733);
  gr::ReleaseHeld(kPlayerH);
  EXPECT(F(kEnemy + 88) == 320 && static_cast<int>(F(kEnemy + 92)) / 16 == 40, "its row: %g", F(kEnemy + 92));
  EXPECT(g_mem->R8(kEnemy + 0xF3F8) == 0 && g_mem->R8(kEnemy + 0xF3F9) == 7, "final: its room %u", g_mem->R8(kEnemy + 0xF3F9));
  own(0x821E3FB0), g_mem->W8(kEnemy + 0xF3F9, 9), Grab(), Think();
  g_mem->W32(kWorld + 0x14, kHeap + 0xA0000), W16(kHeap + 0xA0000 + 2 * (40 * 100 + 20), 0x0033);
  gr::ReleaseHeld(kPlayerH);
  EXPECT(g_mem->R8(kEnemy + 0xF3F9) == 9, "final: no room there, its old one: %u", g_mem->R8(kEnemy + 0xF3F9));
  // another PC's grab of Glasya Labolas in its beam: the beam is out, its time up; before it burns nothing changes
  for (u32 step : {4u, 2u}) {
    constexpr u32 kBeam = kHeap + 0x73000;
    own(0x821E4238), g_mem->W32(kEnemy + 0xF3A4, 6), g_mem->W32(kEnemy + 0xF3D0, step), g_mem->W32(kEnemy + 0xFEBC, kBeam), g_mem->W8(kBeam + 380, 1);
    EXPECT(gr::HoldCopy(kPlayerH, kEnemyH, Carry()) != 0 && g_mem->R8(kBeam + 380) == (step == 4 ? 0 : 1) && (F(kEnemy + 0xF3DC) > 100) == (step == 4),
           "grasha, step %u: its beam", step);
  }
  // another PC asks for ours: his beam here is no reason against it (each PC runs his fight by itself), all else is
  own(0x821E4238), g_mem->W32(kEnemy + 0xF3A4, 6);
  EXPECT(gr::CheckEnemy(kEnemyH) == gr::Why::kBusy && gr::CheckForOther(kEnemyH) == gr::Why::kOk, "grasha in his beam: another PC may have him");
  EXPECT(gr::HoldCopy(kPlayerH, kEnemyH, Carry()) != 0 && gr::CheckForOther(kEnemyH) == gr::Why::kHeld, "grasha in his beam, held: nobody else");
  own(0x821E4238), g_mem->W32(kEnemy + 0xF3A4, 6), g_mem->W8(kEnemy + 466, 1);
  EXPECT(gr::CheckForOther(kEnemyH) == gr::Why::kDying, "grasha in his beam, dying: no");
  own(0x821E4238), g_mem->W32(kEnemy + 0xF3A4, 0);
  EXPECT(gr::CheckForOther(kEnemyH) == gr::Why::kInactive, "grasha not begun: no");
  own(0x821E3DC0), g_mem->W32(kEnemy + 0xF3AC, 8);
  EXPECT(gr::CheckForOther(kEnemyH) == gr::Why::kBusy, "Dullahan in his leap: busy for another PC too");
  // they stand high above their feet: never with them in the floor, held, let go or thrown
  for (auto [vt, under, at] : {std::tuple{0x821E3DC0u, 71.f, 0xF3ACu}, std::tuple{0x821E3FB0u, 80.f, 0xF448u}, std::tuple{0x821E3ED8u, 53.f, 0u}}) {
    const auto high = [&, vt = vt, under = under, at = at] {
      own(vt), W(kEnemy + 92, kFloorY - 1 - under);
      if (at == 0xF3AC) g_mem->W32(kEnemy + at, 3);
      if (vt == 0x821E3ED8) g_mem->W32(kEnemy + 452, 3);
      g_mem->W32(kEnemy + 424, 0), g_mem->W32(kEnemy + 428, 0), g_mem->W32(kEnemy + 432, 3);
      for (u32 k = 0; k < 24; k += 8) W(kEnemy + 400 + k, 0), W(kEnemy + 404 + k, under);
    };
    const auto over = [&, under = under] { return F(kEnemy + 92) + under <= kFloorY; };
    high();
    EXPECT(gr::GrabEnemy(kPlayerH, kEnemyH, Carry(), true) == gr::Why::kOk && Think() && over(), "%X: held, his feet %g", vt, F(kEnemy + 92) + under);
    gr::Throw(kPlayerH, Toss(200, -100)), g_log.clear();
    for (int n = 0; Drain(), Update(), Think() && n < 600;) n++;
    EXPECT(Logged(": landed") && over() && F(kEnemy + 92) + under >= kFloorY - 3, "%X: landed, his feet %g", vt, F(kEnemy + 92) + under);
    high(), gr::GrabEnemy(kPlayerH, kEnemyH, Carry(), true), Think(), gr::ReleaseHeld(kPlayerH);
    EXPECT(over(), "%X: let go, his feet %g", vt, F(kEnemy + 92) + under);
  }
  // where homing shots fly to and the numbers stand: with it when its class sets it itself, else left to the game
  for (u8 self : {1, 0}) {
    Reset(), g_mem->W8(kEnemy + 0xF378, self), W(kEnemy + 0xF37C, 405), W(kEnemy + 0xF380, 700);
    Grab(), Think();
    EXPECT(F(kEnemy + 0xF37C) == (self ? 325 : 405) && Near(F(kEnemy + 0xF380), self ? 636 : 700), "the aim point: %g, %g",
           F(kEnemy + 0xF37C), F(kEnemy + 0xF380));
  }
  // the Gurkha Master with its blade out of its hand: refused, and only for that byte
  Reset(), g_mem->W32(kEnemy, 0x821E5368), g_mem->W8(kEnemy + 0xF404, 1);
  EXPECT(Grab() == gr::Why::kBusy, "troop: its blade is out");
  g_mem->W32(kEnemy + 0xF404, 0x00FFFFFF);
  EXPECT(Grab() == gr::Why::kOk, "troop: its blade is back");
}
void BossNet() {
  const auto point = [](u32 at) { return std::pair{F(kEnemy + at), F(kEnemy + at + 4)}; };
  const auto old = [](std::initializer_list<u32> ats) { for (u32 at : ats) W(kEnemy + at, 500), W(kEnemy + at + 4, 600); };
  const std::pair none{kNone, kNone}, zero{0.0f, 0.0f};
  const struct {
    u32 vt, state, to, from, to2, from2;
    bool here;
  } rows[] = {{kPuppet, 3, 0xFC0C, 0xFC04, 0, 0, false},       {kGergoth, 14, 65892, 65884, 65936, 65928, false},
              {kMenace, 1, 62492, 62512, 0, 0, false},         {kDemon, 0, 62560, 62552, 62588, 62580, true},
              {kDra3, 1, 63364, 63356, 63392, 63384, true}};
  for (const auto& r : rows) {
    const auto gone = [&](const char* when) {
      const std::pair want = r.here ? point(88) : none;
      EXPECT(point(r.to) == want && point(r.from) == zero, "%08X: %s: %g, %g", r.vt, when, F(kEnemy + r.to), F(kEnemy + r.from));
      if (r.to2) EXPECT(point(r.to2) == want && point(r.from2) == zero, "%08X: %s, the second", r.vt, when);
    };
    const auto set = [&] { r.to2 ? old({r.to, r.from, r.to2, r.from2}) : old({r.to, r.from}); };
    Boss(r.vt, r.state), set();
    EXPECT(Grab() == gr::Why::kOk, "%08X: grab", r.vt);
    gone("held");
    set(), Update(), Think(), gr::ReleaseHeld(kPlayerH);
    gone("let go");
    Boss(r.vt, r.state), set(), g_online = true;
    const u32 s = gr::HoldCopy(kPlayerH, kEnemyH, Carry());
    set(), gr::PutCopy(s, 450, 600), gr::EndGrab(s, gr::End::kLanded);
    EXPECT(F(kEnemy + 88) == 450, "%08X: a copy's end", r.vt);
    gone("a copy's end");
    Boss(r.vt, r.state), Grab(), set(), g_mem->W8(kEnemy + 466, 1), Think();
    EXPECT(point(r.to) == std::pair(500.0f, 600.0f), "%08X: dies: his point kept", r.vt);
  }
}
void BossSteps() {
  // the extras of those whose extras decide nothing; the own calls of the others
  const struct {
    u32 vt, state, extras, call;
  } rows[] = {{kPuppet, 3, 1, 0}, {kGergoth, 0, 0, 0}, {kMenace, 1, 0, 0x822AAA68},
              {kFighter, 4, 1, 0}, {kDemon, 0, 0, 0}, {kDra3, 1, 0, 0x8228D320}};
  for (const auto& r : rows) {
    Boss(r.vt, r.state), Grab();
    EXPECT(Update() && g_extras.size() == r.extras, "%08X: extras %zu", r.vt, g_extras.size());
    EXPECT(r.call ? g_calls == std::vector<u32>{r.call} : g_calls.empty(), "%08X: own calls %zu", r.vt, g_calls.size());
    g_mem->W8(kEnemy + 279, 0), Update();
    EXPECT(g_extras.size() == r.extras && g_calls.size() == (r.call != 0), "%08X: not active: none", r.vt);
  }
  // Menace's boxes ask for the hits: the first list, then the second when nothing hit; never an empty record
  constexpr u32 kFirst = kHeap + 0x70000, kSecond = kHeap + 0x70100;
  const auto menace = [&] {
    Boss(kMenace, 1), g_mem->W32(kEnemy + 468, 0x40000000);
    g_mem->W32(kEnemy + 62536 + 4, kFirst), g_mem->W32(kEnemy + 62536 + 8, kFirst + 12);
    g_mem->W32(kEnemy + 62520 + 4, kSecond), g_mem->W32(kEnemy + 62520 + 8, kSecond + 8);
    g_mem->W32(kFirst, 11), g_mem->W32(kFirst + 4, 0xFFFFFFFF), g_mem->W32(kFirst + 8, 12);
    g_mem->W32(kSecond, 21), g_mem->W32(kSecond + 4, 22);
    Grab(), Think();
  };
  const auto asked = [](std::vector<u32> want) {
    std::vector<u32> got;
    for (const Ask& a : g_asks) {
      got.push_back(a.record);
      EXPECT(a.what == 1 && a.zeroed, "menace: asked as the game does");
    }
    return got == want;
  };
  menace();
  EXPECT(asked({11, 12, 21, 22}), "menace: every box asks: %zu", g_asks.size());
  EXPECT(Near(F(kEnemy + 88), 320), "and he is in the hand");
  g_asks.clear(), g_hit_record = 12, Think();
  EXPECT(asked({11, 12}), "menace: hit in the first list: %zu", g_asks.size());
  g_asks.clear(), g_hit_record = 21, Think();
  EXPECT(asked({11, 12, 21}), "menace: hit in the second: %zu", g_asks.size());
  g_asks.clear(), g_hit_record = 0, g_mem->W32(kEnemy + 468, 6), Think();
  EXPECT(g_asks.size() == 4 && g_asks[0].what == 6, "menace: what for: his own word");
  g_asks.clear(), g_ask_kills = true, Think();
  EXPECT(g_asks.size() == 1, "menace: dead at the first: no more: %zu", g_asks.size());
  EXPECT(!Think() && !gr::Any(), "and his own think takes over");
  menace(), g_mem->W32(kEnemy + 62536 + 8, kFirst - 4), g_mem->W32(kEnemy + 62520 + 4, 0), g_asks.clear(), Think();
  EXPECT(g_asks.empty(), "menace: broken lists: nothing asked");
  Boss(kGergoth, 0), Grab(), Think();
  EXPECT(g_asks.empty(), "gergoth asks in his own function");
  // Dracula's hands go with him
  Boss(kDra3, 1);
  for (u32 i = 0; i < 3; i++)
    for (u32 k = 0; k < 6; k++) W(kEnemy + 0xF3BC + 40 * i + 4 * k, 100.0f * static_cast<float>(i + 1) + static_cast<float>(k));
  W(kEnemy + 0xF3BC + 24, 7), Grab(), Think();
  const float dx = F(kEnemy + 88) - 400, dy = F(kEnemy + 92) - kFloorY;
  bool with = true;
  for (u32 i = 0; i < 3; i++)
    for (u32 k = 0; k < 6; k++)
      with = with && Near(F(kEnemy + 0xF3BC + 40 * i + 4 * k), 100.0f * static_cast<float>(i + 1) + static_cast<float>(k) + (k % 2 ? dy : dx));
  EXPECT(with && dx != 0 && dy != 0 && F(kEnemy + 0xF3BC + 24) == 7, "his hands, home, now and target; nothing beside them");
  // the Puppet Master: marked for his chooser; a flight begins again, any other state goes on
  const auto puppet = [&](u32 state) {
    Boss(kPuppet, state);
    for (u32 at : {0xF3ACu, 0xF3C0u, 0xF658u, 0xF5D8u, 0xF5DCu, 0xF5B8u, 0xF5BCu, 0xF598u}) g_mem->W32(kEnemy + at, 2);
    g_mem->W8(kEnemy + 0xF3B8, 1);
    EXPECT(Grab() == gr::Why::kOk && Think() && g_mem->R32(kEnemy + 0xF3AC) == 2, "puppet: held: his flight waits");
    gr::ReleaseHeld(kPlayerH);
    EXPECT(gr::WasPutDown(kEnemyH, kEnemy), "puppet: put down");
  };
  puppet(5);
  EXPECT(!g_mem->R32(kEnemy + 0xF3AC) && !g_mem->R32(kEnemy + 0xF3C0) && !g_mem->R32(kEnemy + 0xF658) && !g_mem->R8(kEnemy + 0xF3B8) &&
             g_mem->R32(kEnemy + 0xF5D8) == 0xFFFFFFFF && g_mem->R32(kEnemy + 0xF5DC) == 0xFFFFFFFF && F(kEnemy + 0xF5B8) == 0 &&
             F(kEnemy + 0xF5BC) == 0 && g_mem->R32(kEnemy + 0xF598) == 2,
         "puppet: his flight begins again, its target kept");
  puppet(6);
  EXPECT(g_mem->R32(kEnemy + 0xF3AC) == 2 && g_mem->R8(kEnemy + 0xF3B8) == 1, "puppet: another state goes on");
  // the kit's grab passes Dracula's controller by: his form stands at the same place
  Boss(kFighter, 4);
  std::memcpy(g_mem->base() + kEnemy2, g_mem->base() + kEnemy, 0x200);
  g_mem->W32(kEnemy2, kDracula), g_mem->W32(kEnemy2 + 4, kEnemy2H), Entity(kEnemy2H, kEnemy2);
  g_word = "1", g_mem->W32(kInput, 0x200), Drain();
  EXPECT(gr::Has(kEnemyH) && !gr::Has(kEnemy2H), "the form is grabbed, not the controller");
}

// ---- the DLC bosses: a stand-in of the exe and its module's object
constexpr u32 kStandIn = 0x821E1960, kMo = kHeap + 0x80000, kMoVt = kHeap + 0x88000, kNode = kHeap + 0x89000;
constexpr u32 kBoxList = kHeap + 0x8A000, kBox = kHeap + 0x8A100;
struct Module {
  u32 a, b, c;   // its class's functions at vt+20, +24, +332
};
constexpr Module kRyu{0x1ED0, 0x1FA0, 0x1678}, kLegion{0x00D0, 0x22C0, 0x18C0}, kBeel{0x1F78, 0x2530, 0x1898};
constexpr Module kCount{0x1E40, 0x2268, 0x1830}, kPet{0x1540, 0x1558, 0x1540}, kMedusa{0x1700, 0x1700, 0x1EA8};
i32 I(u32 a) { return static_cast<i32>(g_mem->R32(a)); }
// In a fight, in the state; the boss byte set
void Dlc(const Module& mod, u32 state, u32 code = 0x8BF10000) {
  Reset();
  g_mem->W32(kEnemy, kStandIn), g_mem->W8(kEnemy + 236, 1), g_mem->W32(kEnemy + 0xF3D8, kMo);
  g_mem->W32(kStandIn + 0x6C, kExtrasAt), g_mem->W32(kStandIn + 0x5C, kDeathAt);
  g_mem->W32(kMo, kMoVt);
  g_mem->W32(kMoVt + 20, code | mod.a), g_mem->W32(kMoVt + 24, code | mod.b), g_mem->W32(kMoVt + 332, code | mod.c);
  if (&mod == &kLegion) g_mem->W8(kMo + 17625, 1), g_mem->W32(kMo + 17760, state), g_mem->W8(kMo + 18008, 1);
  if (&mod == &kRyu || &mod == &kMedusa) g_mem->W32(kMo + 17600, state);
  if (&mod == &kBeel) g_mem->W8(kMo + 17616, 1), g_mem->W32(kMo + 17604, state);
  if (&mod == &kCount) g_mem->W32(kMo + 17624, 1), g_mem->W32(kMo + 17604, state);
}
void DlcStates() {
  using gr::Why;
  const struct {
    const Module* mod;
    const char* name;
    u32 states;
    std::vector<u32> intro, busy;
    Why open;
  } rows[] = {{&kRyu, "ryukotsuki", 13, {0}, {3, 7, 11, 12}, Why::kOk},
              {&kLegion, "legion", 6, {}, {1, 2, 3}, Why::kOk},
              {&kBeel, "beelzebub", 4, {}, {}, Why::kFixed},
              {&kCount, "the count", 12, {}, {11}, Why::kOk},
              {&kPet, "his pet", 1, {}, {}, Why::kParts},
              {&kMedusa, "queen medusa", 5, {0}, {3}, Why::kOk}};
  const auto has = [](const std::vector<u32>& v, u32 x) { return std::find(v.begin(), v.end(), x) != v.end(); };
  for (const auto& r : rows)
    for (u32 s = 0; s < r.states; s++)
      for (u32 code : {0x8BF10000u, 0x86010000u}) {   // (the official one, a copy's own slot)
        Dlc(*r.mod, s, code);
        const Why want = has(r.intro, s) ? Why::kInactive : has(r.busy, s) ? Why::kBusy : r.open, w = Grab();
        EXPECT(w == want, "%s, state %u: %s", r.name, s, gr::WhyText(w));
      }
  const auto with = [&](const Module& mod, u32 state, auto&& change, Why want, const char* what) {
    Dlc(mod, state), change();
    const Why w = Grab();
    EXPECT(w == want, "%s: %s", what, gr::WhyText(w));
  };
  with(kLegion, 2, [] { g_mem->W8(kMo + 18008, 0); }, Why::kOk, "legion: its laser is over, the attack's number stays");
  with(kLegion, 5, [] { g_mem->W8(kMo + 17625, 0), g_mem->W8(kMo + 17624, 1); }, Why::kInactive, "legion: nobody there yet");
  with(kCount, 1, [] { g_mem->W32(kMo + 17624, 0); }, Why::kInactive, "the count: rising");
  with(kCount, 9, [] { g_mem->W8(kEnemy + 285, 0); }, Why::kBusy, "the count: his charge");
  with(kRyu, 2, [] { g_mem->W32(kMoVt + 24, 0x8BF11FA4); }, Why::kBoss, "a boss of a module nobody read");
  with(kRyu, 2, [] { g_mem->W32(kEnemy + 0xF3D8, 0); }, Why::kBoss, "no module's object");
  Dlc(kBeel, 1);
  EXPECT(gr::GrabEnemy(kPlayerH, kEnemyH, Carry(), true) == Why::kOk, "beelzebub, allowed");
  Dlc(kBeel, 1), g_mem->W8(kMo + 17616, 0);
  EXPECT(gr::GrabEnemy(kPlayerH, kEnemyH, Carry(), true) == Why::kInactive, "beelzebub, before his fight");
  Dlc(kBeel, 3);
  EXPECT(gr::GrabEnemy(kPlayerH, kEnemyH, Carry(), true) == Why::kBusy, "beelzebub, dying");
  // no body record of its own: its boxes say whether it can be touched
  const auto boxes = [&](u32 record, u32 broken) {
    Dlc(kLegion, 5), g_mem->W32(kEnemy + 452, 0xFFFFFFFF);
    g_mem->W32(kEnemy + 0xF3A8, kBoxList), g_mem->W32(kEnemy + 0xF3AC, kBoxList + 104);
    g_mem->W32(kBoxList, kBox), g_mem->W32(kBoxList + 52, kBox + 0x40);
    g_mem->W32(kBox, 0xFFFFFFFF), g_mem->W32(kBox + 0x40, record), g_mem->W8(kBox + 0x40 + 28, static_cast<u8>(broken));
    return Grab();
  };
  EXPECT(boxes(7, 0) == Why::kOk, "one box there");
  EXPECT(boxes(7, 1) == Why::kHidden && boxes(0xFFFFFFFF, 0) == Why::kHidden, "broken, none");
  // while held: neither of its own two functions of a frame
  Dlc(kRyu, 2), Grab();
  EXPECT(Update() && Think() && g_extras.empty() && Near(F(kEnemy + 88), 320), "held as every DLC enemy");
}
// Queen Medusa: what her pause ends at, and the host's choices not used yet, are here when she is put down
void DlcMedusa() {
  constexpr u32 kEnd = kNode + 0x200;
  bool official = true;
  const auto boss = [&] {
    Dlc(kMedusa, 4, official ? 0x88B10000 : 0x86010000);
    for (u32 k = 0; k < 24; k += 4) W(kMo + 17700 + k, 900);
    g_mem->W8(kMo + 17728, 1), g_mem->W8(kMo + 17729, 1);
    // (a list of two: end -> a -> b -> end)
    g_mem->W32(kMo + 17684 + 4, kEnd), g_mem->W32(kMo + 17684 + 8, 2);
    g_mem->W32(kEnd, kNode), g_mem->W32(kNode, kNode + 0x100), g_mem->W32(kNode + 0x100, kEnd);
    for (u32 n : {kNode, kNode + 0x100})
      for (u32 k = 8; k < 40; k += 4) g_mem->W32(n + k, 0x11111111);
  };
  const auto here = [&](const char* what) {
    const float x = F(kEnemy + 88), y = F(kEnemy + 92);
    EXPECT(F(kMo + 17704) == x && F(kMo + 17708) == y && F(kMo + 17712) == x && F(kMo + 17716) == y && F(kMo + 17700) == 900 &&
               F(kMo + 17720) == 900 && !g_mem->R8(kMo + 17728) && g_mem->R8(kMo + 17729),
           "medusa, %s: her points: %g, %g", what, F(kMo + 17712), F(kMo + 17716));
    const u32 word = static_cast<u32>(static_cast<int>(x * 10.0f)) << 16 | static_cast<u32>(static_cast<int>(y * 10.0f));
    for (u32 n : {kNode, kNode + 0x100})
      EXPECT(g_mem->R32(n + 16) == word && I(n + 28) == (official ? static_cast<int>(x * 10.0f) : 0x11111111) &&
                 I(n + 32) == (official ? static_cast<int>(y * 10.0f) : 0x11111111) &&
                 g_mem->R32(n + 12) == 0x11111111 && g_mem->R32(n + 20) == 0x11111111 && g_mem->R32(n + 24) == 0x11111111 &&
                 g_mem->R32(n + 36) == 0x11111111,
             "medusa, %s: a choice of the host's: its place only", what);
  };
  boss(), Grab(), Think();
  EXPECT(F(kMo + 17712) == 900, "medusa, held: nothing yet");
  gr::ReleaseHeld(kPlayerH), here("let go");
  boss(), Grab(), Think(), gr::Throw(kPlayerH, Toss(100, 0));
  for (int n = 0; Update() && Think() && n < 600;) n++;
  here("thrown");
  boss(), gr::PlaceEnemy(kEnemyH, 450, 600), here("only the end was heard of");
  boss(), g_mem->W32(kMo + 17684 + 4, 0), Grab(), Think();
  EXPECT(gr::ReleaseHeld(kPlayerH) == gr::Why::kOk && F(kMo + 17712) == F(kEnemy + 88), "medusa: no list");
  EXPECT(!gr::AnyPutDown(), "medusa: nothing left to do");
  // (a copy's entries end with the record)
  official = false, boss(), Grab(), Think(), gr::ReleaseHeld(kPlayerH), here("a copy");
}
// Ryukotsuki: his hops end at the floor he is on until something takes him home
void DlcRyukotsuki() {
  const auto boss = [&](u32 state, u32 step) {
    Dlc(kRyu, state), g_mem->W32(kMo + 17604, step);
    W(kMo + 17704, 900), W(kMo + 17708, 300), W(kEnemy + 132, 0);
  };
  const auto start = [&](float x, float y) { return Near(F(kMo + 17704), x) && Near(F(kMo + 17708), y); };
  const auto put = [&] {
    EXPECT(Grab() == gr::Why::kOk && Think(), "ryukotsuki: held");
    gr::ReleaseHeld(kPlayerH);
    EXPECT(!Think(), "his own think");
  };
  boss(2, 2), put();
  EXPECT(start(900, kFloorY - 1), "in a hop: it ends on the floor under him: %g", F(kMo + 17708));
  W(kEnemy + 92, 650), Think();
  EXPECT(start(900, kFloorY - 1), "still in it");
  // walks up a step: that is his height then; in the air it is not
  g_mem->W32(kMo + 17604, 1), W(kEnemy + 92, 700), g_mem->W8(kMo + 67, 1), Think();
  EXPECT(start(900, kFloorY - 1), "in the air");
  g_mem->W8(kMo + 67, 0), W(kEnemy + 132, 3), Think();
  EXPECT(start(900, kFloorY - 1), "falling");
  W(kEnemy + 132, 0), Think();
  EXPECT(start(900, 700), "on the ground: %g", F(kMo + 17708));
  // vanishes: first where he is, then at an x of his room
  g_mem->W32(kMo + 17604, 3), g_mem->W8(kMo + 17701, 0), Think();
  EXPECT(F(kEnemy + 92) == 700 && gr::AnyPutDown(), "flickering");
  g_mem->W8(kMo + 17701, 1), W(kEnemy + 88, 880), Think();
  EXPECT(F(kEnemy + 92) == 300 && F(kEnemy + 88) == 880 && start(900, 300) && !gr::AnyPutDown(), "home: %g", F(kEnemy + 92));
  W(kEnemy + 92, 500), Think();
  EXPECT(F(kEnemy + 92) == 500 && start(900, 300), "and left alone from then on");
  // taken after the vanishing had moved him: it moves him once more
  boss(2, 3), g_mem->W8(kMo + 17701, 1), W(kMo + 17648, 1.49f), put();
  EXPECT(!g_mem->R8(kMo + 17701) && F(kMo + 17648) == 0 && F(kEnemy + 92) != 300 && gr::AnyPutDown(), "vanishing again");
  // twice put down: his start point is still the first
  boss(6, 1), put();
  EXPECT(start(900, kFloorY - 1), "second form");
  put(), g_mem->W32(kMo + 17600, 7), Think();
  EXPECT(start(900, 300) && !gr::AnyPutDown(), "his second burst ends at his start point: %g", F(kMo + 17708));
  boss(10, 1), put();
  EXPECT(start(900, 300) && !gr::AnyPutDown(), "third form: nothing to do");
  boss(2, 1), g_pit = false, put(), g_mem->W32(kMo + 17600, 3), g_mem->W32(kMo + 17604, 0), W(kEnemy + 92, 500), Think();
  EXPECT(start(900, kFloorY - 1), "his first burst, begun in the air: over the floor");
  boss(2, 1), put(), g_mem->W8(kEnemy + 466, 1), W(kEnemy + 92, 500), Think();
  EXPECT(start(900, kFloorY - 1), "dying: left alone");
}
// R. The Count: his room is where he was put down
void DlcCount() {
  const auto boss = [&](u32 state) {
    Dlc(kCount, state);
    g_mem->W32(kMo + 17732, 100), g_mem->W32(kMo + 17736, 200), g_mem->W32(kMo + 17740, 5000), g_mem->W32(kMo + 17744, 5600);
    g_mem->W32(kMo + 17748, 38), W(kMo + 17644, 5300), W(kMo + 17704, -1), W(kMo + 17828, 5100), W(kMo + 17832, 150);
    g_wall_x = 800;
  };
  const auto put = [&] {
    EXPECT(Grab() == gr::Why::kOk && Think(), "the count: held");
    gr::ReleaseHeld(kPlayerH);
    EXPECT(!Think() && !gr::AnyPutDown(), "the count: once");
  };
  boss(4), put();
  EXPECT(I(kMo + 17732) == 0 && I(kMo + 17736) == kFloorY - 1 && I(kMo + 17740) == 0 && I(kMo + 17744) == 799 && I(kMo + 17748) == 51,
         "his new room: %d, %d, %d to %d, %d columns", I(kMo + 17732), I(kMo + 17736), I(kMo + 17740), I(kMo + 17744), I(kMo + 17748));
  EXPECT(F(kMo + 17644) == 5300 && F(kMo + 17828) == 5100, "no way under way, no flames");
  boss(2), put();
  EXPECT(F(kMo + 17644) == 783, "a teleport ends in the new room: %g", F(kMo + 17644));
  boss(3), put();
  EXPECT(F(kMo + 17644) == F(kEnemy + 88), "a dash ends here");
  boss(8), g_mem->W8(kMo + 17804, 1), put();
  EXPECT(F(kMo + 17828) == F(kEnemy + 88) - 8 && F(kMo + 17832) == F(kEnemy + 92) - 44, "his flames come from him");
  boss(10), g_mem->W8(kMo + 17804, 1), put();
  EXPECT(F(kMo + 17828) == 5100, "those at the player stay there");
  boss(4), g_wall_x = 360, put();
  EXPECT(I(kMo + 17740) == 0 && I(kMo + 17744) == 351, "to the wall in whole cells: %d", I(kMo + 17744));
  boss(4), Grab(), Think(), g_pit = true, gr::ReleaseHeld(kPlayerH), Think();
  EXPECT(I(kMo + 17736) == 200 && I(kMo + 17740) == 5000 && gr::AnyPutDown(), "no floor: his old room");
  g_pit = false, Think();
  EXPECT(I(kMo + 17736) == 200 && gr::AnyPutDown(), "until his teleport");
  g_mem->W32(kMo + 17604, 2), g_mem->W32(kMo + 17608, 1), Think();
  EXPECT(gr::AnyPutDown(), "on his way");
  g_mem->W32(kMo + 17608, 2), Think();
  EXPECT(gr::AnyPutDown(), "a teleport that had landed before he was taken");
  W(kEnemy + 92, 200), Think();
  EXPECT(I(kMo + 17736) == 200 && !gr::AnyPutDown(), "is home again");
  // his true form can't teleport: any place is his room; also when he changes before he got home
  boss(4), Grab(), Think(), g_pit = true, gr::ReleaseHeld(kPlayerH), Think(), g_pit = false;
  g_mem->W32(kMo + 17624, 2), g_mem->W32(kMo + 17604, 5), Think();
  EXPECT(I(kMo + 17736) == kFloorY - 1 && I(kMo + 17744) == 799 && !gr::AnyPutDown(), "his true form: here");
  boss(6), g_mem->W32(kMo + 17624, 2), g_wall_x = 64, W(kEnemy + 88, 30), W(kEnemy + 92, kFloorY);
  gr::PlaceEnemy(kEnemyH, 30, static_cast<float>(kFloorY)), Think();
  EXPECT(I(kMo + 17736) == kFloorY - 1 && I(kMo + 17740) == 0 && I(kMo + 17744) == 63 && gr::AnyPutDown(), "a narrow one too: %d",
         I(kMo + 17744));
  g_wall_x = 800, W(kEnemy + 88, 200), Think();
  EXPECT(I(kMo + 17744) == 799 && !gr::AnyPutDown(), "and the wide one he hops into");
  boss(4), g_wall_x = 64, gr::PlaceEnemy(kEnemyH, 30, static_cast<float>(kFloorY)), Think();
  EXPECT(I(kMo + 17736) == 200 && gr::AnyPutDown(), "narrow, his first form: his old room");
  // his picture stands still in the hand, whatever the mod asked for
  boss(4);
  gr::HoldArgs loose = Carry();
  loose.freeze = false;
  EXPECT(Grab(loose) == gr::Why::kOk && Think() && Still(), "a boss's picture stands still");
}

int main() {
  GuestMem mem;
  g_mem = &mem;
  mem.Map(kImage, kImageSize), mem.Map(kHeap, kHeapSize), mem.Map(kStack, kStackSize);
  gr::Arm(false);
  EXPECT(!hod::bus::Armed(hod::HookId::StageUpdate), "another build: no hooks");
  gr::Arm(true);
  EXPECT(hod::bus::Armed(hod::HookId::StageUpdate), "armed");
  Refusals();
  Held();
  Astarte();
  DeathBoss();
  Brauner();
  BossStates();
  BossBodies();
  GergothModel();
  ModelStays();
  BodyGoesWith();
  BossNet();
  BossSteps();
  DlcStates();
  DlcMedusa();
  DlcRyukotsuki();
  DlcCount();
  ClassPoints();
  HoldEnds();
  Thrown();
  BodyFallback();
  Online();
  TestGrab();
  Switches();
  if (g_fail) return std::printf("%d FAILED\n", g_fail), 1;
  std::printf("grab, the game side: all passed\n");
  return 0;
}
