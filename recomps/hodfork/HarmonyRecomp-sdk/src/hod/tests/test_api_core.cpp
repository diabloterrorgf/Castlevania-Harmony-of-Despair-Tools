// OpenHoD game API core, offline test (no game; row T-recomp-fork-api-core): the JSON layer, handles, the dispatch
// (unknown names, grants, argument checks, unavailable facts, no stage), queued reads answered at a fake drain point
// (the generated hook function HodHook_api_frame_end called by the test, as the game's code calls it), unarmed with no
// client (every API hook has no subscriber), command order, events (spawn / remove / stage / scene_changed) and the
// handle generation bump on free, snapshots, the synchronous read, the lock order (a simulated collision lock held by
// another thread: no deadlock), the in-flight counts and their log line, and the describe schema.
// Build and run: src\hod\tests\run_tests.cmd.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "busy_pc.h"
#include "../api/api.h"
#include "../api/api_gives.h"
#include "../bus.h"
#include "../hooks_gen.h"
#include "../items/items.h"

using namespace hod;
using namespace hod::api;
using namespace hod::api::model;
using json::Value;

static int g_fail, g_pass;
#define CHECK(c, ...)                                  \
  do {                                                 \
    if (c) {                                           \
      g_pass++;                                        \
    } else {                                           \
      g_fail++;                                        \
      std::printf("FAIL line %d: ", __LINE__);         \
      std::printf(__VA_ARGS__);                        \
      std::printf("\n");                               \
    }                                                  \
  } while (0)

// ---- a sparse big-endian guest image (as test_api_model.cpp's)
class FakeMem final : public Mem {
 public:
  bool Read(uint32_t addr, void* out, uint32_t n) const override {
    std::lock_guard<std::mutex> lock(mu_);
    for (uint32_t k = 0; k < n; k++) {
      auto it = pages_.find((addr + k) >> 12);
      if (it == pages_.end()) return false;
      static_cast<uint8_t*>(out)[k] = it->second[(addr + k) & 0xFFF];
    }
    return true;
  }
  bool Write(uint32_t, const void*, uint32_t) const override { return false; }
  void Map(uint32_t addr, uint32_t n) {
    std::lock_guard<std::mutex> lock(mu_);
    for (uint64_t p = addr >> 12; p <= (uint64_t(addr) + n - 1) >> 12; p++) pages_[uint32_t(p)].resize(0x1000);
  }
  void U8(uint32_t a, uint8_t v) { Raw(a, &v, 1); }
  void U16(uint32_t a, uint16_t v) {
    uint8_t b[2] = {uint8_t(v >> 8), uint8_t(v)};
    Raw(a, b, 2);
  }
  void U32(uint32_t a, uint32_t v) {
    uint8_t b[4] = {uint8_t(v >> 24), uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)};
    Raw(a, b, 4);
  }
  void F32(uint32_t a, float f) {
    uint32_t v;
    std::memcpy(&v, &f, 4);
    U32(a, v);
  }
  void Str(uint32_t a, const char* s) { Raw(a, s, uint32_t(strlen(s) + 1)); }

 private:
  void Raw(uint32_t a, const void* p, uint32_t n) {
    Map(a, n);
    std::lock_guard<std::mutex> lock(mu_);
    for (uint32_t k = 0; k < n; k++) pages_[(a + k) >> 12][(a + k) & 0xFFF] = static_cast<const uint8_t*>(p)[k];
  }
  mutable std::mutex mu_;
  mutable std::map<uint32_t, std::vector<uint8_t>> pages_;
};

constexpr uint32_t kMgr = 0x40000000, kTable = 0x40001000, kPlayer = 0x40010000, kCtrl = 0x40020000,
                   kStats = 0x40030000, kCharTab = 0x40040000, kHandles = 0x40041000, kEnemy = 0x40050000,
                   kRecord = 0x40060000, kStageMgr = 0x40070000, kWorld = 0x40080000, kMapHdr = 0x40081000,
                   kCells = 0x40082000, kOverlay = 0x40083000, kAreas = 0x40090000, kList = 0x400A0000,
                   kVec = 0x400B0000, kRec0 = 0x400C0000, kRec1 = 0x400C0100, kShape = 0x400C0800,
                   kCamera = 0x400D0000, kUi = 0x400D1000, kBook = 0x400E0000, kPage = 0x400F0000,
                   kMsg = 0x400F1000;
constexpr uint32_t kPlayerHandle = 0x00010003, kEnemyHandle = 0x00010005;

static uint32_t G(Global g) { return Info(g).addr; }

static void Build(FakeMem& m) {
  for (int g = 0; g < kGlobalCount; g++) m.Map(kGlobals[g].addr, kGlobals[g].span);
  m.U32(G(Global::entity_manager), kMgr);
  m.U32(kMgr + 0xAC, kTable);
  m.U32(kMgr + 0xB0, kTable + 16 * 8);
  m.Map(kTable, 16 * 8);
  m.U32(kTable + 16 * 3, kPlayerHandle);
  m.U32(kTable + 16 * 3 + 4, kPlayer);
  m.U32(kTable + 16 * 5, kEnemyHandle);
  m.U32(kTable + 16 * 5 + 4, kEnemy);
  m.Map(kPlayer, 0xC00);
  m.U32(kPlayer + 4, kPlayerHandle);
  m.U32(kPlayer + 8, 0x2);
  m.F32(kPlayer + 0x8D4, 300.0f);
  m.F32(kPlayer + 0x8D8, 736.0f);
  m.U32(kPlayer + 0x924, kCtrl);
  m.U32(kPlayer + 0x930, 1);
  m.U32(kPlayer + 0x938, 0);
  m.U32(kCtrl + 0x58, kStats);
  m.U32(kCtrl + 0x23C, 12);
  m.U32(kCtrl + 0x250, 1);
  m.U32(kCtrl + 0x2B4, 5);   // (hurt kind)
  m.F32(kStats + 4, 320.0f);
  m.F32(kStats + 8, 40.0f);
  m.F32(kStats + 0x10, 300.0f);
  m.F32(kStats + 0x1C, 20.0f);
  m.U32(G(Global::char_table), kCharTab);
  m.U32(kCharTab + 0x14, kHandles);
  m.Map(kHandles, 24);
  m.U32(kHandles + 0, kPlayerHandle);
  m.Map(kEnemy, 0x300);
  m.U32(kEnemy + 4, kEnemyHandle);
  m.U32(kEnemy + 8, 0x4);
  m.F32(kEnemy + 0x58, 744.0f);
  m.F32(kEnemy + 0x5C, 736.0f);
  m.F32(kEnemy + 0x98, 50.0f);
  m.F32(kEnemy + 0x9C, 60.0f);
  m.U32(kEnemy + 0xC0, kRecord);
  m.Str(kRecord + 0x50, "Zombie");
  m.U32(G(Global::stage_manager), kStageMgr);
  m.U32(kStageMgr + 4, 3);
  m.U32(kStageMgr + 0x0C, 2);
  m.F32(kStageMgr + 0x50, 12.5f);
  m.F32(kStageMgr + 0x64, 600.0f);
  m.U32(G(Global::stage_world), kWorld);
  m.U32(kWorld + 4, kAreas);
  m.U32(kWorld + 8, kAreas + 4);
  m.U32(kWorld + 0x10, kMapHdr);
  m.U32(kWorld + 0x14, kCells);
  m.U32(kWorld + 0x18, kOverlay);
  m.U16(kMapHdr + 4, 4);
  m.U16(kMapHdr + 6, 3);
  m.Map(kCells, 24);
  m.U16(kCells + 2 * (2 * 4 + 1), 0x0702);   // (x 1, y 2): room 7, code 2
  m.Map(kOverlay, 12);
  m.U32(kAreas, kList);
  m.U32(kList + 0x24, kVec);
  m.U32(kList + 0x28, kVec + 8);
  m.U32(kList + 0x34, kVec + 8);
  m.U32(kList + 0x38, kVec + 8);
  m.U32(kList + 0x44, kVec + 8);
  m.U32(kList + 0x48, kVec + 8);
  m.U32(kVec, kRec0);
  m.U32(kVec + 4, kRec1);
  m.U32(kRec0 + 4, 0x80020021);
  m.U8(kRec0 + 8, 3);
  m.U32(kRec0 + 12, kShape);
  m.U32(kRec0 + 20, kPlayerHandle);
  m.U32(kRec1 + 4, 0x80000008);
  m.U32(kRec1 + 16, kPlayerHandle);   // (source: the player fired it; owner the enemy)
  m.U32(kRec1 + 20, kEnemyHandle);
  m.U32(kEnemy + 0x10, 0x30000);
  m.U32(kShape + 4, 1);
  m.F32(kShape + 8, 290.0f);
  m.U32(G(Global::camera), kCamera);
  m.F32(kCamera + 664, 2.0f);
  m.U32(G(Global::backbuffer), 720);
  m.U32(G(Global::backbuffer) + 0xC, 1280);
  m.U8(G(Global::game_data) + 0x1013, 4);   // (presence 4: in a stage)
  m.U32(G(Global::save) + 0x28 + 5 * 60 + 8 * 4, 0x80D);
  m.U8(G(Global::save) + 0x3E8 + 0x80D, 0x13);
  m.U32(G(Global::save) + 0x2474, 12345);
  m.U8(G(Global::save) + 0x32C8, 6);
  m.U8(G(Global::game_data) + 0xFC1, 6);
  m.U32(G(Global::ui_holder), kUi);
  m.U32(kUi, kBook);
  m.U8(kBook + 916, 5);
  m.U32(kBook + 832, 1);
  m.U32(kBook + 800 + 8, kPage);
  m.U32(kPage + 128, 37);
  m.U32(G(Global::msgbox), kMsg);
}

// ---- the log
static std::mutex g_log_mu;
static std::vector<std::string> g_log;
static void TestLog(const char* line) {
  std::lock_guard<std::mutex> lock(g_log_mu);
  g_log.push_back(line);
}
static int LogCount(const char* prefix) {
  std::lock_guard<std::mutex> lock(g_log_mu);
  int n = 0;
  for (const auto& l : g_log) n += l.rfind(prefix, 0) == 0;
  return n;
}

// ---- a simulated game lock (the collision lock: recursive, owner known)
static std::timed_mutex g_coll;
static std::atomic<std::thread::id> g_coll_owner{};
static bool CollLock(double ms) {
  if (!g_coll.try_lock_for(std::chrono::microseconds(static_cast<long long>(ms * 1000)))) return false;
  g_coll_owner = std::this_thread::get_id();
  return true;
}
static void CollUnlock() {
  g_coll_owner = std::thread::id();
  g_coll.unlock();
}
static bool CollHeld() { return g_coll_owner.load() == std::this_thread::get_id(); }

static void Drain() {
  PPCRegister r{};
  HodHook_api_frame_end(r);
}

static Value Args(std::initializer_list<std::pair<const char*, Value>> kv) {
  Value v = Value::Object();
  for (const auto& [k, x] : kv) v.Set(k, x);
  return v;
}

// Queues a call and answers it with one fake drain.
static Value Call(const std::string& name, Value args = {}, Grant g = Grant::kControl) {
  Value got;
  bool done = false;
  Queue(name, std::move(args), g, [&](const Value& r) {
    got = r;
    done = true;
  });
  if (!done) Drain();
  return done ? got : Value("no reply");
}
static const Value& Ok(const Value& r) {
  static const Value none;
  const Value* v = r.Find("ok");
  return v ? *v : none;
}
static std::string Err(const Value& r) {
  const Value* e = r.Find("error");
  return e ? e->as_string() : "";
}
static bool AllApiHooks(bool armed) {
  for (HookId h : {HookId::ApiFrameEnd, HookId::EntityAlloc, HookId::EntityFree, HookId::StageUpdateEnd,
                   HookId::EnemyThinkEnter, HookId::EnemyThinkLeave})
    if (bus::Armed(h) != armed) return false;
  return true;
}

static FakeMem g_mem;
static Model g_model(&g_mem);

static void Setup() {
  ResetForTest();
  bus::ResetForTest();
  Identity id;
  id.openhod = "0.0-test";
  id.build = "tu2";
  id.mod_host_api = 2;
  id.features = {"game-api"};
  GameLocks locks;
  locks.collision_lock = &CollLock;
  locks.collision_unlock = &CollUnlock;
  locks.game_lock_held = &CollHeld;
  Configure(&g_model, id, locks, &TestLog);
}

// ---- 1. JSON
static void TestJson() {
  Value v;
  std::string err;
  CHECK(json::Parse(R"( {"a": [1, 2.5, -3e2, true, null, "x\"\u00e9\ud83d\ude00"], "b": {}} )", &v, &err), "%s",
        err.c_str());
  CHECK(v.Find("a") && v.Find("a")->size() == 6 && (*v.Find("a"))[2].as_number() == -300, "parsed values");
  CHECK((*v.Find("a"))[5].as_string() == "x\"\xC3\xA9\xF0\x9F\x98\x80", "escapes and surrogate pairs to UTF-8");
  Value back;
  CHECK(json::Parse(json::Dump(v), &back, &err) && back == v, "Dump then Parse gives the same value");
  CHECK(json::Dump(Value(12.5f)) == "12.5" && json::Dump(Value(7)) == "7" && json::Dump(Value(NAN)) == "null",
        "numbers: %s %s", json::Dump(Value(12.5f)).c_str(), json::Dump(Value(7)).c_str());
  CHECK(json::Dump(Value("a\nb")) == "\"a\\nb\"", "a string dumps on one line");
  for (const char* bad : {"", "{", "[1,]", "{\"a\" 1}", "01", "1.", "nan", "\"\\x\"", "[1] 2", "\"\\ud800\""})
    CHECK(!json::Parse(bad, &v, &err), "refused: %s", bad);
  std::string deep(100, '[');
  CHECK(!json::Parse(deep, &v, &err), "too deep");
}

// ---- 2. handles
static void TestHandles() {
  CHECK(HandleText('e', 0x00020005) == "e:5:2", "handle text");
  uint32_t h = 0;
  CHECK(ParseHandle(Value("p:3:1"), &h) && h == 0x00010003, "handle parse");
  for (const char* bad : {"p:3", "3:1:1", "p:70000:1", "p:1:x", "p::1", "p:0:0", "P:1:1", "p:1:1:1"})
    CHECK(!ParseHandle(Value(bad), &h), "bad handle %s", bad);
  CHECK(!ParseHandle(Value(5), &h), "a number is no handle");
  HandleBook b;
  CHECK(!b.Stale(0x00010005), "an index never seen is not stale");
  b.Alloc(0x00010005);
  CHECK(!b.Stale(0x00010005) && b.Generation(5) == 1, "allocated");
  b.Free(0x00010005);
  CHECK(b.Stale(0x00010005) && b.Generation(5) == 2, "a free bumps the generation: the old handle is stale");
  b.Alloc(0x00020005);
  CHECK(!b.Stale(0x00020005) && b.Stale(0x00010005), "the reused index: the new handle reads, the old one is stale");
  b.Free(0xFFFF0007);
  CHECK(b.Generation(7) == 0, "the generation wraps as the game's 16 bits do");
}

// ---- 3. unarmed with no client; arming
static void TestArming() {
  Setup();
  CHECK(!Armed() && AllApiHooks(false), "no client, no call: every API hook unarmed");
  Drain();
  CHECK(Frame() == 0, "an unarmed drain hook does nothing");
  const int c = Connect();
  CHECK(Armed() && AllApiHooks(true), "a connected client arms the drain point and the API's hooks");
  Drain();
  CHECK(Frame() == 1 && Armed(), "the drain runs while a client is connected");
  Disconnect(c);
  CHECK(Armed(), "a disconnect leaves the disarm to the next drain");
  Drain();
  CHECK(!Armed() && AllApiHooks(false), "the next drain disarms: stock again");
  // a queued call arms, its drain answers it and disarms
  Value r = Call("game.frame");
  CHECK(Ok(r).Find("frame") && Ok(r).Find("frame")->as_int() == 3, "a queued read is answered at the drain: %s",
        json::Dump(r).c_str());
  CHECK(!Armed() && AllApiHooks(false), "after the answer, nothing queued: unarmed");
  CHECK(LogCount("openhod: api: armed") >= 2 && LogCount("openhod: api: disarmed") >= 2, "arm / disarm logged");
}

// ---- 4. dispatch
static void TestDispatch() {
  Setup();
  CHECK(Err(Call("no.such")) == "unknown", "an undeclared name can't be called");
  Value r = Call("game.mark", Args({{"text", "x"}}), Grant::kRead);
  CHECK(Err(r) == "permission" && r.Find("need") && r.Find("need")->as_string() == "control",
        "a read grant can't call a command: %s", json::Dump(r).c_str());
  CHECK(Err(Call("stage.cell", Args({{"x", 1}}))) == "bad args", "a missing arg");
  CHECK(Err(Call("stage.cell", Args({{"x", 1.5}, {"y", 2}}))) == "bad args", "an int arg given a fraction");
  CHECK(Err(Call("stage.cell", Args({{"x", 1}, {"y", 2}, {"z", 3}}))) == "bad args", "an undeclared arg");
  CHECK(Err(Call("player.get", Args({{"h", "nope"}}))) == "bad args", "a bad handle");
  CHECK(Err(Call("game.frame", Value(3))) == "bad args", "args not an object");
  CHECK(!Armed(), "refused calls are answered at once and arm nothing");
  CHECK(Ok(Call("game.frame", Value())).is_object(), "null args mean none");

  // reads on the fake world
  r = Call("game.version");
  CHECK(Ok(r).Find("openhod")->as_string() == "0.0-test" && (*Ok(r).Find("game_api"))[1].as_int() == kApiNewest,
        "game.version: %s", json::Dump(r).c_str());
  r = Call("game.build");
  CHECK(Ok(r).Find("build")->as_string() == "tu2" && Ok(r).Find("model_fields_on")->as_int() == kFieldCount,
        "game.build: %s", json::Dump(r).c_str());
  r = Call("game.scene");
  CHECK(Ok(r).Find("name")->as_string() == "stage" && Ok(r).Find("presence")->as_int() == 4 &&
            Ok(r).Find("book")->Find("page_type")->as_int() == 37,
        "game.scene: %s", json::Dump(r).c_str());
  r = Call("stage.current");
  CHECK(Ok(r).Find("state")->as_int() == 3 && Ok(r).Find("elapsed")->as_number() == 12.5 &&
            Ok(r).Find("limit")->as_number() == 600,
        "stage.current: %s", json::Dump(r).c_str());
  r = Call("stage.size");
  CHECK(Ok(r).Find("w")->as_int() == 4 && Ok(r).Find("h_px")->as_int() == 48, "stage.size: %s", json::Dump(r).c_str());
  r = Call("stage.cell", Args({{"x", 1}, {"y", 2}}));
  CHECK(Ok(r).Find("code")->as_int() == 2 && Ok(r).Find("room")->as_int() == 7, "stage.cell: %s",
        json::Dump(r).c_str());
  CHECK(Err(Call("stage.cell", Args({{"x", 9}, {"y", 2}}))) == "range", "a cell off the map");
  r = Call("stage.cells");
  CHECK(Ok(r).Find("w")->as_int() == 4 && Ok(r).Find("rows")->as_int() == 3 && Ok(r).Find("next")->is_null() &&
            json::Dump(*Ok(r).Find("runs")) == "[0,9,1794,1,0,2]",
        "stage.cells: %s", json::Dump(r).c_str());
  r = Call("stage.cells", Args({{"y", 2}}));
  CHECK(Ok(r).Find("y")->as_int() == 2 && Ok(r).Find("rows")->as_int() == 1 &&
            json::Dump(*Ok(r).Find("runs")) == "[0,1,1794,1,0,2]",
        "stage.cells from a row: %s", json::Dump(r).c_str());
  CHECK(Err(Call("stage.cells", Args({{"y", 3}}))) == "range", "stage.cells past the last row");
  r = Call("stage.room_at", Args({{"x", 20.0}, {"y", 40.5}}));
  CHECK(Ok(r).Find("room")->as_int() == 7 && Ok(r).Find("cx")->as_int() == 1, "stage.room_at: %s",
        json::Dump(r).c_str());
  r = Call("players");
  CHECK(Ok(r).size() == 1 && (*Ok(r).items().data()).Find("h")->as_string() == "p:3:1", "players: %s",
        json::Dump(r).c_str());
  r = Call("player.get", Args({{"h", "p:3:1"}}));
  CHECK(Ok(r).Find("x")->as_number() == 300 && Ok(r).Find("hp")->as_number() == 320 &&
            Ok(r).Find("hp_max")->as_number() == 320 && Ok(r).Find("state")->as_int() == 12 &&
            Ok(r).Find("facing_left")->as_bool(),
        "player.get: %s", json::Dump(r).c_str());
  r = Call("player.get", Args({{"h", "p:3:1"}, {"fields", Value::Array().Push("x").Push("hp")}}));
  CHECK(Ok(r).size() == 2 && Ok(r).Find("x") && Ok(r).Find("hp"), "player.get with fields: %s",
        json::Dump(r).c_str());
  CHECK(Err(Call("player.get", Args({{"h", "e:5:1"}}))) == "kind", "player.get on an enemy");
  CHECK(Err(Call("player.get", Args({{"h", "p:3:2"}}))) == "stale", "a handle of another generation is stale");
  r = Call("enemies");
  CHECK(Ok(r).size() == 1 && Ok(r)[0].Find("h")->as_string() == "e:5:1" &&
            Ok(r)[0].Find("kind_name")->as_string() == "Zombie",
        "enemies: %s", json::Dump(r).c_str());
  r = Call("entity.get", Args({{"h", "e:5:1"}}));
  CHECK(Ok(r).Find("x")->as_number() == 744 && Ok(r).Find("hp_max")->as_number() == 60, "entity.get: %s",
        json::Dump(r).c_str());
  r = Call("save.equipment", Args({{"character", 6}}));
  CHECK(Ok(r).size() == 15 && Ok(r)[8].as_int() == 0x80D, "save.equipment: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("save.owned", Args({{"item", 0x80D}}))).as_int() == 0x13, "save.owned");
  CHECK(Ok(Call("save.gold")).as_int() == 12345, "save.gold");
  r = Call("camera.get");
  CHECK(Ok(r).Find("zoom")->as_number() == 2 && Ok(r).Find("back_w")->as_int() == 1280, "camera.get: %s",
        json::Dump(r).c_str());
  r = Call("shapes", Args({{"h", "p:3:1"}}));
  CHECK(Ok(r).Find("consistent")->as_bool() && Ok(r).Find("shapes")->size() == 1 &&
            (*Ok(r).Find("shapes"))[0].Find("role")->as_string() == "attack" &&
            (*(*Ok(r).Find("shapes"))[0].Find("p"))[0].as_number() == 290,
        "shapes under the collision lock: %s", json::Dump(r).c_str());

  // API 4: stage.manager, stage.records, save.inventory, save.characters, player.get hurt_kind
  r = Call("stage.manager");
  CHECK(Ok(r).Find("state")->as_int() == 3 && Ok(r).Find("elapsed")->as_number() == 12.5, "stage.manager: %s",
        json::Dump(r).c_str());
  CHECK(Ok(Call("player.get", Args({{"h", "p:3:1"}}))).Find("hurt_kind")->as_int() == 5, "player.get hurt_kind");
  r = Call("stage.records");
  CHECK(Ok(r).Find("consistent")->as_bool() && Ok(r).Find("records")->size() == 2, "stage.records: %s",
        json::Dump(r).c_str());
  if (Ok(r).Find("records") && Ok(r).Find("records")->size() == 2) {
    const Value& a = (*Ok(r).Find("records"))[0];
    const Value& b = (*Ok(r).Find("records"))[1];
    CHECK(a.Find("owner")->as_string() == "p:3:1" && a.Find("source")->is_null() && a.Find("list")->as_int() == 0 &&
              a.Find("role")->as_string() == "attack" && (*a.Find("p"))[0].as_number() == 290,
          "a record owned by the player, no source");
    CHECK(b.Find("owner")->as_string() == "e:5:1" && b.Find("source")->as_string() == "p:3:1" &&
              b.Find("owner_type")->as_int() == 0x30000,
          "a record the player fired: owner, source and the owner's type word");
  }
  CHECK(!Ok(Call("stage.records")).Find("truncated")->as_bool(), "two records: not truncated");
  {  // 6,000 records on the attack side: all of them (API 32)
    constexpr uint32_t kBigVec = 0x40500000;
    g_mem.Map(kBigVec, 6000 * 4);
    for (uint32_t i = 0; i < 6000; i++) g_mem.U32(kBigVec + 4 * i, kRec0);
    g_mem.U32(kList + 0x24, kBigVec);
    g_mem.U32(kList + 0x28, kBigVec + 6000 * 4);
    r = Call("stage.records");
    const size_t n = Ok(r).Find("records") ? Ok(r).Find("records")->size() : 0;
    CHECK(!Ok(r).Find("truncated")->as_bool() && n >= 6000 && json::Dump(r).size() > 512 * 1024, "6,000 records: %zu, %zu bytes", n,
          json::Dump(r).size());
    g_mem.U32(kList + 0x24, kVec);
    g_mem.U32(kList + 0x28, kVec + 8);
  }
  r = Call("save.inventory");
  CHECK(Ok(r).size() == 8331 && Ok(r)[0x80D].as_int() == 0x13 && Ok(r)[0].as_int() == 0, "save.inventory whole");
  r = Call("save.inventory", Args({{"from", 0x80D}, {"count", 2}}));
  CHECK(Ok(r).size() == 2 && Ok(r)[0].as_int() == 0x13, "save.inventory range: %s", json::Dump(r).c_str());
  CHECK(Err(Call("save.inventory", Args({{"from", 8330}, {"count", 2}}))) == "range", "save.inventory past the end");
  CHECK(Err(Call("save.inventory", Args({{"from", -1}}))) == "range", "save.inventory before the start");
  r = Call("save.characters");
  CHECK(Ok(r).Find("local_character")->as_int() == 6 && Ok(r).Find("selected_character")->as_int() == 6,
        "save.characters: %s", json::Dump(r).c_str());

  // the describe schema
  r = Call("api.describe");
  CHECK(Ok(r).Find("functions") && Ok(r).Find("functions")->size() == static_cast<size_t>(kFunctionCount) &&
            Ok(r).Find("events")->size() == static_cast<size_t>(kEventCount) &&
            (*Ok(r).Find("api"))[0].as_int() == kApiOldest,
        "api.describe lists every declared function and event");
  for (int i = 0; i < kFunctionCount; i++) CHECK(Ok(r).Find("functions")->Find(kFunctions[i].name), "%s", kFunctions[i].name);

  // outside a stage (the stage hooks decide once seen)
  Connect();
  PPCRegister r3{};
  HodHook_stage_leave(r3);
  CHECK(Err(Call("stage.cell", Args({{"x", 1}, {"y", 2}}))) == "no stage", "a stage call outside a stage");
  CHECK(Err(Call("stage.records")) == "no stage", "stage.records is stage-only");
  CHECK(Ok(Call("stage.manager")).Find("elapsed")->as_number() == 12.5, "stage.manager answers outside a stage");
  CHECK(Ok(Call("game.scene")).Find("in_stage")->as_bool() == false, "game.scene follows the stage hooks");
  HodHook_stage_enter(r3);
  CHECK(Ok(Call("stage.cell", Args({{"x", 1}, {"y", 2}}))).is_object(), "back in the stage");
}

// ---- 5. a fact turned off by the boot check makes its calls unavailable
static void TestUnavailable() {
  Setup();
  static Model off(&g_mem);
  Model::Env env;
  env.function_exists = [](uint32_t fn) { return fn != Info(Global::save).check_fn; };
  off.Check(env);
  Configure(&off, {}, {}, &TestLog);
  Value r = Call("save.gold");
  CHECK(Err(r) == "unavailable" && r.Find("detail")->as_string() == "save.gold", "save.gold unavailable: %s",
        json::Dump(r).c_str());
  CHECK(Ok(Call("game.frame")).is_object(), "other calls still answer");
  Configure(&g_model, {}, {}, &TestLog);
}

// ---- 6. command order, one frame for the reads of a drain
static void TestOrder() {
  Setup();
  std::vector<std::string> order;
  auto rec = [&](std::string tag) { return [&order, tag](const Value& r) { order.push_back(tag + json::Dump(r)); }; };
  Queue("game.mark", Args({{"text", "a"}}), Grant::kControl, rec("A"));
  Queue("game.frame", {}, Grant::kRead, rec("R1"));
  Queue("game.mark", Args({{"text", "b"}}), Grant::kControl, rec("B"));
  Queue("game.frame", {}, Grant::kRead, rec("R2"));
  Drain();
  CHECK(order.size() == 4 && order[0][0] == 'A' && order[1][0] == 'B' && order[2].rfind("R1", 0) == 0 &&
            order[3].rfind("R2", 0) == 0,
        "commands first, in arrival order, then reads");
  CHECK(order.size() == 4 && order[2].substr(2) == order[3].substr(2), "the reads of one drain see the same frame");
  std::vector<std::string> marks;
  {
    std::lock_guard<std::mutex> lock(g_log_mu);
    for (const auto& l : g_log)
      if (l.rfind("openhod: api mark ", 0) == 0) marks.push_back(l);
  }
  CHECK(marks.size() >= 2 && marks[marks.size() - 2] == "openhod: api mark a" && marks.back() == "openhod: api mark b",
        "the marks reach the log in order");
  // a waiting caller on another thread
  std::shared_ptr<Pending> p;
  std::thread t([&] { p = Request("game.frame", {}, Grant::kRead); });
  t.join();
  Drain();
  CHECK(p && p->Wait(1000) && Ok(p->reply).Find("frame"), "Request: the answer reaches a waiting caller");
}

// ---- 7. events: spawn / remove and the generation bump, stage, scene_changed
static void TestEvents() {
  Setup();
  std::vector<Value> evs;
  const uint64_t sub = SubscribeEvents([&](const Value& e) { evs.push_back(e); });
  CHECK(sub && Armed(), "an event subscriber arms the hooks");
  Drain();
  PPCRegister a{}, b{}, mgr{};
  a.u64 = kEnemyHandle;
  HodHook_entity_alloc(a);
  mgr.u64 = kMgr;
  b.u64 = kEnemyHandle;
  HodHook_entity_free(mgr, b);
  Drain();
  CHECK(evs.size() == 2 && evs[0].Find("event")->as_string() == "spawn" &&
            evs[1].Find("event")->as_string() == "remove",
        "spawn then remove, in order: %zu", evs.size());
  if (evs.size() == 2) {
    const Value& sd = *evs[0].Find("data");
    CHECK(sd.Find("h")->as_string() == "e:5:1" && sd.Find("kind")->as_string() == "enemy" &&
              sd.Find("kind_name")->as_string() == "Zombie",
          "spawn data: %s", json::Dump(evs[0]).c_str());
    CHECK(evs[1].Find("data")->Find("kind")->as_string() == "enemy", "remove keeps the kind read at the free");
  }
  // the freed handle is stale at once, though the (fake) table still holds it
  CHECK(Err(Call("entity.get", Args({{"h", "e:5:1"}}))) == "stale", "the generation bump: the freed handle is stale");
  // the game reuses the index with the next generation
  g_mem.U32(kTable + 16 * 5, 0x00020005);
  g_mem.U32(kEnemy + 4, 0x00020005);
  a.u64 = 0x00020005;
  HodHook_entity_alloc(a);
  CHECK(Ok(Call("entity.get", Args({{"h", "e:5:2"}}))).Find("x"), "the new generation reads");
  CHECK(Err(Call("entity.get", Args({{"h", "e:5:1"}}))) == "stale", "the old one stays stale");
  g_mem.U32(kTable + 16 * 5, kEnemyHandle);
  g_mem.U32(kEnemy + 4, kEnemyHandle);
  // stage events and scene_changed
  evs.clear();
  PPCRegister r3{};
  HodHook_stage_leave(r3);
  Drain();
  bool end = false, changed = false;
  for (const Value& e : evs) {
    end = end || e.Find("event")->as_string() == "stage_end";
    changed = changed || (e.Find("event")->as_string() == "scene_changed" &&
                          e.Find("data")->Find("to")->Find("name")->as_string() == "menu");
  }
  CHECK(end && changed, "stage_end and scene_changed (stage -> menu) posted");
  evs.clear();
  Drain();
  CHECK(evs.empty(), "no change, no event");
  // stage_start comes when the stage's chapter is chosen (StageChosen: the end of sub_82593438), not at the task's
  // enter, where the manager's +12 is still -1: a client that asks for the chapter as stage_start arrives gets it
  // (B-fork-level-script-stage-read-early's API side). A fake chapter list: entries 0-2 are chapters 7, 8, 9.
  {
    const uint32_t list = kStageMgr + 0x800, entries = kStageMgr + 0x900;
    g_mem.U32(kStageMgr + 0xCC, list);
    g_mem.U32(kStageMgr + 0xD0, list + 3 * 4);
    for (uint32_t i = 0; i < 3; i++) {
      g_mem.U32(list + i * 4, entries + i * 0x40);
      g_mem.U32(entries + i * 0x40, 7 + i);
    }
  }
  // a client: at stage_start it asks stage.current for the chapter at once (the first drain after the event)
  auto chapter_at_start = [&](const char* what) -> Value {
    for (const Value& e : evs)
      if (e.Find("event")->as_string() == "stage_start") return *Ok(Call("stage.current")).Find("chapter");
    std::printf("(%s: no stage_start yet)\n", what);
    return Value();
  };
  auto count = [&](const char* name) {
    int n = 0;
    for (const Value& e : evs) n += e.Find("event")->as_string() == name;
    return n;
  };
  evs.clear();
  g_mem.U32(kStageMgr + 0x0C, 0xFFFFFFFFu);   // (the enter: no chapter chosen yet)
  HodHook_stage_enter(r3);
  Drain();
  for (const Value& e : evs)   // (old behaviour: stage_start here, and the chapter read null)
    if (e.Find("event")->as_string() == "stage_start")
      CHECK(!chapter_at_start("enter").is_null(), "stage_start at the enter: the chapter is null there");
  CHECK(count("stage_start") == 0, "no stage_start at the task's enter");
  evs.clear();
  g_mem.U32(kStageMgr + 0x0C, 2);   // (sub_82593438 writes the stage's list position)
  StageChosen();
  Drain();
  const Value ch = chapter_at_start("chosen");
  CHECK(count("stage_start") == 1 && ch.is_integer() && ch.as_int() == 9, "stage_start once the chapter is chosen, chapter 9: %s",
        json::Dump(ch).c_str());
  evs.clear();
  StageChosen();   // (once a stage)
  Drain();
  CHECK(count("stage_start") == 0, "a second StageChosen in the same stage posts nothing");
  HodHook_stage_leave(r3);
  Drain();
  CHECK(count("stage_end") == 1, "stage_end after its stage_start");
  // a stage left before its chapter was chosen: neither event
  evs.clear();
  HodHook_stage_enter(r3);
  HodHook_stage_leave(r3);
  Drain();
  CHECK(count("stage_start") == 0 && count("stage_end") == 0, "left before its start: no stage_start, no stage_end");
  // enter, chosen and leave between two drains: one of each, in order
  evs.clear();
  HodHook_stage_enter(r3);
  StageChosen();
  HodHook_stage_leave(r3);
  Drain();
  {
    int first_start = -1, first_end = -1;
    for (int i = 0; i < int(evs.size()); i++) {
      const std::string n = evs[i].Find("event")->as_string();
      if (n == "stage_start" && first_start < 0) first_start = i;
      if (n == "stage_end" && first_end < 0) first_end = i;
    }
    CHECK(count("stage_start") == 1 && count("stage_end") == 1 && first_start < first_end,
          "enter, chosen, leave: one of each, start first");
  }
  CHECK(UnsubscribeEvents(sub), "unsubscribe");
  Drain();
  CHECK(!Armed(), "no subscriber left: disarmed");
  // unarmed: the hooks raise nothing (no event gathered, no handle book change), StageChosen neither
  a.u64 = 0x00030009;
  HodHook_entity_alloc(a);
  StageChosen();
  const uint64_t again = SubscribeEvents([&](const Value& e) { evs.push_back(e); });
  evs.clear();
  Drain();
  CHECK(count("spawn") == 0 && count("stage_start") == 0, "an allocation or a chosen stage while unarmed is not seen");
  evs.clear();   // (the scene_changed the re-arm finds: the stage left above, presence says stage)
  // armed while the stage loads (after its enter, before its chapter is chosen): its start comes, then its end
  StageChosen();
  HodHook_stage_leave(r3);
  Drain();
  CHECK(count("stage_start") == 1 && count("stage_end") == 1, "armed after the enter: stage_start and stage_end");
  g_mem.U32(kStageMgr + 0x0C, 2);
  UnsubscribeEvents(again);
  Drain();
}

// ---- 8. snapshots
static void TestSnapshots() {
  Setup();
  std::vector<Value> got;
  CHECK(AddSnapshot({{"game.mark", Args({{"text", "x"}})}}, 1, [](const Value&) {}) == 0, "a snapshot takes reads only");
  CHECK(AddSnapshot({{"game.frame", {}}}, 0, [](const Value&) {}) == 0, "every >= 1");
  const uint64_t id = AddSnapshot({{"game.frame", {}}, {"save.gold", {}}}, 2, [&](const Value& v) { got.push_back(v); });
  CHECK(id && Armed(), "a snapshot arms");
  const uint64_t id2 = AddSnapshot({{"game.frame", {}}}, 1, [](const Value&) {});
  CHECK(id2 && id2 != id && RemoveSnapshot(id2), "each AddSnapshot returns its own id");
  for (int i = 0; i < 4; i++) Drain();
  CHECK(got.size() == 2 && got[0].Find("data")->Find("save.gold")->Find("ok")->as_int() == 12345,
        "every 2 drains: %zu", got.size());
  CHECK(RemoveSnapshot(id) && !RemoveSnapshot(id), "removed once");
  Drain();
  CHECK(!Armed(), "no snapshot left: disarmed");
}

// ---- 9. the synchronous read and the lock order
static void TestLocks() {
  Setup();
  Value r = ReadNow("save.gold", {});
  CHECK(Ok(r).as_int() == 12345, "ReadNow on a game thread with no game lock: %s", json::Dump(r).c_str());
  CHECK(Err(ReadNow("game.mark", Args({{"text", "x"}}))) == "not a read", "ReadNow refuses a command");
  CHECK(!Armed(), "ReadNow arms nothing");
  CollLock(0);
  CHECK(Err(ReadNow("save.gold", {})) == "locked", "never the API lock while a game lock is held");
  CollUnlock();

  // A game worker holds the collision lock and asks the API at once; the drain (API lock held) needs the collision
  // lock for shapes. Neither waits on the other unbounded.
  std::atomic<bool> holding{false}, drained{false}, finished{false};
  std::string g_reply;
  std::thread watchdog([&] {
    for (int i = 0; i < 500 && !finished; i++) std::this_thread::sleep_for(std::chrono::milliseconds(10));
    if (!finished) {
      std::printf("FAIL lock order: deadlock (no progress in 5 s)\n");
      std::fflush(stdout);
      std::_Exit(1);
    }
  });
  std::thread game([&] {
    CollLock(1000);
    holding = true;
    g_reply = Err(ReadNow("shapes", Args({{"h", "p:3:1"}})));
    while (!drained) std::this_thread::yield();
    CollUnlock();
  });
  while (!holding) std::this_thread::yield();
  Value shapes;
  Queue("shapes", Args({{"h", "p:3:1"}}), Grant::kRead, [&](const Value& v) { shapes = v; });
  const auto t0 = std::chrono::steady_clock::now();
  Drain();
  const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
  drained = true;
  game.join();
  finished = true;
  watchdog.join();
  CHECK(g_reply == "locked", "the worker holding the game lock is refused, not blocked: %s", g_reply.c_str());
  CHECK(Ok(shapes).Find("consistent") && !Ok(shapes).Find("consistent")->as_bool() &&
            Ok(shapes).Find("shapes")->size() == 1,
        "the drain's bounded wait gives up: records read, marked not consistent: %s", json::Dump(shapes).c_str());
  CHECK(ms < 1000, "the drain was not held (%.1f ms)", ms);

  // many shapes calls in one drain while the lock is held elsewhere: one wait budget for the drain, not one per call
  std::atomic<bool> held{false}, release{false};
  std::thread holder([&] {
    CollLock(1000);
    held = true;
    while (!release) std::this_thread::yield();
    CollUnlock();
  });
  while (!held) std::this_thread::yield();
  int answered = 0;
  double ms2 = 0;
  // (measured again only when the PC was busy meanwhile: busy_pc.h)
  const busy::Result timed = busy::Timed("50 shapes calls", [&] {
    answered = 0;
    for (int i = 0; i < 50; i++)
      Queue("shapes", Args({{"h", "p:3:1"}}), Grant::kRead, [&](const Value& v) { answered += Ok(v).is_object(); });
    const auto t1 = std::chrono::steady_clock::now();
    Drain();
    ms2 = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t1).count();
    CHECK(answered == 50, "50 shapes calls, lock held elsewhere: %d answered", answered);   // (in every try)
    return ms2 < 200;
  });
  release = true;
  holder.join();
  CHECK(timed.ok, "50 shapes calls, lock held elsewhere: all answered in %.1f ms (one budget)", ms2);
  Drain();

  // unarmed ReadNow: the handle book and stage hooks of the last armed period don't decide
  const int c2 = Connect();
  PPCRegister fr{}, mg{};
  mg.u64 = kMgr;
  fr.u64 = kPlayerHandle;
  HodHook_entity_free(mg, fr);   // (the book now calls p:3:1 stale)
  PPCRegister r3{};
  HodHook_stage_leave(r3);       // (and the stage left)
  Disconnect(c2);
  Drain();
  CHECK(!Armed(), "unarmed again");
  r = ReadNow("player.get", Args({{"h", "p:3:1"}}));
  CHECK(Ok(r).Find("x"), "unarmed ReadNow: the game's table decides, not the old book: %s", json::Dump(r).c_str());
  CHECK(Ok(ReadNow("stage.size", {})).Find("w"), "unarmed ReadNow: presence decides the stage, not the old hooks");

  // no stage hook seen: presence 4 and 5 are a stage (5: an enemy's or boss's code set it), any other is none;
  // unarmed (ReadNow), then armed in the middle of a stage
  for (int round = 0; round < 2; round++) {
    const int c3 = round ? Connect() : -1;
    if (round) Drain();
    CHECK(Armed() == (round == 1), "presence, round %d: armed %d", round, int(Armed()));
    for (int v = 0; v <= 8; v++) {
      g_mem.U8(G(Global::game_data) + 0x1013, uint8_t(v));
      const bool want = v == 4 || v == 5;
      r = round ? Call("game.scene") : ReadNow("game.scene", {});
      CHECK(Ok(r).Find("in_stage")->as_bool() == want, "round %d, presence %d: game.scene %s", round, v,
            json::Dump(r).c_str());
      r = round ? Call("stage.size") : ReadNow("stage.size", {});
      CHECK(want ? Ok(r).Find("w") != nullptr : Err(r) == "no stage", "round %d, presence %d: stage.size %s", round, v,
            json::Dump(r).c_str());
    }
    g_mem.U8(G(Global::game_data) + 0x1013, 4);
    if (round) {
      Disconnect(c3);
      Drain();
    }
  }
}

// ---- 10. the in-flight counts at the drain and their log line
static void TestOverlap() {
  Setup();
  const int c = Connect();
  Drain();
  std::atomic<int> step{0};
  std::thread worker([&] {
    PPCRegister r{};
    HodHook_stage_update(r);          // (inside the stage task's update)
    HodHook_enemy_think_enter(r);     // (and an enemy's think)
    step = 1;
    while (step != 2) std::this_thread::yield();
    HodHook_enemy_think_leave(r);
    HodHook_stage_update_end(r);
    step = 3;
  });
  while (step != 1) std::this_thread::yield();
  Drain();
  OverlapStats o = Overlap();
  CHECK(o.drains == 2 && o.stage_busy_drains == 1 && o.stage_busy_max == 1 && o.enemy_busy_drains == 1,
        "a drain while another worker is inside the stage update and an enemy think: %llu %llu %d %llu",
        (unsigned long long)o.drains, (unsigned long long)o.stage_busy_drains, o.stage_busy_max,
        (unsigned long long)o.enemy_busy_drains);
  CHECK(o.stage_updates == 1 && o.enemy_thinks == 1 && o.drain_threads == 1, "the brackets counted");
  step = 2;
  while (step != 3) std::this_thread::yield();
  worker.join();
  Drain();
  o = Overlap();
  CHECK(o.drains == 3 && o.stage_busy_drains == 1, "after the brackets close, the drain finds nobody inside");
  // a bracket end with no begin (armed mid-update) changes nothing
  PPCRegister r{};
  HodHook_stage_update_end(r);
  Drain();
  CHECK(Overlap().stage_busy_drains == 1, "an unmatched end is ignored");
  for (int i = 0; i < kOverlapEvery; i++) Drain();
  CHECK(LogCount("openhod: api overlap drains=") == 1, "one overlap line per %d drains with a client", kOverlapEvery);
  {
    std::lock_guard<std::mutex> lock(g_log_mu);
    for (const auto& l : g_log)
      if (l.rfind("openhod: api overlap", 0) == 0) std::printf("  %s\n", l.c_str());
  }
  Disconnect(c);
  Drain();
  for (int i = 0; i < kOverlapEvery; i++) Drain();
  CHECK(LogCount("openhod: api overlap drains=") == 1, "no client: no overlap line (and unarmed)");
}

// ---- 4b. direct play: stage.play / restart / reload hand the request to the poster (src/hod/play), queued reply
static PlayArgs g_play_got;
static int g_play_posts = 0;
static std::string FakePoster(const PlayArgs& a, uint64_t* serial) {
  g_play_got = a;
  g_play_posts++;
  if (a.chapter == "98") return "chapter 98 is not installed";
  *serial = 40 + uint64_t(g_play_posts);
  return {};
}

static void TestPlay() {
  Setup();
  SetPlayPoster(nullptr);
  Value r = Call("stage.play", Args({{"chapter", "1"}}));
  CHECK(Err(r) == "unavailable", "stage.play with no direct play: %s", json::Dump(r).c_str());
  SetPlayPoster(&FakePoster);
  CHECK(Err(Call("stage.play", Args({{"chapter", "1"}}), Grant::kRead)) == "permission", "stage.play needs control");
  CHECK(Err(Call("stage.play", Value::Object())) == "bad args", "stage.play needs a chapter");
  CHECK(g_play_posts == 0, "refused calls post nothing");
  r = Call("stage.play", Args({{"chapter", "32"}, {"character", "7"}, {"difficulty", "hard"}}));
  CHECK(Ok(r).Find("queued") && Ok(r).Find("queued")->as_bool() && Ok(r).Find("play")->as_int() == 41,
        "stage.play queued: %s", json::Dump(r).c_str());
  CHECK(g_play_got.kind == PlayArgs::Kind::kPlay && g_play_got.chapter == "32" && g_play_got.character == "7" &&
            g_play_got.difficulty == "hard",
        "stage.play's arguments reach the poster");
  r = Call("stage.play", Args({{"chapter", "98"}}));
  CHECK(Err(r) == "refused" && r.Find("detail") && r.Find("detail")->as_string() == "chapter 98 is not installed",
        "the poster's refusal: %s", json::Dump(r).c_str());
  r = Call("stage.restart");
  CHECK(Ok(r).Find("play") && g_play_got.kind == PlayArgs::Kind::kRestart && g_play_got.chapter.empty(),
        "stage.restart: %s", json::Dump(r).c_str());
  r = Call("stage.reload");
  CHECK(Ok(r).Find("play") && g_play_got.kind == PlayArgs::Kind::kReload, "stage.reload: %s", json::Dump(r).c_str());
  SetPlayPoster(nullptr);
}

// ---- items in the stage, chests and gives (API 18)
static void TestLoot() {
  Setup();
  constexpr uint32_t kItem = 0x40200000, kChest = 0x40201000, kMsgObj = 0x40202000, kTypes = hod::items::kTypeTable;
  constexpr uint32_t kItemHandle = 0x00010001, kChestHandle = 0x00020002;
  CHECK(Ok(Call("items.field_items")).size() == 0 && Ok(Call("items.chests")).size() == 0, "none yet");
  uint32_t base = 0;
  for (int t = 0; t < 17; t++, base += 500) g_mem.U32(kTypes + 4 * t, base);
  g_mem.U32(kTable + 16, kItemHandle);
  g_mem.U32(kTable + 16 + 4, kItem);
  g_mem.Map(kItem, 0x100);
  g_mem.U32(kItem, 0x821E57A0);
  g_mem.U32(kItem + 4, kItemHandle);
  g_mem.U32(kItem + 64, 1502);
  g_mem.U8(kItem + 129, 1);
  g_mem.F32(kItem + 0x58, 420.0f);
  g_mem.F32(kItem + 0x5C, 736.0f);
  g_mem.U32(kTable + 16 * 2, kChestHandle);
  g_mem.U32(kTable + 16 * 2 + 4, kChest);
  g_mem.Map(kChest, 0x200);
  g_mem.U32(kChest, 0x821E7700);
  g_mem.U32(kChest + 4, kChestHandle);
  g_mem.U32(kChest + 228, 2);
  g_mem.F32(kChest + 232, 900.0f);
  g_mem.F32(kChest + 236, 735.0f);
  g_mem.U32(kChest + 240, 4);

  Value r = Call("items.field_items");
  CHECK(Ok(r).size() == 1 && Ok(r)[0].Find("h")->as_string() == "a:1:1" && Ok(r)[0].Find("item")->as_int() == 1502 &&
            Ok(r)[0].Find("type")->as_int() == 3 && Ok(r)[0].Find("index")->as_int() == 2 &&
            Ok(r)[0].Find("x")->as_number() == 420 && Ok(r)[0].Find("armed")->as_bool() &&
            !Ok(r)[0].Find("done")->as_bool(),
        "items.field_items: %s", json::Dump(r).c_str());
  uint32_t table[17];
  for (uint32_t t = 0; t < 17; t++) table[t] = t * 500;
  uint32_t ext_id = 0;
  CHECK(hod::items::IdOf(table, 3, 507, &ext_id) && hod::items::IsExt(ext_id), "an extension weapon's id");
  g_mem.U32(kItem + 64, ext_id);
  r = Call("items.field_items");
  CHECK(Ok(r)[0].Find("item")->as_number() == double(ext_id) && Ok(r)[0].Find("type")->as_int() == 3 &&
            Ok(r)[0].Find("index")->as_int() == 507,
        "a mod's item lying in the stage: %s", json::Dump(r).c_str());
  r = Call("items.chests");
  CHECK(Ok(r).size() == 1 && Ok(r)[0].Find("h")->as_string() == "a:2:2" && Ok(r)[0].Find("boss")->as_bool() &&
            !Ok(r)[0].Find("shown")->as_bool() && !Ok(r)[0].Find("opened")->as_bool() &&
            Ok(r)[0].Find("opener")->is_null() && Ok(r)[0].Find("gave")->is_null() &&
            Ok(r)[0].Find("y")->as_number() == 735,
        "items.chests: %s", json::Dump(r).c_str());

  // the chest opens and gives the mod's weapon; then the player touches the field item (message 260 from each)
  g_mem.U8(kChest + 364, 1);
  g_mem.U8(kChest + 296, 1);
  g_mem.U32(kChest + 360, kPlayerHandle);
  auto give = [&](uint32_t id, uint32_t from, uint32_t item, uint8_t instant) {
    g_mem.Map(kMsgObj, 32);
    g_mem.U32(kMsgObj + 4, id);
    g_mem.U32(kMsgObj + 8, from);
    g_mem.U32(kMsgObj + 12, kPlayerHandle);
    g_mem.U32(kMsgObj + 20, item);
    g_mem.U8(kMsgObj + 24, instant);
    gives::NoteMessage(g_model, kMsgObj);
  };
  gives::Get().StageEnter();
  r = Call("items.gives");
  const int64_t before = Ok(r).Find("seq")->as_int();
  CHECK(Ok(r).Find("gives")->size() == 0, "no gives yet: %s", json::Dump(r).c_str());
  give(521, kChestHandle, 1, 0);   // (another message: not a give)
  give(260, kChestHandle, ext_id, 0);
  give(0x80000000u | 260, kItemHandle, 1502, 1);   // (bit 31 is no part of the id)
  r = Call("items.chests");
  const Value* gave = Ok(r)[0].Find("gave");
  CHECK(Ok(r)[0].Find("opener")->as_string() == "p:3:1" && gave->is_object() &&
            gave->Find("item")->as_number() == double(ext_id) && gave->Find("to")->as_string() == "p:3:1",
        "the opened chest says what it gave: %s", json::Dump(r).c_str());
  r = Call("items.gives");
  CHECK(Ok(r).Find("seq")->as_int() == before + 2 && Ok(r).Find("gives")->size() == 2 &&
            (*Ok(r).Find("gives"))[0].Find("chest")->as_bool() && !(*Ok(r).Find("gives"))[1].Find("chest")->as_bool() &&
            (*Ok(r).Find("gives"))[1].Find("from")->as_string() == "a:1:1" &&
            (*Ok(r).Find("gives"))[1].Find("instant")->as_bool(),
        "items.gives: %s", json::Dump(r).c_str());
  r = Call("items.gives", Args({{"since", before + 1}}));
  CHECK(Ok(r).Find("gives")->size() == 1, "items.gives since: %s", json::Dump(r).c_str());
  CHECK(Err(Call("items.gives", Args({{"since", -1}}))) == "range", "a negative since");
  // many pickups never push the chest's give out; a new stage run starts empty and the numbers go on
  for (int i = 0; i < 600; i++) give(260, kItemHandle, 1, 1);
  r = Call("items.gives");
  CHECK(Ok(r).Find("gives")->size() == gives::Log::kMax, "the list keeps its last 256");
  CHECK(Ok(Call("items.chests"))[0].Find("gave")->is_object(), "the chest's give is still there");
  gives::Get().StageEnter();
  r = Call("items.gives");
  CHECK(Ok(r).Find("gives")->size() == 0 && Ok(r).Find("seq")->as_int() == before + 602, "a new stage run: %s",
        json::Dump(r).c_str());
  CHECK(Ok(Call("items.chests"))[0].Find("gave")->is_null(), "no give of the last run");
  g_mem.U32(kTable + 16, 0);
  g_mem.U32(kTable + 16 * 2, 0);
}

// API 19: what Game-sense's autoplay reads (api_sense.cpp).
static void TestSense() {
  Setup();
  // players: player.get's fields with the handle, in one call
  g_mem.U32(kPlayer + 0x97C, 0);
  g_mem.U32(kPlayer + 0xB98, 0xFFFFFFFFu);
  g_mem.U32(kPlayer + 0x918, 3);
  g_mem.F32(kStats + 0x14, 80.0f);
  g_mem.F32(kStats + 0x20, 20.0f);
  g_mem.F32(kStats + 328, 101.0f);
  constexpr uint32_t kLoadout = 0x40500000;
  g_mem.Map(kLoadout, 0x80);
  g_mem.U32(kLoadout + 56, 8);
  g_mem.U32(kLoadout + 76, 5);
  g_mem.U32(kPlayer + 0x9C8, kLoadout);
  g_mem.U32(kPlayer + 2380, 0xFFFFFFFFu);
  g_mem.U32(kPlayer + 2852, 4);
  g_mem.U32(kPlayer + 2688, 0x40600000);
  g_mem.U32(kCtrl + 764, 25);
  Value r = Call("stage.players");
  CHECK(Ok(r)[0].Find("item")->as_int() == 8 && Ok(r)[0].Find("item_count")->as_int() == 5 &&
            Ok(r)[0].Find("item_lock")->as_int() == -1 && Ok(r)[0].Find("item_message")->as_bool() &&
            Ok(r)[0].Find("guardian_out")->as_bool() && Ok(r)[0].Find("skill_cost")->as_int() == 25,
        "the item, guardian and skill values: %s", json::Dump(r).c_str());
  CHECK(Ok(r).size() == 1 && Ok(r)[0].Find("h")->as_string() == "p:3:1" && Ok(r)[0].Find("x")->is_number() &&
            Ok(r)[0].Find("character")->as_int() == 3 && Ok(r)[0].Find("mp_max")->as_number() == 100 &&
            Ok(r)[0].Find("body_x")->as_number() == 101 && !Ok(r)[0].Find("held")->as_bool() &&
            !Ok(r)[0].Find("use_prompt")->as_bool(),
        "stage.players: %s", json::Dump(r).c_str());
  g_mem.U32(kPlayer + 0x97C, 0x40123456);
  g_mem.U32(kPlayer + 0xB98, 0x00010044);
  r = Call("stage.players");
  CHECK(Ok(r)[0].Find("held")->as_bool() && Ok(r)[0].Find("use_prompt")->as_bool(), "held, and the use prompt is up");

  // enemies: the boss byte, and the state words only for the classes that have them
  g_mem.U32(kPlayer + 0x918, 1);
  CHECK(Ok(Call("stage.players"))[0].Find("skill_cost")->is_null(), "no skill cost for another character");
  // (a mod character: its number is its own, the module's id function still names the character it was made from)
  constexpr uint32_t kVt = 0x40700000, kIdFn = 0x40701000;
  g_mem.Map(kVt, 0x400), g_mem.Map(kIdFn, 0x10);
  const uint32_t was_vt = 0;
  g_mem.U32(kPlayer + 0x918, 0x120);
  g_mem.U32(kCtrl, kVt), g_mem.U32(kVt + 144 * 4, kIdFn);
  g_mem.U32(kIdFn, 0x38600003), g_mem.U32(kIdFn + 4, 0x4E800020);
  CHECK(Ok(Call("stage.players"))[0].Find("skill_cost")->as_int() == 25, "a mod character made from Jonathan has one");
  g_mem.U32(kIdFn, 0x38600006);
  CHECK(Ok(Call("stage.players"))[0].Find("skill_cost")->is_null(), "one made from another character has none");
  g_mem.U32(kCtrl, was_vt);
  g_mem.U32(kPlayer + 0x918, 1);
  g_mem.U32(kPlayer + 0x9C8, 0);
  g_mem.U8(kEnemy + 0xEC, 1);
  r = Call("stage.enemies");
  const Value* e = &(*Ok(r).Find("enemies"))[0];
  CHECK(Ok(r).Find("enemies")->size() == 1 && Ok(r).Find("next")->is_null() && e->Find("h")->as_string() == "e:5:1" &&
            e->Find("boss")->as_bool() && !e->Find("words") && !e->Find("uuid"),
        "stage.enemies: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("stage.enemies", Args({{"ids", true}}))).Find("enemies")->operator[](0).Find("uuid"), "ids asked for");
  g_mem.Str(kRecord + 0x50, "FAFNI.2");
  g_mem.U32(kEnemy + 0xF3A4, 5);
  g_mem.U32(kEnemy + 0xF3B0, 2);
  r = Call("stage.enemies");
  const Value* w = (*Ok(r).Find("enemies"))[0].Find("words");
  CHECK(w && w->Find("state")->as_int() == 5 && w->Find("mode")->as_int() == 2 && !w->Find("intro_step"),
        "Fafnir's words: %s", json::Dump(r).c_str());
  CHECK(Err(Call("stage.enemies", Args({{"from", -1}}))) == "range", "a negative from");

  // API 24: the Puppet Master's and the Nova Skeleton's words
  g_mem.Str(kRecord + 0x50, "puppet.7");
  g_mem.U32(kEnemy + 0xF3A8, 3), g_mem.U32(kEnemy + 0xF670, 7), g_mem.U32(kEnemy + 0xF6FC, 0);
  g_mem.U8(kEnemy + 0xF665, 0), g_mem.U8(kEnemy + 0xF664, 1), g_mem.U8(kEnemy + 0xF594, 1);
  r = Call("stage.enemies");
  w = (*Ok(r).Find("enemies"))[0].Find("words");
  CHECK(w && w->Find("state")->as_int() == 3 && w->Find("attack")->as_int() == 7 && !w->Find("attack_ready")->as_bool() &&
            w->Find("maiden")->is_null() && w->Find("fight")->as_bool() && w->Find("low_health")->as_bool(),
        "the Puppet Master's words: %s", json::Dump(r).c_str());
  g_mem.U32(kEnemy + 0xF6FC, 0x00010004), g_mem.U8(kEnemy + 0xF665, 1), g_mem.U8(kEnemy + 0xF664, 0);
  r = Call("stage.enemies");
  w = (*Ok(r).Find("enemies"))[0].Find("words");
  CHECK(w->Find("maiden")->as_string() == "a:4:1" && w->Find("attack_ready")->as_bool() && !w->Find("fight")->as_bool(),
        "his maiden's handle: %s", json::Dump(r).c_str());
  g_mem.Str(kRecord + 0x50, "YA_SK7");
  g_mem.U32(kEnemy + 0xF444, 6), g_mem.U8(kEnemy + 0xF467, 1);
  r = Call("stage.enemies");
  w = (*Ok(r).Find("enemies"))[0].Find("words");
  CHECK(w && w->Find("state")->as_int() == 6 && w->Find("charge_taken")->as_bool() && !w->Find("fight"),
        "the Nova Skeleton's words: %s", json::Dump(r).c_str());

  // API 24: entity.anims: a base-game enemy's sprites, a DLC enemy's parts, lists that are not whole
  constexpr uint32_t kSprites = 0x40700000, kSprite = 0x40701000, kModule = 0x40710000, kParts = 0x40720000;
  const Value enemy = Args({{"h", "e:5:1"}});
  g_mem.U32(kEnemy + 0x108, 0), g_mem.U32(kEnemy + 0x10C, 0), g_mem.U32(kEnemy, 0x821E3998);
  r = Call("entity.anims", enemy);
  CHECK(Ok(r).Find("sprites")->size() == 0 && Ok(r).Find("parts")->is_null() && Ok(r).Find("complete")->as_bool(),
        "no sprites: %s", json::Dump(r).c_str());
  g_mem.U32(kEnemy + 0x108, kSprites), g_mem.U32(kEnemy + 0x10C, kSprites + 8);
  g_mem.U32(kSprites, kSprite), g_mem.U32(kSprites + 4, 0);
  g_mem.U16(kSprite + 8, 5), g_mem.U8(kSprite + 0xC, 1), g_mem.U32(kSprite + 0x30, 2), g_mem.U8(kSprite + 0x49, 0);
  r = Call("entity.anims", enemy);
  const Value* sp = Ok(r).Find("sprites");
  CHECK(sp->size() == 2 && (*sp)[0].Find("anim")->as_int() == 5 && (*sp)[0].Find("flip")->as_int() == 2 &&
            (*sp)[0].Find("visible")->as_bool() && !(*sp)[0].Find("playing")->as_bool() && (*sp)[1].Find("anim")->is_null(),
        "the sprites, an empty one too: %s", json::Dump(r).c_str());
  g_mem.U32(kEnemy + 0x10C, kSprites + 7);
  CHECK(Ok(Call("entity.anims", enemy)).Find("sprites")->size() == 0, "a list not of pointers: none");
  g_mem.U32(kEnemy + 0x10C, kSprites), g_mem.U32(kEnemy, 0x821E1960), g_mem.U32(kEnemy + 0xF3D8, kModule);
  g_mem.U32(kModule + 696, kParts), g_mem.U32(kModule + 700, kParts + 2 * 0x84);
  g_mem.Map(kParts, 2 * 0x84);
  g_mem.U32(kParts + 0x84, 9), g_mem.U8(kParts + 0x84 + 40, 1), g_mem.U8(kParts + 0x84 + 41, 1);
  r = Call("entity.anims", enemy);
  const Value* pa = Ok(r).Find("parts");
  CHECK(pa->size() == 2 && (*pa)[1].Find("anim")->as_int() == 9 && (*pa)[1].Find("done")->as_bool() &&
            (*pa)[1].Find("visible")->as_bool() && !(*pa)[0].Find("visible")->as_bool(),
        "a DLC enemy's parts: %s", json::Dump(r).c_str());
  g_mem.U32(kModule + 700, kParts + 0x84 * 4000), g_mem.Map(kParts, 0x84 * 4000);
  r = Call("entity.anims", enemy);
  CHECK(!Ok(r).Find("complete")->as_bool() && json::Dump(r).size() < 48 * 1024, "a full answer says so");
  constexpr uint32_t kSlots = 0x40900000;   // (many sprites and many parts: one size for both, under a line's 64 KiB)
  g_mem.Map(kSlots, 4 * 500);
  g_mem.U32(kEnemy + 0x108, kSlots), g_mem.U32(kEnemy + 0x10C, kSlots + 4 * 500);
  r = Call("entity.anims", enemy);
  CHECK(Ok(r).Find("sprites")->size() == 500 && Ok(r).Find("parts")->size() > 1 && !Ok(r).Find("complete")->as_bool() &&
            json::Dump(r).size() < 48 * 1024, "both lists share one size: %zu", json::Dump(r).size());
  g_mem.U32(kEnemy + 0x108, kSprites), g_mem.U32(kEnemy + 0x10C, kSprites);
  CHECK(Err(Call("entity.anims", Args({{"h", "p:3:1"}}))) == "kind", "a player has none here");
  g_mem.U32(kEnemy, 0);

  // API 24: the sound lists: free entries left out, the list's own capacity (no fixed one), paging
  const uint32_t lists = G(Global::sound_lists);
  constexpr uint32_t kBanks = 0x40800000, kMost = 1000;
  g_mem.Map(kBanks, kMost * 0x10C);
  r = Call("sound.banks", Args({{"kind", "wave"}}));
  CHECK(Ok(r).Find("banks")->size() == 0 && Ok(r).Find("next")->is_null(), "no lists yet: %s", json::Dump(r).c_str());
  g_mem.U32(lists + 0, 2), g_mem.U32(lists + 0x10, 64), g_mem.U32(lists + 0x14, kBanks);
  g_mem.Str(kBanks + 0x10C * 1, "a.xsb"), g_mem.U32(kBanks + 0x10C * 1 + 0x100, 7);
  g_mem.Str(kBanks + 0x10C * 3, "b.xsb"), g_mem.U32(kBanks + 0x10C * 3 + 0x100, 8);
  r = Call("sound.banks", Args({{"kind", "sound"}}));
  const Value* bk = Ok(r).Find("banks");
  CHECK(bk->size() == 2 && (*bk)[0].Find("name")->as_string() == "a.xsb" && (*bk)[1].Find("index")->as_int() == 3 &&
            Ok(r).Find("capacity")->as_int() == 64 && Ok(r).Find("loaded")->as_int() == 2,
        "the sound banks: %s", json::Dump(r).c_str());
  const std::string path(200, 'w');
  for (uint32_t i = 0; i < kMost; i++)
    g_mem.Str(kBanks + 0x10C * i, path.c_str()), g_mem.U32(kBanks + 0x10C * i + 0x100, 1);
  g_mem.U32(lists + 4, kMost), g_mem.U32(lists + 8, kMost), g_mem.U32(lists + 0xC, kBanks);
  size_t banks = 0, bank_pages = 0;
  for (int64_t at = 0; bank_pages < 50; bank_pages++) {
    r = Call("sound.banks", Args({{"kind", "wave"}, {"from", at}}));
    banks += Ok(r).Find("banks")->size();
    if (Ok(r).Find("next")->is_null()) break;
    at = Ok(r).Find("next")->as_int();
  }
  CHECK(banks == kMost && bank_pages > 1, "%zu wave banks over %zu pages", banks, bank_pages + 1);
  CHECK(Err(Call("sound.banks", Args({{"kind", "x"}}))) == "range", "an unknown list");
  g_mem.U32(G(Global::sound_loader) + 8, 200);   // (more than the game's 32: the rest wait outside its ring)
  r = Call("sound.requests");
  CHECK(Ok(r).Find("waiting")->as_int() == 200 && Ok(r).Find("capacity")->is_null(), "sound.requests: %s",
        json::Dump(r).c_str());

  // more than 64 enemies: every one comes, over pages that each stay under the list's size
  constexpr uint32_t kMany = 300, kBig = 0x41000000, kFoe = 0x42000000;
  g_mem.Map(kBig, 16 * (kMany + 8));
  for (uint32_t i = 0; i < kMany; i++) {
    const uint32_t h = 0x00010000 | (i + 8), obj = kFoe + 0x1000 * i;
    g_mem.U32(kBig + 16 * (i + 8), h);
    g_mem.U32(kBig + 16 * (i + 8) + 4, obj);
    g_mem.Map(obj, 0x300);
    g_mem.U32(obj + 4, h);
    g_mem.U32(obj + 8, 4);
    g_mem.U32(obj + 0xC0, kRecord);
    g_mem.F32(obj + 0x58, float(i));
  }
  g_mem.Str(kRecord + 0x50, "zombi");
  g_mem.U32(kMgr + 0xAC, kBig);
  g_mem.U32(kMgr + 0xB0, kBig + 16 * (kMany + 8));
  size_t got = 0, pages = 0;
  Value args = Args({{"from", 0}});
  for (;;) {
    r = Call("stage.enemies", args);
    CHECK(json::Dump(r).size() < 48 * 1024, "a page under the pipe's line");
    const Value& list = *Ok(r).Find("enemies");
    for (size_t i = 0; i < list.size(); i++, got++)
      CHECK(list[i].Find("x")->as_number() == double(got), "enemy %zu in table order, none twice", got);
    if (++pages > 50 || Ok(r).Find("next")->is_null()) break;
    args = Args({{"from", Ok(r).Find("next")->as_int()}});
  }
  CHECK(got == kMany && pages > 1 && pages < 10, "%zu enemies over %zu pages", got, pages);

  // API 28: the older lists too, with `from`; without it they answer as before
  auto pages_of = [&](const char* fn, const char* key, Value more, size_t* n_pages) {
    std::vector<std::string> seen;
    int64_t at = 0;
    for (*n_pages = 1; *n_pages < 100; ++*n_pages) {
      Value a = more;
      a.Set("from", at);
      const Value x = Call(fn, a);
      CHECK(json::Dump(x).size() < 48 * 1024, "%s: a page under the pipe's line", fn);
      const Value* list = Ok(x).Find(key);
      if (!list) break;
      for (const Value& v : list->items()) seen.push_back(v.Find("h") ? v.Find("h")->as_string() : json::Dump(*v.Find("id")));
      if (Ok(x).Find("next")->is_null()) break;
      at = Ok(x).Find("next")->as_int();
    }
    return seen;
  };
  auto distinct = [](std::vector<std::string> v) {
    std::sort(v.begin(), v.end());
    return size_t(std::unique(v.begin(), v.end()) - v.begin());
  };
  size_t np = 0;
  CHECK(Ok(Call("enemies")).size() == 64, "enemies without from: the first 64, an array");
  auto all = pages_of("enemies", "enemies", Value::Object(), &np);
  CHECK(all.size() == kMany && distinct(all) == kMany, "enemies: %zu of them", all.size());
  all = pages_of("enemies", "enemies", Args({{"max", 7}}), &np);
  CHECK(all.size() == kMany && distinct(all) == kMany && np == kMany / 7 + 1, "enemies by 7: %zu over %zu", all.size(), np);
  CHECK(Err(Call("enemies", Args({{"from", -1}}))) == "range" && Err(Call("enemies", Args({{"from", 0}, {"max", 0}}))) == "range",
        "enemies: a bad from, a page of none");
  for (uint32_t i = 0; i < kMany; i++) g_mem.U32(kFoe + 0x1000 * i, 0x821E57A0);   // (field items now)
  CHECK(Ok(Call("items.field_items")).size() == 200, "items.field_items without from: the first 200, an array");
  all = pages_of("items.field_items", "items", Value::Object(), &np);
  CHECK(all.size() == kMany && distinct(all) == kMany, "items.field_items: %zu of them", all.size());
  for (uint32_t i = 0; i < kMany; i++) g_mem.U32(kFoe + 0x1000 * i, 0x821E7700);   // (chests)
  CHECK(Ok(Call("items.chests")).size() == 200, "items.chests without from: the first 200, an array");
  all = pages_of("items.chests", "chests", Value::Object(), &np);
  CHECK(all.size() == kMany && distinct(all) == kMany, "items.chests: %zu of them", all.size());
  for (uint32_t i = 0; i < kMany; i++) g_mem.U32(kFoe + 0x1000 * i, 0);
  // (a list longer than any the stock game makes: 5,000 records, 700 of them the player's)
  constexpr uint32_t kRecs = 5000, kOwn = 700, kPtrs = 0x43000000, kRecAt = 0x43100000;
  g_mem.Map(kPtrs, 4 * kRecs), g_mem.Map(kRecAt, 0x20 * kRecs);
  for (uint32_t i = 0; i < kRecs; i++) {
    g_mem.U32(kPtrs + 4 * i, kRecAt + 0x20 * i);
    g_mem.U32(kRecAt + 0x20 * i + 4, i);
    g_mem.U32(kRecAt + 0x20 * i + 12, kShape);
    g_mem.U32(kRecAt + 0x20 * i + 20, i < kRecs - kOwn ? kEnemyHandle : kPlayerHandle);
  }
  g_mem.U32(kMgr + 0xAC, kTable), g_mem.U32(kMgr + 0xB0, kTable + 16 * 8);   // (the player's table again)
  g_mem.U32(kList + 0x24, kPtrs), g_mem.U32(kList + 0x28, kPtrs + 4 * kRecs);
  all = pages_of("shapes", "shapes", Args({{"h", "p:3:1"}}), &np);
  CHECK(all.size() == kOwn && np > 1, "shapes: %zu over %zu pages", all.size(), np);
  g_mem.U32(kList + 0x24, kVec), g_mem.U32(kList + 0x28, kVec + 8);
  g_mem.U32(kMgr + 0xAC, kTable);
  g_mem.U32(kMgr + 0xB0, kTable + 16 * 8);
  g_mem.Str(kRecord + 0x50, "Zombie");
  g_mem.U8(kEnemy + 0xEC, 0);

  // gimmicks by class
  constexpr uint32_t kG = 0x40300000;
  auto put = [&](uint32_t slot, uint32_t vt) {
    const uint32_t obj = kG + 0x1000 * slot, h = 0x00010000 | slot;
    g_mem.U32(kTable + 16 * slot, h);
    g_mem.U32(kTable + 16 * slot + 4, obj);
    g_mem.Map(obj, 0x300);
    g_mem.U32(obj, vt);
    g_mem.U32(obj + 4, h);
    return obj;
  };
  const uint32_t wall = put(1, 0x821E58A0), mirror = put(2, 0x821E7908), maiden = put(4, 0x821E6698);
  put(6, 0x821E1234);   // (a class it does not name)
  g_mem.U32(wall + 228, 2), g_mem.U32(wall + 232, 320), g_mem.U32(wall + 236, 480);
  g_mem.U32(wall + 252, 16), g_mem.U32(wall + 256, 64), g_mem.U32(wall + 412, 3);
  g_mem.U32(mirror + 244, 100), g_mem.U32(mirror + 248, 200), g_mem.U32(mirror + 292, 900), g_mem.U32(mirror + 296, 208);
  g_mem.U32(mirror + 420, 0xFFFFFFFFu);
  g_mem.F32(maiden + 232, 500), g_mem.F32(maiden + 236, 400), g_mem.U32(maiden + 276, kPlayerHandle);
  g_mem.F32(maiden + 248, 492), g_mem.F32(maiden + 252, 368), g_mem.F32(maiden + 256, 508), g_mem.F32(maiden + 260, 400);
  r = Call("stage.gimmicks");
  const Value& gs = *Ok(r).Find("gimmicks");
  CHECK(gs.size() == 3 && gs[0].Find("kind")->as_string() == "break_wall" && gs[0].Find("hits")->as_int() == 3 &&
            gs[0].Find("h_px")->as_int() == 64 && !gs[0].Find("broken")->as_bool() &&
            gs[1].Find("kind")->as_string() == "warp_mirror" && (*gs[1].Find("b"))[0].as_int() == 900 &&
            gs[1].Find("player_end")->as_int() == -1 && gs[2].Find("kind")->as_string() == "iron_maiden" &&
            gs[2].Find("trap")->as_bool() && (*gs[2].Find("box"))[1].as_number() == 368 &&
            gs[2].Find("holds")->as_string() == "p:3:1",
        "stage.gimmicks: %s", json::Dump(r).c_str());
  for (uint32_t slot : {1u, 2u, 4u, 6u}) g_mem.U32(kTable + 16 * slot, 0);

  // collision objects: each once, a circle centre first, an object with no readable shape kept
  constexpr uint32_t kSolVec = 0x40400000, kSol = 0x40401000, kSolShape = 0x40402000;
  for (uint32_t i = 0; i < 4; i++) g_mem.U32(kSolVec + 4 * i, kSol + 0x20 * (i == 3 ? 0 : i));
  g_mem.U32(kList + 0x14, kSolVec);
  g_mem.U32(kList + 0x18, kSolVec + 16);
  g_mem.U32(kSol, 7), g_mem.U32(kSol + 4, 3), g_mem.U32(kSol + 8, kSolShape);
  g_mem.U32(kSolShape + 4, 1);
  for (uint32_t i = 0; i < 4; i++) g_mem.F32(kSolShape + 8 + 4 * i, 10.0f * float(i + 1));
  g_mem.U32(kSol + 0x20 + 4, 1), g_mem.U32(kSol + 0x20 + 8, kSolShape + 0x40);
  g_mem.U32(kSolShape + 0x44, 2);
  for (uint32_t i = 0; i < 3; i++) g_mem.F32(kSolShape + 0x48 + 4 * i, 5.0f * float(i + 1));
  g_mem.U32(kSol + 0x40 + 4, 0x80000001u), g_mem.U32(kSol + 0x40 + 8, 0);
  r = Call("stage.solids");
  const Value& so = *Ok(r).Find("solids");
  CHECK(so.size() == 3 && so[0].Find("id")->as_int() == 7 && so[0].Find("p")->size() == 4 &&
            so[1].Find("kind")->as_int() == 2 && so[1].Find("p")->size() == 3 && (*so[1].Find("p"))[2].as_number() == 15 &&
            so[2].Find("kind")->is_null() && so[2].Find("flags")->as_number() == double(0x80000001u) &&
            so[0].Find("key")->as_number() != so[1].Find("key")->as_number(),
        "stage.solids: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("stage.solids", Args({{"from", 2}}))).Find("solids")->size() == 1, "stage.solids from 2");
  g_mem.U32(kList + 0x14, 0);
  g_mem.U32(kList + 0x18, 0);
}

// API 31 (T-sense-openhod-api): player.get's controller and body words and its equipment, sound.cues, stage.objects
static void TestSense31() {
  Setup();
  // player.get: the new keys, null where unreadable
  g_mem.U32(kCtrl + 0x244, 7), g_mem.U32(kCtrl + 0x248, 41), g_mem.F32(kCtrl + 0x2C4, 580.0f);
  g_mem.U32(kCtrl + 0x160, 1), g_mem.U32(kCtrl + 0x164, 2), g_mem.U32(kCtrl + 0x16C, 9), g_mem.U32(kCtrl + 0x178, 30);
  g_mem.F32(kStats + 0x150, -120.5f), g_mem.F32(kStats + 0x154, 64.0f), g_mem.F32(kStats + 0x158, 3.0f);
  g_mem.F32(kStats + 0x15C, 290.0f);
  g_mem.U32(kCtrl + 0x260, 6), g_mem.U32(kCtrl + 0x25C, 4), g_mem.U32(kCtrl + 0x264, 2), g_mem.U8(kCtrl + 0x254, 1);
  g_mem.U32(kPlayer + 0x1DC, 0x40000029u), g_mem.U32(kPlayer + 0xA64, 0xFFFFFFFFu);
  g_mem.U32(kPlayer + 0x9C8, 0);
  Value r = Call("player.get", Args({{"h", "p:3:1"}}));
  const Value& p = Ok(r);
  CHECK(p.Find("next_state")->as_int() == 7 && p.Find("motion")->as_int() == 41 && p.Find("gravity")->as_number() == 580 &&
            p.Find("ma_on")->as_int() == 1 && p.Find("ma_state")->as_int() == 2 && p.Find("ma_art")->as_int() == 9 &&
            p.Find("ma_cost")->as_int() == 30 && p.Find("vx")->as_number() == -120.5 && p.Find("vy")->as_number() == 64 &&
            p.Find("body_ax")->as_number() == 3 && p.Find("body_g")->as_number() == 290 && p.Find("equipment")->is_null() &&
            p.Find("attack_kind")->as_int() == 6 && p.Find("attack_request")->as_int() == 4 &&
            p.Find("attack_phase")->as_int() == 2 && p.Find("can_act")->as_number() == double(0x01000000u) &&
            p.Find("attack_attrs")->as_number() == double(0x40000029u) && p.Find("guard_slot")->as_int() == -1,
        "player.get API 31 keys: %s", json::Dump(r).c_str());
  constexpr uint32_t kLoadout = 0x40510000;
  g_mem.Map(kLoadout, 0x80);
  for (uint32_t s = 0; s < 15; s++) g_mem.U32(kLoadout + 4 * s, 0x100 + s);
  g_mem.U32(kPlayer + 0x9C8, kLoadout);
  r = Call("player.get", Args({{"h", "p:3:1"}, {"fields", Value::Array().Push("equipment").Push("gravity")}}));
  const Value* eq = Ok(r).Find("equipment");
  CHECK(eq && eq->size() == 15 && (*eq)[0].as_int() == 0x100 && (*eq)[14].as_int() == 0x10E && Ok(r).size() == 2,
        "player.get equipment: %s", json::Dump(r).c_str());
  CHECK((*Ok(Call("stage.players"))[0].Find("equipment"))[3].as_int() == 0x103, "stage.players has the equipment too");
  g_mem.U32(kPlayer + 0x9C8, 0);
  g_mem.U32(kCtrl + 0x58, 0);   // (no body block: its words read null, the controller's still come)
  r = Call("player.get", Args({{"h", "p:3:1"}}));
  CHECK(Ok(r).Find("vx")->is_null() && Ok(r).Find("body_g")->is_null() && Ok(r).Find("motion")->as_int() == 41,
        "no body block: %s", json::Dump(r).c_str());
  g_mem.U32(kCtrl + 0x58, kStats);

  // sound.cues: no table yet, then the slots used at least once, the counter, the voice flag, paging
  r = Call("sound.cues");
  CHECK(Ok(r).Find("slots")->size() == 0 && Ok(r).Find("count")->as_int() == 0 && Ok(r).Find("next")->is_null() &&
            !Ok(r).Find("voice_jp")->as_bool(),
        "sound.cues before the table: %s", json::Dump(r).c_str());
  const uint32_t cues = G(Global::cue_table);
  constexpr uint32_t kCues = 0x40A00000, kSlot = 0x364, kN = 8;
  g_mem.Map(kCues, kN * kSlot);
  g_mem.U16(cues, 12), g_mem.U32(cues + 8, kCues), g_mem.U32(cues + 0x14, kN);
  g_mem.U32(G(Global::voice_language), 1);
  g_mem.U32(kCues + kSlot * 1, 0xFFFFFFFFu), g_mem.U16(kCues + kSlot * 1 + 4, 12), g_mem.Str(kCues + kSlot * 1 + 6, "VXJ_PROS_ATK");
  g_mem.U16(kCues + kSlot * 4 + 4, 3), g_mem.Str(kCues + kSlot * 4 + 6, "SE_WHIP");   // (ended: freed, its name kept)
  g_mem.U8(kCues + kSlot * 4 + 6 + 2, 0x01);   // (a stray byte reads '?')
  r = Call("sound.cues");
  const Value& sl = *Ok(r).Find("slots");
  CHECK(Ok(r).Find("counter")->as_int() == 12 && Ok(r).Find("count")->as_int() == 8 && Ok(r).Find("voice_jp")->as_bool() &&
            sl.size() == 2 && sl[0].Find("index")->as_int() == 1 && sl[0].Find("state")->as_int() == -1 &&
            sl[0].Find("start")->as_int() == 12 && sl[0].Find("name")->as_string() == "VXJ_PROS_ATK" &&
            sl[1].Find("index")->as_int() == 4 && sl[1].Find("state")->as_int() == 0 &&
            sl[1].Find("name")->as_string() == "SE?WHIP" && Ok(r).Find("next")->is_null(),
        "sound.cues: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("sound.cues", Args({{"from", 2}}))).Find("slots")->size() == 1, "sound.cues from 2");
  constexpr uint32_t kMany = 400;
  g_mem.Map(kCues, kMany * kSlot);
  const std::string longname(120, 'c');
  for (uint32_t i = 0; i < kMany; i++) g_mem.Str(kCues + kSlot * i + 6, longname.c_str());
  g_mem.U32(cues + 0x14, kMany);
  size_t got = 0, pages = 0;
  for (int64_t at = 0; pages < 50; pages++) {
    r = Call("sound.cues", Args({{"from", at}}));
    got += Ok(r).Find("slots")->size();
    if (Ok(r).Find("next")->is_null()) break;
    at = Ok(r).Find("next")->as_int();
  }
  CHECK(got == kMany && pages > 0, "%zu cue slots over %zu pages", got, pages + 1);
  g_mem.U32(cues + 0x14, 0x10000);   // (above what a handle can name: a table not set up, never walked)
  r = Call("sound.cues");
  CHECK(Ok(r).Find("count")->is_null() && Ok(r).Find("slots")->size() == 0, "sound.cues, count 65536: %s",
        json::Dump(r).c_str());
  g_mem.U32(cues + 8, 0), g_mem.U32(cues + 0x14, 0), g_mem.U32(G(Global::voice_language), 0);

  // stage.objects: neither players nor enemies; a shot's owner, position and module; the type word filter
  constexpr uint32_t kO = 0x40B00000, kMod = 0x40B80000;
  auto put = [&](uint32_t slot, uint32_t vt, uint32_t kind, uint32_t type) {
    const uint32_t obj = kO + 0x1000 * slot, h = 0x00010000 | slot;
    g_mem.U32(kTable + 16 * slot, h);
    g_mem.U32(kTable + 16 * slot + 4, obj);
    g_mem.Map(obj, 0x300);
    g_mem.U32(obj, vt), g_mem.U32(obj + 4, h), g_mem.U32(obj + 8, kind), g_mem.U32(obj + 0x10, type);
    return obj;
  };
  const uint32_t shot = put(1, 0x821EA188, 0x18, 0x30000), strike = put(2, 0x821EA0F0, 0x8, 0x30000);
  put(4, 0x821E58A0, 0, 0x40000);   // (a gimmick)
  put(6, 0x821E1234, 0x4, 0x20000);   // (an enemy: left out)
  g_mem.F32(shot + 0x2C, 512.0f), g_mem.F32(shot + 0x30, 700.0f), g_mem.U32(shot + 0xA4, kEnemyHandle);
  g_mem.U32(shot + 0x180, kMod), g_mem.Map(kMod, 0x10), g_mem.U32(kMod, 0x83A91234);
  g_mem.U32(strike + 0xA4, kPlayerHandle);
  r = Call("stage.objects");
  const Value& ob = *Ok(r).Find("objects");
  CHECK(ob.size() == 3 && ob[0].Find("h")->as_string() == "a:1:1" && ob[0].Find("type_word")->as_int() == 0x30000 &&
            ob[0].Find("owner")->as_string() == "e:5:1" && ob[0].Find("x")->as_number() == 512 &&
            ob[0].Find("y")->as_number() == 700 && ob[0].Find("module")->as_number() == double(kMod) &&
            ob[0].Find("module_vtable")->as_number() == double(0x83A91234u) && ob[0].Find("kind")->as_int() == 0x18 &&
            ob[1].Find("owner")->as_string() == "p:3:1" && ob[1].Find("module")->is_null() &&
            ob[2].Find("owner")->is_null() && ob[2].Find("x")->is_null() &&
            ob[2].Find("vtable")->as_number() == double(0x821E58A0u) && Ok(r).Find("next")->is_null(),
        "stage.objects: %s", json::Dump(r).c_str());
  r = Call("stage.objects", Args({{"type_word", 0x30000}}));
  CHECK(Ok(r).Find("objects")->size() == 2, "stage.objects of type 0x30000: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("stage.objects", Args({{"from", 2}}))).Find("objects")->size() == 2, "stage.objects from 2");
  CHECK(Err(Call("stage.objects", Args({{"type_word", -1}}))) == "range", "a bad type word");
  for (uint32_t slot : {1u, 2u, 4u, 6u}) g_mem.U32(kTable + 16 * slot, 0);
}

// API 33 (T-sense-api-harpy-lastbomb-shots): the Harpy's, LastBomb's and Menace's words, a collider's speed, the named
// shots, the player's motion animation and queued sounds
static void TestSense33() {
  Setup();
  auto words = [&](const char* record) {
    g_mem.Str(kRecord + 0x50, record);
    const Value r = Call("stage.enemies");
    const Value* w = (*Ok(r).Find("enemies"))[0].Find("words");
    return w ? *w : Value();
  };
  g_mem.U32(kEnemy + 0xF3A4, 4), g_mem.U32(kEnemy + 0xF3A8, 3);
  g_mem.F32(kEnemy + 0xF3C8, 0.25f), g_mem.F32(kEnemy + 0xF3D4, 0.5f), g_mem.F32(kEnemy + 0xF3E0, 1.5f);
  g_mem.U8(kEnemy + 0xF3D8, 1);
  Value w = words("harpy.fs");
  CHECK(w.Find("state")->as_int() == 4 && w.Find("sub_state")->as_int() == 3 && w.Find("timer")->as_number() == 0.25 &&
            w.Find("windup_speed")->as_number() == 0.5 && w.Find("carries")->as_bool() && !w.Find("mode"),
        "the Harpy's words: %s", json::Dump(w).c_str());
  g_mem.U8(kEnemy + 0xF3D8, 0);
  CHECK(!words("HARPY").Find("carries")->as_bool(), "a Harpy that has thrown");
  // LastBomb has no record in the game: known by its class, kind_name null, its own name in "name"
  const uint32_t rec = kRecord, vt = 0x821E31D8;
  g_mem.U32(kEnemy + 0xC0, 0);
  Value en = Call("stage.enemies");
  CHECK(!(*Ok(en).Find("enemies"))[0].Find("words") && !(*Ok(en).Find("enemies"))[0].Find("name"),
        "an enemy without a record and of another class: no name, no words");
  g_mem.U32(kEnemy, vt);
  en = Call("stage.enemies");
  const Value& bomb = (*Ok(en).Find("enemies"))[0];
  CHECK(bomb.Find("kind_name")->is_null() && bomb.Find("name") && bomb.Find("name")->as_string() == "LastBomb" &&
            bomb.Find("words"), "a LastBomb without a record: %s", json::Dump(bomb).c_str());
  w = bomb.Find("words") ? *bomb.Find("words") : Value::Object();
  g_mem.U32(kEnemy, 0), g_mem.U32(kEnemy + 0xC0, rec);
  CHECK(w.Find("state")->as_int() == 4 && w.Find("timer")->as_number() == 1.5 && !w.Find("mode") && !w.Find("part_vx"),
        "LastBomb's words: %s", json::Dump(w).c_str());
  g_mem.U32(kEnemy + 0xF3A4, 18), g_mem.U32(kEnemy + 0xF3A8, 2);
  g_mem.F32(kEnemy + 0xF3FC, -40.0f), g_mem.F32(kEnemy + 0xF400, 12.5f);
  w = words("Last");
  CHECK(w.Find("state")->as_int() == 18 && w.Find("sub_state")->as_int() == 2 && w.Find("part_vx")->as_number() == -40 &&
            w.Find("part_vy")->as_number() == 12.5 && w.Find("intro_step") && w.Find("mode"),
        "Menace's words: %s", json::Dump(w).c_str());
  CHECK(words("harpyx").is_null(), "another enemy has no words");
  g_mem.Str(kRecord + 0x50, "Zombie");   // (as Build made it: later tests read it)
  g_mem.U32(kEnemy + 0xF3A4, 0), g_mem.U32(kEnemy + 0xF3A8, 0);

  constexpr uint32_t kO = 0x40B00000;
  struct Shot {
    uint32_t vt, timer_at;
    const char* name;
  };
  constexpr Shot kShots[] = {{0x821EA8B8, 0, "brauner_curse"},      {0x821EA970, 0x1A0, "brauner_poison"},
                             {0x821EAA08, 0, "brauner_poison_drop"}, {0x821EAAA0, 0, "brauner_third"},
                             {0x821EA800, 0x184, "brauner_creature"}, {0x821EC378, 0x17C, "harpy_shot"}};
  for (const Shot& t : kShots) {
    g_mem.Map(kO, 0x300);
    g_mem.U32(kTable + 16, 0x00010001), g_mem.U32(kTable + 16 + 4, kO);
    g_mem.U32(kO, t.vt), g_mem.U32(kO + 4, 0x00010001), g_mem.U32(kO + 8, 0x8), g_mem.U32(kO + 0x10, 0x30000);
    g_mem.F32(kO + 0x2C, 100.0f), g_mem.F32(kO + 0x30, 200.0f), g_mem.F32(kO + 0x44, 60.0f), g_mem.F32(kO + 0x48, -9.5f);
    for (const uint32_t at : {0x17Cu, 0x184u, 0x1A0u}) g_mem.F32(kO + at, at == t.timer_at ? 0.75f : 7.0f);
    g_mem.U32(kO + 0x164, 3), g_mem.U32(kO + 0xA4, kEnemyHandle);
    const Value r = Call("stage.objects");
    const Value& ob = *Ok(r).Find("objects");
    CHECK(ob.size() == 1 && ob[0].Find("name")->as_string() == t.name && ob[0].Find("vx")->as_number() == 60 &&
              ob[0].Find("vy")->as_number() == -9.5 && ob[0].Find("x")->as_number() == 100 &&
              ob[0].Find("words")->Find("state")->as_int() == 3 &&
              (t.timer_at ? ob[0].Find("words")->Find("timer")->as_number() == 0.75
                          : ob[0].Find("words")->Find("timer")->is_null()),
          "%s: %s", t.name, json::Dump(r).c_str());
  }
  g_mem.U32(kO, 0x821F2AD8);   // (a shot with no name: its speed only)
  Value r = Call("stage.objects");
  const Value& plain = (*Ok(r).Find("objects"))[0];
  CHECK(plain.Find("name")->is_null() && plain.Find("words")->is_null() && plain.Find("vx")->as_number() == 60,
        "an unnamed shot: %s", json::Dump(r).c_str());
  g_mem.U32(kO, 0x821EA8B8), g_mem.U32(kO + 0x10, 0x40000);   // (no collider: nothing of a shot is read)
  r = Call("stage.objects");
  const Value& other = (*Ok(r).Find("objects"))[0];
  CHECK(other.Find("name")->is_null() && other.Find("words")->is_null() && other.Find("vx")->is_null(),
        "no collider: %s", json::Dump(r).c_str());
  g_mem.U32(kTable + 16, 0);

  // player.get: motion 46's animation in his own table, the sounds queued
  constexpr uint32_t kQueue = 0x40B90000;
  g_mem.Map(kQueue, 0x200);
  g_mem.U32(kQueue, 317), g_mem.U32(kQueue + 4, 8);
  g_mem.U32(kCtrl + 0x248, 46), g_mem.U32(kPlayer + 0x74 + 8 * 46, 54);
  g_mem.U32(kCtrl + 0x32C, kQueue), g_mem.U32(kCtrl + 0x330, kQueue + 8);
  auto get = [&] { return Ok(Call("player.get", Args({{"h", "p:3:1"}}))); };
  Value p = get();
  CHECK(p.Find("motion_anim")->as_int() == 54 && p.Find("sound_queue")->size() == 2 &&
            (*p.Find("sound_queue"))[0].as_int() == 317 && (*p.Find("sound_queue"))[1].as_int() == 8,
        "player.get API 33 keys: %s", json::Dump(p).c_str());
  g_mem.U32(kCtrl + 0x330, kQueue);
  g_mem.U32(kCtrl + 0x248, 268);
  p = get();
  CHECK(p.Find("motion_anim")->is_null() && p.Find("sound_queue")->is_array() && p.Find("sound_queue")->size() == 0,
        "a motion past the table, an empty queue: %s", json::Dump(p).c_str());
  g_mem.U32(kCtrl + 0x248, 0xFFFFFFFFu);
  for (const uint32_t end : {kQueue - 4, kQueue + 6, kQueue + 4 * 33}) {   // (torn, not whole words, too many)
    g_mem.U32(kCtrl + 0x330, end);
    p = get();
    CHECK(p.Find("sound_queue")->is_null() && p.Find("motion_anim")->is_null(), "no queue to %08X: %s", end,
          json::Dump(p).c_str());
  }
  g_mem.U32(kCtrl + 0x32C, 0), g_mem.U32(kCtrl + 0x330, 0), g_mem.U32(kCtrl + 0x248, 0);
  CHECK(get().Find("sound_queue")->size() == 0, "a queue never used is empty");
}

int main() {
  Build(g_mem);
  TestJson();
  TestHandles();
  TestArming();
  TestDispatch();
  TestPlay();
  TestLoot();
  TestSense();
  TestSense31();
  TestSense33();
  TestUnavailable();
  TestOrder();
  TestEvents();
  TestSnapshots();
  TestLocks();
  TestOverlap();
  std::printf("test_api_core: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
