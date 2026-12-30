// hod.enemy_info / enemy_info (behaviour/bh_enemyinfo.h) on a fake guest memory: what each kind of enemy answers, in a
// real Lua state and through the WebAssembly entry, its size (the vendored bh_boxes.h) and what turns the recording on
// (the vendored loader's own fork_lua_wants). The engine's handle table is the real one (bh_objects.h); the few other
// engine functions it needs are extracted (test_enemyinfo.inc) or stood in for here. No game, no game files.
#include "gen_harness.h"

#include <atomic>
#include <cmath>
#include <string>
#include <vector>

extern "C" {
#include "../behaviour/proxy/hodproxy/behaviour/lua/lua.h"
#include "../behaviour/proxy/hodproxy/behaviour/lua/lauxlib.h"
#include "../behaviour/proxy/hodproxy/behaviour/lua/lualib.h"
}
#include "../behaviour/proxy/hodproxy/behaviour/wasm3/wasm3.h"

#define HOD_FORK_HOST 1
#include "../../online/game/game.h"
#include "../api/model/model.h"
#include "../api/model/model_game.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_boxes.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_objects.h"
#include "../bus.h"
#include "../grab/grab_game.h"
#include "../spawn/spawn.h"

// ---- the engine's parts bh_enemyinfo.h uses
namespace bh {
static std::atomic<bool> g_wants_boxes{false}, g_wants_sizes{false}, g_wants_strikes{false};
static const int kGetCost = 8;
static size_t g_charged;
static void lm_charge(lua_State*, size_t n) { g_charged += n; }
static void bh_engine_enter(lua_State*) {}
static void bh_engine_leave(lua_State*) {}
static bool g_gas = true;
static bool wm_pay(IM3Runtime, uint64_t) { return g_gas; }
static M3Result wm_pay_trap(IM3Runtime) { return "out of gas"; }
#include "test_enemyinfo.inc"
}  // namespace bh
#include "../behaviour/bh_enemyinfo.h"

static uint8_t g_wmem[4096];   // (the module's memory)
extern "C" {
size_t m3_GetMemorySizeAt(const void*) { return sizeof g_wmem; }
M3Result const m3Err_none = nullptr;
M3Result const m3Err_trapOutOfBoundsMemoryAccess = "[trap] out of bounds memory access";
}

namespace gr = hod::grab;
namespace sp = hod::spawn;
namespace model = hod::api::model;
using gen_harness::GuestMem;

namespace {

constexpr u32 kImage = 0x82000000, kImageSize = 0xA00000, kHeap = 0x40000000, kHeapSize = 0x100000;
constexpr u32 kEm = kHeap, kTable = kHeap + 0x1000, kChars = kHeap + 0x2000, kSeats = kHeap + 0x2100;
constexpr u32 kPlayer = kHeap + 0x10000, kCtrl = kHeap + 0x11000, kStats = kHeap + 0x12000;
constexpr u32 kEnemy = kHeap + 0x20000, kRecord = kHeap + 0x60000;
constexpr u32 kPlayerH = 0x00010003, kEnemyH = 0x00020005;
constexpr u32 kZombi = 0x821E55F0, kAsyu = 0x821E1CD8, kFafni = 0x821E2658, kDracula = 0x821E1AE8, kEnt = 0x821E3ED8, kDlc = 0x821E1960, kPillar = 0x82123456;

GuestMem* g_mem = nullptr;
bool g_online = false;
bool g_group = false;   // in a group, but in no room
uint64_t g_h = 0;   // the engine's handle of the enemy

void W(u32 a, float v) { g_mem->W32(a, std::bit_cast<u32>(v)); }

}  // namespace

extern "C" {
REX_FUNC(HodFloorProbe_Enemy) { ctx.r3.u64 = 0; }
REX_FUNC(HodCeilProbe_Enemy) { ctx.r3.u64 = 0; }
REX_FUNC(HodWallProbeL_Enemy) { ctx.r3.u64 = 0; }
REX_FUNC(HodWallProbeR_Enemy) { ctx.r3.u64 = 0; }
}
namespace hod::grab::test {
uint8_t* Base() { return g_mem ? g_mem->base() : nullptr; }
void LogSink(const std::string&) {}
const std::string* TestGrabWord() { return nullptr; }
PPCFunc* FindFunction(uint32_t) { return nullptr; }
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
  PPCRegister* regs[] = {&r3};
  hod::bus::Raise(id, regs, 1);
}

// A stage with the player and one standing, active enemy of the class and record; nothing recorded yet
void World(u32 vtable = kZombi, const char* record = "zombi") {
  std::memset(g_mem->base() + kHeap, 0, kHeapSize);
  g_mem->W32(0x8291D9F0, kEm), g_mem->W32(kEm + 0xAC, kTable), g_mem->W32(kEm + 0xB0, kTable + 16 * 16);
  g_mem->W32(0x8291D968, kChars), g_mem->W32(kChars + 0x14, kSeats), g_mem->W32(kSeats, kPlayerH);
  g_mem->W32(kPlayer + 4, kPlayerH), g_mem->W32(kPlayer + 8, 2), g_mem->W32(kPlayer + 0x930, 1);
  g_mem->W32(kPlayer + 0x924, kCtrl), g_mem->W32(kCtrl + 0x58, kStats), W(kStats + 4, 100);
  Entity(kPlayerH, kPlayer);
  g_mem->W32(kEnemy, vtable), g_mem->W32(kEnemy + 4, kEnemyH), g_mem->W32(kEnemy + 8, 4);
  W(kEnemy + 88, 400), W(kEnemy + 92, 700), W(kEnemy + 152, 50);
  g_mem->W32(kEnemy + 192, kRecord);
  std::memcpy(g_mem->base() + kRecord + 0x50, record, std::strlen(record) + 1);
  for (u32 at : {278u, 279u, 285u, 293u}) g_mem->W8(kEnemy + at, 1);   // started, active, gravity, collision
  g_mem->W32(kEnemy + 452, 3);
  Entity(kEnemyH, kEnemy);
  g_online = g_group = false;
  Raise(hod::HookId::StageLeave), Raise(hod::HookId::StageEnter);
  bhbox::sizes_clear();
  g_h = bh::obj_get(kEnemy, bh::K_ENEMY);
}

// ---- the two ways in
lua_State* g_L;
bool Lua(const std::string& code, const char* what) {
  lua_pushlightuserdata(g_L, reinterpret_cast<void*>(static_cast<uintptr_t>(g_h))), lua_setglobal(g_L, "e");
  const bool ok = !luaL_dostring(g_L, code.c_str());
  EXPECT(ok, "%s: %s", what, ok ? "" : lua_tostring(g_L, -1));
  lua_settop(g_L, 0);
  return ok;
}
// result, or -1 with the trap's words
int Wasm(int32_t e, uint32_t dst, int32_t len, std::string* trap = nullptr) {
  uint64_t sp[4] = {0xDEADull, static_cast<uint32_t>(e), dst, static_cast<uint32_t>(len)};
  const char* t = static_cast<const char*>(bh::wapi_enemy_info(nullptr, nullptr, sp, g_wmem));
  if (trap) *trap = t ? t : "";
  return t ? -1 : static_cast<int32_t>(sp[0]);
}
bh::EnemyInfoBlock Block() {
  bh::EnemyInfoBlock b{};
  std::memset(g_wmem, 0xCC, sizeof g_wmem);
  EXPECT(Wasm(bh::wasm_handle(g_h), 64, 136) == 136, "the block's size");
  std::memcpy(&b, g_wmem + 64, sizeof b);
  EXPECT(g_wmem[63] == 0xCC && g_wmem[64 + 136] == 0xCC, "nothing past the block");
  return b;
}

void Shape(float x0, float y0, float x1, float y1, u32 flags = 0x40000009, u32 handle = kEnemyH, float x = 400, float y = 700) {
  bhbox::Bounds b;
  b.kind = 1, b.x0 = x + x0, b.y0 = y + y0, b.x1 = x + x1, b.y1 = y + y1, b.cx = x, b.cy = y;
  bhbox::frame_seen(), bhbox::record_size(handle, flags, b, x, y);
}
void Frame() { bhbox::frame_mark(); }

sp::Record Rec(const char* name, u8 id, bool official) {
  sp::Record r;
  r.name = name, r.official = official, r.has_uuid = id != 0;
  for (int i = 0; i < 16; i++) r.uuid[i] = id ? static_cast<u8>(id + i) : 0;
  return r;
}

void Kinds() {
  struct Case {
    const char* what;
    u32 vtable;
    const char* record;
    const char* base;
    const char* uuid;   // the first 8 digits; null: none
    bool boss;
    const char* why;    // null: grabbable
    gr::Why code;
  };
  const Case cases[] = {
      {"base game", kZombi, "zombi", "zombi", "10111213", false, nullptr, gr::Why::kOk},
      {"official DLC", kDlc, "DLL_FCzombi", "DLL_FCzombi", "20212223", false, nullptr, gr::Why::kOk},
      {"a copy of a base one", kZombi, "zombi.190", "zombi", "30313233", false, nullptr, gr::Why::kOk},
      {"a copy of a DLC one", kDlc, "DLL_FCZOmbi", "DLL_FCzombi", "40414243", false, nullptr, gr::Why::kOk},
      {"a mod's own", kDlc, "DLL_WoRmy", "DLL_WoRmy", "50515253", false, nullptr, gr::Why::kOk},
      {"a record the run does not list", kDlc, "DLL_Other", "DLL_Other", nullptr, false, nullptr, gr::Why::kOk},
      {"Dracula's controller", kDracula, "x1dr00", "x1dr00", nullptr, true, "parts", gr::Why::kParts},
      {"its copy", kDracula, "x1dr00.190", "x1dr00", nullptr, true, "parts", gr::Why::kParts},
      {"Gergoth before his fall is done", kFafni, "fafni", "fafni", nullptr, true, "not active", gr::Why::kInactive},
      {"an exe boss opened for grabbing (Astarte)", kAsyu, "asyu", "asyu", nullptr, true, nullptr, gr::Why::kOk},
      {"its copy", kAsyu, "asyu.190", "asyu", nullptr, true, nullptr, gr::Why::kOk},
      {"the Bone Pillar", kPillar, "honeb", "honeb", nullptr, false, "parts", gr::Why::kParts},
      {"one that belongs to its spot", kEnt, "ent", "ent", nullptr, false, "fixed", gr::Why::kFixed},
  };
  for (const Case& c : cases) {
    World(c.vtable, c.record);
    std::string s = "local i = hod.enemy_info(e) assert(i, 'nil') assert(i.record == '" + std::string(c.record) +
                    "', i.record) assert(i.base == '" + c.base + "', i.base) assert(i.boss == " + (c.boss ? "true" : "false") +
                    ", 'boss') assert(i.flying == false, 'flying') assert(i.grabbable == " + (c.why ? "false" : "true") +
                    ", 'grabbable') assert(i.why == " + (c.why ? "'" + std::string(c.why) + "'" : "nil") + ", i.why) ";
    s += c.uuid ? "assert(#i.uuid == 36 and i.uuid:sub(1, 9) == '" + std::string(c.uuid) + "-', i.uuid)" : "assert(i.uuid == nil, 'uuid')";
    Lua(s, c.what);
    const bh::EnemyInfoBlock b = Block();
    EXPECT(!std::strcmp(b.record, c.record) && !std::strcmp(b.base, c.base), "%s: WASM names %s %s", c.what, b.record, b.base);
    EXPECT(b.why == static_cast<int>(c.code), "%s: WASM why %d", c.what, b.why);
    EXPECT(b.flags == ((c.boss ? 1u : 0u) | (c.why ? 0u : 4u) | (c.uuid ? 8u : 0u) | 64u), "%s: WASM flags %X", c.what, b.flags);
  }
  // the boss byte on any enemy (a DLC boss's, a copy made the stage's boss)
  World(kDlc, "DLL_FCzombi"), g_mem->W8(kEnemy + 236, 1);
  Lua("local i = hod.enemy_info(e) assert(i.boss and not i.grabbable and i.why == 'boss')", "the boss byte");
  // the whole UUID, as ids::Format writes it
  World();
  Lua("assert(hod.enemy_info(e).uuid == '10111213-1415-1617-1819-1a1b1c1d1e1f')", "the UUID's form");
  EXPECT(Block().uuid[0] == 0x10 && Block().uuid[15] == 0x1F, "the UUID's bytes");
  // a flyer: no gravity, or no collision (the game's fall is inside it)
  World(), g_mem->W8(kEnemy + 285, 0);
  Lua("assert(hod.enemy_info(e).flying == true)", "a flyer");
  EXPECT(Block().flags & 2, "a flyer, WASM");
  World(), g_mem->W8(kEnemy + 293, 0);
  Lua("assert(hod.enemy_info(e).flying == true)", "no collision");
}

void Refusals() {
  const auto why = [](auto&& change, const char* want, const char* what) {
    World(), change();
    Lua("local i = hod.enemy_info(e) assert(i and i.record == 'zombi' and not i.grabbable and i.why == '" +
            std::string(want) + "', i and i.why or 'nil')", what);
  };
  why([] { g_mem->W8(kEnemy + 466, 1); }, "dying", "dying");
  why([] { g_mem->W8(kEnemy + 544, 1); }, "stoned", "stoned");
  why([] { g_mem->W32(kEnemy + 452, 0xFFFFFFFF); }, "hidden", "nothing to hit");
  why([] { g_mem->W8(kEnemy + 279, 0); }, "not active", "not active");
  Lua("assert(hod.enemy_info(e).flying == nil)", "not started: not known whether it flies");
  EXPECT(!(Block().flags & (2 | 64)), "the same, WASM");
  why([] { g_online = true; }, "not all players can", "online");
  World(), g_group = true;
  Lua("assert(hod.enemy_info(e).grabbable and not hod.enemy_info(e).why)", "in a group, but in no room: as alone");
  why([] { Raise(hod::HookId::StageLeave); }, "no stage", "after the stage");
  // the answer is GrabEnemy's own
  why([] { EXPECT(gr::GrabEnemy(kPlayerH, kEnemyH, {}) == gr::Why::kOk, "grab"); }, "held", "held");
  EXPECT(gr::GrabEnemy(kPlayerH, kEnemyH, {}) == gr::Why::kHeld, "a second grab");
  EXPECT(gr::ReleaseHeld(kPlayerH) == gr::Why::kOk, "release");
  Lua("assert(hod.enemy_info(e).grabbable)", "let go");
  World(kDlc, "DLL_FCzombi"), g_mem->W8(kEnemy + 236, 1), g_online = true;
  Lua("assert(hod.enemy_info(e).why == 'boss')", "a boss online: still boss");
  World(kAsyu, "asyu"), g_online = true;
  Lua("assert(hod.enemy_info(e).boss and hod.enemy_info(e).why == 'not all players can')", "Astarte online: the net's answer");
}

void Handles() {
  // dead and gone: nil, 0 and an untouched buffer
  const auto none = [](const char* what) {
    Lua("assert(hod.enemy_info(e) == nil)", what);
    std::memset(g_wmem, 0xCC, sizeof g_wmem);
    EXPECT(Wasm(bh::wasm_handle(g_h), 64, 136) == 0 && g_wmem[64] == 0xCC, "%s, WASM", what);
  };
  World(), Entity(kEnemyH, 0);
  none("removed from the game");
  World(), Entity(kEnemyH, kEnemy + 0x1000);
  none("its handle is another's");
  World(), g_mem->W32(kEnemy + 8, 2);
  none("no enemy any more");
  World(), bh::handle_release(bh::g_handles, bh::obj_forget(kEnemy), GetTickCount64());
  none("a stale handle");
  World();
  const uint64_t enemy = g_h;
  g_h = bh::obj_get(kPlayer, bh::K_PLAYER);
  Lua("local ok, m = pcall(hod.enemy_info, e) assert(not ok and m:find('must be an enemy'))", "a player");
  std::string trap;
  EXPECT(Wasm(bh::wasm_handle(g_h), 64, 136, &trap) == -1 && trap.find("must be an enemy") != std::string::npos, "a player, WASM");
  Lua("for _, v in ipairs{0, 'x', {}} do assert(not pcall(hod.enemy_info, v)) end assert(not pcall(hod.enemy_info))", "no handle");
  g_h = enemy;
  EXPECT(Wasm(0, 64, 136) == 0, "0, WASM");
  // the buffer: short, none, past the memory, negative
  std::memset(g_wmem, 0xCC, sizeof g_wmem);
  EXPECT(Wasm(bh::wasm_handle(g_h), 64, 8) == 136 && g_wmem[68] == 0 && g_wmem[72] == 0xCC, "a short buffer");
  EXPECT(Wasm(bh::wasm_handle(g_h), 0, 0) == 136, "no buffer");
  EXPECT(Wasm(bh::wasm_handle(g_h), 4000, 136) == -1 && Wasm(bh::wasm_handle(g_h), 64, -1) == -1, "a bad buffer");
  bh::g_gas = false;
  EXPECT(Wasm(bh::wasm_handle(g_h), 64, 136, &trap) == -1 && trap == "out of gas", "no gas");
  bh::g_gas = true;
}

void Sizes() {
  World();
  Lua("local i = hod.enemy_info(e) assert(i.w == nil and i.h == nil and i.box == nil and i.grabbable)", "no shape yet");
  EXPECT(!(Block().flags & 48), "no shape yet, WASM");
  // two shapes of one frame, a shield and another enemy's: the rectangle around the two
  Frame(), Shape(-10, -40, 8, 0), Shape(-4, -52, 4, -38), Shape(-60, -60, 60, 60, 0x40000018), Shape(-99, -99, 99, 99, 0x40000009, 77);
  Lua("local i = hod.enemy_info(e) local b = i.box assert(i.w == 18 and i.h == 52) "
      "assert(#b == 4 and b[1] == -10 and b[2] == -52 and b[3] == 8 and b[4] == 0)", "one frame");
  const bh::EnemyInfoBlock b = Block();
  EXPECT((b.flags & 48) == 48 && b.w == 18 && b.h == 52 && b.l == -10 && b.t == -52 && b.r == 8 && b.b == 0, "one frame, WASM");
  // a fast one leaves no trail: the box is from where it stood at the registration
  for (int i = 1; i <= 3; i++) Frame(), Shape(-9, -50, 9, 0, 0x40000009, kEnemyH, 400.0f + 64 * i);
  Lua("local i = hod.enemy_info(e) assert(i.w == 18 and i.box[1] == -9 and i.box[3] == 9)", "moving");
  // a long attack pose changes the box and not the size
  World();
  for (int i = 0; i < 40; i++) Frame(), Shape(-10, -40, 10, 0);
  for (int i = 0; i < 19; i++) Frame(), Shape(-10, -40, 90, 0);
  Lua("local i = hod.enemy_info(e) assert(i.w == 20 and i.h == 40 and i.box[3] == 90)", "a pose");
  for (int i = 0; i < 31; i++) Frame(), Shape(-10, -40, 90, 0);
  Lua("assert(hod.enemy_info(e).w == 100)", "the last 60 frames only");
  // hidden while others register: after 2 frames no box, the size stays
  for (int i = 0; i < 2; i++) Frame(), Shape(0, 0, 9, 9, 0x40000009, 77);
  Lua("assert(hod.enemy_info(e).box)", "2 frames old");
  Frame(), Shape(0, 0, 9, 9, 0x40000009, 77);
  Lua("local i = hod.enemy_info(e) assert(i.box == nil and i.w == 100)", "hidden");
  // the pause: stage updates with no registration age nothing
  Frame(), Shape(-10, -40, 10, 0);
  for (int i = 0; i < 100; i++) Frame();
  Lua("assert(hod.enemy_info(e).box)", "paused");
  // a new stage forgets; broken numbers are no shape
  bhbox::sizes_clear();
  Frame(), Shape(NAN, 0, 1, 1), Shape(5, 0, -5, 1), Shape(0, 0, 1, 1, 0x40000009, kEnemyH, NAN);
  Lua("assert(hod.enemy_info(e).w == nil)", "a new stage");
  // no count of enemies (T-recomp-fork-nolimit-script-tables; the old table pushed the one seen longest ago out at 513)
  World(), Frame(), Shape(-10, -40, 10, 0);
  for (u32 i = 0; i < 4999; i++) Frame(), Shape(0, 0, 9, 9, 0x40000009, 0x10000 + i);
  EXPECT(bhbox::size_of(kEnemyH).has_size && bhbox::size_of(0x10000).has_size && bhbox::size_of(0x10000 + 4998).has_size,
         "5,000 enemies keep their sizes");
}

void Wants() {
  const auto wants = [](const char* src) {
    bh::g_wants_boxes = false, bh::g_wants_sizes = false;
    bh::fork_lua_wants(reinterpret_cast<const uint8_t*>(src), std::strlen(src));
    return (bh::g_wants_boxes ? 1 : 0) + (bh::g_wants_sizes ? 2 : 0);
  };
  EXPECT(wants("hod.on('tick', function() local e = hod.nearest_enemy(1, 2, 3) end)") == 0 && wants("") == 0 &&
             wants("enemy_inf") == 0, "a mod without the call records nothing");
  EXPECT(wants("local i = hod.enemy_info(e)") == 3, "a mod with it");
}

}  // namespace

int main() {
  GuestMem mem;
  g_mem = &mem;
  mem.Map(kImage, kImageSize), mem.Map(kHeap, kHeapSize);
  EXPECT(bh::handles_init(bh::g_handles, 65536), "handles");
  gr::Arm(true);
  sp::SetRecords({Rec("zombi", 0x10, true), Rec("DLL_FCzombi", 0x20, true), Rec("asyu", 0, true), Rec("ent", 0, true),
                  Rec("honeb", 0, true), Rec("zombi.190", 0x30, false), Rec("DLL_FCZOmbi", 0x40, false),
                  Rec("DLL_WoRmy", 0x50, false), Rec("asyu.190", 0, false),
                  Rec("fafni", 0, true), Rec("fafni.190", 0, false)});
  g_L = luaL_newstate();
  luaL_requiref(g_L, "_G", luaopen_base, 1), luaL_requiref(g_L, "string", luaopen_string, 1);
  lua_newtable(g_L), lua_pushcfunction(g_L, bh::api_enemy_info), lua_setfield(g_L, -2, "enemy_info"), lua_setglobal(g_L, "hod");
  Kinds();
  Refusals();
  Handles();
  Sizes();
  Wants();
  lua_close(g_L);
  if (g_fail) return std::printf("%d FAILED\n", g_fail), 1;
  std::printf("enemy_info: all passed\n");
  return 0;
}
