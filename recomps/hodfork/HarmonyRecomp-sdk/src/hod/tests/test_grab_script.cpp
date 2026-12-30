// hod.grab and its family (behaviour/bh_grab.h) from a real mod: the whole vendored behaviour engine in this test, a Lua
// script and a WebAssembly module loaded by its own loader, the grab core, its game side and the port of the game's hit
// function, on a fake guest memory. The frame is the game's: the drain, the events, the enemies' thinks, then the
// strikes meet the enemies. The game's damage is a stand-in (power off the HP, one hit an enemy and frame, the repeat
// window by key). Checked: the four damage moments (§2.4) alone and in every combination, who is hurt and how often.
#include "gen_harness.h"

#include <array>
#include <atomic>
#include <cmath>
#include <cstdarg>
#include <filesystem>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "../../online/game/game.h"
#include "../api/model/model.h"
#include "../api/model/model_game.h"
#include "../bus.h"
#include "../grab/grab_game.h"
#include "../spawn/spawn.h"

// ---- what bh_host.cpp gives the engine
#define HOD_FORK_HOST 1
#define HOD_FEATURE_HUB 1
#define HOD_FEATURE_BEHAVIOUR 1
#define HOD_CTX_F0 0x160
static std::vector<std::string> g_log;
static void logf(const char* fmt, ...) {
  char line[2048];
  va_list a;
  va_start(a, fmt);
  vsnprintf(line, sizeof line, fmt, a);
  va_end(a);
  g_log.push_back(line);
}
static wchar_t g_dir[32768];
static int (*g_ep_path_step)(uint8_t*, uint32_t, double, bool, double*, double*) = nullptr;
static int (*g_ep_path_has)(uint8_t*, uint32_t) = nullptr;
static int (*g_ep_path_anim)(uint8_t*, uint32_t, int) = nullptr;
#define BH_ENEMY_PATH_STEP g_ep_path_step
static bool gok(uint8_t*, uint32_t a, uint32_t, uint32_t = 4) { return a != 0; }
static uint32_t ld32(uint8_t* base, uint32_t a) { return _byteswap_ulong(*(uint32_t*)(base + a)); }
#include "../behaviour/proxy/hodproxy/collshapes.h"
#include "../behaviour/bh_charuuid.h"
#include "../behaviour/bh_itemext.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_engine.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_boxes.h"
namespace bh {
static int api_clear_stage(lua_State*) { return 0; }   // (bh_levelevents.h's, not used here)
static int api_skeletons_go_on(lua_State*) { return 0; }
static int api_next_chapter(lua_State*) { return 0; }
static int api_pick_up_hint(lua_State*) { return 0; }
static int api_break_thing(lua_State*) { return 0; }
static int api_switch(lua_State*) { return 0; }
static int api_switched(lua_State*) { return 0; }
static int api_copy_blocks(lua_State*) { return 0; }
static int api_clear_blocks(lua_State*) { return 0; }
static int api_restore_blocks(lua_State*) { return 0; }
static void stage_objects_publish() {}
static void stage_objects_here(int32_t) {}   // (bh_stageorder.h, not used here)
}
// The game thread the drain runs on (the SDK's answer lives in its dll)
namespace rex::ppc {
static BoundThread TestBoundThread();
}
#define GetBoundThread TestBoundThread
#include "../behaviour/bh_spawn.h"
#include "../behaviour/bh_enemyinfo.h"
#include "../behaviour/bh_grab.h"
#include "../behaviour/bh_survivalend.h"
// (quitstage_game.cpp's, where the stage is: what the script asked for)
namespace hod::quitstage {
static Why g_answer = Why::kOk;
static int g_ends = 0;
static bool g_with_points = false;
static PointList g_got;
Why EndSurvival(bool has_points, PointList points) {
  if (g_answer != Why::kOk) return g_answer;
  ++g_ends, g_with_points = has_points, g_got = std::move(points);
  std::sort(g_got.begin(), g_got.end(), [](const Points& a, const Points& b) { return a.member < b.member; });
  return Why::kOk;
}
const char* WhyText(Why w) { return w == Why::kNotHost ? "online: only the host does this" : "?"; }
}  // namespace hod::quitstage

namespace gr = hod::grab;
namespace model = hod::api::model;
using gen_harness::GuestMem;

namespace {

constexpr u32 kImage = 0x82000000, kImageSize = 0xA00000, kHeap = 0x40000000, kHeapSize = 0x200000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x20000;
constexpr u32 kEm = kHeap, kTable = kHeap + 0x1000, kChars = kHeap + 0x2000, kSeats = kHeap + 0x2100;
constexpr u32 kMgr = kHeap + 0x2200, kWorld = kHeap + 0x2400, kMap = kHeap + 0x2500;
constexpr u32 kTask = kHeap + 0x2600, kBlock = kHeap + 0x2700, kPair = kHeap + 0x2800;
constexpr u32 kPlayer = kHeap + 0x10000, kCtrl = kHeap + 0x11000, kStats = kHeap + 0x12000, kRecord = kHeap + 0x13000;
constexpr u32 kPlayerH = 0x00010003, kZombi = 0x821E55F0, kDeathAt = 0x83005C00;
constexpr u32 kEnemies = kHeap + 0x20000;
constexpr int kFloorY = 736;
constexpr float kHp = 1000;
u32 Obj(int i) { return kEnemies + 0x10000 * static_cast<u32>(i); }
u32 Handle(int i) { return 0x00020005 + static_cast<u32>(i); }

GuestMem* g_mem = nullptr;
bool g_online = false;
bool g_group = false;   // in a group, but in no room
bool g_pit = false;   // no floor
int g_wall_x = 1 << 20, g_ceiling_y = -(1 << 20);   // the wall's first solid column; the ceiling's last solid row
std::vector<u32> g_kills, g_exp;

float F(u32 a) { return std::bit_cast<float>(g_mem->R32(a)); }
void W(u32 a, float v) { g_mem->W32(a, std::bit_cast<u32>(v)); }
float Lost(int i) { return kHp - F(Obj(i) + 152); }

PPCContext g_game_ctx{};
void Death(PPCContext& ctx, u8* base) { base[ctx.r3.u32 + 466] = 1; }
void GiveExp(PPCContext& ctx, u8*) { g_exp.push_back(ctx.r3.u32); }
void CountKill(PPCContext& ctx, u8*) { g_kills.push_back(ctx.r3.u32); }

// ---- the strikes of this frame, as the game would have their colliders
struct Strike {
  bh::StrikeReq q;
  u32 source;
};
std::vector<Strike> g_strikes;
int g_made = 0;
bool g_no_strike = false;   // the game makes none (its tables are full)
struct Window {   // (8224E4E8: the repeat window of one enemy, by key)
  int key = 0, until = 0;
};
std::map<u32, std::vector<Window>> g_windows;
int g_frame = 0;

// ---- the game's breakable things: candles
constexpr u32 kGimmicks = kHeap + 0x2A00, kGimmickList = kHeap + 0x2B00, kThings = kHeap + 0x120000, kThingBoxes = kHeap + 0x140000;
constexpr u32 kCandle = 0x821E5BA8, kCandleBack = 0x821E5CD0, kDropAt = 0x83007C00;
u32 Thing(int i) { return kThings + 0x400 * static_cast<u32>(i); }
u32 ThingHandle(int i) { return 0x00030010 + static_cast<u32>(i); }
int g_nthings = 0, g_asked = 0;    // made; the boxes that asked for an attack
bool g_attack = false;             // an attack meets every box that asks
std::vector<std::pair<float, float>> g_drops, g_sounds;   // where
void Drop(PPCContext& ctx, u8*) { g_drops.push_back({F(ctx.r3.u32 + 324), F(ctx.r3.u32 + 328)}); }
PPCFunc* ResolveThing(u32) { return &Drop; }

int MakeStrike(void*, uint8_t*, const bh::StrikeReq& q) {
  EXPECT(q.step && q.source && !q.target && q.owner == kPlayer && q.repeat == 0 && q.key >= 0 && q.key < 128, "a grab's strike");
  if (g_no_strike) return 0;
  const u32 source = 0x00500000 + static_cast<u32>(++g_made);
  *q.source = source;
  g_strikes.push_back({q, source});
  return 1;
}
bool Field(uint8_t*, uint32_t p, int f, double* out) {
  if (p != kPlayer) return false;
  if (f == bh::PF_LOCAL) *out = g_mem->R32(p + 0x930) == 1;
  else if (f == bh::PF_ALIVE) *out = F(kStats + 4) > 0;
  else if (f == bh::PF_NUMBER) *out = g_mem->R32(p + 0x938);
  else return false;
  return true;
}

}  // namespace

extern "C" {
// (r3 x, r4 y: the push out of the solid, the game's signs)
REX_FUNC(HodFloorProbe_Enemy) { ctx.r3.s64 = !g_pit && ctx.r4.s32 >= kFloorY ? -(ctx.r4.s32 - kFloorY + 1) : 0; }
REX_FUNC(HodCeilProbe_Enemy) {
  const int y = ctx.r4.s32;
  ctx.r3.s64 = !g_pit && y >= kFloorY ? 16 : y <= g_ceiling_y ? g_ceiling_y - y + 1 : 0;
}
REX_FUNC(HodWallProbeL_Enemy) { ctx.r3.s64 = 0; }
REX_FUNC(HodWallProbeR_Enemy) { ctx.r3.s64 = ctx.r3.s32 >= g_wall_x ? -(ctx.r3.s32 - g_wall_x + 1) : 0; }

// The game's hit (82246DF0), as far as the grab asks it: the repeat window, then power off the HP, then the death
REX_FUNC(__imp__sub_8226B218) {}
REX_FUNC(__imp__sub_822AF728) {}
REX_FUNC(__imp__sub_82246DF0) {
  const u32 obj = ctx.r3.u32, pair = ctx.r5.u32, source = ld32(base, ld32(base, pair) + 16);
  const Strike* s = nullptr;
  for (const Strike& k : g_strikes)
    if (k.source == source) s = &k;
  if (!s || base[obj + 545] || base[obj + 466]) return;
  for (const Window& w : g_windows[obj])
    if (w.key == s->q.key && g_frame < w.until) {
      base[pair + 13] = 1;
      return;
    }
  g_windows[obj].push_back({s->q.key, g_frame + 1});
  W(obj + 152, F(obj + 152) - s->q.power);
  if (F(obj + 152) <= 0) base[obj + 466] = 1;
}
REX_FUNC(openhod_port_sub_82246DF0);
// (the rest of grab_ports.cpp: not run here)
REX_FUNC(__imp__sub_823C4C40) {}
REX_FUNC(__savegprlr_26) {} REX_FUNC(__restgprlr_26) {}
REX_FUNC(sub_82242798) {} REX_FUNC(sub_82243EA8) {} REX_FUNC(sub_8224AE48) {} REX_FUNC(sub_825A8088) {}

// A candle's think is the game's own (gen/grab_candle.inc); what it calls: an attack meets its box or not, its sound, the
// rest of the break nothing to see
REX_FUNC(sub_823C5098) {
  g_asked++;
  if (!g_attack) return void(ctx.r3.u64 = 0);
  g_mem->W32(kPair + 0x100 + 24, 1), g_mem->W32(kPair + 0x100 + 32, 0x41200000);
  g_mem->W32(ctx.r4.u32, kPair + 0x100), ctx.r3.u64 = 1;
}
REX_FUNC(sub_82250AD8) { g_sounds.push_back({static_cast<float>(ctx.r4.s32), static_cast<float>(ctx.r5.s32)}); }
REX_FUNC(sub_822D2870) {} REX_FUNC(sub_82372C10) {} REX_FUNC(sub_82378FA0) {} REX_FUNC(sub_82379428) {} REX_FUNC(sub_82382268) {}
REX_FUNC(sub_82382900) {} REX_FUNC(sub_823794C8) { ctx.r3.u64 = 1; } REX_FUNC(sub_824761F0) { ctx.r3.u64 = 1; }
REX_FUNC(sub_825C1030) { ctx.r3.u64 = 0; }
REX_FUNC(__savegprlr_23) {} REX_FUNC(__restgprlr_23) {}
#include "gen/grab_candle.inc"
REX_FUNC(__imp__sub_82381638) { gen_sub_82381638(ctx, base); }
REX_FUNC(sub_82381638);
}

rex::ppc::BoundThread rex::ppc::TestBoundThread() {
  BoundThread t{};
  t.ctx = &g_game_ctx, t.base = g_mem->base();
  return t;
}
namespace hod::grab::test {
uint8_t* Base() { return g_mem ? g_mem->base() : nullptr; }
void LogSink(const std::string&) {}
const std::string* TestGrabWord() { return nullptr; }
PPCFunc* FindFunction(uint32_t guest) {
  return guest == kDeathAt ? &Death : guest == 0x82223E70 ? &GiveExp : guest == 0x82248D48 ? &CountKill : nullptr;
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
void Raise(hod::HookId id) {
  PPCRegister r3{};
  r3.u64 = kTask;
  PPCRegister* regs[] = {&r3};
  hod::bus::Raise(id, regs, 1);
}

int g_n = 0;   // enemies made
// A walker 20 wide and 40 tall, its feet at (x, y)
void Enemy(float x, float y = kFloorY) {
  const u32 o = Obj(g_n);
  g_mem->W32(o, kZombi), g_mem->W32(o + 4, Handle(g_n)), g_mem->W32(o + 8, 4), g_mem->W32(kZombi + 0x5C, kDeathAt);
  W(o + 88, x), W(o + 92, y), W(o + 152, kHp), g_mem->W32(o + 192, kRecord);
  for (u32 at : {278u, 279u, 285u, 293u}) g_mem->W8(o + at, 1);
  W(o + 304, 0), W(o + 308, -39), g_mem->W32(o + 424, 1);
  for (int i = 0; i < 3; i++) W(o + 320 + 8 * i, 10), W(o + 324 + 8 * i, -36.0f + 16 * i);
  g_mem->W32(o + 428, 3), W(o + 400, 0), W(o + 404, -1), g_mem->W32(o + 432, 1), g_mem->W32(o + 452, 3);
  Entity(Handle(g_n), o);
  g_n++;
}
void StageEnd() { bh::grab_stage_end(), bh::ev_stage_end(), Raise(hod::HookId::StageLeave); }
// A new stage: the player at 300 facing right, one enemy at 400
void Reset() {
  if (bh::g_stage_live.load()) StageEnd();
  std::memset(g_mem->base() + kHeap, 0, kHeapSize);
  g_mem->W32(0x8291D9F0, kEm), g_mem->W32(kEm + 0xAC, kTable), g_mem->W32(kEm + 0xB0, kTable + 16 * 32);
  g_mem->W32(0x8291D968, kChars), g_mem->W32(kChars + 0x14, kSeats), g_mem->W32(kSeats, kPlayerH);
  g_mem->W32(0x8291D8F4, kMgr), g_mem->W32(0x8291D918, kWorld), g_mem->W32(kWorld + 0x10, kMap);
  g_mem->W32(kMap + 4, 100u << 16 | 50);
  g_mem->W32(kTask + 72, kBlock), g_mem->W32(kBlock + 32, 11);
  g_mem->W32(kPlayer + 4, kPlayerH), g_mem->W32(kPlayer + 8, 2), g_mem->W32(kPlayer + 0x930, 1);
  W(kPlayer + 0x8D4, 300), W(kPlayer + 0x8D8, 700), W(kPlayer + 0x98C, 36);
  g_mem->W32(kPlayer + 0x924, kCtrl), g_mem->W32(kCtrl + 0x58, kStats), W(kStats + 4, 100);
  Entity(kPlayerH, kPlayer);
  std::memcpy(g_mem->base() + kRecord + 0x50, "zombi", 6), g_mem->W32(kRecord + 24, 7);
  g_online = g_group = g_pit = false, g_wall_x = 1 << 20, g_ceiling_y = -(1 << 20), g_n = 0;
  g_nthings = g_asked = 0, g_attack = false, g_drops.clear(), g_sounds.clear();
  g_strikes.clear(), g_windows.clear(), g_kills.clear(), g_exp.clear(), g_log.clear();
  Enemy(400);
  Raise(hod::HookId::StageEnter), bhbox::sizes_clear(), bh::grab_clear(), bh::ev_stage_enter(), bh::ev_stage_start();
}

// A thing that stands with the middle of its bottom edge at (x, y): two boxes one over the other, its drop from its middle
void Candle(float x, float y, float w = 16, float h = 48, u32 vtable = kCandle) {
  const u32 o = Thing(g_nthings), box = kThingBoxes + 0x100 * static_cast<u32>(g_nthings);
  g_mem->W32(o, vtable), g_mem->W32(vtable + 124, kDropAt), g_mem->W32(o + 4, ThingHandle(g_nthings)), g_mem->W32(o + 8, 1);
  g_mem->W32(o + 140, static_cast<u32>(g_nthings)), g_mem->W32(o + 228, 1);
  g_mem->W32(o + 244, static_cast<u32>(static_cast<i32>(x))), g_mem->W32(o + 248, static_cast<u32>(static_cast<i32>(y)));
  g_mem->W32(o + 312, box), g_mem->W32(o + 316, box + 48), W(o + 324, x), W(o + 328, y - h / 2);
  W(box + 8, x - w / 2), W(box + 12, y - h), W(box + 16, x + w / 2), W(box + 20, y - h / 2);
  W(box + 32, x - w / 2), W(box + 36, y - h / 2), W(box + 40, x + w / 2), W(box + 44, y);
  g_mem->W32(kGimmickList + 4 * static_cast<u32>(g_nthings), o), Entity(ThingHandle(g_nthings), o);
  g_mem->W32(0x8291D8FC, kGimmicks), g_mem->W32(kGimmicks + 20, kGimmickList);
  g_mem->W32(kGimmicks + 24, kGimmickList + 4 * static_cast<u32>(++g_nthings));
}

// One hit of the game: the strike's record against the enemy, through the fork's port
void HitBy(const Strike& s, u32 obj) {
  const u32 attack = kPair + 0x40, hurt = kPair + 0x80;
  g_mem->W32(kPair, attack), g_mem->W32(kPair + 4, hurt), g_mem->W32(kPair + 12, 0);
  g_mem->W32(attack + 16, s.source), g_mem->W32(hurt + 4, 0x40000008);
  PPCContext c{};
  c.r3.u64 = obj, c.r4.u64 = 1, c.r5.u64 = kPair;
  openhod_port_sub_82246DF0(c, g_mem->base());
}
void Frame(int n = 1) {
  while (n-- > 0) {
    g_frame++;
    g_strikes.clear();
    bhbox::frame_mark(), bh::ev_frame_mark();
    bh::grab_stage_closing(g_mem->base(), kTask);
    Raise(hod::HookId::StageUpdate);
    bh::grab_deliver();
    for (int i = 0; i < g_n; i++) {   // the thinks: the fork's step, or a stock enemy that stands
      PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x1000);
      gr::HeldThink(c, g_mem->base(), Obj(i), 1.0 / 60);
    }
    for (int i = 0; i < g_nthings; i++) {
      if (g_mem->R32(kTable + 16 * (ThingHandle(i) & 0xFFFF)) != ThingHandle(i)) continue;
      PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x1000);
      c.r3.u64 = Thing(i), c.f1.f64 = 1.0 / 60;
      sub_82381638(c, g_mem->base());
    }
    for (int i = 0; i < g_n; i++) {   // the shapes, then the queries: one accepted hit an enemy
      const u32 o = Obj(i);
      const float x = F(o + 88), y = F(o + 92);
      if (g_mem->R8(o + 466) || !g_mem->R32(kTable + 16 * (Handle(i) & 0xFFFF) + 4)) continue;
      bhbox::Bounds b;
      b.kind = 1, b.x0 = x - 10, b.y0 = y - 40, b.x1 = x + 10, b.y1 = y, b.cx = x, b.cy = y;
      bhbox::frame_seen(), bhbox::record_size(Handle(i), 0x40000009, b, x, y);
      const float before = F(o + 152);
      for (const Strike& s : g_strikes)
        if (F(o + 152) == before && std::fabs(s.q.x - x) < s.q.hw + 10 && std::fabs(s.q.y - (y - 20)) < s.q.hh + 20) HitBy(s, o);
    }
  }
}

// ---- the mod's two sides
bh::LoadedMod& Mod() { return *bh::g_mods[0]; }
void Lua(const std::string& code, const char* what) {
  lua_State* L = Mod().lua->L;
  if (luaL_loadstring(L, ("local p, e, e2 = ... " + code).c_str())) {
    EXPECT(false, "%s: %s", what, lua_tostring(L, -1));
    lua_settop(L, 0);
    return;
  }
  lua_setglobal(L, "chunk");
  const size_t had = g_log.size();
  lua_pushlightuserdata(L, (void*)(uintptr_t)bh::obj_get(kPlayer, bh::K_PLAYER));
  for (int i = 0; i < 2; i++)
    if (i < g_n) lua_pushlightuserdata(L, (void*)(uintptr_t)bh::obj_get(Obj(i), bh::K_ENEMY));
    else lua_pushnil(L);
  const bool ok = bh::lm_call_global(Mod().lua, "chunk", 3, 0, bh::kHandlerBudget, 1000) == bh::ENTRY_OK;
  EXPECT(ok, "%s: %s", what, had < g_log.size() ? g_log[had].c_str() : "failed");
  lua_settop(L, 0);
}
std::string Told() {   // the script's events since the last call: "grabbed thrown land:floor ..."
  lua_State* L = Mod().lua->L;
  lua_getglobal(L, "told");
  const std::string s = lua_tostring(L, -1) ? lua_tostring(L, -1) : "?";
  lua_pop(L, 1);
  lua_pushstring(L, ""), lua_setglobal(L, "told");
  return s;
}
void Fly() {
  Frame();   // (the calls wait for the drain)
  for (int i = 0; i < 400 && gr::Any(); i++) Frame();
  Frame(4);
}
std::string Num(float v) { return std::to_string(static_cast<int>(v)); }

// Every combination of the five amounts, onto the floor past a second enemy: who lost what, once each
void Combinations() {
  for (int m = 0; m < 32; m++) {
    Reset(), Enemy(420), Told();
    Frame(2);
    const float grab = m & 1 ? 3.0f : 0, thrown = m & 2 ? 5.0f : 0, land = m & 4 ? 7.0f : 0, hit = m & 8 ? 11.0f : 0,
                target = m & 16 ? 13.0f : 0;
    const auto field = [](const char* k, float v) { return v > 0 ? std::string(", ") + k + " = " + Num(v) : std::string(); };
    Lua("assert(hod.grab(p, e, {x = 20, y = 0" + field("grab_damage", grab) + "}))", "grab");
    Frame(3);
    EXPECT(Lost(0) == grab && Lost(1) == 0, "%d: the grab: %g %g", m, Lost(0), Lost(1));
    Lua("assert(hod.throw(p, {vx = 400, vy = -100" + field("throw_damage", thrown) + field("land_damage", land) +
            field("hit_damage", hit) + field("target_damage", target) + "}))", "throw");
    Frame(2);
    EXPECT(Lost(0) == grab + thrown, "%d: the throw: %g", m, Lost(0));
    Fly();
    EXPECT(Lost(0) == grab + thrown + land + hit, "%d: the thrown one: %g", m, Lost(0));
    EXPECT(Lost(1) == target, "%d: the one it hit: %g", m, Lost(1));
    const std::string told = Told();
    EXPECT(told == "grabbed thrown hit:1 land:floor end:landed " || told == "grabbed thrown hit:1 end:landed land:floor ",
           "%d: told %s", m, told.c_str());
  }
}

// The landing: by surface, a number for all, the first with an amount, once
void Landings() {
  const auto thrown = [](const char* args, float want, const char* end) {
    Told();
    Lua("assert(hod.grab(p, e, {x = 20, y = -60}))", "grab");
    Frame(2);
    Lua(std::string("assert(hod.throw(p, ") + args + "))", args);
    Fly();
    const std::string told = Told();
    EXPECT(Lost(0) == want, "%s: %g", args, Lost(0));
    EXPECT(told == std::string("grabbed thrown ") + end + " ", "%s: told %s", args, told.c_str());
  };
  Reset(), thrown("{vx = 100, land_damage = {floor = 60, wall = 90}}", 60, "land:floor end:landed");
  Reset(), g_wall_x = 500, thrown("{vx = 900, gravity = 0, land_damage = {floor = 60, wall = 90}}", 90, "land:wall end:wall");
  Reset(), g_wall_x = 500, thrown("{vx = 900, gravity = 0, bounce = 0.5, land_damage = 40, time = 1}", 40, "land:wall end:time");
  Reset(), g_wall_x = 500, thrown("{vx = 900, bounce = 0.5, land_damage = {floor = 60}}", 60, "land:floor end:landed");
  Reset(), g_ceiling_y = 560, thrown("{vx = 60, vy = -900, land_damage = {ceiling = 30, floor = 60}}", 30, "land:ceiling end:landed");
  Reset(), g_ceiling_y = 560, thrown("{vx = 60, vy = -900, land_damage = {floor = 60}}", 60, "land:floor end:landed");
  Reset(), thrown("{vx = 10, gravity = 0, time = 0.1, land_damage = 60}", 0, "end:time");
}

// The game's own things, with the game's own think: found, carried, thrown, broken once
struct ThingAt {   // everything of it that stands in the stage, from its first place
  float x, y, spot_x, spot_y, box[8];
  bool operator==(const ThingAt&) const = default;
};
ThingAt Where(int i) {
  const u32 o = Thing(i), box = kThingBoxes + 0x100 * static_cast<u32>(i);
  ThingAt a{static_cast<float>(static_cast<i32>(g_mem->R32(o + 244))), static_cast<float>(static_cast<i32>(g_mem->R32(o + 248))), F(o + 324), F(o + 328), {}};
  for (u32 k = 0; k < 4; k++) a.box[k] = F(box + 8 + 4 * k), a.box[4 + k] = F(box + 32 + 4 * k);
  return a;
}
ThingAt By(ThingAt a, float dx, float dy) {
  a.x += dx, a.spot_x += dx, a.y += dy, a.spot_y += dy;
  for (int k = 0; k < 8; k++) a.box[k] += k % 2 ? dy : dx;
  return a;
}
bool Whole(int i) { return g_mem->R32(Thing(i) + 228) == 1 && !g_mem->R8(Thing(i) + 240); }
const char* const kTake = "local t = hod.things{x = 340, y = 720, hw = 20, hh = 20}[1].thing assert(hod.grab(p, t, {x = 20, y = -60}))";
void Things() {
  // what a script sees
  Reset(), Candle(340, 736), Candle(330, 736, 64, 71), Candle(900, 736), Candle(350, 736, 16, 48, kCandleBack), Frame(2);
  Lua("local t = hod.things{x = 340, y = 712, hw = 100, hh = 100} assert(#t == 2, #t)"
      " assert(t[1].x == 340 and t[1].y == 736 and t[1].w == 16 and t[1].h == 48 and t[1].kind == 'candle')"
      " assert(t[1].grabbable and t[1].why == nil and t[2].w == 64 and t[2].h == 71)"
      " assert(#hod.things{x = 340, y = 712, hw = 0, hh = 0} == 2 and #hod.things{x = 600, y = 0, hw = 10, hh = 10} == 0)"
      " local ok, why = hod.grab(p, t[1].thing, {mode = 'ride'}) assert(not ok and why == 'bad arguments', why)"
      " assert(hod.enemy_info(t[1].thing) == nil)"
      " assert(not pcall(hod.things, {x = 1}) and not pcall(hod.things, {x = 1, y = 1, hw = 1, hh = 1, h = 1}))"
      " assert(not pcall(hod.grab, p, p))",
      "hod.things");
  EXPECT(g_asked > 0 && Whole(0), "nobody grabs: each asks for attacks");
  // carried: every point of it moves with the player, nothing hits it, nobody's drop
  Reset(), Candle(340, 736), Frame(2), Told();
  const ThingAt first = Where(0);
  Lua(kTake, "take"), Frame(2), g_asked = 0, g_attack = true, Frame(3);
  EXPECT(Told() == "grabbed " && Where(0) == By(first, -20, -60) && Whole(0) && g_asked == 0, "in the hand: %g, %g", Where(0).x, Where(0).y);
  EXPECT(g_mem->R32(Thing(0) + 316) == g_mem->R32(Thing(0) + 312) + 48, "its boxes are its own again");
  Lua("local t, s = hod.held(p) assert(t and s == 'held' and hod.enemy_info(t) == nil)"
      " assert(not hod.things{x = 320, y = 660, hw = 20, hh = 20}[1].grabbable)"
      " local ok, why = hod.grab(p, e) assert(not ok and why == 'hands full')",
      "held");
  W(kPlayer + 0x8D4, 311.4f), Frame();
  EXPECT(Where(0) == By(first, -9, -60), "by whole pixels: %g", Where(0).x);
  for (int i = 0; i < 200; i++) W(kPlayer + 0x8D4, 311.4f + static_cast<float>(i % 7) * 0.3f), Frame();
  W(kPlayer + 0x8D4, 300), Frame();
  EXPECT(Where(0) == By(first, -20, -60), "and no drift: %g, %g", Where(0).spot_x, Where(0).box[0]);
  // thrown onto the floor: it breaks there, once, with what it drops
  g_attack = false;
  Lua("assert(hod.throw(p, {vx = 100, bounce = 1, land_damage = 9, throw_damage = 9, hit_damage = 9, target_damage = 5}))", "throw"), Fly();
  EXPECT(Told() == "thrown land:floor end:landed " && !gr::Any() && !Whole(0), "lands");
  EXPECT(g_drops.size() == 1 && g_sounds.size() == 1 && std::fabs(g_drops[0].second - 712) <= 2 && g_drops[0].first > 330 &&
             std::fabs(g_sounds[0].second - 736) <= 2, "its drop and sound, once: %g, %g, %g", g_drops[0].first, g_drops[0].second, g_sounds[0].second);
  EXPECT(g_mem->R8(Thing(0) + 241) == 1 && g_mem->R32(Thing(0) + 228) >= 3 && Lost(0) == 0, "the think tells nobody else");
  Lua("assert(#hod.things{x = 340, y = 720, hw = 500, hh = 500} == 0)", "a broken one is none");
  // onto an enemy: hurt once, the thing breaks at it
  Reset(), Candle(340, 736), Frame(2), Told(), Lua(kTake, "take"), Frame(2);
  Lua("assert(hod.throw(p, {vx = 500, gravity = 0, target_damage = 20, hit_damage = 9}))", "throw"), Frame(1), Fly();
  EXPECT(Lost(0) == 0, "over his head: %g", Lost(0));
  Reset(), Candle(340, 736), Enemy(420), Frame(2), Told(), Lua(kTake, "take"), Frame(2);
  Lua("assert(hod.grab_offset(p, 20, -4))", "offset"), Frame(2);
  Lua("assert(hod.throw(p, {vx = 500, gravity = 0, target_damage = 20, hit_damage = 9}))", "throw"), Fly();
  const std::string told = Told();
  EXPECT(told == "grabbed thrown hit:1 hit:1 end:hit " || told == "grabbed thrown hit:1 end:hit ", "hits: %s", told.c_str());
  EXPECT(Lost(0) == 20 && g_drops.size() == 1 && !Whole(0), "an enemy takes it once: %g, %zu drops", Lost(0), g_drops.size());
  // every other end breaks it where it is
  const auto ends = [](auto&& how, const char* want, const char* what) {
    Reset(), Candle(340, 736), Frame(2), Told(), Lua(kTake, "take"), Frame(2), how(), Frame(6);
    const std::string t = Told();
    EXPECT(t == want && !gr::Any() && g_drops.size() == 1 && !Whole(0), "%s: %s, %zu drops", what, t.c_str(), g_drops.size());
  };
  ends([] { Lua("assert(hod.release(p))", "release"); }, "grabbed end:released ", "put down");
  ends([] { g_mem->W8(kPlayer + 0x9A0, 1); }, "grabbed end:hurt ", "the holder is hit");
  ends([] { W(kStats + 4, 0); }, "grabbed end:player_died ", "the holder dies");
  ends([] { g_mem->W8(Thing(0) + 240, 1), g_mem->W8(Thing(0) + 241, 1); }, "grabbed end:enemy_died ", "another PC's news broke it");
  ends([] { g_wall_x = 330, Lua("assert(hod.throw(p, {vx = 900, gravity = 0}))", "throw"); }, "grabbed thrown land:wall end:wall ", "a wall");
  ends([] { Lua("assert(hod.throw(p, {gravity = 0, time = 0.05}))", "throw"); }, "grabbed thrown end:time ", "no time left");
  // in a ceiling over the player's head, then down a pit: it breaks where the player stands
  Reset(), Candle(340, 736), Frame(2), Lua(kTake, "take"), g_ceiling_y = 690, Frame(2), Lua("hod.release(p)", "release"), Frame(3);
  EXPECT(g_drops.size() == 1 && std::fabs(g_drops[0].first - 300) <= 1 && std::fabs(g_drops[0].second - 711) <= 1, "in a ceiling: %g, %g",
         g_drops.empty() ? 0 : g_drops[0].first, g_drops.empty() ? 0 : g_drops[0].second);
  Reset(), Candle(340, 736), Frame(2), Lua(kTake, "take"), Frame(2), g_pit = true, Lua("hod.throw(p, {vx = 10})", "throw"), Fly();
  EXPECT(g_drops.size() == 1 && g_drops[0].second < 720, "the pit: its drop can be reached: %g", g_drops.empty() ? 0 : g_drops[0].second);
  // gone with its entity (nothing left to break), and the stage's end
  Reset(), Candle(340, 736), Frame(2), Told(), Lua(kTake, "take"), Frame(2), Entity(ThingHandle(0), 0), Frame(3);
  EXPECT(Told() == "grabbed end:enemy_died " && !gr::Any(), "gone");
  Reset(), Candle(340, 736), Frame(2), Told(), Lua(kTake, "take"), Frame(2), g_mem->W32(kBlock + 32, 20), Frame();
  EXPECT(Told() == "grabbed end:stage_end ", "the stage ends");
  // a grab that never counted (online, the host said no) puts it back to the last bit
  Reset(), Candle(340, 736), Frame(2);
  {
    static const gr::Net net{[](u32) { return gr::Why::kOk; }, [](u32, u32) {}, [](u32 i) { return i == 0 ? gr::Why::kOk : gr::Why::kHeld; },
                             [](u32, u32 i) { EXPECT(i == 0, "its index: %u", i); }};
    gr::SetNet(&net), g_online = true;
    const ThingAt stood = Where(0);
    Told(), Lua(kTake, "take"), Frame(3);
    gr::Entry e;
    EXPECT(gr::OfPlayer(kPlayerH, &e) && e.pending && e.thing && !(Where(0) == stood) && Told().empty(), "it waits in the hand");
    gr::EndGrab(e.serial, gr::End::kTaken), Frame(2);
    EXPECT(Told() == "end:taken " && Where(0) == stood && Whole(0) && g_drops.empty(), "back where it stood");
    // the others' copies: held with their player, broken by the holder's end at its place
    const u32 serial = gr::HoldThingCopy(kPlayerH, 0, {});
    EXPECT(serial && gr::HoldThingCopy(kPlayerH, 0, {}) == 0, "a copy, once");
    Frame(3), gr::PutCopy(serial, 600, 736), gr::EndGrab(serial, gr::End::kLanded), Frame(3);
    EXPECT(g_drops.size() == 1 && g_drops[0].first == 600 && !Whole(0), "a copy breaks at END's place");
    gr::BreakThing(0, 1, 1), Frame(3);
    EXPECT(g_drops.size() == 1, "and only once");
    // in a group, but in no room: the net rules (which refuse all but the first) aren't asked, and the thing is thrown as alone
    Reset(), Candle(340, 736), Frame(2);
    static const gr::Net never{[](u32) { return gr::Why::kHeld; }, [](u32, u32) { EXPECT(false, "told of an enemy"); }, [](u32) { return gr::Why::kHeld; },
                               [](u32, u32) { EXPECT(false, "told of a thing"); }};
    gr::SetNet(&never), g_online = false, g_group = true;
    Told(), Lua(kTake, "take"), Frame(3);
    EXPECT(gr::OfPlayer(kPlayerH, &e) && !e.pending && Told() == "grabbed ", "in a group alone: it counts at once");
    gr::SetNet(nullptr), g_online = g_group = false;
  }
  Reset(), Candle(340, 736), Frame(2), gr::BreakThing(0, 500, 736), Frame(3);
  EXPECT(g_drops.size() == 1 && g_drops[0].first == 500, "one without a copy's entry breaks at END's place too");
  // the camera still pans here (the stage task's state 9), a faster PC's news is in already
  if (bh::g_stage_live.load()) StageEnd();
  Reset(), g_mem->W32(kBlock + 32, 7), Candle(340, 736), Frame(), gr::BreakThing(0, 600, 736);
  EXPECT(g_mem->R8(Thing(0) + 240) == 0, "before the countdown's end: not yet");
  g_mem->W32(kBlock + 32, 9), Frame(), gr::BreakThing(0, 600, 736), Frame(3);
  EXPECT(g_drops.size() == 1 && g_drops[0].first == 600, "in the camera's pan: it breaks");
  // a tall lamp's light is above what was asked for room: its drop comes down into that
  Reset(), Candle(340, 736, 48, 91), W(Thing(0) + 328, 640), Frame(2), Lua(kTake, "take"), Frame(2), Lua("hod.release(p)", "release"), Frame(3);
  EXPECT(g_drops.size() == 1 && g_drops[0].first == 320 && g_drops[0].second == 676 - 24, "a tall one: %g", g_drops.empty() ? 0 : g_drops[0].second);
  Reset(), Candle(340, 736, 48, 91), W(Thing(0) + 328, 640), Frame(2), gr::BreakThing(0, 500, 736), Frame(3);
  EXPECT(g_drops.size() == 1 && g_drops[0].first == 500 && g_drops[0].second == 736 - 24, "also one without a copy's entry");
  // one whose picture still loads: as soon as it is there; and without a place: where it stands
  Reset(), Candle(340, 736), g_mem->W32(Thing(0) + 228, 0), Frame(2);
  gr::BreakThing(0, NAN, NAN);
  EXPECT(g_mem->R8(Thing(0) + 240) == 1, "noted");
  g_mem->W32(Thing(0) + 228, 1), Frame(3);
  EXPECT(g_drops.size() == 1 && g_drops[0].first == 340, "a loading one");
  // the game's own hit, with nobody grabbing: bit for bit the game's think, also beside a held one
  for (const bool beside : {false, true}) {
    Reset(), Candle(340, 736), Candle(700, 736), Frame(2);
    if (beside) Lua(kTake, "take"), Frame(2);
    static u8 before[0x400], want[0x400];
    const int i = 1;
    std::memcpy(before, g_mem->base() + Thing(i), sizeof before);
    for (const bool attack : {false, true}) {
      g_attack = attack;
      const auto twice = [&](PPCFunc* fn) {
        std::memcpy(g_mem->base() + Thing(i), before, sizeof before);
        for (int k = 0; k < 2; k++) {
          PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x1000);
          c.r3.u64 = Thing(i), c.f1.f64 = 1.0 / 60;
          fn(c, g_mem->base());
        }
      };
      twice(&gen_sub_82381638), std::memcpy(want, g_mem->base() + Thing(i), sizeof want);
      twice(&sub_82381638);
      EXPECT(!std::memcmp(want, g_mem->base() + Thing(i), sizeof want), "the game's own (%d, %d)", beside, attack);
      EXPECT(g_mem->R8(Thing(i) + 241) == 0 && (g_mem->R32(Thing(i) + 228) > 1) == attack, "and it tells the other PCs itself");
    }
  }
}

// Enemies as targets: several at once, a wall, an invulnerable one, held ones, and kills at each moment
void Targets() {
  const auto toss = [](const std::string& args) {
    Frame(2), Told();
    Lua("assert(hod.grab(p, e, {x = 20, y = 0})) assert(hod.throw(p, " + args + "))", args.c_str());   // (one handler)
    Fly();
  };
  Reset(), Enemy(420), Enemy(424), Enemy(700);
  toss("{vx = 400, vy = -60, hit_damage = 10, target_damage = 20}");
  EXPECT(Lost(1) == 20 && Lost(2) == 20 && Lost(3) == 0 && Lost(0) == 20, "two at once: %g %g %g %g", Lost(1), Lost(2), Lost(3), Lost(0));
  Reset(), Enemy(420), Enemy(560);
  toss("{vx = 500, gravity = 0, through = false, hit_damage = 10, target_damage = 20}");
  std::string told = Told();
  EXPECT(told == "grabbed thrown hit:1 end:hit " && Lost(1) == 20 && Lost(2) == 0 && Lost(0) == 10, "an enemy as a wall: %s", told.c_str());
  Reset(), Enemy(420), Enemy(560);
  toss("{vx = 500, gravity = 0, through = false, time = 1}");
  told = Told();
  EXPECT(told == "grabbed thrown hit:1 end:hit " && Lost(1) == 0 && Lost(0) == 0, "and without amounts: %s", told.c_str());
  Reset(), Enemy(420), g_mem->W8(Obj(1) + 545, 1);
  toss("{vx = 400, vy = -60, hit_damage = 10, target_damage = 20}");
  EXPECT(Told() == "grabbed thrown land:floor end:landed " && Lost(1) == 0 && Lost(0) == 0, "one that can't be hurt: no contact");
  // the own damage waits for an enemy that ignores hits for a while
  Reset(), Frame(2), g_mem->W8(Obj(0) + 545, 1);
  Lua("assert(hod.grab(p, e, {grab_damage = 8}))", "grab"), Frame(10);
  EXPECT(Lost(0) == 0, "invulnerable");
  g_mem->W8(Obj(0) + 545, 0), Frame(5);
  EXPECT(Lost(0) == 8, "then once: %g", Lost(0));
  // ... and for a strike that could not be made, with nobody held any more; tried for a while, then dropped
  for (const int frames : {10, 200}) {
    Reset(), Frame(2);
    Lua("assert(hod.grab(p, e, {x = 20, y = -60}))", "grab"), Frame(2);
    Lua("assert(hod.throw(p, {vx = 100, land_damage = 9}))", "throw"), Frame();
    g_no_strike = true;
    for (int i = 0; i < 400 && gr::Any(); i++) Frame();
    Frame(frames);
    EXPECT(!gr::Any() && Lost(0) == 0, "landed, no strike yet: %g", Lost(0));
    g_no_strike = false, Frame(5);
    EXPECT(Lost(0) == (frames == 10 ? 9 : 0) && bh::g_grab_own.empty(), "after %d frames: %g", frames, Lost(0));
  }
  // kills: on the grab, the throw, a hit, the landing
  Reset(), Frame(2), Told();
  Lua("assert(hod.grab(p, e, {grab_damage = 2000}))", "grab"), Frame(4);
  EXPECT(Told() == "grabbed end:enemy_died " && g_mem->R8(Obj(0) + 466), "dies in the hand");
  Lua("assert(hod.throw(p, {vx = 100}) == false and hod.held(p) == nil)", "nothing to throw");
  Reset(), toss("{vx = 100, vy = -300, throw_damage = 2000}");
  EXPECT(Told() == "grabbed thrown end:enemy_died " && F(Obj(0) + 88) < 405, "dies where the throw starts");
  Reset(), Enemy(420), toss("{vx = 400, vy = -60, hit_damage = 2000, target_damage = 2000, land_damage = 5}");
  told = Told();
  EXPECT(told == "grabbed thrown hit:1 end:enemy_died " && g_mem->R8(Obj(1) + 466) && g_mem->R8(Obj(0) + 466), "both die: %s", told.c_str());
  Reset(), toss("{vx = 100, land_damage = 2000}");
  EXPECT(Told() == "grabbed thrown land:floor end:landed " && g_mem->R8(Obj(0) + 466), "dies at the landing");
}

// hod.end_survival (bh_survivalend.h): what the script says, and its mistakes; hod.net.send of a dead player
void Survival() {
  namespace qs = hod::quitstage;
  Reset(), Frame(2);
  const uint32_t number = g_mem->R32(kPlayer + 0x938);
  g_mem->W32(kPlayer + 0x938, 3);
  Lua("assert(hod.end_survival() == true)", "by the scores");
  EXPECT(qs::g_ends == 1 && !qs::g_with_points && qs::g_got.empty(), "by the scores: no points");
  Lua("assert(hod.end_survival(p) == true)", "a winner");
  EXPECT(qs::g_ends == 2 && qs::g_with_points && qs::g_got == (qs::PointList{{3, 1}}), "a winner: 1 point for player 3");
  Lua("assert(hod.end_survival({[1] = 2, [3] = 3, [70] = 0, [2] = 99999}) == true)", "points");
  EXPECT(qs::g_ends == 3 && qs::g_got == (qs::PointList{{1, 2}, {2, 99999}, {3, 3}, {70, 0}}), "each player's points");
  Lua("assert(hod.end_survival({}) == true)", "nobody has any");
  EXPECT(qs::g_ends == 4 && qs::g_with_points && qs::g_got.empty(), "an empty table: points, and nobody has any");
  Lua("for _, a in ipairs{{[0] = 1}, {[256] = 1}, {[1] = -1}, {[1] = 1.5}, {[1] = 100000}, {[1] = 'x'}, {a = 1}, {[1.5] = 1}, 7, 'p', true} do "
      "assert(not pcall(hod.end_survival, a)) end assert(not pcall(hod.end_survival, e))", "mistakes");
  EXPECT(qs::g_ends == 4, "a mistake ends nothing");
  qs::g_answer = qs::Why::kNotHost;
  Lua("local ok, why = hod.end_survival(p) assert(ok == nil and why == 'online: only the host does this', why)", "a guest");
  qs::g_answer = qs::Why::kOk;
  g_mem->W32(kPlayer + 0x938, number);

  static int sent = 0;
  bh::g_net_data_send = [](uint32_t, const char*, size_t, const uint8_t*, size_t) { return ++sent, 0; };
  const uint64_t p = bh::obj_get(kPlayer, bh::K_PLAYER, 0);
  bh::HandleSlot slot;
  bh::handle_get(bh::g_handles, p, bh::K_PLAYER, &slot);
  bh::ThreadState* t = bh::ts();
  const auto update = t->in_owner_update;
  const auto scope = t->owner_scope;
  const auto source = t->scope_source;
  t->in_owner_update = 1, t->owner_scope = slot.owner, t->scope_source = 1;   // (inside the player's own update)
  const float hp = F(kStats + 4);
  const char* why = nullptr;
  for (const float now : {hp, 0.0f}) {   // (a dead host still tells the others how the round stands)
    W(kStats + 4, now);
    EXPECT(bh::net_send_now(Mod().mod, p, "round", 5, bh::nv_int(5), &why), "a player with %g HP sends: %s", now, why ? why : "?");
  }
  EXPECT(sent == 2, "both messages went out: %d", sent);
  g_mem->W32(kPlayer + 0x930, 2);
  EXPECT(!bh::net_send_now(Mod().mod, p, "round", 5, bh::nv_int(5), &why) && sent == 2, "another PC's player");
  g_mem->W32(kPlayer + 0x930, 1);
  t->in_owner_update = update, t->owner_scope = scope, t->scope_source = source;
  W(kStats + 4, hp), bh::g_net_data_send = nullptr;
}

void Calls() {
  Reset(), Enemy(420), Frame(2), Told();
  Lua("assert(hod.held(p) == nil and hod.release(p) == false and hod.throw(p) == false and hod.grab_offset(p, 0, 0) == false)",
      "nothing held");
  Lua("assert(hod.grab(p, e, {x = 20, y = -40, time = 1})) local ok, why = hod.grab(p, e2) assert(not ok and why == 'hands full', why)",
      "one per player");
  EXPECT(!gr::Any(), "a call waits for the drain");
  Frame();
  Lua("local h, s = hod.held(p) assert(h == e and s == 'held') assert(hod.grab_offset(p, 30, -50))", "held");
  Frame(2);
  EXPECT(F(Obj(0) + 88) == 330 && F(Obj(0) + 92) == 686, "moved: %g %g", F(Obj(0) + 88), F(Obj(0) + 92));
  Lua("assert(hod.release(p) and not hod.release(p))", "release"), Frame(2);
  EXPECT(Told() == "grabbed end:released " && !gr::Any(), "released");
  Lua("assert(hod.grab(p, e, {time = 0.1}))", "time"), Frame(12);
  EXPECT(Told() == "grabbed end:time ", "the time");
  // mistakes are errors, with the field's name
  Lua("for _, t in ipairs{{vx = 'a'}, {vx = 5000}, {gravity = 5}, {bounce = -1}, {land_damage = {roof = 1}}, {hit_damage = -1}, "
      "{target_damage = 0/0}, {elements = 3}, {speed = 1}} do assert(not pcall(hod.throw, p, t)) end "
      "for _, t in ipairs{{mode = 'x'}, {x = 600}, {time = 31}, {grab_damage = -1}, {damage = 1}, 7} do assert(not pcall(hod.grab, p, e, t)) end "
      "assert(not pcall(hod.grab, e, e) and not pcall(hod.grab, p, p) and not pcall(hod.grab, p))", "mistakes");
  g_mem->W8(Obj(0) + 236, 1);
  Lua("local ok, why = hod.grab(p, e) assert(not ok and why == 'boss', why)", "a boss");
  g_mem->W8(Obj(0) + 236, 0), g_mem->W32(kPlayer + 0x930, 0);
  Lua("local ok, why = hod.grab(p, e) assert(not ok and why == 'no player', why)", "another PC's player");
  g_mem->W32(kPlayer + 0x930, 1), g_online = true;
  Lua("local ok, why = hod.grab(p, e) assert(not ok and why == 'not all players can', why)", "online without the net rules");
  g_online = false, g_group = true;
  Lua("assert(hod.grab(p, e)) hod.release(p)", "in a group, in no room: as alone");
  g_group = false, Frame(2), Told();
  // refused only at the drain: taken, without grabbed
  Told(), Lua("assert(hod.grab(p, e))", "grab"), g_mem->W8(Obj(0) + 544, 1), Frame(2), g_mem->W8(Obj(0) + 544, 0);
  EXPECT(Told() == "end:taken ", "taken");
  // the ride: the player held on top of it, let go at the throw, the release and the end
  const auto anchored = [](float* y) {
    float x = 0;
    bool still = false;
    return bh::anchor_take(kPlayer, 0, &x, y, &still) && still && x == 400;
  };
  for (const char* off : {"hod.throw(p, {vx = 300})", "hod.release(p)", "hod.grab_offset(p, 0, -60)"}) {
    Reset(), Frame(2);
    float y = 0;
    Lua("assert(hod.grab(p, e, {mode = 'ride', y = -4}))", "ride"), Frame(2);
    EXPECT(anchored(&y) && y == kFloorY - 40 - 4 - 36, "on its top: %g", y);
    Lua(std::string("assert(") + off + ")", off), Frame(2);
    EXPECT(!anchored(&y), "%s: free", off);
  }
  // the stage's end: told before the scripts' stage_end; nothing goes over
  Reset(), Frame(2), Lua("assert(hod.grab(p, e, {grab_damage = 5}))", "grab"), Frame(2), Told();
  StageEnd();
  EXPECT(Told() == "end:stage_end stage_end ", "the stage's end");
  EXPECT(!gr::Any() && bh::g_grab_rows.empty() && bh::g_grab_own.empty(), "all gone");
  // as the game ends a stage: a second in state 20, then its objects go, and the task's leave comes later. Told once, while
  // the player is there, also when the global work runs elsewhere at first
  for (const bool busy : {false, true}) {
    Reset(), Frame(2), Lua("assert(hod.grab(p, e, {grab_damage = 5}))", "grab"), Frame(2), Told();
    g_mem->W32(kBlock + 32, 20);
    if (busy) {
      AcquireSRWLockExclusive(&bh::g_global_lk), Frame(), ReleaseSRWLockExclusive(&bh::g_global_lk);
      EXPECT(Told().empty(), "the global work is busy");
    }
    Frame();
    EXPECT(Told() == "end:stage_end ", "the stage closes");
    Frame(3);
    EXPECT(Told().empty(), "told once");
    Entity(kPlayerH, 0), Entity(Handle(0), 0), g_mem->W32(kBlock + 32, 21), Frame(3);
    StageEnd();
    EXPECT(Told() == "stage_end ", "the leave has nothing more to tell");
    EXPECT(!gr::Any() && bh::g_grab_rows.empty() && bh::g_grab_own.empty(), "all gone");
  }
  // the pit: EXP and the kill are the thrower's
  Reset(), g_pit = true, Frame(2), Told();
  Lua("assert(hod.grab(p, e, {x = 20})) assert(hod.throw(p, {vx = 50, land_damage = 9}))", "over a pit"), Fly();
  EXPECT(Told() == "grabbed thrown end:enemy_died " && g_mem->R8(Obj(0) + 466), "the pit");
  EXPECT(g_exp == std::vector<u32>{7} && g_kills == std::vector<u32>{kPlayerH} && g_mem->R32(kMgr + 688) == 7 &&
             g_mem->R32(Obj(0) + 568) == kPlayerH, "its EXP and kill: the thrower's, once");
  // the mod goes off: its enemy is let go, its damage stops
  Reset(), Frame(2), Lua("assert(hod.grab(p, e, {x = 20}))", "grab"), Frame(2);
  Mod().mod.off.store(true), Frame(2);
  EXPECT(!gr::Any(), "the mod is off");
  Mod().mod.off.store(false), Frame(2);
}

// ---- WebAssembly: a module of wrappers, one export per import, and handlers that keep their arguments
using Bytes = std::vector<uint8_t>;
struct Import {
  const char* name;
  const char* sig;   // as the engine's table ('*' a pointer, 'F' f64)
};
constexpr Import kImports[] = {{"grab", "i(iiiFFFFi)"}, {"grab_offset", "i(iFF)"}, {"throw_held", "i(i*i)"},
                               {"release_held", "i(i)"}, {"held", "i(i*)"},        {"on", "i(*iii)"}};
constexpr const char* kEvents[] = {"grabbed", "thrown", "throw_land", "throw_hit", "grab_end"};
Bytes Module() {
  Bytes out = {0, 'a', 's', 'm', 1, 0, 0, 0};
  const auto leb = [](Bytes& b, uint32_t v) {
    do b.push_back(static_cast<uint8_t>(v & 0x7F | (v > 0x7F ? 0x80 : 0))), v >>= 7;
    while (v);
  };
  const auto name = [&](Bytes& b, const std::string& s) { leb(b, (uint32_t)s.size()), b.insert(b.end(), s.begin(), s.end()); };
  const auto section = [&](uint8_t id, const Bytes& b) { out.push_back(id), leb(out, (uint32_t)b.size()), out.insert(out.end(), b.begin(), b.end()); };
  const uint32_t ni = std::size(kImports), ne = std::size(kEvents);
  const auto params = [](const char* sig) { return std::string(sig + 2, std::strlen(sig) - 3); };
  Bytes types, imports, funcs, exports, elems, code, data;
  leb(types, ni + 3);
  for (const Import& i : kImports) {
    const std::string p = params(i.sig);
    types.push_back(0x60), leb(types, (uint32_t)p.size());
    for (char c : p) types.push_back(c == 'F' ? 0x7C : 0x7F);
    types.push_back(1), types.push_back(0x7F);
  }
  for (uint32_t n : {2u, 3u, 0u}) {   // the handlers', hod_init's
    types.push_back(0x60), leb(types, n);
    for (uint32_t k = 0; k < n; k++) types.push_back(0x7F);
    types.push_back(0);
  }
  leb(imports, ni);
  for (uint32_t k = 0; k < ni; k++) name(imports, "hod"), name(imports, kImports[k].name), imports.push_back(0), leb(imports, k);
  leb(funcs, ni + ne + 1), leb(exports, ni + 2), leb(code, ni + ne + 1);
  const auto body = [&](Bytes b) { b.insert(b.begin(), 0), b.push_back(0x0B), leb(code, (uint32_t)b.size()), code.insert(code.end(), b.begin(), b.end()); };
  for (uint32_t k = 0; k < ni; k++) {
    leb(funcs, k), name(exports, kImports[k].name), exports.push_back(0), leb(exports, ni + k);
    Bytes b;
    for (uint32_t a = 0; a < params(kImports[k].sig).size(); a++) b.push_back(0x20), leb(b, a);
    b.push_back(0x10), leb(b, k), body(b);
  }
  Bytes init;
  std::string names;
  for (uint32_t k = 0; k < ne; k++) {   // memory 1024 + 16 * k: how often, then the arguments
    const uint32_t n = k < 2 ? 2 : 3, at = 1024 + 16 * k;
    leb(funcs, ni + (n == 2 ? 0 : 1));
    Bytes b = {0x41, 0, 0x41, 0, 0x28, 2};
    leb(b, at), b.insert(b.end(), {0x41, 1, 0x6A, 0x36, 2}), leb(b, at);
    for (uint32_t a = 0; a < n; a++) b.insert(b.end(), {0x41, 0, 0x20, (uint8_t)a, 0x36, 2}), leb(b, at + 4 + 4 * a);
    body(b);
    init.push_back(0x41), leb(init, (uint32_t)names.size()), init.push_back(0x41), leb(init, (uint32_t)std::strlen(kEvents[k]));
    init.insert(init.end(), {0x41, (uint8_t)k, 0x41, 0, 0x10, (uint8_t)(ni - 1), 0x1A});
    names += kEvents[k];
  }
  leb(funcs, ni + 2), body(init);
  name(exports, "hod_init"), exports.push_back(0), leb(exports, 2 * ni + ne), name(exports, "memory"), exports.push_back(2), leb(exports, 0);
  leb(elems, 1), elems.insert(elems.end(), {0, 0x41, 0, 0x0B}), leb(elems, ne);
  for (uint32_t k = 0; k < ne; k++) leb(elems, 2 * ni + k);
  data = {1, 0, 0x41, 0, 0x0B}, name(data, names);
  section(1, types), section(2, imports), section(3, funcs), section(4, {1, 0x70, 1, (uint8_t)ne, (uint8_t)ne}), section(5, {1, 1, 1, 1});
  section(7, exports), section(9, elems), section(10, code), section(11, data);
  return out;
}
uint8_t* Memory() {
  size_t n = 0;
  return bh::wm_memory(Mod().wasm[0], &n);
}
template <class... A>
int Wasm(const char* fn, A... a) {
  const void* av[] = {&a...};
  IM3Function f = nullptr;
  int32_t r = 0;
  const void* rv[] = {&r};
  const bool ok = bh::wm_call(Mod().wasm[0], fn, sizeof...(a), av, bh::kWasmHandlerUnits, 1000, &f) == bh::WCALL_OK;
  EXPECT(ok && !bh::wm_get_results(Mod().wasm[0], f, 1, rv), "WASM %s", fn);
  return r;
}
int32_t Got(int ev, int i) {   // i 0: how often; 1..: the arguments of the last one
  int32_t v;
  std::memcpy(&v, Memory() + 1024 + 16 * ev + 4 * i, 4);
  return v;
}

void WebAssembly() {
  Reset(), Enemy(420), Frame(2);
  std::memset(Memory() + 1024, 0, 80);
  const int32_t p = bh::wasm_handle(bh::obj_get(kPlayer, bh::K_PLAYER)), e = bh::wasm_handle(bh::obj_get(Obj(0), bh::K_ENEMY)),
                e2 = bh::wasm_handle(bh::obj_get(Obj(1), bh::K_ENEMY)), none = 0, at = 512, len = 96;
  EXPECT(Wasm("held", p, at) == 0 && Wasm("release_held", p) == 0, "nothing held");
  EXPECT(Wasm("grab", p, none, 0, 0.0, 0.0, 5.0, 0.0, 1) == -(int)gr::Why::kNotEnemy, "no enemy");
  EXPECT(Wasm("grab", p, e, 0, 20.0, 0.0, 5.0, 3.0, 1) == 1, "grab");
  EXPECT(Wasm("grab", p, e2, 0, 20.0, 0.0, 5.0, 3.0, 1) == -(int)gr::Why::kHandsFull, "hands full");
  Frame(3);
  int32_t state = 0;
  EXPECT(Wasm("held", p, at) == e, "held");
  std::memcpy(&state, Memory() + at, 4);
  EXPECT(state == 1 && Lost(0) == 3 && Got(0, 0) == 1 && Got(0, 1) == p && Got(0, 2) == e, "grabbed: %g", Lost(0));
  EXPECT(Wasm("grab_offset", p, 20.0, -2.0) == 1, "offset");
  bh::GrabThrowBlock b{};
  b.vx = 400, b.vy = -100, b.gravity = 1, b.time = 3, b.throw_damage = 5, b.land_floor = 7, b.land_wall = 70, b.land_ceiling = 700;
  b.hit_damage = 11, b.target_damage = 13, b.flags = 1;
  std::memcpy(Memory() + at, &b, sizeof b);
  EXPECT(Wasm("throw_held", p, at, len) == 1, "throw");
  Fly();
  EXPECT(Lost(0) == 3 + 5 + 7 + 11 && Lost(1) == 13, "all four moments: %g, %g", Lost(0), Lost(1));
  EXPECT(Got(1, 0) == 1 && Got(1, 2) == e && Got(2, 0) == 1 && Got(2, 3) == 0 && Got(3, 0) == 1 && Got(3, 3) == e2 &&
             Got(4, 0) == 1 && Got(4, 3) == (int)gr::End::kLanded, "the events once each, floor, its target, landed");
}

constexpr const char* kScript = R"(
told = ""
local function tell(s) told = told .. s .. " " end
hod.on("grabbed", function(p, e) assert(p and e) tell("grabbed") end)
hod.on("thrown", function(p, e) tell("thrown") end)
hod.on("throw_land", function(p, e, s) tell("land:" .. s) end)
hod.on("throw_hit", function(p, e, t) assert(t and t ~= e) tell("hit:1") end)
hod.on("grab_end", function(p, e, why) tell("end:" .. why) end)
hod.on("stage_end", function() tell("stage_end") end)
)";

}  // namespace

// The engine's owner slots: any player number has one (a member who joins the lobby again is 65 or up, not 32-39)
static void Owners() {
  bh::owners_release();
  const int a = bh::owner_of_number(32), b = bh::owner_of_number(33), c = bh::owner_of_number(65), d = bh::owner_of_number(INT32_MAX);
  EXPECT(a >= 0 && b >= 0 && c >= 0 && d >= 0 && a != b && a != c && a != d && b != c && b != d && c != d,
         "owner slots: 32, 33, 65 and the largest number each have their own");
  EXPECT(bh::owner_of_number(65) == c && bh::owner_of_number(32) == a, "owner slots: kept for the stage");
  EXPECT(bh::owner_of_number(-1) == -1, "owner slots: no number, no slot");
  bh::owners_release();
}

int main(int, char** argv) {
  namespace fs = std::filesystem;
  GuestMem mem;
  g_mem = &mem;
  mem.Map(kImage, kImageSize), mem.Map(kHeap, kHeapSize), mem.Map(kStack, kStackSize);
  const fs::path data = fs::absolute(argv[0]).parent_path() / "grab_script_data", dir = data / "behaviour" / "grab-test";
  fs::create_directories(dir);
  const Bytes wasm = Module();
  std::ofstream(dir / "behaviour.txt", std::ios::binary) << "api " << bh::kApiVersion << "\nlua main\nwasm side\n";
  std::ofstream(dir / "main.lua", std::ios::binary) << kScript;
  std::ofstream(dir / "side.wasm", std::ios::binary).write(reinterpret_cast<const char*>(wasm.data()), (std::streamsize)wasm.size());
  SetEnvironmentVariableW(L"HOD_BEHAVIOUR", L"grab-test"), SetEnvironmentVariableW(L"HOD_FEATURE_DATA", data.c_str());
  bh::g_game.field = &Field, bh::g_game.strike = &MakeStrike;
  bh::g_game_base.store(mem.base());
  bh::boot([](const char* line) { g_log.push_back(line); });
  if (bh::g_nmods != 1 || Mod().mod.off.load() || !Mod().lua || Mod().nwasm != 1) {
    for (const std::string& l : g_log) std::printf("%s\n", l.c_str());
    return std::printf("FAIL: the mod did not load\n"), 1;
  }
  EXPECT(bh::g_wants_strikes.load() && bh::g_wants_boxes.load() && bh::g_wants_sizes.load(), "hod.grab turns its hooks on");
  Owners();
  gr::Arm(true), bh::grab_boot();
  Combinations();
  Landings();
  Targets();
  gen_harness::g_resolve = &ResolveThing;
  Things();
  Calls();
  Survival();
  WebAssembly();
  if (g_fail) return std::printf("%d FAILED\n", g_fail), 1;
  std::printf("grab from a script: all passed\n");
  return 0;
}
