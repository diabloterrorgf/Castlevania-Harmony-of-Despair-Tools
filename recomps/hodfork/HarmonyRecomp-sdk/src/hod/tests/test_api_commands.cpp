// OpenHoD game API commands, offline test (no game; row T-recomp-fork-api-commands): each command's path on a fake
// guest image with a fake guest call (the game functions it calls, their arguments and order, run on the drain's
// thread), grants (control / test), the online gate (owner, host, test refused in a group), the order at the drain
// (commands in arrival order before the reads of the same drain), the writable fields' limits, and input.inject /
// suppress through the pad filter's Apply with their frame counts (and the API kept armed while they hold).
// Build and run: src\hod\tests\run_tests.cmd.
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include <rex/platform/thread.h>

#include "../chars/looks.h"
#include "../chars/looks_api.h"
#include "../chars/looks_picker.h"
#include "../chars/palette_game.h"
#include "../api/api.h"
#include "../api/api_ext.h"
#include "../api/api_input.h"
#include "../bus.h"
#include "../capacity.h"
#include "../chars/current.h"
#include "../chars/rowblocks.h"
#include "../hooks_gen.h"
#include "../items/items.h"
#include "../items/items_inv.h"
#include "../items/items_mastery.h"
#include "../levelevents/levelevents.h"
#include "../picture.h"
#include "../ports/offscreen_switch.h"
#include "../spawn/spawn.h"
#include "../uiwin.h"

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

// ---- a sparse big-endian guest image that can be written
class FakeMem final : public Mem {
 public:
  bool Read(uint32_t addr, void* out, uint32_t n) const override {
    if (!n || n > 0x1000) return false;  // (as the game's reads, model_game.cpp)
    std::lock_guard<std::mutex> lock(mu_);
    for (uint32_t k = 0; k < n; k++) {
      auto it = pages_.find((addr + k) >> 12);
      if (it == pages_.end()) return false;
      static_cast<uint8_t*>(out)[k] = it->second[(addr + k) & 0xFFF];
    }
    return true;
  }
  bool Write(uint32_t addr, const void* in, uint32_t n) const override {
    std::lock_guard<std::mutex> lock(mu_);
    for (uint32_t k = 0; k < n; k++)
      if (pages_.find((addr + k) >> 12) == pages_.end()) return false;
    for (uint32_t k = 0; k < n; k++) pages_[(addr + k) >> 12][(addr + k) & 0xFFF] = static_cast<const uint8_t*>(in)[k];
    writes_++;
    return true;
  }
  void Map(uint32_t addr, uint32_t n) {
    std::lock_guard<std::mutex> lock(mu_);
    for (uint64_t p = addr >> 12; p <= (uint64_t(addr) + n - 1) >> 12; p++)
      if (!pages_.count(uint32_t(p))) pages_[uint32_t(p)].resize(0x1000);
  }
  void U8(uint32_t a, uint8_t v) { Raw(a, &v, 1); }
  void U32(uint32_t a, uint32_t v) {
    uint8_t b[4] = {uint8_t(v >> 24), uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)};
    Raw(a, b, 4);
  }
  void F32(uint32_t a, float f) {
    uint32_t v;
    std::memcpy(&v, &f, 4);
    U32(a, v);
  }
  uint8_t Get8(uint32_t a) const {
    uint8_t v = 0;
    Read(a, &v, 1);
    return v;
  }
  uint32_t Get32(uint32_t a) const {
    uint8_t b[4] = {};
    Read(a, b, 4);
    return uint32_t(b[0]) << 24 | uint32_t(b[1]) << 16 | uint32_t(b[2]) << 8 | b[3];
  }
  float GetF(uint32_t a) const {
    const uint32_t v = Get32(a);
    float f;
    std::memcpy(&f, &v, 4);
    return f;
  }
  int writes() const { return writes_; }
  void Clear() {
    std::lock_guard<std::mutex> lock(mu_);
    pages_.clear();
    writes_ = 0;
  }

 private:
  void Raw(uint32_t a, const void* p, uint32_t n) {
    Map(a, n);
    std::lock_guard<std::mutex> lock(mu_);
    for (uint32_t k = 0; k < n; k++) pages_[(a + k) >> 12][(a + k) & 0xFFF] = static_cast<const uint8_t*>(p)[k];
  }
  mutable std::mutex mu_;
  mutable std::map<uint32_t, std::vector<uint8_t>> pages_;
  mutable int writes_ = 0;
};

constexpr uint32_t kMgr = 0x40000000, kTable = 0x40001000, kPlayer = 0x40010000, kCtrl = 0x40020000,
                   kStats = 0x40030000, kCharTab = 0x40040000, kHandles = 0x40041000, kEnemy = 0x40050000,
                   kStageMgr = 0x40070000, kEquip = 0x40080000, kInvMap = 0x40081000, kPlayer2 = 0x40090000,
                   kCtrl2 = 0x400A0000, kStats2 = 0x400B0000, kCtrlVt = 0x400C0000, kEnemyVt = 0x400D0000;
constexpr uint32_t kPlayerHandle = 0x00010003, kEnemyHandle = 0x00010005, kRemoteHandle = 0x00010006;
constexpr uint32_t kFnCharId = 0x82FF0000, kFnKill = 0x82FF1000;
constexpr uint32_t kFnRecover = 0x8244E268, kFnMpGain = 0x8244E3C8, kFnSlotDefault = 0x822248A8,
                   kFnEquipCheck = 0x8245A000, kFnEquipSet = 0x8245A400, kFnItemMax = 0x823C9800,
                   kFnGive = 0x82459050, kFnRefresh = 0x8245ABE8, kFnOnline = 0x8243F6D0, kFnSendEquip = 0x8245F528;
constexpr uint32_t kRefusedItem = 0x999;
// (T-recomp-fork-api-item-ext) the item row lookup: a loaded table holds extension offsets 0-2 of each type here
constexpr uint32_t kFnItemRow = 0x823C8C40;
constexpr uint32_t kExtGlyph = 0x10000 + (9u << 20);   // type 9, the first index past its stock range
constexpr uint32_t kExtNoRow = kExtGlyph + 5;            // (no table covers it)
constexpr uint32_t kFnCast = 0x8244CA98, kFnSkillLevel = 0x823CA6D8, kFnLevelOne = 0x82FF2000;
// (a made-up type table at the game's 0x821D4878: type t's ids start at kTypes[t])
constexpr uint32_t kTypeTableAt = 0x821D4878;
constexpr uint32_t kTypes[17] = {0, 1, 41, 51, 551, 1551, 1651, 1751, 1851, 1951, 2051, 2151, 2251, 2351, 2451, 2551, 8331};

static uint32_t G(Global g) { return Info(g).addr; }
static uint32_t SaveAt(uint32_t off) { return G(Global::save) + off; }

static FakeMem g_mem;
static Model g_model(&g_mem);

static void Build(FakeMem& m) {
  for (int g = 0; g < kGlobalCount; g++) m.Map(kGlobals[g].addr, kGlobals[g].span);
  m.Map(G(Global::save), 0x3B00);
  m.U32(G(Global::entity_manager), kMgr);
  m.U32(kMgr + 0xAC, kTable);
  m.U32(kMgr + 0xB0, kTable + 16 * 8);
  m.Map(kTable, 16 * 8);
  m.U32(kTable + 16 * 3, kPlayerHandle);
  m.U32(kTable + 16 * 3 + 4, kPlayer);
  m.U32(kTable + 16 * 5, kEnemyHandle);
  m.U32(kTable + 16 * 5 + 4, kEnemy);
  m.U32(kTable + 16 * 6, kRemoteHandle);
  m.U32(kTable + 16 * 6 + 4, kPlayer2);
  // (this machine's player, character 3; its equipment and inventory map)
  m.Map(kPlayer, 0xC00);
  m.U32(kPlayer + 4, kPlayerHandle);
  m.U32(kPlayer + 8, 0x2);
  m.U32(kPlayer + 0x924, kCtrl);
  m.U32(kPlayer + 0x930, 1);
  m.U32(kPlayer + 0x9C8, kEquip);
  m.U32(kPlayer + 0x9CC, kInvMap);
  m.U32(kCtrl, kCtrlVt);
  m.U32(kCtrlVt + 144 * 4, kFnCharId);
  m.U32(kCtrlVt + 168, kFnLevelOne);
  m.Map(kTypeTableAt, 17 * 4);
  for (int t = 0; t < 17; t++) m.U32(kTypeTableAt + 4 * t, kTypes[t]);
  m.U32(kCtrl + 0x58, kStats);
  m.F32(kStats + 4, 100.0f);
  m.F32(kStats + 8, 10.0f);
  m.F32(kStats + 0x10, 300.0f);
  m.Map(kEquip, 0x100);
  m.Map(kInvMap, 0x10);
  // (another machine's player: not local)
  m.Map(kPlayer2, 0xC00);
  m.U32(kPlayer2 + 4, kRemoteHandle);
  m.U32(kPlayer2 + 8, 0x2);
  m.U32(kPlayer2 + 0x924, kCtrl2);
  m.U32(kPlayer2 + 0x930, 2);   // (a remote copy, as the game marks it)
  m.U32(kCtrl2, kCtrlVt);
  m.U32(kCtrl2 + 0x58, kStats2);
  m.F32(kStats2 + 4, 80.0f);
  m.U32(G(Global::char_table), kCharTab);
  m.U32(kCharTab + 0x14, kHandles);
  m.Map(kHandles, 24);
  m.U32(kHandles + 0, kPlayerHandle);
  m.U32(kHandles + 4, kRemoteHandle);
  // (an enemy with a kill entry)
  m.Map(kEnemy, 0x300);
  m.U32(kEnemy, kEnemyVt);
  m.U32(kEnemyVt + 0x5C, kFnKill);
  m.U32(kEnemy + 4, kEnemyHandle);
  m.U32(kEnemy + 8, 0x4);
  m.F32(kEnemy + 0x98, 50.0f);
  m.F32(kEnemy + 0x9C, 60.0f);
  m.U8(kEnemy + 0x17, 0);
  m.U8(kEnemy + 0x1D2, 0);
  m.U32(G(Global::stage_manager), kStageMgr);
  m.Map(kStageMgr, 0x110);
  m.U32(kStageMgr + 4, 3);
  m.F32(kStageMgr + 0x50, 12.5f);
  m.F32(kStageMgr + 0x60, 0.0f);
  m.F32(kStageMgr + 0x64, 600.0f);
  m.U8(G(Global::game_data) + 0x1013, 4);   // (presence 4: in a stage)
  m.U8(SaveAt(0x3E8 + 0x80D), 0x30);         // (item 0x80D: 3 copies)
  m.U8(SaveAt(0x3E8 + 0x100), 0x80);         // (item 0x100: 8 copies)
}

// ---- the fake guest call: what each game function does to the fake image, every call recorded
struct GuestCallRec {
  uint32_t fn;
  std::vector<uint64_t> args;
  double f1;
  std::thread::id thread;
};
static std::mutex g_calls_mu;
static std::vector<GuestCallRec> g_calls;
static uint64_t g_online_answer = 0;
static uint64_t g_level_one = 0;
static std::vector<StackWord> g_stack_words;   // (the last call_stack's words)

static bool g_end_thread = false;   // the next game call ends its thread, as a title that exits does
static bool FakeCall(uint32_t fn, const uint64_t* args, int n, const double* f1_in, uint64_t* r3, double* f1_out) {
  if (g_end_thread) {
    g_end_thread = false;
    throw rex::ThreadStop{3};
  }
  {
    std::lock_guard<std::mutex> lock(g_calls_mu);
    g_calls.push_back({fn, std::vector<uint64_t>(args, args + n), f1_in ? *f1_in : NAN, std::this_thread::get_id()});
  }
  uint64_t out = 0;
  double f1v = 0;
  const uint32_t a0 = n > 0 ? uint32_t(args[0]) : 0;
  switch (fn) {
    case kFnRecover: {   // (stats +4 += hp, at most the max)
      const uint32_t s = g_mem.Get32(g_mem.Get32(a0 + 0x924) + 0x58);
      g_mem.F32(s + 4, std::fmin(300.0f, g_mem.GetF(s + 4) + float(*f1_in)));
      break;
    }
    case kFnMpGain: {
      const uint32_t s = g_mem.Get32(g_mem.Get32(a0 + 0x924) + 0x58);
      g_mem.F32(s + 8, g_mem.GetF(s + 8) + float(*f1_in));
      break;
    }
    case kFnCharId:
      out = 3;
      break;
    case kFnSlotDefault:
      out = 172;
      break;
    case kFnEquipCheck:
      out = uint32_t(args[1]) != kRefusedItem;
      break;
    case kFnEquipSet:
      g_mem.U32(a0 + 4 * uint32_t(args[2]), uint32_t(args[1]));
      out = 1;
      break;
    case kFnItemMax:
      out = 9;
      break;
    case kFnItemRow:
      out = hod::items::IsExt(a0) && hod::items::ExtOffset(a0) <= 2 ? 0 : 0xFFFFFFFFu;
      break;
    case kFnGive: {
      if (hod::items::IsExt(uint32_t(args[1]))) {   // (the fork's port: the extension id's byte in the store)
        const uint32_t id = uint32_t(args[1]);
        hod::items::inv::Set(G(Global::save), id, uint8_t(hod::items::inv::Get(G(Global::save), id) + (uint32_t(args[2]) << 4)));
        break;
      }
      const uint32_t at = SaveAt(0x3E8 + uint32_t(args[1]));
      g_mem.U8(at, uint8_t(g_mem.Get8(at) + (uint32_t(args[2]) << 4)));
      break;
    }
    case kFnOnline:
      out = g_online_answer;
      break;
    case kFnKill:
      g_mem.U8(a0 + 0x1D2, 1);
      break;
    case kFnLevelOne:
      out = g_level_one;
      break;
    case kFnSkillLevel:
      out = 4;
      break;
    // (API 31) the stat getters (player -> f1), a weapon's row and attack value, a shop row's price and owned count
    case 0x82452658: f1v = 25; break;
    case 0x824526D0: f1v = 30; break;
    case 0x822300F0: f1v = 12; break;
    case 0x82451AA8: f1v = 18; break;
    case 0x823C8BE8: out = a0 == 0x100 ? 7 : 0xFFFFFFFFu; break;
    case 0x824519C8: f1v = 40.0 + double(uint32_t(args[1])); break;
    case 0x823C9C98: out = a0 == 0x80D ? 1000 : a0 == 0x100 ? 3000 : 500; break;
    case 0x82459238: out = uint32_t(args[1]) == 0x101 ? 9 : 2; break;
    default:
      break;
  }
  if (r3) *r3 = out;
  if (f1_out) *f1_out = f1v;
  return true;
}
static bool FakeCallStack(uint32_t fn, const uint64_t* args, int n, const double* f1_in, const StackWord* words,
                          int nwords, uint64_t* r3) {
  g_stack_words.assign(words, words + nwords);
  return FakeCall(fn, args, n, f1_in, r3, nullptr);
}
static std::vector<GuestCallRec> Calls() {
  std::lock_guard<std::mutex> lock(g_calls_mu);
  return g_calls;
}
static void ClearCalls() {
  std::lock_guard<std::mutex> lock(g_calls_mu);
  g_calls.clear();
}
static int CountCalls(uint32_t fn) {
  int k = 0;
  for (const auto& c : Calls()) k += c.fn == fn;
  return k;
}
static const GuestCallRec* FirstCall(uint32_t fn) {
  static GuestCallRec rec;
  for (const auto& c : Calls())
    if (c.fn == fn) return &(rec = c);
  return nullptr;
}

// ---- the log
static std::mutex g_log_mu;
static std::vector<std::string> g_log;
static void TestLog(const char* line) {
  std::lock_guard<std::mutex> lock(g_log_mu);
  g_log.push_back(line);
}
static int LogCount(const std::string& text) {
  std::lock_guard<std::mutex> lock(g_log_mu);
  int n = 0;
  for (const auto& l : g_log) n += l == text;
  return n;
}

static void Drain() {
  PPCRegister r{};
  HodHook_api_frame_end(r);
}

static Value Args(std::initializer_list<std::pair<const char*, Value>> kv) {
  Value v = Value::Object();
  for (const auto& [k, x] : kv) v.Set(k, x);
  return v;
}
static Value Names(std::initializer_list<const char*> names) {
  Value v = Value::Array();
  for (const char* n : names) v.Push(n);
  return v;
}

static Value Call(const std::string& name, Value args = Value::Object(), Grant g = Grant::kTest) {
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
static std::string Need(const Value& r) {
  const Value* e = r.Find("need");
  return e ? e->as_string() : "";
}
static const char* P() { return "p:3:1"; }
static const char* E() { return "e:5:1"; }

static bool g_group = false, g_host = false;

static void Setup(bool guest = true) {
  ResetForTest();
  bus::ResetForTest();
  g_mem.Clear();
  Build(g_mem);
  g_model.Reset();
  Identity id;
  id.openhod = "0.0-test";
  id.build = "tu2";
  Configure(&g_model, id, GameLocks{}, &TestLog);
  if (guest) SetGuestCalls({&FakeCall, &FakeCallStack});
  g_group = g_host = false;
  g_online_answer = 0;
  g_level_one = 0;
  g_stack_words.clear();
  ClearCalls();
}

// ---- 1. grants and declarations
static void TestGrants() {
  Setup();
  Value r = Call("player.heal", Args({{"h", P()}, {"hp", 10}}), Grant::kRead);
  CHECK(Err(r) == "permission" && Need(r) == "control", "a command needs control: %s", json::Dump(r).c_str());
  r = Call("stage.set_time", Args({{"elapsed", 5}}), Grant::kControl);
  CHECK(Err(r) == "permission" && Need(r) == "test", "a test command needs test: %s", json::Dump(r).c_str());
  CHECK(Calls().empty(), "a refused call calls nothing");
  int commands = 0, tests = 0;
  for (const FunctionInfo& f : kFunctions) {
    commands += f.kind == Kind::kCommand;
    tests += f.kind == Kind::kTest;
  }
  CHECK(commands >= 4 && tests >= 11 && kApiNewest >= 3, "declared: %d commands, %d test commands, api %d", commands, tests,
        kApiNewest);
  for (const char* name : {"player.heal", "player.restore_mp", "player.equip"}) {
    for (const FunctionInfo& f : kFunctions)
      if (std::string(f.name) == name) CHECK(f.online == Online::kOwner && f.since == 2, "%s: owner, since 2", name);
  }
}

// ---- 2. heal and MP through the game's functions
static void TestHeal() {
  Setup();
  Value r = Call("player.heal", Args({{"h", P()}, {"hp", 50}}), Grant::kControl);
  CHECK(Ok(r).Find("hp") && Ok(r).Find("hp")->as_number() == 150, "healed to 150: %s", json::Dump(r).c_str());
  const GuestCallRec* c = FirstCall(kFnRecover);
  CHECK(c && c->args.size() == 1 && c->args[0] == kPlayer && c->f1 == 50, "recovery(player; f1 50)");
  CHECK(c && c->thread == std::this_thread::get_id(), "called on the drain's thread");
  r = Call("player.restore_mp", Args({{"h", P()}, {"mp", 5}}), Grant::kControl);
  c = FirstCall(kFnMpGain);
  CHECK(c && c->args == std::vector<uint64_t>({kPlayer, 0, 0, 1}) && c->f1 == 5 && Ok(r).Find("mp")->as_number() == 15,
        "MP gain(player, 0, 0, 1; f1 5): %s", json::Dump(r).c_str());
  ClearCalls();
  CHECK(Err(Call("player.heal", Args({{"h", P()}, {"hp", 0}}), Grant::kControl)) == "bad args", "hp 0 refused");
  CHECK(Err(Call("player.heal", Args({{"h", P()}, {"hp", 2e6}}), Grant::kControl)) == "bad args", "hp 2e6 refused");
  CHECK(Err(Call("player.heal", Args({{"h", "p:6:1"}, {"hp", 5}}), Grant::kControl)) == "bad target",
        "another machine's player refused");
  CHECK(Err(Call("player.heal", Args({{"h", E()}, {"hp", 5}}), Grant::kControl)) == "bad target", "an enemy refused");
  CHECK(Err(Call("player.heal", Args({{"h", "p:9:1"}, {"hp", 5}}), Grant::kControl)) == "stale", "no such entity");
  g_mem.F32(kStats + 4, 0.0f);
  CHECK(Err(Call("player.heal", Args({{"h", P()}, {"hp", 5}}), Grant::kControl)) == "bad target", "a dead player refused");
  CHECK(CountCalls(kFnRecover) == 0, "no refused heal called the game");
  Setup(false);
  CHECK(Err(Call("player.heal", Args({{"h", P()}, {"hp", 5}}), Grant::kControl)) == "unavailable",
        "no guest calls: unavailable");
}

// ---- 2b. cast (T-recomp-fork-api-cast): 8244CA98 as 8244CE88 calls it, the level on the stack
static void TestCast() {
  Setup();
  const uint32_t sub = kTypes[5] + 7;   // (type 5: cast kind 2, index 7)
  Value r = Call("player.cast", Args({{"h", P()}, {"item", int(sub)}}), Grant::kControl);
  CHECK(Ok(r).Find("kind") && Ok(r).Find("kind")->as_number() == 2 && Ok(r).Find("index")->as_number() == 7 &&
            Ok(r).Find("level")->as_number() == 4,
        "cast kind 2, index 7, level 4: %s", json::Dump(r).c_str());
  const GuestCallRec* c = FirstCall(kFnSkillLevel);
  CHECK(c && c->args == std::vector<uint64_t>({3, 5, 7}), "level = 823CA6D8(character 3, type 5, index 7)");
  c = FirstCall(kFnLevelOne);
  CHECK(c && c->args == std::vector<uint64_t>({kCtrl}), "ctrl vt+168(ctrl) asked first");
  c = FirstCall(kFnCast);
  CHECK(c && c->args == std::vector<uint64_t>({kPlayer, 7, 2, 0, 0, 0, 0, 0}) && c->f1 == 0,
        "8244CA98(player, 7, kind 2, sub 0, slot 0, 0, 0, 0; f1 0)");
  CHECK(c && c->thread == std::this_thread::get_id(), "called on the drain's thread");
  CHECK(g_stack_words.size() == 3 && g_stack_words[0].off == 92 && g_stack_words[0].value == 0 &&
            g_stack_words[1].off == 100 && g_stack_words[1].value == 4 && g_stack_words[2].off == 108 &&
            g_stack_words[2].value == 0,
        "stack words sp+92 0, sp+100 level 4, sp+108 0");
  // an extension id (type 5, offset 0xFFFFF) is refused before any guest call: its index is bounded by nothing
  ClearCalls();
  r = Call("player.cast", Args({{"h", P()}, {"item", int(0x10000u + (5u << 20) + 0xFFFFFu)}}), Grant::kControl);
  CHECK(Err(r) == "bad args" && CountCalls(kFnCast) == 0 && CountCalls(kFnSkillLevel) == 0,
        "extension id refused: %s", json::Dump(r).c_str());
  // API 7: an extension id whose row a table holds is cast with its index past the stock range (Decode)
  ClearCalls();
  r = Call("player.cast", Args({{"h", P()}, {"item", double(kExtGlyph)}}), Grant::kControl);
  const uint32_t ext_index = kTypes[10] - kTypes[9];   // (type 9's range + offset 0)
  CHECK(Ok(r).Find("kind") && Ok(r).Find("kind")->as_number() == 6 && Ok(r).Find("index")->as_number() == ext_index,
        "an extension glyph cast: kind 6, index %u: %s", ext_index, json::Dump(r).c_str());
  c = FirstCall(kFnCast);
  CHECK(c && c->args[1] == ext_index && c->args[2] == 6, "8244CA98 got the extension index");
  CHECK(CountCalls(kFnItemRow) == 1, "its row looked up first");
  ClearCalls();
  r = Call("player.cast", Args({{"h", P()}, {"item", double(kExtNoRow)}}), Grant::kControl);
  CHECK(Err(r) == "bad args" && CountCalls(kFnCast) == 0, "an extension id no table holds refused: %s",
        json::Dump(r).c_str());
  ClearCalls();
  r = Call("player.cast", Args({{"h", P()}, {"item", 0x208B}}), Grant::kControl);
  CHECK(Err(r) == "bad args" && CountCalls(kFnCast) == 0, "id past the stock range refused: %s", json::Dump(r).c_str());
  // every castable type maps as 8244CE88's switch read backwards
  const int kinds[17] = {0, 0, 0, 1, 0, 2, 3, 4, 5, 6, 7, 8, 10, 0, 0, 0, 0};
  for (int t = 1; t < 16; t++) {
    ClearCalls();
    r = Call("player.cast", Args({{"h", P()}, {"item", int(kTypes[t])}}), Grant::kControl);
    if (kinds[t])
      CHECK(Ok(r).Find("kind") && Ok(r).Find("kind")->as_number() == kinds[t], "type %d -> kind %d: %s", t, kinds[t],
            json::Dump(r).c_str());
    else
      CHECK(Err(r) == "bad args" && CountCalls(kFnCast) == 0, "type %d is not cast: %s", t, json::Dump(r).c_str());
  }
  // ctrl vt+168 true: level 1, no level lookup (8244CE88)
  ClearCalls();
  g_level_one = 1;
  r = Call("player.cast", Args({{"h", P()}, {"item", int(sub)}}), Grant::kControl);
  CHECK(Ok(r).Find("level") && Ok(r).Find("level")->as_number() == 1 && CountCalls(kFnSkillLevel) == 0 &&
            g_stack_words.size() == 3 && g_stack_words[1].value == 1,
        "ctrl vt+168 true: level 1: %s", json::Dump(r).c_str());
  g_level_one = 0;
  ClearCalls();
  CHECK(Err(Call("player.cast", Args({{"h", P()}, {"item", 0}}), Grant::kControl)) == "bad args", "item 0 refused");
  CHECK(Err(Call("player.cast", Args({{"h", P()}, {"item", 1558.5}}), Grant::kControl)) == "bad args",
        "a fractional item refused");
  CHECK(Err(Call("player.cast", Args({{"h", "p:6:1"}, {"item", int(sub)}}), Grant::kControl)) == "bad target",
        "another machine's player refused");
  CHECK(Err(Call("player.cast", Args({{"h", E()}, {"item", int(sub)}}), Grant::kControl)) == "bad target",
        "an enemy refused");
  CHECK(Err(Call("player.cast", Args({{"h", P()}, {"item", int(sub)}}), Grant::kRead)) == "permission",
        "a cast needs control");
  CHECK(CountCalls(kFnCast) == 0, "no refused cast called the game");
  for (const FunctionInfo& f : kFunctions)
    if (std::string(f.name) == "player.cast")
      CHECK(f.kind == Kind::kCommand && f.online == Online::kOwner && f.since == 3, "player.cast: command, owner, since 3");
  Setup(false);
  SetGuestCalls({&FakeCall});   // (no stack-word calls)
  CHECK(Err(Call("player.cast", Args({{"h", P()}, {"item", int(sub)}}), Grant::kControl)) == "unavailable",
        "no stack-word guest calls: unavailable");
}

// ---- 3. equipment
static void TestEquip() {
  Setup();
  Value r = Call("player.equip", Args({{"h", P()}, {"slot", 2}, {"item", 0x80D}}), Grant::kControl);
  CHECK(Ok(r).Find("equipped") && Ok(r).Find("equipped")->as_bool() && Ok(r).Find("character")->as_int() == 3,
        "equipped: %s", json::Dump(r).c_str());
  const GuestCallRec* c = FirstCall(kFnCharId);
  CHECK(c && c->args == std::vector<uint64_t>({kCtrl}), "the character id from ctrl vt entry 144(ctrl)");
  c = FirstCall(kFnEquipCheck);
  CHECK(c && c->args == std::vector<uint64_t>({3, 0x80D, 2}), "the check (character, item, slot)");
  c = FirstCall(kFnEquipSet);
  CHECK(c && c->args == std::vector<uint64_t>({kEquip, 0x80D, 2}), "the setter (equipment, item, slot)");
  CHECK(g_mem.Get32(kEquip + 8) == 0x80D, "slot 2 holds the item");
  CHECK(CountCalls(kFnOnline) == 1 && CountCalls(kFnSendEquip) == 0, "offline: nothing sent");
  ClearCalls();
  r = Call("player.equip", Args({{"h", P()}, {"slot", 14}, {"item", 0x80D}}), Grant::kControl);
  CHECK(g_mem.Get8(SaveAt(0x32B8 + 2)) == 3, "slot 14: the save's count byte for character 3 = 3 copies (%d)",
        g_mem.Get8(SaveAt(0x32B8 + 2)));
  ClearCalls();
  r = Call("player.equip", Args({{"h", P()}, {"slot", 3}, {"item", (int)kRefusedItem}}), Grant::kControl);
  CHECK(Ok(r).Find("equipped") && !Ok(r).Find("equipped")->as_bool() && CountCalls(kFnEquipSet) == 0,
        "a refused item: not set: %s", json::Dump(r).c_str());
  ClearCalls();
  r = Call("player.equip", Args({{"h", P()}, {"slot", 4}, {"item", 0}}), Grant::kControl);
  CHECK(CountCalls(kFnSlotDefault) == 1 && CountCalls(kFnEquipCheck) == 0 && g_mem.Get32(kEquip + 16) == 172,
        "item 0: the slot's default, unchecked");
  CHECK(Err(Call("player.equip", Args({{"h", P()}, {"slot", 15}, {"item", 1}}), Grant::kControl)) == "bad args",
        "slot 15 refused");
  CHECK(Err(Call("player.equip", Args({{"h", P()}, {"slot", 1}, {"item", 0x208B}}), Grant::kControl)) == "bad args",
        "item past 0x208A refused");
  ClearCalls();
  g_online_answer = 1;
  Call("player.equip", Args({{"h", P()}, {"slot", 2}, {"item", 0x80D}}), Grant::kControl);
  c = FirstCall(kFnSendEquip);
  CHECK(c && c->args == std::vector<uint64_t>({kPlayer}), "online: the equipment sent to the others");

  // save.set_equipment: the player path for the played character, the save model's slot for another one
  Setup();
  r = Call("save.set_equipment", Args({{"character", 3}, {"slot", 5}, {"item", 0x80D}}));
  CHECK(Ok(r).Find("via") && Ok(r).Find("via")->as_string() == "player" && g_mem.Get32(kEquip + 20) == 0x80D,
        "the played character: through the player: %s", json::Dump(r).c_str());
  r = Call("save.set_equipment", Args({{"character", 5}, {"slot", 5}, {"item", 0x80D}}));
  CHECK(Ok(r).Find("via") && Ok(r).Find("via")->as_string() == "save" &&
            g_mem.Get32(SaveAt(0x28 + 4 * 60 + 5 * 4)) == 0x80D,
        "another character: the save model's slot: %s", json::Dump(r).c_str());
  r = Call("save.set_equipment", Args({{"character", 5}, {"slot", 6}, {"item", (int)kRefusedItem}}));
  CHECK(Ok(r).Find("equipped") && !Ok(r).Find("equipped")->as_bool() && g_mem.Get32(SaveAt(0x28 + 4 * 60 + 6 * 4)) == 0,
        "the game's check refuses: nothing written");
  CHECK(Err(Call("save.set_equipment", Args({{"character", 16}, {"slot", 0}, {"item", 1}}))) == "bad args",
        "character 16 refused");
  CHECK(LogCount("openhod: api test save.set_equipment") == 4, "each test command logged");
}

// ---- 4. items and the save
static void TestSave() {
  Setup();
  Value r = Call("save.give", Args({{"item", 0x80D}, {"n", 2}}));
  CHECK(Ok(r).Find("given") && Ok(r).Find("given")->as_int() == 2 && Ok(r).Find("owned")->as_int() == 5,
        "gave 2: %s", json::Dump(r).c_str());
  const GuestCallRec* c = FirstCall(kFnGive);
  CHECK(c && c->args == std::vector<uint64_t>({kInvMap, 0x80D, 2}), "the chest's give (map, item, n)");
  c = FirstCall(kFnRefresh);
  CHECK(c && c->args == std::vector<uint64_t>({kEquip}), "then the refresh (equipment)");
  ClearCalls();
  r = Call("save.give", Args({{"item", 0x100}, {"n", 5}}));
  CHECK(Ok(r).Find("given")->as_int() == 1 && Ok(r).Find("owned")->as_int() == 9, "clamped to the maximum: %s",
        json::Dump(r).c_str());
  ClearCalls();
  r = Call("save.give", Args({{"item", 0x100}, {"n", 1}}));
  CHECK(Ok(r).Find("given")->as_int() == 0 && CountCalls(kFnGive) == 0, "full: nothing given");
  CHECK(Err(Call("save.give", Args({{"item", 0x100}, {"n", 10}}))) == "bad args", "n 10 refused");
  CHECK(Err(Call("save.give", Args({{"item", 0}, {"n", 1}}))) == "bad args", "item 0 refused");

  r = Call("save.set_cleared", Args({{"chapter", 6}, {"difficulty", 0}, {"cleared", true}}));
  CHECK(Ok(r).Find("was") && Ok(r).Find("was")->as_int() == 0 && g_mem.Get8(SaveAt(0x36C6)) == 1,
        "chapter 6 Normal cleared (the Hard unlock byte 0x36C6): %s", json::Dump(r).c_str());
  // save.cleared (API 16): the bytes set_cleared writes, one, a chapter's pair, a difficulty's 32, or all pairs
  Call("save.set_cleared", Args({{"chapter", 1}, {"difficulty", 1}, {"cleared", true}}));
  r = Call("save.cleared", Args({{"chapter", 6}, {"difficulty", 0}}));
  CHECK(Ok(r).as_int() == 1, "save.cleared chapter 6 Normal: %s", json::Dump(r).c_str());
  r = Call("save.cleared", Args({{"chapter", 1}}));
  CHECK(Ok(r).is_array() && Ok(r).size() == 2 && Ok(r)[0].as_int() == 0 && Ok(r)[1].as_int() == 1,
        "save.cleared chapter 1: [normal, hard]: %s", json::Dump(r).c_str());
  r = Call("save.cleared", Args({{"difficulty", 0}}));
  CHECK(Ok(r).is_array() && Ok(r).size() == 32 && Ok(r)[5].as_int() == 1 && Ok(r)[0].as_int() == 0,
        "save.cleared Normal: chapters 1-32: %s", json::Dump(r).c_str());
  r = Call("save.cleared");
  CHECK(Ok(r).is_array() && Ok(r).size() == 32 && Ok(r)[0].size() == 2 && Ok(r)[0][1].as_int() == 1 &&
            Ok(r)[5][0].as_int() == 1 && Ok(r)[5][1].as_int() == 0,
        "save.cleared: 32 [normal, hard] pairs: %s", json::Dump(r).c_str());
  CHECK(Err(Call("save.cleared", Args({{"chapter", 33}}))) == "range", "save.cleared chapter 33 refused");
  CHECK(Err(Call("save.cleared", Args({{"chapter", 0}}))) == "range", "save.cleared chapter 0 refused");
  CHECK(Err(Call("save.cleared", Args({{"difficulty", 2}}))) == "range", "save.cleared difficulty 2 refused");
  Call("save.set_cleared", Args({{"chapter", 1}, {"difficulty", 1}, {"cleared", false}}));
  Call("save.set_cleared", Args({{"chapter", 6}, {"difficulty", 0}, {"cleared", false}}));
  CHECK(g_mem.Get8(SaveAt(0x36C6)) == 0, "and back");
  r = Call("save.cleared", Args({{"chapter", 6}, {"difficulty", 0}}));
  CHECK(Ok(r).as_int() == 0, "save.cleared reads it back: %s", json::Dump(r).c_str());
  CHECK(Err(Call("save.set_cleared", Args({{"chapter", 33}, {"difficulty", 0}, {"cleared", true}}))) == "bad args",
        "chapter 33 refused");
}

// ---- 4b. extension item ids (T-recomp-fork-api-item-ext)
static void TestItemExt() {
  Setup();
  hod::items::inv::Clear(G(Global::save));
  hod::items::mastery::Clear(G(Global::save));
  // give: the row is checked first, then the game's give gets the id; the count comes from the fork's store
  Value r = Call("save.give", Args({{"item", double(kExtGlyph)}, {"n", 2}}));
  CHECK(Ok(r).Find("given") && Ok(r).Find("given")->as_int() == 2 && Ok(r).Find("owned")->as_int() == 2,
        "an extension id given: %s", json::Dump(r).c_str());
  CHECK(CountCalls(kFnItemRow) == 1 && FirstCall(kFnItemRow)->args == std::vector<uint64_t>({kExtGlyph}),
        "its row looked up (823C8C40) first");
  CHECK(hod::items::inv::Get(G(Global::save), kExtGlyph) == 0x20, "the store holds 2 copies");
  ClearCalls();
  CHECK(Err(Call("save.give", Args({{"item", double(kExtNoRow)}, {"n", 1}}))) == "bad args",
        "an extension id no table holds: refused");
  CHECK(CountCalls(kFnGive) == 0 && CountCalls(kFnItemMax) == 0 && CountCalls(kFnItemRow) == 1,
        "only the row lookup saw it");
  ClearCalls();
  CHECK(Err(Call("save.give", Args({{"item", 0x9000}, {"n", 1}}))) == "bad args" && Calls().empty(),
        "an id past 8330 that is not an extension id: refused, nothing called");
  CHECK(Err(Call("save.give", Args({{"item", double(0x10000 + (2u << 20))}, {"n", 1}}))) == "bad args" &&
            Calls().empty(),
        "type 2 is not an item kind: refused");
  // equip: the check and the setter get the extension id
  ClearCalls();
  r = Call("player.equip", Args({{"h", P()}, {"slot", 8}, {"item", double(kExtGlyph)}}), Grant::kControl);
  CHECK(Ok(r).Find("equipped") && Ok(r).Find("equipped")->as_bool() && Ok(r).Find("item")->as_number() == kExtGlyph,
        "an extension id equipped: %s", json::Dump(r).c_str());
  const GuestCallRec* c = FirstCall(kFnEquipCheck);
  CHECK(c && c->args == std::vector<uint64_t>({3, kExtGlyph, 8}), "the check (character, extension id, slot)");
  CHECK(g_mem.Get32(kEquip + 32) == kExtGlyph, "slot 8 holds it");
  ClearCalls();
  r = Call("player.equip", Args({{"h", P()}, {"slot", 14}, {"item", double(kExtGlyph)}}), Grant::kControl);
  CHECK(g_mem.Get8(SaveAt(0x32B8 + 2)) == 2, "slot 14: the count byte from the store (2): %d",
        g_mem.Get8(SaveAt(0x32B8 + 2)));
  ClearCalls();
  CHECK(Err(Call("player.equip", Args({{"h", P()}, {"slot", 8}, {"item", double(kExtNoRow)}}), Grant::kControl)) ==
                "bad args" &&
            CountCalls(kFnEquipCheck) == 0 && CountCalls(kFnEquipSet) == 0,
        "equip: an extension id with no row refused before the check");
  r = Call("save.set_equipment", Args({{"character", 5}, {"slot", 9}, {"item", double(kExtGlyph)}}));
  CHECK(Ok(r).Find("via") && Ok(r).Find("via")->as_string() == "save" &&
            g_mem.Get32(SaveAt(0x28 + 4 * 60 + 9 * 4)) == kExtGlyph,
        "save.set_equipment: the save model's slot holds the extension id: %s", json::Dump(r).c_str());
  r = Call("save.equipment", Args({{"character", 5}}), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r).items().size() == 15 && Ok(r).items()[9].as_number() == kExtGlyph,
        "save.equipment reads it back: %s", json::Dump(r).c_str());
  // reads: save.owned and save.mastery
  r = Call("save.owned", Args({{"item", double(kExtGlyph)}}), Grant::kRead);
  CHECK(Ok(r).as_int() == 0x20, "save.owned: an extension id's byte from the store: %s", json::Dump(r).c_str());
  r = Call("save.owned", Args({{"item", double(kExtNoRow)}}), Grant::kRead);
  CHECK(Ok(r).as_int() == 0, "save.owned: an extension id no mod has: 0");
  CHECK(Err(Call("save.owned", Args({{"item", 0x9000}}), Grant::kRead)) == "range", "save.owned: 0x9000 refused");
  r = Call("save.owned", Args({{"item", 0x80D}}), Grant::kRead);
  CHECK(Ok(r).as_int() == 0x30, "save.owned: a stock id as before");
  const uint32_t stock3 = kTypes[9] + 3, stock60 = kTypes[9] + 60;
  g_mem.U32(SaveAt(0x2638 + 1 * 200 + 3 * 4), 777);
  hod::items::mastery::Set(G(Global::save), 2, stock60, 55);
  hod::items::mastery::Set(G(Global::save), 2, kExtGlyph + 1, 42);
  r = Call("save.mastery", Args({{"character", 2}, {"item", double(stock3)}}), Grant::kRead);
  CHECK(Ok(r).as_number() == 777, "save.mastery: a stock id below index 50: the save's word: %s", json::Dump(r).c_str());
  r = Call("save.mastery", Args({{"character", 2}}), Grant::kRead);
  int at777 = 0;
  for (const Value& v : Ok(r).items()) at777 += !v.is_null() && v.as_number() == 777;
  CHECK(Ok(r).size() == 50 && at777 == 1, "save.mastery without an item: the character's 50 words: %s", json::Dump(r).c_str());
  r = Call("save.mastery", Args({{"character", 2}, {"item", double(stock60)}}), Grant::kRead);
  CHECK(Ok(r).as_number() == 55, "save.mastery: index 60: the fork's store: %s", json::Dump(r).c_str());
  r = Call("save.mastery", Args({{"character", 2}, {"item", double(kExtGlyph + 1)}}), Grant::kRead);
  CHECK(Ok(r).as_number() == 42, "save.mastery: an extension id: the fork's store: %s", json::Dump(r).c_str());
  r = Call("save.mastery", Args({{"character", 3}, {"item", double(kExtGlyph + 1)}}), Grant::kRead);
  CHECK(Ok(r).as_number() == 0, "save.mastery: another character: 0");
  // a mod character (its number past 255, its rows in its own block: chars/rowblocks.h)
  {
    namespace ch = hod::chars;
    const uint32_t run = ch::RunIdAt(300), kBlock = 0x40F00000;
    CHECK(Err(Call("save.set_equipment", Args({{"character", double(run)}, {"slot", 5}, {"item", 0x80D}}))) == "bad args" &&
              Err(Call("save.equipment", Args({{"character", double(run)}}), Grant::kRead)) == "range" &&
              Err(Call("save.mastery", Args({{"character", double(run)}, {"item", double(stock3)}}), Grant::kRead)) == "range",
          "a number no installed character has: refused");
    g_mem.Map(kBlock, ch::kRowBlockBytes);
    ch::SetRowBlock(run, kBlock);
    const uint32_t below = g_mem.Get32(SaveAt(0x28 + 14 * 60 + 5 * 4));
    r = Call("save.set_equipment", Args({{"character", double(run)}, {"slot", 5}, {"item", 0x80D}}));
    CHECK(Ok(r).Find("via") && Ok(r).Find("via")->as_string() == "save" && g_mem.Get32(kBlock + 5 * 4) == 0x80D &&
              g_mem.Get32(SaveAt(0x28 + 14 * 60 + 5 * 4)) == below,
          "save.set_equipment: a mod character's own rows: %s", json::Dump(r).c_str());
    r = Call("save.equipment", Args({{"character", double(run)}}), Grant::kRead);
    CHECK(Ok(r).is_array() && Ok(r).size() == 15 && Ok(r)[5].as_int() == 0x80D, "save.equipment: %s", json::Dump(r).c_str());
    g_mem.U32(kBlock + 88 + 4 * 3, 4321);
    r = Call("save.mastery", Args({{"character", double(run)}, {"item", double(stock3)}}), Grant::kRead);
    CHECK(Ok(r).as_number() == 4321, "save.mastery: %s", json::Dump(r).c_str());
    hod::items::mastery::Set(G(Global::save), run, kExtGlyph + 1, 24);
    r = Call("save.mastery", Args({{"character", double(run)}, {"item", double(kExtGlyph + 1)}}), Grant::kRead);
    CHECK(Ok(r).as_number() == 24, "save.mastery: an extension id: %s", json::Dump(r).c_str());
    ch::ClearRowBlocks();
  }
  CHECK(Err(Call("save.mastery", Args({{"character", 17}, {"item", 1}}), Grant::kRead)) == "range" &&
            Err(Call("save.mastery", Args({{"character", 1}, {"item", 0}}), Grant::kRead)) == "range" &&
            Err(Call("save.mastery", Args({{"character", 1}, {"item", 0x9000}}), Grant::kRead)) == "range",
        "save.mastery: character 17, item 0 and 0x9000 refused");
  for (const FunctionInfo& f : kFunctions)
    if (std::string(f.name) == "save.mastery") CHECK(f.kind == Kind::kRead && f.since == 5, "save.mastery: a read, since 5");
  hod::items::inv::Clear(G(Global::save));
  hod::items::mastery::Clear(G(Global::save));
}

// ---- 5. the stage clock, enemies
static void TestStageAndEnemies() {
  Setup();
  Value r = Call("stage.set_time", Args({{"elapsed", 100}, {"limit", 900}}));
  CHECK(Ok(r).Find("elapsed")->as_number() == 100 && Ok(r).Find("limit")->as_number() == 900 &&
            g_mem.GetF(kStageMgr + 0x50) == 100 && g_mem.GetF(kStageMgr + 0x64) == 900,
        "elapsed and limit written: %s", json::Dump(r).c_str());
  CHECK(LogCount("openhod: api test stage.set_time") == 1, "logged as a test command");
  const int w = g_mem.writes();
  CHECK(Err(Call("stage.set_time", Args({{"elapsed", 400000}}))) == "bad args" && g_mem.writes() == w,
        "past the writable limit: refused, nothing written");
  CHECK(Err(Call("stage.set_time", Args({{"elapsed", -1}}))) == "bad args", "a negative time refused");
  CHECK(Err(Call("stage.set_time", Args({{"elapsed", 5}, {"limit", 1e9}}))) == "bad args" &&
            g_mem.GetF(kStageMgr + 0x50) == 100,
        "a bad limit: neither field written");
  r = Call("stage.end", Args({{"result", "timeout"}}));
  CHECK(Ok(r).Find("result") && g_mem.GetF(kStageMgr + 0x50) == 900, "timeout: elapsed = the limit");
  CHECK(Err(Call("stage.end", Args({{"result", "clear"}}))) == "unsupported", "an unknown result: unsupported");
  // the clear request (API 13): a latch the stage update's clear test reads (levelevents::Clear)
  hod::levelevents::ResetClearRequest();
  r = Call("stage.clear", Args({}));
  CHECK(Ok(r).Find("requested") && Ok(r).Find("requested")->as_bool() && hod::levelevents::ClearRequested(),
        "stage.clear: requested: %s", json::Dump(r).c_str());
  r = Call("stage.clear", Args({}));
  CHECK(!Ok(r).Find("requested")->as_bool(), "asked twice: requested false");
  hod::levelevents::ResetClearRequest();
  r = Call("stage.end", Args({{"result", "cleared"}}));
  CHECK(Ok(r).Find("result")->as_string() == "cleared" && Ok(r).Find("requested")->as_bool() &&
            hod::levelevents::ClearRequested(),
        "stage.end('cleared'): the same request");
  hod::levelevents::ResetClearRequest();
  hod::levelevents::ClearStarted();
  CHECK(!Ok(Call("stage.clear", Args({}))).Find("requested")->as_bool() && !hod::levelevents::ClearRequested(),
        "this run's clear already started: nothing asked");
  hod::levelevents::ResetClearRequest();
  hod::levelevents::SetClearBlocked(true);   // (Survival: the stage update never reaches the clear test)
  CHECK(!Ok(Call("stage.clear", Args({}))).Find("requested")->as_bool() && !hod::levelevents::ClearRequested(),
        "Survival: nothing asked");
  hod::levelevents::SetClearBlocked(false);
  g_mem.U8(G(Global::game_data) + 0x1013, 2);
  CHECK(Err(Call("stage.set_time", Args({{"elapsed", 5}}))) == "no stage", "outside a stage: no stage");
  g_mem.U8(G(Global::game_data) + 0x1013, 4);

  r = Call("entity.set_hp", Args({{"h", E()}, {"hp", 7}}));
  CHECK(Ok(r).Find("hp")->as_number() == 7 && g_mem.GetF(kEnemy + 0x98) == 7, "enemy HP 7");
  CHECK(Err(Call("entity.set_hp", Args({{"h", E()}, {"hp", 2e7}}))) == "bad args" && g_mem.GetF(kEnemy + 0x98) == 7,
        "HP past 1e7 refused");
  CHECK(Err(Call("entity.set_hp", Args({{"h", P()}, {"hp", 7}}))) == "bad target", "a player's HP: not here");
  ClearCalls();
  r = Call("entity.kill", Args({{"h", E()}}));
  const GuestCallRec* c = FirstCall(kFnKill);
  CHECK(Ok(r).Find("killed") && Ok(r).Find("killed")->as_bool() && c && c->args == std::vector<uint64_t>({kEnemy}) &&
            g_mem.GetF(kEnemy + 0x98) == 0 && g_mem.Get8(kEnemy + 0x1D2) == 1,
        "killed through its vt+0x5C: %s", json::Dump(r).c_str());
  ClearCalls();
  r = Call("entity.kill", Args({{"h", E()}}));
  CHECK(Ok(r).Find("killed") && !Ok(r).Find("killed")->as_bool() && Calls().empty(), "already dying: nothing called");
  g_mem.U8(kEnemy + 0x1D2, 0);
  g_mem.U32(kEnemyVt + 0x5C, 0x12345678);
  CHECK(Err(Call("entity.kill", Args({{"h", E()}}))) == "unavailable", "a kill entry outside the code: refused");

  // a remote copy (+0x930 == 2) is never "local"
  for (const char* fn : {"players", "stage.players"}) {
    r = Call(fn, Args({}));
    int mine = 0, remote = 0;
    for (const Value& p : Ok(r).items()) {
      const Value* l = p.Find("local");
      if (l && l->is_bool()) ++(l->as_bool() ? mine : remote);
    }
    CHECK(mine == 1 && remote == 1, "%s: one local player, one remote: %s", fn, json::Dump(r).c_str());
    // the remote one left the lobby and joined again: its number is the new member id, 65 and up
    const uint32_t was = g_mem.Get32(kPlayer2 + 0x938);
    for (uint32_t n : {65u, 255u, 0x7FFFFFFFu}) {
      g_mem.U32(kPlayer2 + 0x938, n);
      r = Call(fn, Args({}));
      bool found = false;
      for (const Value& p : Ok(r).items())
        if (const Value* v = p.Find("number"); v && v->is_integer() && v->as_int() == static_cast<int64_t>(n)) found = true;
      CHECK(found && Ok(r).size() == 2, "%s: number %u of a rejoined player: %s", fn, n, json::Dump(r).c_str());
    }
    g_mem.U32(kPlayer2 + 0x938, was);
  }

  // entity.remove (API 22): the delete byte alone; never a boss, a dying or removed enemy, or a player
  g_mem.F32(kEnemy + 0x98, 50.0f);
  g_mem.U8(kEnemy + 0xEC, 1);
  int rw = g_mem.writes();
  CHECK(Err(Call("entity.remove", Args({{"h", E()}}))) == "bad target" && g_mem.writes() == rw, "a boss: refused");
  g_mem.U8(kEnemy + 0xEC, 0);
  CHECK(Err(Call("entity.remove", Args({{"h", P()}}))) == "bad target" && g_mem.writes() == rw, "a player: refused");
  g_mem.U8(kEnemy + 0x1D2, 1);
  r = Call("entity.remove", Args({{"h", E()}}));
  CHECK(Ok(r).Find("removed") && !Ok(r).Find("removed")->as_bool() && g_mem.writes() == rw, "dying: not removed");
  g_mem.U8(kEnemy + 0x1D2, 0);
  ClearCalls();
  r = Call("entity.remove", Args({{"h", E()}}));
  CHECK(Ok(r).Find("removed") && Ok(r).Find("removed")->as_bool() && g_mem.Get8(kEnemy + 0x17) == 1 &&
            g_mem.writes() == rw + 1 && g_mem.GetF(kEnemy + 0x98) == 50 && Calls().empty(),
        "the delete byte, nothing else: %s", json::Dump(r).c_str());
  rw = g_mem.writes();
  r = Call("entity.remove", Args({{"h", E()}}));
  CHECK(Ok(r).Find("removed") && !Ok(r).Find("removed")->as_bool() && g_mem.writes() == rw, "asked twice: false");
  g_mem.U8(kEnemy + 0x17, 0);
}

// ---- 6. input: the pad filter's view, frame counts, armed while held
static void Pad(uint32_t user, uint16_t* b, uint8_t* lt, uint8_t* rt, uint16_t start = 0) {
  *b = start;
  *lt = *rt = 0;
  input::Apply(user, *b, *lt, *rt);
}
static void TestInput() {
  Setup();
  uint16_t b;
  uint8_t lt, rt;
  Value r = Call("input.inject", Args({{"seat", 0}, {"buttons", Names({"Right", "a", "rt"})}, {"ticks", 3}}));
  CHECK(Ok(r).Find("buttons") && Ok(r).Find("buttons")->as_int() == (0x0008 | 0x1000 | 0x20000),
        "the bits: %s", json::Dump(r).c_str());
  Pad(0, &b, &lt, &rt);
  CHECK(b == 0x1008 && rt == 255 && lt == 0, "held after the drain that ran it: %04X rt %d", b, rt);
  Pad(1, &b, &lt, &rt);
  CHECK(b == 0, "another seat untouched");
  CHECK(bus::Armed(HookId::ApiFrameEnd), "armed while held (no client)");
  Drain();
  Drain();
  Pad(0, &b, &lt, &rt);
  CHECK(b == 0x1008, "still held after 2 more frames");
  Drain();
  Pad(0, &b, &lt, &rt);
  CHECK(b == 0 && rt == 0, "let go after 3 frames");
  Drain();
  CHECK(!bus::Armed(HookId::ApiFrameEnd), "back to stock once nothing is held");

  Call("input.suppress", Args({{"seat", 0}, {"buttons", Names({"b", "lt"})}, {"ticks", 2}}));
  Pad(0, &b, &lt, &rt, 0x2001);
  CHECK(b == 0x0001, "B masked from the real pad, Up kept: %04X", b);
  Call("input.inject", Args({{"seat", 0}, {"buttons", Names({"b"})}, {"ticks", 5}}));
  Pad(0, &b, &lt, &rt);
  CHECK(b == 0, "a mask wins over a hold");
  Call("input.suppress", Args({{"seat", 0}, {"buttons", Names({"b"})}, {"ticks", 0}}));
  Pad(0, &b, &lt, &rt);
  CHECK(b == 0x2000, "ticks 0 lets the mask go");
  CHECK(Err(Call("input.inject", Args({{"seat", 0}, {"buttons", Names({"jump"})}, {"ticks", 1}}))) == "bad args",
        "an unknown name refused");
  CHECK(Err(Call("input.inject", Args({{"seat", 4}, {"buttons", Names({"a"})}, {"ticks", 1}}))) == "bad args",
        "seat 4 refused");
  CHECK(Err(Call("input.inject", Args({{"seat", 0}, {"buttons", Names({"a"})}, {"ticks", 3601}}))) == "bad args",
        "past 3600 frames refused");
  CHECK(Err(Call("input.inject", Args({{"seat", 0}, {"buttons", Names({"a"})}, {"ticks", 1}}), Grant::kControl)) ==
            "permission",
        "input.inject needs test");
  Setup();
  Call("menu.confirm");
  Pad(0, &b, &lt, &rt);
  CHECK(b == 0x1000, "menu.confirm: A");
  Drain();
  Drain();
  Pad(0, &b, &lt, &rt);
  CHECK(b == 0, "for 2 frames");
  Call("menu.cancel");
  Pad(0, &b, &lt, &rt);
  CHECK(b == 0x2000, "menu.cancel: B");
}

// ---- 7. the online gate
static void TestOnline() {
  Setup();
  SetOnline({[] { return g_group; }, [] { return g_host; }});
  g_group = true;
  g_host = true;
  Value r = Call("stage.set_time", Args({{"elapsed", 5}}));
  CHECK(Err(r) == "permission" && Need(r) == "offline" && g_mem.GetF(kStageMgr + 0x50) == 12.5f,
        "a test command in a group: refused, even for the host: %s", json::Dump(r).c_str());
  CHECK(Err(Call("input.inject", Args({{"seat", 0}, {"buttons", Names({"a"})}, {"ticks", 1}}))) == "permission",
        "input.inject refused in a group");
  g_host = false;
  r = Call("player.heal", Args({{"h", P()}, {"hp", 5}}), Grant::kControl);
  CHECK(Ok(r).Find("hp"), "a guest heals its own player: %s", json::Dump(r).c_str());
  r = Call("player.heal", Args({{"h", "p:6:1"}, {"hp", 5}}), Grant::kControl);
  CHECK(Err(r) == "permission" && Need(r) == "owner", "not another machine's player: %s", json::Dump(r).c_str());
  g_host = true;
  r = Call("player.heal", Args({{"h", "p:6:1"}, {"hp", 5}}), Grant::kControl);
  CHECK(Err(r) == "bad target", "the host passes the gate, but only this machine's player is healed here");
  g_group = false;
  CHECK(Ok(Call("stage.set_time", Args({{"elapsed", 5}}))).Find("elapsed"), "offline again: the test command runs");
  SetOnline({});
}

// ---- 8. order at the drain: commands in arrival order, then the reads of the same drain see them
static void TestOrder() {
  Setup();
  std::vector<std::string> order;
  std::vector<Value> replies(4);
  std::mutex mu;
  auto cb = [&](int i, const char* tag) {
    return [&, i, tag](const Value& v) {
      std::lock_guard<std::mutex> lock(mu);
      replies[i] = v;
      order.push_back(tag);
    };
  };
  // (queued from another thread, as the pipe does; answered at the next drain on this one)
  std::thread t([&] {
    Queue("player.get", Args({{"h", P()}}), Grant::kTest, cb(0, "read"));
    Queue("player.heal", Args({{"h", P()}, {"hp", 20}}), Grant::kTest, cb(1, "heal"));
    Queue("stage.set_time", Args({{"elapsed", 42}}), Grant::kTest, cb(2, "time"));
    Queue("player.heal", Args({{"h", P()}, {"hp", 30}}), Grant::kTest, cb(3, "heal2"));
  });
  t.join();
  CHECK(Calls().empty(), "nothing runs on the queueing thread");
  Drain();
  CHECK(order == std::vector<std::string>({"heal", "time", "heal2", "read"}), "commands in order, then the read");
  const auto calls = Calls();
  CHECK(calls.size() == 2 && calls[0].f1 == 20 && calls[1].f1 == 30 && calls[0].thread == std::this_thread::get_id(),
        "two recoveries, in order, on the drain's thread");
  CHECK(Ok(replies[0]).Find("hp") && Ok(replies[0]).Find("hp")->as_number() == 150,
        "the read of the same drain sees both heals: %s", json::Dump(replies[0]).c_str());
}

// ---- 9. online.members: the fork's member map, characters from the players in the stage
static std::vector<MemberInfo> FakeMembers() {
  MemberInfo a, b;
  a.id = 1, a.xuid = 0x0009000000000001ull, a.local = true, a.host = true, a.slot = 0;
  b.id = 2, b.xuid = 0x0009000000000002ull, b.slot = -1;
  return {a, b};
}
static void TestMembers() {
  Setup();
  SetMembers(&FakeMembers);
  Value r = Call("online.members", Value::Object(), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r).size() == 0, "offline: an empty list: %s", json::Dump(r).c_str());
  SetOnline({[] { return g_group; }, [] { return g_host; }});
  g_group = true;
  g_mem.U32(kPlayer + 0x918, 3);      // (the player's own id field)
  g_mem.U32(kFnCharId, 0x38600005);   // (the image's code, li r3,5; blr: a template's id, never the answer)
  g_mem.U32(kFnCharId + 4, 0x4E800020);
  r = Call("online.members", Value::Object(), Grant::kRead);
  const Value& l = Ok(r);
  CHECK(l.is_array() && l.size() == 2, "two members: %s", json::Dump(r).c_str());
  if (l.size() == 2) {
    CHECK(l[0].Find("id")->as_int() == 1 && l[0].Find("local")->as_bool() && l[0].Find("host")->as_bool() &&
              l[0].Find("seat")->as_int() == 0 && l[0].Find("character")->as_int() == 3 &&
              l[0].Find("h")->as_string() == "p:3:1" && l[0].Find("xuid")->as_string() == "0009000000000001",
          "the local host in seat 0 plays character 3");
    CHECK(l[1].Find("seat")->is_null() && l[1].Find("character")->is_null() && l[1].Find("h")->is_null() &&
              !l[1].Find("local")->as_bool(),
          "a member with no player: seat, h and character null");
  }
  CHECK(Calls().empty(), "a read calls no game function");
  SetOnline({});
}

// ---- 11b. API 7 (T-recomp-fork-api-lobby-loadout): player.loadout (a remote copy too), online.lobby
static void TestApi7() {
  Setup();
  // the local player's Loadout (kEquip) and a guardian soul of index 3, level 2
  for (uint32_t s = 0; s < 15; s++) g_mem.U32(kEquip + 4 * s, s == 2 ? kExtGlyph : kTypes[3] + s);
  g_mem.U32(kPlayer + 0xA88, 3);
  g_mem.U32(kPlayer + 0xA8C, 2);
  Value r = Call("player.loadout", Args({{"h", P()}}), Grant::kRead);
  const Value* slots = Ok(r).Find("slots");
  CHECK(slots && slots->size() == 15 && (*slots)[0].as_number() == kTypes[3] && (*slots)[2].as_number() == kExtGlyph,
        "15 slots, an extension id kept whole: %s", json::Dump(r).c_str());
  const Value* g = Ok(r).Find("guardian");
  CHECK(g && g->Find("index") && g->Find("index")->as_int() == 3 && g->Find("level")->as_int() == 2 &&
            g->Find("item")->as_number() == kTypes[6] + 3,
        "guardian soul index 3 = soul item T[6] + 3: %s", json::Dump(r).c_str());
  // a remote player's copy (kPlayer2): no Loadout yet -> unavailable; none guardian -> null
  g_mem.U32(kPlayer2 + 0x9C8, 0);
  r = Call("player.loadout", Args({{"h", "p:6:1"}}), Grant::kRead);
  CHECK(Err(r) == "unavailable", "a player with no Loadout: unavailable: %s", json::Dump(r).c_str());
  g_mem.Map(kEquip + 0x80, 0x40);
  g_mem.U32(kPlayer2 + 0x9C8, kEquip + 0x80);
  g_mem.U32(kPlayer2 + 0xA88, 0xFFFFFFFFu);
  r = Call("player.loadout", Args({{"h", "p:6:1"}}), Grant::kRead);
  CHECK(Ok(r).Find("slots") && Ok(r).Find("guardian") && Ok(r).Find("guardian")->is_null(),
        "the remote copy: slots, no guardian: %s", json::Dump(r).c_str());
  CHECK(Err(Call("player.loadout", Args({{"h", E()}}), Grant::kRead)) == "kind", "an enemy refused");
  // online.lobby: offline [], then two entries in a group
  SetMembers(&FakeMembers);
  r = Call("online.lobby", Value::Object(), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r).size() == 0, "offline: []: %s", json::Dump(r).c_str());
  SetOnline({[] { return g_group; }, [] { return g_host; }});
  g_group = true;
  r = Call("online.lobby", Value::Object(), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r).size() == 0, "no lobby object: []: %s", json::Dump(r).c_str());
  constexpr uint32_t kLobby = 0x400E0000, kEntries = 0x400E1000;
  g_mem.Map(G(Global::game_data) + 0x4B1C, 4);
  g_mem.U32(G(Global::game_data) + 0x4B1C, kLobby);
  g_mem.Map(kLobby, 0x200);
  g_mem.Map(kEntries, 80);
  g_mem.U32(kLobby + 0x11C, kEntries);
  g_mem.U32(kLobby + 0x120, kEntries + 80);
  g_mem.U8(kEntries + 0, 1), g_mem.U8(kEntries + 1, 12), g_mem.U8(kEntries + 2, 0);
  g_mem.U8(kEntries + 40, 2), g_mem.U8(kEntries + 41, 12), g_mem.U8(kEntries + 42, 1);
  r = Call("online.lobby", Value::Object(), Grant::kRead);
  const Value& l = Ok(r);
  CHECK(l.is_array() && l.size() == 2, "two lobby entries: %s", json::Dump(r).c_str());
  if (l.size() == 2) {
    CHECK(l[0].Find("member")->as_int() == 1 && l[0].Find("character")->as_int() == 12 &&
              l[0].Find("colour")->as_int() == 0 && l[0].Find("local")->as_bool() && l[0].Find("host")->as_bool(),
          "member 1: character 12, colour 0, local host");
    CHECK(l[1].Find("member")->as_int() == 2 && l[1].Find("character")->as_int() == 12 &&
              l[1].Find("colour")->as_int() == 1 && !l[1].Find("local")->as_bool(),
          "member 2: character 12, colour 1, remote");
  }
  {
    // a mod character's pick: the byte 0x20, its number kept beside it (chars/current.h PutWideByte)
    namespace ch = hod::chars;
    const uint32_t run = ch::RunIdAt(300);
    {
      std::lock_guard lock(ch::current_detail::g_mu);
      ch::current_detail::g_bytes[kEntries + 41] = {true, 0, run, ch::kNarrowId};
    }
    g_mem.U8(kEntries + 41, ch::kNarrowId);
    r = Call("online.lobby", Value::Object(), Grant::kRead);
    CHECK(Ok(r).size() == 2 && Ok(r)[0].Find("character")->as_int() == 12 && Ok(r)[1].Find("character")->as_int() == int(run),
          "member 2: a mod character's number: %s", json::Dump(r).c_str());
    ch::ResetCurrent();
  }
  g_mem.U32(kLobby + 0xF0, 0x89ABCDEF);
  r = Call("online.seed", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("seed")->as_int() == 0x89ABCDEFll && !Ok(r).Find("set")->as_bool(), "the seed, not set yet: %s",
        json::Dump(r).c_str());
  g_mem.U8(kLobby + 0xEB, 1);
  CHECK(Ok(Call("online.seed", Value::Object(), Grant::kRead)).Find("set")->as_bool(), "the host's seed is in");
  g_group = false;
  r = Call("online.seed", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("seed")->is_null() && !Ok(r).Find("set")->as_bool(), "no group: no seed");
  g_group = true;
  g_mem.U32(kLobby + 0x120, kEntries + 81);
  r = Call("online.lobby", Value::Object(), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r).size() == 0, "a vector not of 40-byte entries: []");
  for (const FunctionInfo& f : kFunctions) {
    const std::string n = f.name;
    if (n == "player.loadout" || n == "online.lobby") CHECK(f.kind == Kind::kRead && f.since == 7, "%s: read, since 7", f.name);
  }
  g_group = false;
  SetOnline({});
}

// ---- 12. API 6 (T-recomp-fork-uuid-api, T-modloader-openhod-api): ids.*, the Compendium by UUID, enemy UUIDs,
// UUID arguments, mods.loaded, settings.get / set, through fake sources (api_ext.h)
static const char* kUA = "11111111-2222-4333-8444-555555555555";  // record 60 (a mod's enemy)
static const char* kUD = "99999999-2222-4333-8444-555555555555";  // a dormant enemy
static const char* kUI = "aaaaaaaa-2222-4333-8444-555555555555";  // item 41
static const char* kUC = "cccccccc-2222-4333-8444-555555555555";  // character 2
static const char* kUCh = "dddddddd-2222-4333-8444-555555555555";  // chapter 32 (API 21)
static bool IsUuid(const std::string& t) { return t.size() == 36 && t[8] == '-'; }
static std::string Lower(std::string t) {
  for (char& ch : t)
    if (ch >= 'A' && ch <= 'Z') ch = char(ch + 32);
  return t;
}
static int FakeLookup(int kind, const std::string& text, uint32_t* index) {
  if (!IsUuid(text)) return -1;
  const std::string t = Lower(text);
  if (kind == 0 && t == kUA) return *index = 60, 1;
  if (kind == 1 && t == kUI) return *index = 41, 1;
  if (kind == 3 && t == kUC) return *index = 2, 1;
  if (kind == 2 && t == kUCh) return *index = 32, 1;
  return 0;
}
static bool FakeUuidOf(int kind, uint32_t index, std::string* out) {
  if (kind == 0 && index == 60) return *out = kUA, true;
  if (kind == 1 && index == 41) return *out = kUI, true;
  if (kind == 3 && index == 2) return *out = kUC, true;
  if (kind == 2 && index == 32) return *out = kUCh, true;
  return false;
}
static bool FakeCanon(const std::string& text, std::string* out) {
  if (!IsUuid(text)) return false;
  *out = Lower(text);
  return true;
}
static std::vector<IdEntry> FakeList() {
  return {{0, 60, kUA, false}, {1, 41, kUI, false}, {4, 77, "bbbbbbbb-2222-4333-8444-555555555555", true}};
}
static std::vector<BestiaryEntry> FakeBestiary() {
  BestiaryEntry a{kUA, 12, kBestiarySeen | kBestiaryHard, 1700000000, true, 60};
  BestiaryEntry d{kUD, 3, kBestiarySeen, 0, false, 0};
  return {a, d};
}
static int g_record_walks = 0;
static std::vector<std::pair<uint32_t, std::string>> FakeRecords(const GuestRead& read) {
  uint8_t b[1];
  g_record_walks++;
  CHECK(read(kEnemy, b, 1), "the record walk reads guest memory through the API's reader");
  return {{60, "zombie_mod"}, {3, "skeleton"}};
}
static ModsInfo FakeMods() {
  ModsInfo m;
  m.state = "inputs";
  m.features = {"collision_shapes"};
  m.vars = {"HOD_FEATURES"};
  m.hodmods_files = {"modules.txt"};
  m.modules = {"enemy60.dll"};
  m.feature_data = "C:\\kit\\features";
  return m;
}
static std::map<std::string, std::string> g_settings_vals;
static std::vector<SettingInfo> FakeSettingsGet(const std::string& name) {
  std::vector<SettingInfo> out;
  for (const auto& [k, v] : g_settings_vals) {
    if (!name.empty() && k != name && k.rfind(name + ".", 0) != 0) continue;
    SettingInfo i;
    i.name = k;
    i.value = v;
    i.default_value = "false";
    i.layer = "runtime";
    i.mode = k == "harmony.save_location" ? "init_only" : "normal";
    out.push_back(i);
  }
  return out;
}
static int g_settings_changed = 0;
static bool FakeSettingsSet(const std::string& name, const std::string& value, std::string* why) {
  if (!g_settings_vals.count(name)) return *why = "not found", false;
  if (name == "harmony.save_location") return *why = "init only", false;
  if (value != "true" && value != "false") return *why = "not a bool", false;
  g_settings_vals[name] = value;
  return true;
}

static void TestApi6() {
  Setup();
  // no sources: unavailable, never a crash
  SetIdsSource(nullptr);
  SetModsSource(nullptr);
  SetSettingsSource(nullptr);
  CHECK(Err(Call("ids.lookup", Args({{"kind", "enemy"}, {"uuid", kUA}}), Grant::kRead)) == "unavailable",
        "no registry: unavailable");
  CHECK(Err(Call("mods.loaded", Value::Object(), Grant::kRead)) == "unavailable", "no mod host: unavailable");
  CHECK(Err(Call("settings.get", Value::Object(), Grant::kRead)) == "unavailable", "no settings: unavailable");
  Value r = Call("save.owned", Args({{"item", kUI}}), Grant::kRead);
  CHECK(Err(r) == "unavailable", "a UUID argument with no registry: unavailable: %s", json::Dump(r).c_str());
  r = Call("save.owned", Args({{"item", 41}}), Grant::kRead);
  CHECK(Err(r).empty(), "a number still works with no registry: %s", json::Dump(r).c_str());

  static IdsSource src;
  src.lookup = &FakeLookup;
  src.uuid_of = &FakeUuidOf;
  src.canon = &FakeCanon;
  src.list = &FakeList;
  src.hash = [] { return uint64_t(0x0123456789ABCDEFull); };
  src.records_known = [] { return true; };
  src.conflicts = [] { return std::vector<std::string>{"two UUIDs on enemy 61"}; };
  src.bestiary = &FakeBestiary;
  src.dormant_items = [] { return size_t(2); };
  src.dormant_equips = [] { return size_t(1); };
  src.records = &FakeRecords;
  SetIdsSource(&src);

  // ids.*
  r = Call("ids.lookup", Args({{"kind", "enemy"}, {"uuid", kUA}}), Grant::kRead);
  CHECK(Ok(r).as_int() == 60, "ids.lookup enemy: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("ids.lookup", Args({{"kind", "enemy"}, {"uuid", kUD}}), Grant::kRead)).is_null(), "dormant: null");
  CHECK(Err(Call("ids.lookup", Args({{"kind", "enemy"}, {"uuid", "nope"}}), Grant::kRead)) == "bad args",
        "bad text: bad args");
  CHECK(Err(Call("ids.lookup", Args({{"kind", "monster"}, {"uuid", kUA}}), Grant::kRead)) == "bad args",
        "an unknown kind: bad args");
  CHECK(Ok(Call("ids.uuid", Args({{"kind", "enemy"}, {"index", 60}}), Grant::kRead)).as_string() == kUA, "ids.uuid");
  CHECK(Ok(Call("ids.uuid", Args({{"kind", "enemy"}, {"index", 61}}), Grant::kRead)).is_null(), "ids.uuid none: null");
  r = Call("ids.list", Args({{"kind", "package"}}), Grant::kRead);
  CHECK(Ok(r).size() == 1 && Ok(r)[0].Find("index")->as_int() == 77 && Ok(r)[0].Find("unstable")->as_bool(),
        "ids.list one kind: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("ids.list", Value::Object(), Grant::kRead)).size() == 3, "ids.list all");
  r = Call("ids.table_hash", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("hash")->as_string() == "0123456789abcdef" && Ok(r).Find("records_known")->as_bool(),
        "ids.table_hash: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("ids.conflicts", Value::Object(), Grant::kRead)).size() == 1, "ids.conflicts");

  // the Compendium
  r = Call("save.bestiary", Value::Object(), Grant::kRead);
  const Value& b = Ok(r);
  CHECK(b.size() == 2, "two entries: %s", json::Dump(r).c_str());
  if (b.size() == 2) {
    CHECK(b[0].Find("record")->as_int() == 60 && b[0].Find("name")->as_string() == "zombie_mod" &&
              b[0].Find("kills")->as_int() == 12 && b[0].Find("seen")->as_bool() && b[0].Find("hard")->as_bool() &&
              !b[0].Find("dormant")->as_bool(),
          "resolved entry: record, name, kills, flags");
    CHECK(b[1].Find("record")->is_null() && b[1].Find("name")->is_null() && b[1].Find("dormant")->as_bool(),
          "dormant entry: no record");
  }
  CHECK(Ok(Call("save.kills", Args({{"enemy", kUA}}), Grant::kRead)).as_int() == 12, "kills by UUID");
  std::string upper = kUA;
  for (char& ch : upper) ch = char(std::toupper(static_cast<unsigned char>(ch)));
  CHECK(Ok(Call("save.kills", Args({{"enemy", upper}}), Grant::kRead)).as_int() == 12, "kills by UUID, any case");
  CHECK(Ok(Call("save.kills", Args({{"enemy", 60}}), Grant::kRead)).as_int() == 12, "kills by record (its UUID)");
  CHECK(Ok(Call("save.kills", Args({{"enemy", kUD}}), Grant::kRead)).as_int() == 3, "kills of a dormant UUID");
  g_mem.U32(SaveAt(0x3700 + 4 * 3), 7);
  CHECK(Ok(Call("save.kills", Args({{"enemy", 3}}), Grant::kRead)).as_int() == 7,
        "a record with no UUID entry: the stock array");
  CHECK(Ok(Call("save.kills", Args({{"enemy", 300}}), Grant::kRead)).as_int() == 0, "past 256, no entry: 0");
  CHECK(Err(Call("save.kills", Args({{"enemy", "x"}}), Grant::kRead)) == "bad args", "bad text: bad args");
  CHECK(Err(Call("save.kills", Args({{"enemy", true}}), Grant::kRead)) == "bad args", "a bool: bad args (type id)");
  r = Call("save.dormant", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("enemies")->size() == 1 && Ok(r).Find("items")->as_int() == 2 && Ok(r).Find("equips")->as_int() == 1,
        "save.dormant: %s", json::Dump(r).c_str());

  // enemy UUIDs in entity.get and enemies
  g_mem.U32(kEnemy + 0xC0, kEnemy + 0x200);
  const char name[] = "zombie_mod";
  for (uint32_t i = 0; i < sizeof name; i++) g_mem.U8(kEnemy + 0x200 + 0x50 + i, uint8_t(name[i]));
  r = Call("entity.get", Args({{"h", E()}}), Grant::kRead);
  CHECK(Ok(r).Find("uuid") && Ok(r).Find("uuid")->as_string() == kUA && Ok(r).Find("record")->as_int() == 60,
        "entity.get: the enemy's record and UUID: %s", json::Dump(r).c_str());
  // API 31: the size and grab state (null without a source; from EnemyGrabSource with one)
  CHECK(Ok(r).Find("size")->is_null() && Ok(r).Find("box")->is_null() && Ok(r).Find("held")->is_null() &&
            Ok(r).Find("grabbable")->is_null() && Ok(r).Find("grab_allow")->is_null(),
        "entity.get without a grab source: null: %s", json::Dump(r).c_str());
  {
    static uint32_t s_asked = 0;
    static int s_held = 0;
    static const EnemyGrabSource kGrab{[](uint32_t obj, EnemyGrabInfo* g) {
      s_asked = obj;
      g->has_size = true, g->w = 24, g->h = 40;
      g->has_box = true, g->l = 88, g->t = 60, g->r = 112, g->b = 100;
      g->grabbable = s_held == 0, g->why = s_held ? "held" : "";
      g->allow = "yes", g->held = s_held, g->holder = s_held ? 0x00020003u : 0, g->remote = s_held == 2;
      return true;
    }};
    SetEnemyGrabSource(&kGrab);
    r = Call("entity.get", Args({{"h", E()}}), Grant::kRead);
    const Value* size = Ok(r).Find("size");
    const Value* box = Ok(r).Find("box");
    CHECK(s_asked == kEnemy && size && size->size() == 2 && (*size)[1].as_number() == 40 && box && box->size() == 4 &&
              (*box)[2].as_number() == 112 && Ok(r).Find("grabbable")->as_bool() && Ok(r).Find("grab_why")->is_null() &&
              Ok(r).Find("grab_allow")->as_string() == "yes" && Ok(r).Find("held")->is_null() &&
              Ok(r).Find("holder")->is_null() && Ok(r).Find("held_remote")->is_null(),
          "entity.get: a free enemy's size, box and switch: %s", json::Dump(r).c_str());
    s_held = 1;
    r = Call("entity.get", Args({{"h", E()}, {"fields", Value::Array().Push("held").Push("holder").Push("grab_why")}}),
             Grant::kRead);
    CHECK(Ok(r).Find("held")->as_string() == "held" && Ok(r).Find("holder")->as_string() == "p:3:2" &&
              Ok(r).Find("grab_why")->as_string() == "held" && !Ok(r).Find("x"),
          "entity.get: held, by whom (fields picks them): %s", json::Dump(r).c_str());
    s_held = 2;
    r = Call("entity.get", Args({{"h", E()}}), Grant::kRead);
    CHECK(Ok(r).Find("held")->as_string() == "thrown" && Ok(r).Find("held_remote")->as_bool(),
          "entity.get: thrown by another PC's player: %s", json::Dump(r).c_str());
    SetEnemyGrabSource(nullptr);
  }
  r = Call("enemies", Value::Object(), Grant::kRead);
  CHECK(Ok(r).size() >= 1 && Ok(r)[0].Find("uuid")->as_string() == kUA, "enemies: uuid: %s", json::Dump(r).c_str());
  // (the record map is walked once an answer, however many enemies it has)
  {
    const uint32_t spare = kTable + 16 * 7;
    const uint32_t was_h = g_mem.Get32(spare), was_o = g_mem.Get32(spare + 4), h2 = 0x00070007u;
    constexpr uint32_t kTwin = 0x40A00000;
    g_mem.Map(kTwin, 0x400);
    g_mem.U32(kTwin + 4, h2), g_mem.U32(kTwin + 8, 4), g_mem.U32(kTwin + 0xC0, kEnemy + 0x200);
    g_mem.U32(spare, h2), g_mem.U32(spare + 4, kTwin);
    g_record_walks = 0;
    r = Call("stage.enemies", Args({{"ids", true}}), Grant::kRead);
    CHECK(Ok(r).Find("enemies")->size() >= 2 && (*Ok(r).Find("enemies"))[1].Find("record")->as_int() == 60 && g_record_walks == 1,
          "stage.enemies with ids: %d walks: %s", g_record_walks, json::Dump(r).c_str());
    g_mem.U32(spare, was_h), g_mem.U32(spare + 4, was_o);
  }

  // UUID arguments
  g_mem.U8(SaveAt(0x3E8 + 41), 0x30);
  r = Call("save.owned", Args({{"item", kUI}}), Grant::kRead);
  CHECK(Ok(r).as_int() == 0x30, "save.owned by UUID: %s", json::Dump(r).c_str());
  r = Call("save.owned", Args({{"item", kUD}}), Grant::kRead);
  CHECK(Err(r) == "dormant", "save.owned by a UUID not installed: dormant: %s", json::Dump(r).c_str());
  r = Call("save.equipment", Args({{"character", kUC}}), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r).size() == 15, "save.equipment by UUID: %s", json::Dump(r).c_str());

  // API 21: every item, character and chapter argument takes a UUID, and answers carry one beside the number
  g_mem.U32(SaveAt(0x28 + 1 * 60 + 3 * 4), 41);
  r = Call("save.equipment", Args({{"character", kUC}, {"uuids", true}}), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r).size() == 15 && Ok(r)[3].Find("item")->as_int() == 41 &&
            Ok(r)[3].Find("item_uuid")->as_string() == kUI && Ok(r)[0].Find("item_uuid")->is_null(),
        "save.equipment with uuids: {item, item_uuid} per slot: %s", json::Dump(r).c_str());
  r = Call("save.equipment", Args({{"character", 2}}), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r)[3].as_int() == 41, "save.equipment without uuids: numbers as before: %s", json::Dump(r).c_str());
  r = Call("save.set_cleared", Args({{"chapter", kUCh}, {"difficulty", 0}, {"cleared", true}}));
  CHECK(Err(r).empty() && g_mem.Get8(SaveAt(0x36BC + 31 * 2)) == 1, "save.set_cleared by a chapter's UUID: %s", json::Dump(r).c_str());
  r = Call("save.cleared", Args({{"chapter", kUCh}, {"difficulty", 0}}), Grant::kRead);
  CHECK(Ok(r).as_int() == 1, "save.cleared by a chapter's UUID: %s", json::Dump(r).c_str());
  r = Call("save.cleared", Args({{"chapter", 32}}), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r)[0].as_int() == 1, "save.cleared by number as before: %s", json::Dump(r).c_str());
  CHECK(Err(Call("save.cleared", Args({{"chapter", kUD}}), Grant::kRead)) == "dormant", "save.cleared: a UUID not installed: dormant");
  CHECK(Err(Call("save.set_cleared", Args({{"chapter", 33}, {"difficulty", 0}, {"cleared", true}}))) == "bad args",
        "save.set_cleared: chapter 33 refused");
  // API 28: the chapters past 32, where the game has a store of them (chapters.h)
  {
    static uint8_t store[99 - 32][2];
    static const ChapterClears clears{[] { return 99u; }, [](uint32_t ch, uint32_t d) { return store[ch - 33][d]; },
                                      [](uint32_t ch, uint32_t d, uint8_t v) { store[ch - 33][d] = v; }};
    SetChapterClears(&clears);
    r = Call("save.set_cleared", Args({{"chapter", 33}, {"difficulty", 1}, {"cleared", true}}));
    CHECK(Ok(r).Find("was")->as_int() == 0 && store[0][1] == 1, "save.set_cleared: chapter 33: %s", json::Dump(r).c_str());
    r = Call("save.cleared", Args({{"chapter", 33}}), Grant::kRead);
    CHECK(Ok(r)[0].as_int() == 0 && Ok(r)[1].as_int() == 1, "save.cleared: chapter 33: %s", json::Dump(r).c_str());
    CHECK(Ok(Call("save.cleared", Value::Object(), Grant::kRead)).size() == 32, "save.cleared without from: 32 as before");
    r = Call("save.cleared", Args({{"from", 1}}), Grant::kRead);
    const Value* list = Ok(r).Find("chapters");
    CHECK(list && list->size() == 99 && Ok(r).Find("next")->is_null() && (*list)[32].Find("chapter")->as_int() == 33 &&
              (*(*list)[32].Find("cleared"))[1].as_int() == 1 && (*list)[31].Find("chapter_uuid")->as_string() == kUCh,
          "save.cleared with from: every chapter: %s", json::Dump(r).c_str());
    r = Call("save.cleared", Args({{"from", 33}, {"difficulty", 1}}), Grant::kRead);
    CHECK(Ok(r).Find("chapters")->size() == 67 && (*Ok(r).Find("chapters"))[0].Find("cleared")->as_int() == 1,
          "save.cleared from 33, Hard: %s", json::Dump(r).c_str());
    CHECK(Err(Call("save.cleared", Args({{"chapter", 100}}), Grant::kRead)) == "range", "save.cleared: chapter 100 refused");
    SetChapterClears(nullptr);
  }
  r = Call("save.mastery", Args({{"character", kUC}, {"item", kUI}}), Grant::kRead);
  const Value by_number = Call("save.mastery", Args({{"character", 2}, {"item", 41}}), Grant::kRead);
  CHECK(Err(r).empty() && json::Dump(Ok(r)) == json::Dump(Ok(by_number)), "save.mastery by UUIDs = by numbers: %s", json::Dump(r).c_str());
  r = Call("save.set_equipment", Args({{"character", kUC}, {"slot", 3}, {"item", kUI}}));
  CHECK(Err(r).empty() && Ok(r).Find("via") && Ok(r).Find("via")->as_string() == "save",
        "save.set_equipment by UUIDs: %s", json::Dump(r).c_str());
  CHECK(Err(Call("save.set_equipment", Args({{"character", kUC}, {"slot", 3}, {"item", kUD}}))) == "dormant",
        "save.set_equipment: an item UUID not installed: dormant");
  CHECK(Err(Call("save.give", Args({{"item", kUD}, {"n", 1}}))) == "dormant", "save.give: dormant UUID refused before the stage check");
  ClearCalls();  // (the set_equipment above called the game's equip check: the next check is about the API 6 reads)
  CHECK(Ok(Call("stage.manager", Value::Object(), Grant::kRead)).Find("chapter") &&
            Ok(Call("stage.manager", Value::Object(), Grant::kRead)).Find("chapter_uuid"),
        "stage.manager answers chapter and chapter_uuid (API 21)");
  g_mem.U32(kPlayer + 0x918, 2);
  r = Call("player.get", Args({{"h", P()}}), Grant::kRead);
  CHECK(Ok(r).Find("character")->as_int() == 2 && Ok(r).Find("character_uuid")->as_string() == kUC,
        "player.get answers character and character_uuid (API 21): %s", json::Dump(r).c_str());

  // mods.loaded
  SetModsSource(&FakeMods);
  r = Call("mods.loaded", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("feature_data")->as_string() == "C:\\kit\\features", "the kinds folder");
  CHECK(Ok(r).Find("state")->as_string() == "inputs" && Ok(r).Find("modules")->size() == 1 &&
            Ok(r).Find("packages")->size() == 1 && Ok(r).Find("packages")->operator[](0).Find("number")->as_int() == 77,
        "mods.loaded: %s", json::Dump(r).c_str());

  // settings
  static const SettingsSource ss{&FakeSettingsGet, &FakeSettingsSet, [] { ++g_settings_changed; }};
  g_settings_vals = {{"harmony.show_fps", "false"}, {"harmony.save_location", "documents"}, {"remap.a", "A"}};
  SetSettingsSource(&ss);
  CHECK(Ok(Call("settings.get", Value::Object(), Grant::kRead)).size() == 3, "settings.get all");
  CHECK(Ok(Call("settings.get", Args({{"name", "harmony"}}), Grant::kRead)).size() == 2, "settings.get a scope");
  r = Call("settings.set", Args({{"name", "harmony.show_fps"}, {"value", "true"}}), Grant::kRead);
  CHECK(Err(r) == "permission", "settings.set needs control");
  r = Call("settings.set", Args({{"name", "harmony.show_fps"}, {"value", "true"}}), Grant::kControl);
  CHECK(Ok(r).Find("value")->as_string() == "true" && g_settings_vals["harmony.show_fps"] == "true",
        "settings.set: %s", json::Dump(r).c_str());
  CHECK(g_settings_changed == 1, "settings.set: the game's FPS line follows (B-fork-fps-line-live-setting): %d", g_settings_changed);
  CHECK(Err(Call("settings.set", Args({{"name", "harmony.nope"}, {"value", "1"}}), Grant::kControl)) == "not found",
        "an unknown name: not found");
  r = Call("settings.set", Args({{"name", "harmony.save_location"}, {"value", "install"}}), Grant::kControl);
  CHECK(Err(r) == "refused" && g_settings_vals["harmony.save_location"] == "documents", "init only: refused");
  CHECK(g_settings_changed == 1, "a refused set changes nothing");
  CHECK(Err(Call("settings.set", Args({{"name", "show_fps"}, {"value", "true"}}), Grant::kControl)) == "bad args",
        "a name with no scope: bad args");
  SetOnline({[] { return g_group; }, [] { return g_host; }});
  g_group = true;
  r = Call("settings.set", Args({{"name", "harmony.show_fps"}, {"value", "false"}}), Grant::kControl);
  CHECK(Err(r).empty(), "settings.set runs in an online group as a guest (online any): %s", json::Dump(r).c_str());
  SetOnline({});
  // stage.list: the stage manager's chapter list (+0xCC / +0xD0, entry +0 chapter, +0x10 name)
  g_mem.Map(kStageMgr + 0x800, 0x200);
  g_mem.U32(kStageMgr + 0xCC, kStageMgr + 0x800);
  g_mem.U32(kStageMgr + 0xD0, kStageMgr + 0x808);
  for (uint32_t i = 0; i < 2; i++) {
    const uint32_t e = kStageMgr + 0x840 + i * 0x40;
    g_mem.U32(kStageMgr + 0x800 + i * 4, e);
    g_mem.U32(e, i ? 32 : 1);
    g_mem.U32(e + 0x10, e + 0x20);
    const char* nm = i ? "stage31_99" : "stage00";
    for (uint32_t k = 0; nm[k]; k++) g_mem.U8(e + 0x20 + k, uint8_t(nm[k]));
  }
  r = Call("stage.list", Value::Object(), Grant::kRead);
  CHECK(Ok(r).size() == 2 && Ok(r)[1].Find("chapter")->as_int() == 32 &&
            Ok(r)[1].Find("stage")->as_string() == "stage31_99" && Ok(r)[0].Find("stage")->as_string() == "stage00",
        "stage.list: %s", json::Dump(r).c_str());
  CHECK(Ok(r)[1].Find("chapter_uuid")->as_string() == kUCh && Ok(r)[0].Find("chapter_uuid")->is_null(),
        "stage.list: a chapter_uuid beside each chapter: %s", json::Dump(r).c_str());
  g_mem.U32(kStageMgr + 0xD0, kStageMgr + 0x806);
  CHECK(Err(Call("stage.list", Value::Object(), Grant::kRead)) == "unavailable", "a torn list: unavailable");
  {   // (T-recomp-fork-nolimit-script-tables f: a list longer than the old 256 is read whole; stage.chapter at its end)
    const uint32_t kL = kStageMgr + 0x10000, kN = 300;
    g_mem.Map(kL, 0x8000);
    g_mem.U32(kStageMgr + 0xCC, kL);
    g_mem.U32(kStageMgr + 0xD0, kL + 4 * kN);
    for (uint32_t i = 0; i < kN; i++) {
      const uint32_t e = kL + 0x800 + i * 0x18;
      g_mem.U32(kL + 4 * i, e);
      g_mem.U32(e, 100 + i);
      g_mem.U32(e + 0x10, e + 0x14);
      g_mem.U8(e + 0x14, uint8_t('a' + i % 26));
    }
    r = Call("stage.list", Value::Object(), Grant::kRead);
    CHECK(Ok(r).size() == kN && Ok(r)[kN - 1].Find("chapter")->as_int() == 100 + kN - 1,
          "stage.list: a list of %u entries read whole (%zu)", kN, Ok(r).size());
    Ctx sc{&g_model};
    CHECK(StageChapterAt(sc, kN - 1).value_or(0) == 100 + kN - 1 && !StageChapterAt(sc, kN), "StageChapterAt: past 256, to the list's end");
    g_mem.U32(kStageMgr + 0xD0, kL + 0x8000 + 0x100);   // (an end past readable memory: torn)
    CHECK(Err(Call("stage.list", Value::Object(), Grant::kRead)) == "unavailable" && !StageChapterAt(sc, 0), "an end past readable memory: unavailable");
  }
  g_mem.U32(G(Global::stage_manager), 0);
  CHECK(Ok(Call("stage.list", Value::Object(), Grant::kRead)).size() == 0, "no stage manager: []");
  CHECK(Calls().empty(), "API 6 calls no game function");
  SetIdsSource(nullptr);
  SetModsSource(nullptr);
  SetSettingsSource(nullptr);
}

// ---- API 9 (T-sense-fork-char-select-menu): menu.screen, menu.char_select
static std::vector<SelectRowInfo> g_sel_rows;
static uint32_t g_sel_obj = 0, g_notice_seq = 0;
static bool FakeSelectRows(uint32_t obj, std::vector<SelectRowInfo>* rows, bool* identity) {
  if (obj != g_sel_obj) return false;
  *rows = g_sel_rows;
  *identity = false;
  return true;
}
static uint32_t FakeNotice(std::string* text) {
  *text = g_notice_seq ? "Four mod characters are in use already: this one can't be picked now" : "";
  return g_notice_seq;
}

static void TestApi9() {
  Setup();
  constexpr uint32_t kUi = 0x40100000, kBook = 0x40101000, kPage = 0x40102000, kData = 0x40103000,
                     kWin = 0x40104000;
  g_mem.Map(kUi, 0x10);
  g_mem.Map(kBook, 0x400);
  g_mem.Map(kPage, 0x100);
  g_mem.Map(kData, 0x200);
  g_mem.Map(kWin, 0x100);
  // in a stage (presence 4), no book page, no START window noted: sysmenu null
  uiwin::NoteStartWindow(0);
  Value r = Call("menu.screen", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("in_stage") && Ok(r).Find("in_stage")->as_bool() && Ok(r).Find("sysmenu")->is_null() &&
            Ok(r).Find("page")->is_null(), "menu.screen with no menu: %s", json::Dump(r).c_str());
  // the START window: vtable, +0x0C 3 open, +0x70 cursor 5, +0x7C 6 rows
  g_mem.U32(kWin, uiwin::kStartWindowVtable);
  g_mem.U32(kWin + 0x0C, 3);
  g_mem.U32(kWin + 0x70, 5);
  g_mem.U32(kWin + 0x7C, 6);
  uiwin::NoteStartWindow(kWin);
  r = Call("menu.screen", Value::Object(), Grant::kRead);
  const Value* sys = Ok(r).Find("sysmenu");
  CHECK(sys && sys->is_object() && sys->Find("open")->as_bool() && sys->Find("cursor")->as_int() == 5 &&
            sys->Find("rows")->as_int() == 6, "menu.screen sysmenu: %s", json::Dump(r).c_str());
  g_mem.U32(kWin, 0x821F4128);   // (a freed object whose memory another window took)
  CHECK(Ok(Call("menu.screen", Value::Object(), Grant::kRead)).Find("sysmenu")->is_null(), "another vtable: null");
  g_mem.U32(kWin, uiwin::kStartWindowVtable);
  g_mem.U8(G(Global::game_data) + 0x1013, 3);   // (single player menus: no stage, no START window)
  CHECK(Ok(Call("menu.screen", Value::Object(), Grant::kRead)).Find("sysmenu")->is_null(), "outside a stage: null");
  // the book: slot 1's page, type 40 (single player), cursor word +80
  g_mem.U32(G(Global::ui_holder), kUi);
  g_mem.U32(kUi, kBook);
  g_mem.U8(kBook + 0x394, 5);
  g_mem.U32(kBook + 0x340, 1);
  g_mem.U32(kBook + 0x320 + 8, kPage);
  g_mem.U32(kPage + 0x80, 40);
  g_mem.U32(kPage + 0x88, 40);
  g_mem.U32(kPage + 0x9C, kData);
  g_mem.U32(kData + 0x50, 2);
  r = Call("menu.screen", Value::Object(), Grant::kRead);
  const Value* pg = Ok(r).Find("page");
  CHECK(Ok(r).Find("book")->as_string() == "open" && pg && pg->is_object() && pg->Find("type")->as_int() == 40 &&
            pg->Find("cursor")->as_int() == 2 && Ok(r).Find("presence")->as_int() == 3,
        "menu.screen page 40: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("menu.char_select", Value::Object(), Grant::kRead)).is_null(), "char_select off its page: null");
  CHECK(pg->Find("state")->is_null() && pg->Find("box")->is_null(), "page 40: no state word, no box");
  {  // (API 32) the main menu (39): its state word, and its own message box, which the msgbox global doesn't show
    constexpr uint32_t kBox = 0x40105000, kWords = 0x40106000;
    g_mem.Map(kBox, 0x10);
    g_mem.Map(kWords, 0x40);
    const auto msgbox = [] { return Ok(Call("game.scene", Value::Object(), Grant::kRead)).Find("msgbox")->as_int(); };
    const int64_t before = msgbox();
    CHECK(before != -2, "no message box");
    g_mem.U32(kPage + 0x80, 39);
    g_mem.U32(kData + 100, 1);
    g_mem.U32(kBox, kWords);
    g_mem.U32(kWords, 609);
    g_mem.U32(kWords + 24, 2);
    g_mem.U32(kData + 112, 5);
    const Value none = Ok(Call("menu.screen", Value::Object(), Grant::kRead));
    CHECK(none.Find("page")->Find("state")->as_int() == 1 && none.Find("page")->Find("box")->is_null() &&
              !none.Find("msgbox")->as_bool() && msgbox() == before, "the main menu without its box: %s", json::Dump(none).c_str());
    g_mem.U32(kData + 100, 3);   // (the state is set, the box not made: none)
    CHECK(Ok(Call("menu.screen", Value::Object(), Grant::kRead)).Find("page")->Find("box")->is_null() && msgbox() == before,
          "state 3 without a box: none");
    g_mem.U32(kData + 108, kBox);
    const Value up = Ok(Call("menu.screen", Value::Object(), Grant::kRead));
    const Value* box = up.Find("page")->Find("box");
    CHECK(up.Find("page")->Find("state")->as_int() == 3 && box->is_object() && box->Find("text")->as_int() == 609 &&
              box->Find("kind")->as_int() == 2 && box->Find("next")->as_int() == 5 && up.Find("msgbox")->as_bool() && msgbox() == -2,
          "the main menu's box: %s", json::Dump(up).c_str());
    g_mem.U32(kPage + 0x80, 40);   // (the same words on another page mean something else)
    CHECK(Ok(Call("menu.screen", Value::Object(), Grant::kRead)).Find("page")->Find("box")->is_null() && msgbox() == before,
          "another page: no box");
    g_mem.U32(kData + 100, 0), g_mem.U32(kData + 108, 0), g_mem.U32(kData + 112, 0);
  }
  g_mem.U32(kPage + 0x80, 41);   // (a page type with no known cursor word)
  r = Call("menu.screen", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("page")->Find("cursor")->is_null(), "an unknown page's cursor: null");
  // Character Select (type 30): +312 cursor, +316 count, +320 top, +328 colour, +348 state
  g_mem.U32(kPage + 0x80, 30);
  g_mem.U32(kData + 312, 13);
  g_mem.U32(kData + 316, 14);
  g_mem.U32(kData + 320, 12);
  g_mem.U32(kData + 328, 2);
  g_mem.U32(kData + 348, 1);
  CHECK(Ok(Call("menu.screen", Value::Object(), Grant::kRead)).Find("page")->Find("cursor")->as_int() == 13,
        "menu.screen on the select: its cursor");
  r = Call("menu.char_select", Value::Object(), Grant::kRead);
  CHECK(Ok(r).is_object() && Ok(r).Find("cursor")->as_int() == 13 && Ok(r).Find("count")->as_int() == 14 &&
            Ok(r).Find("state")->as_string() == "colour" && Ok(r).Find("rows")->is_null() &&
            Ok(r).Find("notice")->is_null(), "menu.char_select with no source: %s", json::Dump(r).c_str());
  static const MenuSource ms{&FakeSelectRows, &FakeNotice};
  SetMenuSource(&ms);
  g_sel_obj = kData;
  g_sel_rows.clear();
  for (uint32_t i = 0; i < 14; i++) {
    SelectRowInfo ri;
    ri.official = i < 11;
    ri.name = i < 11 ? "Official" : "Mod";
    ri.uuid = i < 11 ? "" : "11111111-2222-4333-8444-55555555555" + std::to_string(i % 10);
    ri.loaded = i < 12;
    ri.run = ri.loaded ? i + 1 : 0;
    g_sel_rows.push_back(ri);
  }
  g_notice_seq = 2;
  r = Call("menu.char_select", Value::Object(), Grant::kRead);
  const Value& o = Ok(r);
  CHECK(o.Find("rows")->size() == 14 && (*o.Find("rows"))[13].Find("loaded")->as_bool() == false &&
            (*o.Find("rows"))[13].Find("run")->is_null() && (*o.Find("rows"))[0].Find("uuid")->is_null() &&
            (*o.Find("rows"))[11].Find("run")->as_int() == 12 && !o.Find("identity")->as_bool(),
        "menu.char_select rows: %s", json::Dump(r).c_str());
  const Value* vis = o.Find("visible");
  CHECK(vis && vis->size() == 3 && (*vis)[0].as_int() == 12 && (*vis)[1].as_int() == 13 && (*vis)[2].as_int() == 0,
        "visible rows wrap: %s", json::Dump(*vis).c_str());
  CHECK(o.Find("notice")->Find("seq")->as_int() == 2, "the last notice: %s", json::Dump(r).c_str());
  g_sel_obj = 0;   // (no session for this object)
  CHECK(Ok(Call("menu.char_select", Value::Object(), Grant::kRead)).Find("rows")->is_null(), "no session: rows null");
  CHECK(Calls().empty(), "API 9 calls no game function");
  SetMenuSource(nullptr);
  uiwin::NoteStartWindow(0);
}

// ---- API 22 (T-sense-openhod-api): menu.screen's online pages, Create Team form, lobby choice and chat wheel
static void TestApi22Menus() {
  Setup();
  constexpr uint32_t kUi = 0x40110000, kBook = 0x40111000, kPage = 0x40112000, kData = 0x40113000,
                     kLob = 0x40114000, kList = 0x40116000, kWm = 0x40117000;
  g_mem.Map(kUi, 0x10);
  g_mem.Map(kBook, 0x400);
  g_mem.Map(kPage, 0x100);
  g_mem.Map(kData, 0x200);
  g_mem.Map(kLob, 0x1000);
  g_mem.Map(kList, 0x100);
  g_mem.Map(kWm, 0x1000);
  uiwin::NoteStartWindow(0);
  auto screen = [] { return Call("menu.screen", Value::Object(), Grant::kRead); };
  // the wheel: player +0xBA4's handle, found in the window manager's second map (its first has another window)
  const uint32_t wm = kWm + 0x10, h1 = kWm + 0x100, h2 = kWm + 0x140, n1 = kWm + 0x180, n2 = kWm + 0x1C0,
                 n3 = kWm + 0x200, win = kWm + 0x240, wd = kWm + 0x280;
  g_mem.Map(0x8291D9D8, 4);
  g_mem.U32(0x8291D9D8, kWm);
  g_mem.U32(kWm, wm);
  g_mem.U32(wm + 12, h1);
  g_mem.U32(wm + 24, h2);
  auto node = [](uint32_t n, uint32_t l, uint32_t r, uint32_t key, uint32_t w, uint8_t nil) {
    g_mem.U32(n, l);
    g_mem.U32(n + 8, r);
    g_mem.U32(n + 12, key);
    g_mem.U32(n + 16, w);
    g_mem.U8(n + 21, nil);
  };
  node(h1, n1, n1, 0, 0, 1);
  g_mem.U32(h1 + 4, n1);
  node(n1, h1, h1, 7, 0x11111111, 0);
  node(h2, n3, n2, 0, 0, 1);
  g_mem.U32(h2 + 4, n2);
  node(n2, n3, h2, 90, 0x22222222, 0);
  node(n3, h2, h2, 42, win, 0);
  g_mem.Map(kPlayer + 0xBA4, 4);
  g_mem.U32(kPlayer + 0xBA4, 42);
  g_mem.U32(win, 0x821F44E0);
  g_mem.U32(win + 12, wd);
  g_mem.U32(wd + 0x3C, 4);
  g_mem.F32(wd + 0x40, -1.0f);
  g_mem.U8(wd + 0x4D, 1);
  Value r = screen();
  const Value* w = Ok(r).Find("wheel");
  CHECK(w && w->is_object() && !w->Find("open")->as_bool() && w->Find("selection")->is_null() &&
            !w->Find("closing")->as_bool(), "the wheel closed: no selection: %s", json::Dump(r).c_str());
  g_mem.F32(wd + 0x40, 0.5f);
  g_mem.U8(wd + 0x4D, 0);
  g_mem.U32(wd + 0x3C, 7);
  r = screen();
  w = Ok(r).Find("wheel");
  CHECK(w->Find("open")->as_bool() && w->Find("selection")->as_int() == 7 && !w->Find("closing")->as_bool(),
        "the wheel open on 7: %s", json::Dump(r).c_str());
  g_mem.U32(win, 0x821F4108);
  CHECK(Ok(screen()).Find("wheel")->is_null(), "another window behind the handle: null");
  g_mem.U32(win, 0x821F44E0);
  g_mem.U32(kPlayer + 0xBA4, 43);
  CHECK(Ok(screen()).Find("wheel")->is_null(), "a handle in neither map: null");
  g_mem.U32(kPlayer + 0xBA4, 42);
  node(n2, n2, n2, 90, 0, 0);   // (a torn tree that points to itself ends too)
  CHECK(Ok(screen()).Find("wheel")->is_null(), "a looping tree: null");
  // the menus: the Create Team form over the stage list (chapters 1, 3, 22)
  g_mem.U8(G(Global::game_data) + 0x1013, 7);
  g_mem.U32(G(Global::ui_holder), kUi);
  g_mem.U32(kUi, kBook);
  g_mem.U8(kBook + 0x394, 5);
  g_mem.U32(kBook + 0x340, 0);
  g_mem.U32(kBook + 0x320, kPage);
  g_mem.U32(kPage + 0x9C, kData);
  g_mem.U32(kStageMgr + 0xCC, kList);
  g_mem.U32(kStageMgr + 0xD0, kList + 12);
  const uint32_t ch[3] = {1, 3, 22};
  for (uint32_t i = 0; i < 3; i++) {
    g_mem.U32(kList + 4 * i, kList + 0x20 + 0x20 * i);
    g_mem.U32(kList + 0x20 + 0x20 * i, ch[i]);
  }
  auto page = [&](uint32_t type) {
    g_mem.U32(kPage + 0x80, type);
    return screen();
  };
  const uint32_t at[][2] = {{2, 0x38}, {3, 0x3C}, {7, 0x80}, {14, 0x50}, {6, 0x5C}, {48, 0x34}, {52, 0x44}, {56, 0x44}};
  for (const auto& x : at) {
    for (const auto& y : at) g_mem.U32(kData + y[1], 9);
    g_mem.U32(kData + 0x58, 0);
    g_mem.U32(kData + x[1], 2);
    r = page(x[0]);
    CHECK(Ok(r).Find("page")->Find("cursor")->as_int() == 2, "page %u's cursor: %s", x[0], json::Dump(r).c_str());
    CHECK(Ok(r).Find("page")->Find("form")->is_null() == (x[0] != 7), "page %u: form", x[0]);
    CHECK(Ok(r).Find("wheel")->is_null(), "no wheel outside a stage");
  }
  g_mem.U32(kData + 0x58, 1);
  r = page(14);
  CHECK(Ok(r).Find("page")->Find("cursor")->is_null() && Ok(r).Find("page")->Find("state")->as_int() == 1,
        "the team lobby's question: no row cursor, state 1: %s", json::Dump(r).c_str());
  g_mem.U32(kData + 0x88, 4);
  g_mem.U32(kData + 0x94, 1);
  g_mem.U32(kData + 0x98, 2);
  g_mem.U8(kData + 0xA4, 1);
  r = page(7);
  const Value* f = Ok(r).Find("page")->Find("form");
  CHECK(f->Find("players")->as_int() == 6 && f->Find("hard")->as_bool() && f->Find("hard_offered")->as_bool() &&
            f->Find("chapter_pos")->as_int() == 2 && f->Find("chapter")->as_int() == 22,
        "the form: 6 players, Hard, chapter 22: %s", json::Dump(r).c_str());
  g_mem.U32(kData + 0x98, 3);
  CHECK(Ok(page(7)).Find("page")->Find("form")->Find("chapter")->is_null(), "a position past the list: chapter null");
  g_mem.Map(G(Global::game_data) + 0x4B1C, 4);
  g_mem.U32(G(Global::game_data) + 0x4B1C, 0);
  CHECK(Ok(screen()).Find("lobby")->is_null(), "no lobby object: null");
  g_mem.U32(G(Global::game_data) + 0x4B1C, kLob);
  g_mem.U8(kLob + 4, 0);
  g_mem.U8(kLob + 0x931, 2);
  r = screen();
  CHECK(Ok(r).Find("lobby")->Find("mode")->as_string() == "survival" && Ok(r).Find("lobby")->Find("hard")->as_bool(),
        "the lobby's choice: %s", json::Dump(r).c_str());
  g_mem.U8(kLob + 4, 1);
  g_mem.U8(kLob + 0x931, 1);
  r = screen();
  CHECK(Ok(r).Find("lobby")->Find("mode")->as_string() == "coop" && !Ok(r).Find("lobby")->Find("hard")->as_bool(),
        "co-op, Normal: %s", json::Dump(r).c_str());
  CHECK(Calls().empty(), "no game function called");
}

// ---- API 10: sound.play / sound.stop and store.get over fake sources (T-recomp-fork-api-sound-play, -api-mod-store)
static int g_snd_mode = 1;          // the fake play's answer: 1 known, 0 not checked (played), 2 not in a bank, -1 no call
static uint32_t g_snd_next = 0x00010003;
static std::map<uint32_t, bool> g_snd_live;
static std::vector<std::string> g_snd_cues;
static std::vector<double> g_snd_xy;
static int FakeSoundPlay(const char* cue, double x, double y, uint32_t* gh) {
  *gh = 0xFFFFFFFFu;
  if (g_snd_mode < 0) return -1;
  g_snd_cues.push_back(cue);
  g_snd_xy = {x, y};
  if (g_snd_mode == 2) return 0;
  *gh = g_snd_next++;
  g_snd_live[*gh] = true;
  return g_snd_mode;
}
static int FakeSoundStop(uint32_t gh) {
  g_snd_live[gh] = false;
  return 1;
}
static int FakeSoundAlive(uint32_t gh) {
  if (g_snd_mode < 0) return -1;
  auto it = g_snd_live.find(gh);
  return it != g_snd_live.end() && it->second ? 1 : 0;
}
static bool FakeStoreInfo(const std::string& mod, StoreInfo* out) {
  if (mod == "nostore") {
    out->id = "nostore", out->status = "none";
    return true;
  }
  if (mod != "relic-keeper" && mod != "0123456789abcdef0123456789ABCDEF" && mod != "01234567-89ab-cdef-0123-456789abcdef")
    return false;
  out->id = "relic-keeper", out->uuid = "0123456789abcdef0123456789abcdef", out->status = "ok";
  out->ready = true, out->writable = true, out->version = 3, out->bytes = 40, out->count = 2;
  return true;
}
static bool FakeStoreValue(const std::string& mod, const std::string& key, std::string* json) {
  if (mod != "relic-keeper") return false;
  if (key == "relics") return *json = "{\"a\":[1,2,{\"b\":true}],\"n\":\"x\"}", true;
  if (key == "count") return *json = "7", true;
  if (key == "huge") return *json = "\"" + std::string(600 * 1024, 'x') + "\"", true;
  if (key == "bad") return *json = "{nope", true;
  return false;
}
static std::vector<std::string> FakeStoreKeys(const std::string& mod) {
  if (mod != "relic-keeper") return {};
  return {"count", "relics"};
}

static void TestApi10() {
  Setup();
  // no sources: unavailable
  CHECK(Err(Call("sound.play", Args({{"cue", "SE_A"}, {"x", 1.0}, {"y", 2.0}}), Grant::kControl)) == "unavailable",
        "sound.play with no source: unavailable");
  CHECK(Err(Call("store.get", Args({{"mod", "relic-keeper"}}), Grant::kRead)) == "unavailable",
        "store.get with no source: unavailable");
  static const SoundSource snd{&FakeSoundPlay, &FakeSoundStop, &FakeSoundAlive};
  SetSoundSource(&snd);
  // grants: a read grant may not play
  CHECK(Err(Call("sound.play", Args({{"cue", "SE_A"}, {"x", 1.0}, {"y", 2.0}}), Grant::kRead)) == "permission",
        "sound.play needs control");
  // in a stage (the fake game's presence 4): x and y needed, and checked
  CHECK(Err(Call("sound.play", Args({{"cue", "SE_A"}}), Grant::kControl)) == "bad args", "in a stage: x, y needed");
  CHECK(Err(Call("sound.play", Args({{"cue", "SE A"}, {"x", 1.0}, {"y", 2.0}}), Grant::kControl)) == "bad args",
        "a cue with a space: bad args");
  CHECK(Err(Call("sound.play", Args({{"cue", std::string(64, 'A')}, {"x", 1.0}, {"y", 2.0}}), Grant::kControl)) ==
            "bad args",
        "a 64-character cue: bad args");
  CHECK(Err(Call("sound.play", Args({{"cue", "SE_A"}, {"x", 3e9}, {"y", 2.0}}), Grant::kControl)) == "bad args",
        "x past 2e9: bad args");
  CHECK(g_snd_cues.empty(), "refused plays never reach the game");
  Value r = Call("sound.play", Args({{"cue", "SE_A"}, {"x", 100.0}, {"y", 200.0}}), Grant::kControl);
  CHECK(Ok(r).Find("played")->as_bool() && Ok(r).Find("known")->as_bool() && Ok(r).Find("handle")->is_integer(),
        "sound.play: %s", json::Dump(r).c_str());
  CHECK(g_snd_cues.size() == 1 && g_snd_cues[0] == "SE_A" && g_snd_xy[0] == 100.0 && g_snd_xy[1] == 200.0,
        "the cue and position reach the game");
  const int64_t h = Ok(r).Find("handle")->as_int();
  // stop: only handles sound.play gave; a second stop is not found
  CHECK(Err(Call("sound.stop", Args({{"handle", 12345}}), Grant::kControl)) == "not found", "a foreign handle");
  r = Call("sound.stop", Args({{"handle", static_cast<long long>(h)}}), Grant::kControl);
  CHECK(Ok(r).Find("stopped")->as_bool() && Ok(r).Find("was_playing")->as_bool() && !g_snd_live[uint32_t(h)],
        "sound.stop: %s", json::Dump(r).c_str());
  CHECK(Err(Call("sound.stop", Args({{"handle", static_cast<long long>(h)}}), Grant::kControl)) == "not found",
        "a spent handle: not found");
  // an ended cue: stopped false, was_playing false
  r = Call("sound.play", Args({{"cue", "SE_B"}, {"x", 1.0}, {"y", 1.0}}), Grant::kControl);
  const int64_t h2 = Ok(r).Find("handle")->as_int();
  g_snd_live[uint32_t(h2)] = false;
  r = Call("sound.stop", Args({{"handle", static_cast<long long>(h2)}}), Grant::kControl);
  CHECK(!Ok(r).Find("stopped")->as_bool() && !Ok(r).Find("was_playing")->as_bool(), "an ended cue: %s",
        json::Dump(r).c_str());
  // not in a bank: not played, no handle; unchecked: played, known null
  g_snd_mode = 2;
  r = Call("sound.play", Args({{"cue", "NOPE"}, {"x", 1.0}, {"y", 1.0}}), Grant::kControl);
  CHECK(!Ok(r).Find("played")->as_bool() && !Ok(r).Find("known")->as_bool() && Ok(r).Find("handle")->is_null(),
        "a cue in no bank: %s", json::Dump(r).c_str());
  g_snd_mode = 0;
  r = Call("sound.play", Args({{"cue", "SE_C"}, {"x", 1.0}, {"y", 1.0}}), Grant::kControl);
  CHECK(Ok(r).Find("played")->as_bool() && Ok(r).Find("known")->is_null() && Ok(r).Find("handle")->is_integer(),
        "the bank check not made: played, known null: %s", json::Dump(r).c_str());
  g_snd_mode = -1;
  CHECK(Err(Call("sound.play", Args({{"cue", "SE_C"}, {"x", 1.0}, {"y", 1.0}}), Grant::kControl)) == "unavailable",
        "no game call: unavailable");
  g_snd_mode = 1;
  // 16 a frame: the 17th in one drain is refused
  int ok = 0, limit = 0;
  for (int i = 0; i < 17; i++)
    Queue("sound.play", Args({{"cue", "SE_D"}, {"x", 1.0}, {"y", 1.0}}), Grant::kControl, [&](const Value& v) {
      if (Err(v).empty()) ok++;
      else if (Err(v) == "limit") limit++;
    });
  Drain();
  CHECK(ok == 16 && limit == 1, "16 plays a frame: %d ok, %d limit", ok, limit);
  CHECK(Ok(Call("sound.play", Args({{"cue", "SE_D"}, {"x", 1.0}, {"y", 1.0}}), Grant::kControl))
            .Find("played")
            ->as_bool(),
        "the next frame plays again");
  // online: any (each machine plays its own)
  SetOnline({[] { return g_group; }, [] { return g_host; }});
  g_group = true;
  CHECK(Err(Call("sound.play", Args({{"cue", "SE_E"}, {"x", 1.0}, {"y", 1.0}}), Grant::kControl)).empty(),
        "sound.play in an online group as a guest");
  SetOnline({});
  // outside a stage: no position needed
  g_mem.U8(G(Global::game_data) + 0x1013, 2);
  r = Call("sound.play", Args({{"cue", "SE_MENU"}}), Grant::kControl);
  CHECK(Ok(r).Find("played")->as_bool() && g_snd_xy[0] == 0 && g_snd_xy[1] == 0, "a menu cue: %s",
        json::Dump(r).c_str());
  g_mem.U8(G(Global::game_data) + 0x1013, 4);
  SetSoundSource(nullptr);

  // store.get
  static const StoreSource st{&FakeStoreInfo, &FakeStoreValue, &FakeStoreKeys};
  SetStoreSource(&st);
  r = Call("store.get", Args({{"mod", "relic-keeper"}}), Grant::kRead);
  CHECK(Ok(r).Find("mod")->as_string() == "relic-keeper" && Ok(r).Find("status")->as_string() == "ok" &&
            Ok(r).Find("version")->as_int() == 3 && Ok(r).Find("count")->as_int() == 2 &&
            Ok(r).Find("keys")->size() == 2 && Ok(r).Find("keys")->operator[](1).as_string() == "relics" &&
            !Ok(r).Find("value"),
        "store.get keys: %s", json::Dump(r).c_str());
  r = Call("store.get", Args({{"mod", "relic-keeper"}, {"key", "relics"}}), Grant::kRead);
  const Value* v = Ok(r).Find("value");
  CHECK(v && v->is_object() && v->Find("a")->size() == 3 && v->Find("a")->operator[](2).Find("b")->as_bool() &&
            v->Find("n")->as_string() == "x" && !Ok(r).Find("keys"),
        "store.get a table value: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("store.get", Args({{"mod", "relic-keeper"}, {"key", "count"}}), Grant::kRead)).Find("value")->as_int() ==
            7,
        "store.get a number");
  CHECK(Ok(Call("store.get", Args({{"mod", "relic-keeper"}, {"key", "none"}}), Grant::kRead)).Find("value")->is_null(),
        "a missing key: null");
  {
    const Value huge = Ok(Call("store.get", Args({{"mod", "relic-keeper"}, {"key", "huge"}}), Grant::kRead));
    CHECK(huge.Find("value") && huge.Find("value")->is_string() && huge.Find("value")->as_string().size() > 512 * 1024,
          "a value over 512 KB comes whole");
  }
  CHECK(Err(Call("store.get", Args({{"mod", "relic-keeper"}, {"key", "bad"}}), Grant::kRead)) == "unavailable",
        "a value that doesn't parse: unavailable");
  CHECK(Err(Call("store.get", Args({{"mod", "relic-keeper"}, {"key", ""}}), Grant::kRead)) == "bad args",
        "an empty key: bad args");
  CHECK(Err(Call("store.get", Args({{"mod", "other"}}), Grant::kRead)) == "not found", "an unknown mod: not found");
  r = Call("store.get", Args({{"mod", "nostore"}}), Grant::kRead);
  CHECK(Ok(r).Find("status")->as_string() == "none" && Ok(r).Find("uuid")->is_null() &&
            Ok(r).Find("keys")->size() == 0,
        "a mod with no store: %s", json::Dump(r).c_str());
  CHECK(Calls().empty(), "API 10 calls no guest function through the API's own guest calls");
  SetStoreSource(nullptr);
}

// ---- API 14: run-time spawns (entity.spawn / entity.spawned / stage.spawn_room over src/hod/spawn/spawn.h)
static void TestSpawn() {
  Setup();
  namespace sp = ::hod::spawn;
  sp::ResetStage();
  sp::Facts f;
  f.in_stage = true, f.mod_chapter = true, f.chapter = 40, f.w_px = 1000, f.h_px = 800;
  f.list_used = 12, f.list_cap = 500;
  sp::SetFacts(f);
  std::vector<sp::Record> recs(3);
  recs[0].name = "zombi", recs[1].name = "fafni", recs[2].name = "skele";
  sp::SetRecords(recs);
  sp::AddPlaced("zombi", 5);
  sp::AddPlaced("fafni", 5);
  sp::SetModKinds({});

  Value r = Call("entity.spawn", Args({{"kind", "zombi"}, {"x", 100}, {"y", 200}, {"facing", -1}, {"param", 3}}));
  const Value* tv = Ok(r).Find("ticket");
  const int64_t t = tv ? tv->as_int() : 0;
  CHECK(t > 0, "entity.spawn of a placed kind: a ticket: %s", json::Dump(r).c_str());
  r = Call("entity.spawned", Args({{"ticket", t}}));
  CHECK(Ok(r).Find("state") && Ok(r).Find("state")->as_string() == "pending", "pending until the drain: %s",
        json::Dump(r).c_str());
  std::vector<sp::Request> q = sp::Take();
  CHECK(q.size() == 1 && q[0].ticket == (uint32_t)t && q[0].name == "zombi" && q[0].x == 100 && q[0].y == 200 &&
            q[0].facing == 0 && q[0].param == 3,
        "the drain takes it as asked (facing -1 = left = 0, as the game reads it)");
  sp::Done((uint32_t)t, 0x10005, 0x40001000, 7);
  r = Call("entity.spawned", Args({{"ticket", t}}));
  CHECK(Ok(r).Find("state")->as_string() == "done" && Ok(r).Find("h") && Ok(r).Find("net_id")->as_int() == 7,
        "done: the handle and net id: %s", json::Dump(r).c_str());
  r = Call("entity.spawned", Args({{"ticket", 999999}}));
  CHECK(Ok(r).Find("state")->as_string() == "unknown", "a ticket never given: unknown");

  CHECK(Err(Call("entity.spawn", Args({{"kind", "fafni"}, {"x", 10}, {"y", 10}}))) == "refused", "a boss: refused");
  CHECK(Err(Call("entity.spawn", Args({{"kind", "skele"}, {"x", 10}, {"y", 10}}))) == "refused",
        "a kind with a record that is not declared: refused");
  CHECK(Err(Call("entity.spawn", Args({{"kind", "nosuch"}, {"x", 10}, {"y", 10}}))) == "refused", "no record: refused");
  CHECK(Err(Call("entity.spawn", Args({{"kind", "zombi"}, {"x", 5000}, {"y", 10}}))) == "refused",
        "outside the map: refused");
  CHECK(Err(Call("entity.spawn", Args({{"kind", "zombi"}, {"x", 10}, {"y", 10}, {"facing", 0}}))) == "bad args",
        "facing 0: bad args");
  CHECK(Err(Call("entity.spawn", Args({{"kind", "zombi"}, {"x", 10}, {"y", 10}, {"param", -1}}))) == "range",
        "a negative param: range");
  sp::SetModKinds({{40, "skele"}});
  r = Call("entity.spawn", Args({{"kind", "skele"}, {"x", 10}, {"y", 10}}));
  const int64_t t2 = Ok(r).Find("ticket") ? Ok(r).Find("ticket")->as_int() : 0;
  CHECK(t2 > t, "a mod's spawn line for this chapter declares it: %s", json::Dump(r).c_str());
  sp::SetModKinds({{41, "skele"}});
  CHECK(Err(Call("entity.spawn", Args({{"kind", "skele"}, {"x", 10}, {"y", 10}}))) == "refused",
        "a spawn line for another chapter: refused");
  (void)sp::Take();
  sp::Refuse((uint32_t)t2, sp::Why::kListFull);
  r = Call("entity.spawned", Args({{"ticket", t2}}));
  CHECK(Ok(r).Find("state")->as_string() == "refused" && Ok(r).Find("why"), "the game's refusal: %s",
        json::Dump(r).c_str());
  r = Call("stage.spawn_room", Args({}));
  CHECK(Ok(r).Find("used")->as_int() == 12 && Ok(r).Find("cap")->as_int() == 500 && Ok(r).Find("made")->as_int() == 1 &&
            Ok(r).Find("refused")->as_int() == 1,
        "stage.spawn_room: %s", json::Dump(r).c_str());
  // API 25: stage.capacity, sizes in KiB
  CHECK(Err(Call("stage.capacity", Args({}))) == "unavailable", "without the game's counts: unavailable");
  hod::capacity::g_look = [](hod::capacity::Stage* s) {
    s->by_room = true, s->made = 18000, s->refused = 616, s->why = "no guest memory left", s->needed = s->needed_made = 1;
    s->rows_live = 18020, s->heap = 5ull << 30, s->game = 300u << 20, s->budget = UINT32_MAX, s->pictures = 36000;
    s->lists[0] = 1, s->lists[1] = 2, s->list_bytes = 24u << 20;
    return true;
  };
  r = Call("stage.capacity", Args({}));
  {
    const json::Value &en = *Ok(r).Find("enemies"), &me = *Ok(r).Find("memory"), &dr = *Ok(r).Find("drawing");
    CHECK(en.Find("by_room")->as_bool() && en.Find("made")->as_int() == 18000 && en.Find("refused")->as_int() == 616 &&
              en.Find("why")->as_string() == "no guest memory left" && en.Find("needed_made")->as_int() == 1 &&
              Ok(r).Find("rows")->Find("live")->as_int() == 18020 && me.Find("heap")->as_int() == 5 << 20 &&
              me.Find("game")->as_int() == 300 << 10 && me.Find("budget")->as_int() == -1 &&
              dr.Find("pictures")->as_int() == 36000 && dr.Find("lists")->as_int() == 2 &&
              dr.Find("list_memory")->as_int() == 24 << 10,
          "stage.capacity: %s", json::Dump(r).c_str());
  }
  hod::capacity::g_look = nullptr;
  // API 27: drawing.far_pictures, asked and switched
  CHECK(Ok(Call("drawing.far_pictures", Args({}))).Find("all")->as_bool() && hod::offscreen::g_draw_all, "no cut unless asked for");
  (void)Call("drawing.far_pictures", Args({{"all", false}}));
  CHECK(!Ok(Call("drawing.far_pictures", Args({}))).Find("all")->as_bool() && !hod::offscreen::g_draw_all, "the cut is on");
  r = Call("drawing.far_pictures", Args({{"all", true}}));
  CHECK(Ok(r).Find("all")->as_bool() && hod::offscreen::g_draw_all && Ok(r).Find("ms")->as_number() > 0, "all drawn: %s",
        json::Dump(r).c_str());
  CHECK(Ok(Call("drawing.far_pictures", Args({}))).Find("all")->as_bool(), "asking changes nothing");
  (void)Call("drawing.far_pictures", Args({{"all", false}}));
  CHECK(!hod::offscreen::g_draw_all, "  the cut again");
  // API 30: picture.save and picture.state (the file itself: test_picture.cpp)
  CHECK(Ok(Call("picture.state", Args({}))).Find("state")->as_string() == "none", "no picture asked for yet");
  CHECK(Call("picture.save", Args({{"name", "a"}})).Find("error")->as_string() == "refused", "no source");
  std::function<void(hod::picture::Picture)> waiting;
  hod::picture::Install([&](std::function<void(hod::picture::Picture)> fn) { waiting = std::move(fn); }, {});
  CHECK(Call("picture.save", Args({{"name", "../a"}})).Find("error")->as_string() == "bad args", "a path is no name");
  CHECK(Ok(Call("picture.save", Args({{"name", "a"}}))).Find("id")->as_int() == 1 && waiting, "asked");
  r = Call("picture.state", Args({}));
  CHECK(Ok(r).Find("state")->as_string() == "busy" && Ok(r).Find("name")->as_string() == "a" && Ok(r).Find("file")->is_null(),
        "busy: %s", json::Dump(r).c_str());
  CHECK(Call("picture.save", Args({{"name", "b"}})).Find("detail")->as_string() == "busy", "one at a time");
  {
    hod::picture::Picture none;
    none.driver = "vulkan", none.error = "no way";
    waiting(none);
    for (int i = 0; i < 1000 && hod::picture::Now().phase == hod::picture::Phase::kBusy; ++i)
      std::this_thread::sleep_for(std::chrono::milliseconds(10));
  }
  r = Call("picture.state", Args({}));
  CHECK(Ok(r).Find("state")->as_string() == "failed" && Ok(r).Find("why")->as_string() == "no way" &&
            Ok(r).Find("driver")->as_string() == "vulkan",
        "failed: %s", json::Dump(r).c_str());

  f.mod_chapter = false, f.chapter = 3;
  sp::SetFacts(f);
  CHECK(Err(Call("entity.spawn", Args({{"kind", "zombi"}, {"x", 10}, {"y", 10}}))) == "refused",
        "an official chapter: refused");
  sp::ResetStage();
  sp::SetFacts(sp::Facts{});
  sp::SetModKinds({});
}

// ---- API 17 (T-sense-replay-menu): replay.state, menu.replays, the results / replay pages in menu.screen, ui.notices
static bool FakeChunk(const GuestRead& read, uint32_t header, ReplayChunkInfo* out) {
  uint8_t magic[4] = {};
  if (!read(header + 0x2800, magic, 4)) return false;
  if (std::memcmp(magic, "OHRP", 4) != 0) return true;   // (state 0: no chunk)
  out->state = 1;
  out->table_hash = 0x1122334455667788ull;
  ReplayChunkNumber n;
  n.kind = 3, n.number = 0x120, n.uuid = "11111111-2222-4333-8444-555555555555", n.required = true;
  out->numbers.push_back(n);
  out->inventory = 2;
  return true;
}

static void TestApi17() {
  Setup();
  CHECK(Ok(Call("replay.state", Value::Object(), Grant::kRead)).is_null(), "no replay object: null");
  constexpr uint32_t kRep = 0x40110000, kHdr = 0x40120000, kUi = 0x40100000, kBook = 0x40101000,
                     kPage = 0x40102000, kData = 0x40103000, kDlg = 0x40108000, kBox = 0x40109000;
  g_mem.Map(kRep, 0x2800);
  g_mem.Map(kHdr, 0x6000);
  g_mem.U32(G(Global::replay), kRep);
  g_mem.U32(kRep + 4, 0);
  g_mem.U32(kRep + 16, 1);
  g_mem.U32(kRep + 28, kHdr);
  g_mem.U32(kRep + 44, 0x1234);
  g_mem.U32(kRep + 48, 0x1234);
  g_mem.U32(kRep + 10084, 1);
  g_mem.U32(kRep + 10092, 0xFFFFFFFF);
  g_mem.U32(kHdr + 12, 0x2000);
  g_mem.U32(kHdr + 40, 0x10001);
  g_mem.U32(kHdr + 88, 5);
  g_mem.U32(kHdr + 92, 1);
  g_mem.U32(kHdr + 96, 0x120);
  g_mem.U8(kHdr + 136 + 1488, 0x20);
  g_mem.U8(kHdr + 136 + 1484, 5);
  g_mem.U8(kHdr + 136 + 1485, 1);
  for (uint32_t k = 0; k < 15; k++) g_mem.U32(kHdr + 136 + 1424 + 4 * k, 100 + k);
  Value r = Call("replay.state", Value::Object(), Grant::kRead);
  const Value& o = Ok(r);
  const Value* h = o.Find("header");
  CHECK(o.Find("mode")->as_int() == 1 && o.Find("finished")->as_bool() && o.Find("load_state")->as_int() == -1 &&
            o.Find("save_state")->as_int() == 1 && h && h->is_object() && h->Find("chapter")->as_int() == 5 &&
            h->Find("character")->as_int() == 0x120 && h->Find("profile")->Find("character")->as_int() == 0x20 &&
            (*h->Find("profile")->Find("equip"))[14].as_int() == 114 && o.Find("chunk")->is_null(),
        "replay.state with no source: %s", json::Dump(r).c_str());
  static const ReplaySource rs{&FakeChunk};
  SetReplaySource(&rs);
  r = Call("replay.state", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("chunk")->Find("state")->as_string() == "none", "no OHRP: state none: %s", json::Dump(r).c_str());
  g_mem.U8(kHdr + 0x2800, 'O'), g_mem.U8(kHdr + 0x2801, 'H'), g_mem.U8(kHdr + 0x2802, 'R'), g_mem.U8(kHdr + 0x2803, 'P');
  g_mem.U32(kRep + 48, 0x1000);
  r = Call("replay.state", Value::Object(), Grant::kRead);
  const Value* ch = Ok(r).Find("chunk");
  CHECK(ch->Find("state")->as_string() == "ok" && (*ch->Find("numbers"))[0].Find("kind")->as_string() == "character" &&
            (*ch->Find("numbers"))[0].Find("required")->as_bool() && ch->Find("inventory")->as_int() == 2 &&
            ch->Find("table_hash")->as_string() == "1122334455667788" && !Ok(r).Find("finished")->as_bool(),
        "replay.state chunk: %s", json::Dump(r).c_str());
  g_mem.U32(kRep + 28, 0);
  CHECK(Ok(Call("replay.state", Value::Object(), Grant::kRead)).Find("header")->is_null(), "no buffer: header null");
  SetReplaySource(nullptr);

  // the book: the results page (38), +352 state
  g_mem.Map(kUi, 0x10);
  g_mem.Map(kBook, 0x400);
  g_mem.Map(kPage, 0x100);
  g_mem.Map(kData, 0xC00);
  g_mem.U32(G(Global::ui_holder), kUi);
  g_mem.U32(kUi, kBook);
  g_mem.U8(kBook + 0x394, 5);
  g_mem.U32(kBook + 0x340, 0);
  g_mem.U32(kBook + 0x320, kPage);
  g_mem.U32(kPage + 0x80, 38);
  g_mem.U32(kPage + 0x9C, kData);
  g_mem.U32(kData + 352, 6);
  r = Call("menu.screen", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("page")->Find("state")->as_int() == 6 && Ok(r).Find("page")->Find("cursor")->is_null(),
        "menu.screen results page state: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("menu.replays", Value::Object(), Grant::kRead)).is_null(), "menu.replays off its pages: null");
  // the save page (46: variant 1, list 0), cursor row 3, slot 4 written, an open save question
  g_mem.U32(kPage + 0x80, 46);
  g_mem.U32(kData + 0, 20);
  g_mem.U32(kData + 12, 1);
  g_mem.U32(kData + 2784, 0);
  g_mem.U32(kData + 208, 1);
  g_mem.U32(kData + 212, 3);
  g_mem.U8(kData + 216 + 3 * 64 + 56, 1);
  g_mem.U8(kData + 216 + 3 * 64 + 53, 7);
  g_mem.U8(kData + 216 + 3 * 64 + 54, 2);
  g_mem.U8(kData + 216 + 3 * 64 + 52, 0);
  g_mem.U32(kData + 216 + 3 * 64 + 44, 12345);
  g_mem.Map(kDlg, 0x10);
  g_mem.Map(kBox, 0x40);
  g_mem.U32(kData + 2800, kDlg);
  g_mem.U32(kDlg, kBox);
  g_mem.U32(kBox, 0x10010B);
  g_mem.U32(kBox + 24, 2);
  r = Call("menu.screen", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("page")->Find("cursor")->as_int() == 3 && Ok(r).Find("page")->Find("state")->as_int() == 20,
        "menu.screen on a replay page: %s", json::Dump(r).c_str());
  r = Call("menu.replays", Value::Object(), Grant::kRead);
  const Value& rp = Ok(r);
  const Value* rows = rp.Find("rows");
  CHECK(rp.Find("type")->as_int() == 46 && rp.Find("state_name")->as_string() == "ask_save" && rp.Find("slot")->as_int() == 4 &&
            rp.Find("top")->as_int() == 1 && rp.Find("dialog")->Find("message")->as_int() == 0x10010B &&
            rp.Find("dialog")->Find("kind")->as_int() == 2 && rows && rows->size() == 20 &&
            (*rows)[3].Find("present")->as_bool() && (*rows)[3].Find("chapter")->as_int() == 7 &&
            (*rows)[3].Find("character")->as_int() == 2 && (*rows)[3].Find("time")->as_int() == 12345 &&
            !(*rows)[2].Find("present")->as_bool() && (*rows)[19].Find("slot")->as_int() == 20,
        "menu.replays save page: %s", json::Dump(r).c_str());
  // the Replay list (45), the second list: slots 101.., no dialog
  g_mem.U32(kPage + 0x80, 45);
  g_mem.U32(kData + 0, 1);
  g_mem.U32(kData + 12, 0);
  g_mem.U32(kData + 2784, 1);
  g_mem.U32(kData + 1288 + 212, 0);
  g_mem.U32(kData + 2800, 0);
  r = Call("menu.replays", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("state_name")->as_string() == "list" && Ok(r).Find("slot")->as_int() == 101 &&
            Ok(r).Find("dialog")->is_null() && (*Ok(r).Find("rows"))[0].Find("slot")->as_int() == 101,
        "menu.replays list 1: %s", json::Dump(r).c_str());
  g_mem.U32(kData + 0, 99);
  CHECK(Ok(Call("menu.replays", Value::Object(), Grant::kRead)).Find("state")->is_null(), "a state past 33: refused");

  // ui.notices: numbered, the last 32, since filters
  for (int i = 1; i <= 34; i++) NoteNotice("notice " + std::to_string(i));
  r = Call("ui.notices", Value::Object(), Grant::kRead);
  const Value* ns = Ok(r).Find("notices");
  const int64_t base = Ok(r).Find("seq")->as_int();
  CHECK(ns->size() == 32 && (*ns)[31].Find("text")->as_string() == "notice 34" && (*ns)[31].Find("seq")->as_int() == base,
        "ui.notices: %s", json::Dump(r).c_str());
  r = Call("ui.notices", Args({{"since", static_cast<double>(base - 1)}}), Grant::kRead);
  CHECK(Ok(r).Find("notices")->size() == 1, "ui.notices since: %s", json::Dump(r).c_str());
  CHECK(Calls().empty(), "API 17 calls no game function");
}

// ---- API 29 (T-recomp-fork-looks): looks.list and the look fields of the other reads, from the real chars/looks.cpp
static const char* const kLookChar = "11111111-2222-4333-8444-555555555551";   // (character 12)
static std::string LookText(int n) {
  char t[40];
  std::snprintf(t, sizeof t, "22222222-2222-4333-8444-%012d", n);
  return t;
}
static bool LookUuidOf(int kind, uint32_t index, std::string* out) {
  if (kind != 3 || (index != 12 && index != 6)) return false;
  *out = index == 12 ? kLookChar : "11111111-2222-4333-8444-555555555552";
  return true;
}
static int LookLookup(int kind, const std::string& uuid, uint32_t* index) {
  if (kind != 3 || uuid != kLookChar) return 0;
  *index = 12;
  return 1;
}
static std::string FakeReplayLook(const GuestRead&, uint32_t) { return LookText(9); }

static void TestApi29() {
  namespace lk = hod::chars::looks;
  const auto uuid = [](const std::string& t) {
    hod::ids::Uuid u;
    hod::ids::Parse(t, &u);
    return u;
  };
  const auto text = [](const Value& o, const char* key) {
    const Value* v = o.Find(key);
    return v && v->is_string() ? v->as_string() : std::string(v && v->is_null() ? "null" : "?");
  };
  Setup();
  CHECK(Err(Call("looks.list", Value::Object(), Grant::kRead)) == "unavailable", "no source: unavailable");
  static const IdsSource ids = [] {
    IdsSource s;
    s.uuid_of = &LookUuidOf;
    s.lookup = &LookLookup;
    return s;
  }();
  SetIdsSource(&ids);
  lk::ArmApi();
  Value r = Call("looks.list", Value::Object(), Grant::kRead);
  CHECK(Ok(r).is_array() && Ok(r).size() == 0, "none installed: []: %s", json::Dump(r).c_str());
  std::vector<lk::Look> all;
  std::vector<std::string> log;
  for (int i = 1; i <= 3; i++) {
    lk::Look l;
    l.uuid = uuid(LookText(i));
    l.character = uuid(i == 3 ? "11111111-2222-4333-8444-555555555552" : kLookChar);
    l.name = "Look " + std::to_string(i);
    l.names = {{"en", l.name}, {"ja", "Aka"}};
    l.base = uint8_t(i), l.sprite = i == 2, l.package = 70;
    l.body = "data/opd/player/l/L" + std::to_string(i) + ".opd";
    if (i == 1) l.owner = uuid(LookText(100));
    all.push_back(l);
  }
  lk::Publish(std::make_shared<const lk::List>(all, &log));
  r = Call("looks.list", Value::Object(), Grant::kRead);
  CHECK(Ok(r).size() == 3 && text(Ok(r)[0], "uuid") == LookText(1) && text(Ok(r)[0], "character_uuid") == kLookChar &&
            text(Ok(r)[0], "name") == "Look 1" && text(*Ok(r)[0].Find("names"), "ja") == "Aka" &&
            text(Ok(r)[0], "kind") == "color" && text(Ok(r)[1], "kind") == "sprite" && Ok(r)[1].Find("base")->as_int() == 2 &&
            Ok(r)[1].Find("package")->as_int() == 70 && text(Ok(r)[0], "owner") == LookText(100) &&
            text(Ok(r)[1], "owner") == "null",
        "looks.list: %s", json::Dump(r).c_str());
  CHECK(Ok(Call("looks.list", Args({{"character", kLookChar}}), Grant::kRead)).size() == 2 &&
            Ok(Call("looks.list", Args({{"character", 6}}), Grant::kRead)).size() == 1,
        "one character's, by UUID and by number");
  CHECK(Err(Call("looks.list", Args({{"character", 7}}), Grant::kRead)) == "range", "a number with no character");
  r = Call("looks.list", Args({{"character", kLookChar}, {"from", 1}}), Grant::kRead);
  CHECK(Ok(r).Find("looks")->size() == 1 && Ok(r).Find("next")->is_null() &&
            text((*Ok(r).Find("looks"))[0], "uuid") == LookText(2),
        "from 1: the second, then nothing: %s", json::Dump(r).c_str());
  {   // more than one line holds: every one is reached
    std::vector<lk::Look> many;
    for (int i = 1; i <= 500; i++) {
      lk::Look l = all[0];
      l.uuid = uuid(LookText(i));
      many.push_back(l);
    }
    lk::Publish(std::make_shared<const lk::List>(many, &log));
    size_t seen = 0;
    int64_t from = 0, calls = 0;
    for (; calls < 100; calls++) {
      r = Call("looks.list", Args({{"from", from}}), Grant::kRead);
      const Value& part = *Ok(r).Find("looks");
      for (size_t k = 0; k < part.size(); k++) seen += text(part[k], "uuid") == LookText(int(seen) + 1);
      if (json::Dump(r).size() > 60 * 1024) break;
      if (Ok(r).Find("next")->is_null()) break;
      from = Ok(r).Find("next")->as_int();
    }
    CHECK(seen == 500 && calls > 1, "500 looks in order over %d calls: %zu", int(calls) + 1, seen);
    lk::Publish(std::make_shared<const lk::List>(all, &log));
  }

  // save.characters: the saved choice, an uninstalled one too, and the replay's over it
  g_mem.U8(G(Global::game_data) + 0xFC1, 12);
  g_mem.U8(G(Global::game_data) + 0xFC2, 1);
  r = Call("save.characters", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("colour")->as_int() == 1 && text(Ok(r), "look_uuid") == "null" && text(Ok(r), "look_installed") == "null",
        "a colour: %s", json::Dump(r).c_str());
  lk::Choose(uuid(kLookChar), uuid(LookText(1)), 1);
  r = Call("save.characters", Value::Object(), Grant::kRead);
  CHECK(text(Ok(r), "look_uuid") == LookText(1) && Ok(r).Find("look_installed")->as_bool(), "a look: %s", json::Dump(r).c_str());
  lk::Choose(uuid(kLookChar), uuid(LookText(9)), 1);
  r = Call("save.characters", Value::Object(), Grant::kRead);
  CHECK(text(Ok(r), "look_uuid") == LookText(9) && Ok(r).Find("look_installed")->is_bool() &&
            !Ok(r).Find("look_installed")->as_bool(), "its mod is gone: %s", json::Dump(r).c_str());
  lk::SetOverride(uuid(LookText(3)));   // (another character's: not installed for this one)
  r = Call("save.characters", Value::Object(), Grant::kRead);
  CHECK(text(Ok(r), "look_uuid") == LookText(3) && !Ok(r).Find("look_installed")->as_bool(), "the replay's look");
  lk::ClearOverride();

  // online.lobby: the own member states an installed look only, the other what it said
  SetMembers(&FakeMembers);
  SetOnline({[] { return g_group; }, [] { return g_host; }});
  g_group = true;
  constexpr uint32_t kLobby = 0x400E0000, kEntries = 0x400E1000;
  g_mem.Map(kLobby, 0x200);
  g_mem.Map(kEntries, 80);
  g_mem.U32(G(Global::game_data) + 0x4B1C, kLobby);
  g_mem.U32(kLobby + 0x11C, kEntries);
  g_mem.U32(kLobby + 0x120, kEntries + 80);
  g_mem.U8(kEntries + 0, 1), g_mem.U8(kEntries + 1, 12), g_mem.U8(kEntries + 2, 1);
  g_mem.U8(kEntries + 40, 2), g_mem.U8(kEntries + 41, 12), g_mem.U8(kEntries + 42, 2);
  lk::SetMember(2, uuid(LookText(2)));
  r = Call("online.lobby", Value::Object(), Grant::kRead);
  CHECK(Ok(r).size() == 2 && text(Ok(r)[0], "look_uuid") == "null" && text(Ok(r)[1], "look_uuid") == LookText(2) &&
            Ok(r)[1].Find("look_installed")->as_bool() && Ok(r)[1].Find("colour")->as_int() == 2,
        "lobby looks: %s", json::Dump(r).c_str());
  lk::Choose(uuid(kLookChar), uuid(LookText(1)), 1);
  lk::SetMember(2, uuid(LookText(9)));
  r = Call("online.lobby", Value::Object(), Grant::kRead);
  CHECK(text(Ok(r)[0], "look_uuid") == LookText(1) && Ok(r)[0].Find("look_installed")->as_bool() &&
            text(Ok(r)[1], "look_uuid") == LookText(9) && !Ok(r)[1].Find("look_installed")->as_bool(),
        "the own look; a peer's that isn't here: %s", json::Dump(r).c_str());

  // custom palettes (version 8 looks, chars/palette.h): this PC's saved one, another player's
  namespace pal = hod::chars::palette;
  pal::Arm(std::make_shared<const lk::List>(all, &log));
  pal::Palette mine;
  mine.uuid = uuid(LookText(200)), mine.character = uuid(kLookChar), mine.base = 1, mine.name = "Mine";
  for (int k = 1; k < 16; ++k) mine.colors[{uint8_t(0), uint8_t(k)}] = {uint8_t(k), 0x80, 0xff};
  CHECK(pal::Save(mine), "a palette saved");
  const std::string content = hod::ids::Format(mine.Content());
  pal::Shared theirs;
  theirs.character = uuid(kLookChar), theirs.base = 2;
  theirs.colors[{uint8_t(1), uint8_t(4)}] = {1, 2, 3};
  theirs.content = pal::ContentUuid(theirs.character, theirs.base, theirs.colors);
  const std::string theirs_text = hod::ids::Format(theirs.content);
  const auto wire = pal::WriteWire(theirs);
  pal::ChangeIf([&](pal::Set& s) { return s.received.Put(7, wire.data(), wire.size(), 0) == pal::Received::Take::Kept; });
  lk::Choose(uuid(kLookChar), mine.uuid, 1);  // (OHLK names the saved palette by its own UUID)
  lk::SetMember(2, theirs.content);
  r = Call("online.lobby", Value::Object(), Grant::kRead);
  CHECK(text(Ok(r)[0], "look_uuid") == content && Ok(r)[0].Find("look_installed")->as_bool() &&
            text(Ok(r)[0], "palette_uuid") == LookText(200) && Ok(r)[0].Find("colors")->size() == 15 &&
            text((*Ok(r)[0].Find("colors"))[14], "rgb") == "#0f80ff" && (*Ok(r)[0].Find("colors"))[14].Find("index")->as_int() == 15 &&
            text(Ok(r)[1], "look_uuid") == theirs_text && Ok(r)[1].Find("look_installed")->as_bool() &&
            text(Ok(r)[1], "palette_uuid") == "null" && Ok(r)[1].Find("colors")->size() == 1 &&
            text((*Ok(r)[1].Find("colors"))[0], "rgb") == "#010203" && (*Ok(r)[1].Find("colors"))[0].Find("row")->as_int() == 1,
        "custom palettes in the lobby: %s", json::Dump(r).c_str());
  lk::SetMember(2, uuid(LookText(9)));
  r = Call("online.lobby", Value::Object(), Grant::kRead);
  CHECK(text(Ok(r)[1], "palette_uuid") == "null" && text(Ok(r)[1], "colors") == "null", "a mod's look: no colors");
  r = Call("save.characters", Value::Object(), Grant::kRead);
  CHECK(text(Ok(r), "look_uuid") == content && Ok(r).Find("look_installed")->as_bool() &&
            text(Ok(r), "palette_uuid") == LookText(200) && Ok(r).Find("colors")->size() == 15,
        "the saved choice of a palette: its content UUID: %s", json::Dump(r).c_str());
  r = Call("looks.list", Value::Object(), Grant::kRead);
  CHECK(Ok(r).size() == 5 && text(Ok(r)[2], "kind") == "color" && text(Ok(r)[2], "palette_uuid") == "?" &&
            text(Ok(r)[3], "kind") == "custom" && text(Ok(r)[3], "uuid") == content &&
            text(Ok(r)[3], "palette_uuid") == LookText(200) && text(Ok(r)[3], "name") == "Mine" &&
            Ok(r)[3].Find("package")->as_int() == 0 && Ok(r)[3].Find("colors")->size() == 15 &&
            text(Ok(r)[4], "kind") == "custom" && text(Ok(r)[4], "uuid") == theirs_text && text(Ok(r)[4], "palette_uuid") == "null",
        "looks.list: the custom palettes after the installed looks: %s", json::Dump(r).c_str());
  lk::ClearMembers();
  g_group = false;
  SetOnline({});

  // player.get: what the body is drawn with
  constexpr uint32_t kSprite = 0x400E2000, kFiles = 0x400E3000, kNames = 0x400E4000;
  const auto str = [](uint32_t a, const std::string& s) {
    for (size_t i = 0; i <= s.size(); i++) g_mem.U8(a + uint32_t(i), i < s.size() ? uint8_t(s[i]) : 0);
  };
  r = Call("player.get", Args({{"h", P()}}), Grant::kRead);
  CHECK(text(Ok(r), "body_file") == "null" && text(Ok(r), "palette_row") == "null" && text(Ok(r), "look_uuid") == "null",
        "no body yet: %s", json::Dump(r).c_str());
  uint32_t slot = 6;
  for (uint32_t s = 0; s < 6; s++)
    if (g_model.Player(s).addr() == kPlayer) slot = s;
  lk::SetPlayer(slot, std::make_shared<const lk::Look>(all[1]));
  g_mem.Map(kSprite, 188);
  g_mem.Map(kFiles, 0x40);
  g_mem.Map(kNames, 3 * 144);
  g_mem.U32(kPlayer + 0x2C, kSprite);
  g_mem.U8(kPlayer + 0x58, 0), g_mem.U8(kPlayer + 0x59, 2);
  g_mem.U32(kSprite + 4, 2);
  g_mem.U8(kSprite + 0x54, 0), g_mem.U8(kSprite + 0x55, 2);
  g_mem.U32(G(Global::file_manager), kFiles);
  g_mem.U32(kFiles, 3);
  g_mem.U32(kFiles + 0x18, kNames);
  str(kNames + 2 * 144 + 1, "DLC14");
  str(kNames + 2 * 144 + 17, "data/opd/player/l/l2.opd");
  r = Call("player.get", Args({{"h", P()}}), Grant::kRead);
  CHECK(text(Ok(r), "body_file") == "DLC14:data/opd/player/l/l2.opd" && text(Ok(r), "look_uuid") == LookText(2) &&
            Ok(r).Find("colour")->as_int() == 2 && Ok(r).Find("palette_row")->as_int() == 2,
        "the look's body is drawn: %s", json::Dump(r).c_str());
  str(kNames + 2 * 144 + 1, "local");
  str(kNames + 2 * 144 + 17, "data/opd/player/soma/p_soma.opd");
  r = Call("player.get", Args({{"h", P()}}), Grant::kRead);
  CHECK(text(Ok(r), "body_file") == "local:data/opd/player/soma/p_soma.opd" && text(Ok(r), "look_uuid") == "null",
        "the slot has a look but another body is drawn: no look: %s", json::Dump(r).c_str());
  g_mem.U32(kSprite + 4, 3);
  r = Call("player.get", Args({{"h", P()}, {"fields", Value::Array().Push("body_file")}}), Grant::kRead);
  CHECK(text(Ok(r), "body_file") == "null", "a file number past the manager's");
  {  // a custom palette's body: the u<tag>.opd made in memory
    const lk::Look* runtime = lk::Installed()->Find(mine.Content());
    CHECK(runtime && runtime->runtime, "the saved palette is a run-time look");
    if (runtime) lk::SetPlayer(slot, std::make_shared<const lk::Look>(*runtime));
    g_mem.U32(kSprite + 4, 2);
    str(kNames + 2 * 144 + 17, "data/opd/player/soma/u0123456789.opd");
    r = Call("player.get", Args({{"h", P()}}), Grant::kRead);
    CHECK(text(Ok(r), "look_uuid") == content, "a custom palette's body: %s", json::Dump(r).c_str());
    str(kNames + 2 * 144 + 17, "data/opd/player/soma/p_soma.opd");
    r = Call("player.get", Args({{"h", P()}}), Grant::kRead);
    CHECK(text(Ok(r), "look_uuid") == "null", "its base colour drawn: no look: %s", json::Dump(r).c_str());
  }
  lk::ClearPlayers();

  // menu.char_select: the open picker
  constexpr uint32_t kUi = 0x40100000, kBook = 0x40101000, kPage = 0x40102000, kData = 0x40103000;
  g_mem.Map(kUi, 0x10);
  g_mem.Map(kBook, 0x400);
  g_mem.Map(kPage, 0x100);
  g_mem.Map(kData, 0x200);
  g_mem.U32(G(Global::ui_holder), kUi);
  g_mem.U32(kUi, kBook);
  g_mem.U8(kBook + 0x394, 5);
  g_mem.U32(kBook + 0x340, 1);
  g_mem.U32(kBook + 0x320 + 8, kPage);
  g_mem.U32(kPage + 0x80, 30);
  g_mem.U32(kPage + 0x9C, kData);
  g_mem.U32(kData + 316, 14);
  g_mem.U32(kData + 328, 5);
  g_mem.U32(kData + 348, 0);
  r = Call("menu.char_select", Value::Object(), Grant::kRead);
  CHECK(text(Ok(r), "entry") == "null" && text(Ok(r), "entries") == "null" && text(Ok(r), "look") == "null",
        "no picker open: %s", json::Dump(r).c_str());
  g_mem.U32(kData + 348, 1);
  r = Call("menu.char_select", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("entry")->as_int() == 5 && Ok(r).Find("entries")->size() == 8 && text(Ok(r), "look") == "null" &&
            (*Ok(r).Find("entries"))[7].Find("colour")->as_int() == 7,
        "a character without looks: the 8 colours: %s", json::Dump(r).c_str());
  lk::picker::View v;
  v.open = true;
  v.entries.assign(8, {});
  v.entries.push_back(uuid(LookText(1)));
  v.entries.push_back(uuid(LookText(2)));
  lk::picker::SetCurrent(v);
  lk::picker::MoveCurrent(9);
  g_mem.U32(kData + 328, 2);
  r = Call("menu.char_select", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("entry")->as_int() == 9 && Ok(r).Find("entries")->size() == 10 && text(Ok(r), "look") == LookText(2) &&
            Ok(r).Find("colour")->as_int() == 2 && text((*Ok(r).Find("entries"))[8], "look") == LookText(1) &&
            text((*Ok(r).Find("entries"))[8], "name") == "Look 1",
        "on a look: %s", json::Dump(r).c_str());
  v.entries.assign(8, {});
  v.entries.push_back(mine.Content());
  v.entries.push_back({});  // (Custom)
  lk::picker::SetCurrent(v);
  lk::picker::MoveCurrent(9);
  r = Call("menu.char_select", Value::Object(), Grant::kRead);
  CHECK(Ok(r).Find("entries")->size() == 10 && text((*Ok(r).Find("entries"))[8], "look") == content &&
            text((*Ok(r).Find("entries"))[8], "name") == "Mine" &&
            text((*Ok(r).Find("entries"))[8], "palette_uuid") == LookText(200) &&
            (*Ok(r).Find("entries"))[9].Find("custom")->as_bool() && !(*Ok(r).Find("entries"))[9].Find("colour") &&
            Ok(r).Find("entry")->as_int() == 9 && text(Ok(r), "look") == "null",
        "a saved palette and Custom: %s", json::Dump(r).c_str());
  lk::picker::SetCurrent({});

  // replay.state: the header's look
  constexpr uint32_t kRep = 0x40110000, kHdr = 0x40120000;
  g_mem.Map(kRep, 0x2800);
  g_mem.Map(kHdr, 0x6000);
  g_mem.U32(G(Global::replay), kRep);
  g_mem.U32(kRep + 28, kHdr);
  g_mem.U32(kHdr + 96, 12);
  static const ReplaySource rs{nullptr, &FakeReplayLook};
  SetReplaySource(&rs);
  r = Call("replay.state", Value::Object(), Grant::kRead);
  CHECK(text(*Ok(r).Find("header"), "look_uuid") == LookText(9) && !Ok(r).Find("header")->Find("look_installed")->as_bool(),
        "a replay's look that isn't installed: %s", json::Dump(r).c_str());
  SetReplaySource(nullptr);
  r = Call("replay.state", Value::Object(), Grant::kRead);
  CHECK(text(*Ok(r).Find("header"), "look_uuid") == "null" && text(*Ok(r).Find("header"), "look_installed") == "null",
        "no source: null");
  CHECK(Calls().empty(), "API 29 calls no game function");
  pal::Change([](pal::Set& s) {
    s.store.Clear();
    s.received.Clear();
  });
  pal::Arm(nullptr);
  lk::ClearChoices();
  lk::Publish(nullptr);
  SetLooksSource(nullptr);
  SetIdsSource(nullptr);
}

// ---- API 31 (T-sense-player-hp, T-sense-stat-totals, T-sense-shop-rows): player.hurt, player.stats, menu.shop
struct HurtRec {
  uint32_t player;
  double amount;
  uint32_t opts;
};
static std::vector<HurtRec> g_hurts;
static bool g_clamp = false;
static int g_hurt_ran = 1;
static int FakeHurt(uint32_t player, double amount, uint32_t opts, int32_t* answer) {
  g_hurts.push_back({player, amount, opts});
  if (g_hurt_ran != 1) return g_hurt_ran;
  const uint32_t s = g_mem.Get32(g_mem.Get32(player + 0x924) + 0x58);   // (the game's damage, DEF left out here)
  const float hp = g_mem.GetF(s + 4);
  g_mem.F32(s + 4, (opts & 2) ? std::fmax(0.0f, hp - float(amount)) : std::fmax(1.0f, hp - float(amount)));
  *answer = 0;
  return 1;
}
static bool FakeClamp() { return g_clamp; }
static const HurtSource kFakeHurt{&FakeHurt, &FakeClamp};

static void TestApi31() {
  // player.hurt: the source missing, then the behaviour engine's hurt_self with each form
  Setup();
  SetHurtSource(nullptr);
  CHECK(Err(Call("player.hurt", Args({{"h", P()}, {"amount", 30}}), Grant::kControl)) == "unavailable", "no hurt source");
  SetHurtSource(&kFakeHurt);
  g_hurts.clear();
  g_clamp = false;
  g_hurt_ran = 1;
  Value r = Call("player.hurt", Args({{"h", P()}, {"amount", 30}}), Grant::kRead);
  CHECK(Err(r) == "permission" && Need(r) == "control", "player.hurt is a command: %s", json::Dump(r).c_str());
  r = Call("player.hurt", Args({{"h", P()}, {"amount", 30}}), Grant::kControl);
  CHECK(Ok(r).is_object() && Ok(r).Find("answer")->as_int() == 0 && Ok(r).Find("hp")->as_number() == 70.0 &&
            g_hurts.size() == 1 && g_hurts[0].player == kPlayer && g_hurts[0].amount == 30.0 && g_hurts[0].opts == 0,
        "player.hurt poison form: %s", json::Dump(r).c_str());
  CHECK(Err(Call("player.hurt", Args({{"h", P()}, {"amount", 0}}), Grant::kControl)) == "bad args", "amount 0 refused");
  CHECK(Err(Call("player.hurt", Args({{"h", P()}, {"amount", 2e6}}), Grant::kControl)) == "bad args", "amount 2e6 refused");
  CHECK(Err(Call("player.hurt", Args({{"h", P()}, {"amount", 5}, {"lethal", true}}), Grant::kControl)) == "bad args",
        "lethal without reaction refused");
  CHECK(Err(Call("player.hurt", Args({{"h", P()}, {"amount", 5}, {"reaction", 1}}), Grant::kControl)) == "bad args",
        "reaction must be a bool");
  r = Call("player.hurt", Args({{"h", P()}, {"amount", 5}, {"reaction", true}}), Grant::kControl);
  CHECK(Err(r) == "unavailable" && g_hurts.size() == 1, "a non-lethal reaction without the clamp: %s", json::Dump(r).c_str());
  g_clamp = true;
  r = Call("player.hurt", Args({{"h", P()}, {"amount", 5}, {"reaction", true}, {"from_back", true}}), Grant::kControl);
  CHECK(Ok(r).is_object() && g_hurts.size() == 2 && g_hurts[1].opts == 5 && Ok(r).Find("hp")->as_number() == 65.0,
        "reaction from behind with the clamp: %s", json::Dump(r).c_str());
  g_clamp = false;
  r = Call("player.hurt", Args({{"h", P()}, {"amount", 500}, {"reaction", true}, {"lethal", true}}), Grant::kControl);
  CHECK(Ok(r).is_object() && g_hurts.size() == 3 && g_hurts[2].opts == 3 && Ok(r).Find("hp")->as_number() == 0.0,
        "a lethal hit (no clamp needed): %s", json::Dump(r).c_str());
  r = Call("player.hurt", Args({{"h", P()}, {"amount", 5}}), Grant::kControl);
  CHECK(Err(r) == "bad target" && g_hurts.size() == 3, "a dead player: %s", json::Dump(r).c_str());
  g_mem.F32(kStats + 4, 100.0f);
  CHECK(Err(Call("player.hurt", Args({{"h", "p:6:1"}, {"amount", 5}}), Grant::kControl)) == "bad target",
        "another machine's player refused");
  CHECK(Err(Call("player.hurt", Args({{"h", E()}, {"amount", 5}}), Grant::kControl)) == "bad target", "an enemy refused");
  g_hurt_ran = 0;
  CHECK(Err(Call("player.hurt", Args({{"h", P()}, {"amount", 5}}), Grant::kControl)) == "refused", "refused before the call");
  g_hurt_ran = -1;
  CHECK(Err(Call("player.hurt", Args({{"h", P()}, {"amount", 5}}), Grant::kControl)) == "failed", "no call");
  g_hurt_ran = 1;
  SetHurtSource(nullptr);

  // player.stats: the game's getters; atk from slot 0's weapon row
  Setup();
  r = Call("player.stats", Args({{"h", P()}}), Grant::kRead);
  CHECK(Ok(r).is_object() && Ok(r).Find("str")->as_number() == 25 && Ok(r).Find("int")->as_number() == 30 &&
            Ok(r).Find("lck")->as_number() == 12 && Ok(r).Find("def")->as_number() == 18 && Ok(r).Find("atk")->is_null() &&
            Ok(r).Find("weapon")->as_int() == 0,
        "player.stats without a weapon: %s", json::Dump(r).c_str());
  const GuestCallRec* str = FirstCall(0x82452658);
  CHECK(str && str->args.size() == 1 && str->args[0] == kPlayer, "the STR getter gets the player");
  g_mem.U32(kEquip, 0x100);
  ClearCalls();
  r = Call("player.stats", Args({{"h", P()}}), Grant::kRead);
  const GuestCallRec* atk = FirstCall(0x824519C8);
  CHECK(Ok(r).Find("atk")->as_number() == 47 && Ok(r).Find("weapon")->as_int() == 0x100 && atk &&
            atk->args.size() == 2 && atk->args[0] == kPlayer && atk->args[1] == 7,
        "player.stats atk through the weapon's row: %s", json::Dump(r).c_str());
  g_mem.U32(kEquip, 0x200);   // (a weapon with no row: atk null)
  CHECK(Ok(Call("player.stats", Args({{"h", P()}}), Grant::kRead)).Find("atk")->is_null(), "no row: atk null");
  CHECK(Ok(Call("player.stats", Args({{"h", "p:6:1"}}), Grant::kRead)).Find("str")->as_number() == 25,
        "another machine's player is read too");
  CHECK(Err(Call("player.stats", Args({{"h", E()}}), Grant::kRead)) == "bad target", "an enemy refused");
  Setup(false);
  CHECK(Err(Call("player.stats", Args({{"h", P()}}), Grant::kRead)) == "unavailable", "no guest calls: unavailable");

  // menu.shop: page 60 (buy), tab 1, cursor 2, three rows
  Setup();
  constexpr uint32_t kUi = 0x40100000, kBook = 0x40101000, kPage = 0x40102000, kData = 0x40103000,
                     kRows = 0x40104000, kInv = 0x40105000;
  g_mem.Map(kUi, 0x10);
  g_mem.Map(kBook, 0x400);
  g_mem.Map(kPage, 0x100);
  g_mem.Map(kData, 0x240);
  g_mem.Map(kRows, 0x10);
  g_mem.Map(kInv, 0x10);
  CHECK(Ok(Call("menu.shop", Value::Object(), Grant::kRead)).is_null(), "no book: null");
  g_mem.U32(G(Global::ui_holder), kUi);
  g_mem.U32(kUi, kBook);
  g_mem.U8(kBook + 0x394, 5);
  g_mem.U32(kBook + 0x340, 1);
  g_mem.U32(kBook + 0x320 + 8, kPage);
  g_mem.U32(kPage + 0x80, 59);
  g_mem.U32(kPage + 0x9C, kData);
  CHECK(Ok(Call("menu.shop", Value::Object(), Grant::kRead)).is_null(), "the shop's entry page 59: null");
  g_mem.U32(kPage + 0x80, 60);
  g_mem.U32(kData + 0x164, 1);
  g_mem.U32(kData + 0x168 + 4, 2);
  g_mem.U32(kData + 0x188, 3);
  g_mem.U32(kData + 0x18C, 0);
  g_mem.U32(kData + 0x194, kRows);
  g_mem.U32(kData + 0x198, kRows + 4);   // (the vector holds one row though count says 3: one row)
  g_mem.U32(kData + 0x1BC, kInv);
  g_mem.U32(kRows + 0, 0x80D);
  CHECK(Ok(Call("menu.shop", Value::Object(), Grant::kRead)).Find("rows")->size() == 1, "rows bounded by the vector");
  g_mem.U32(kData + 0x198, kRows - 4);   // (a vector end before its begin: no rows)
  CHECK(Ok(Call("menu.shop", Value::Object(), Grant::kRead)).Find("rows")->size() == 0, "a bad vector: no rows");
  g_mem.U32(kData + 0x198, kRows + 12);
  g_mem.U32(kRows + 0, 0x80D);
  g_mem.U32(kRows + 4, 0x100);
  g_mem.U32(kRows + 8, 0x101);
  g_mem.U32(SaveAt(0x2474), 2600);
  r = Call("menu.shop", Value::Object(), Grant::kRead);
  const Value& sh = Ok(r);
  const Value* rows = sh.is_object() ? sh.Find("rows") : nullptr;
  CHECK(sh.is_object() && sh.Find("type")->as_int() == 60 && sh.Find("mode")->as_string() == "buy" &&
            sh.Find("tab")->as_int() == 1 && sh.Find("cursor")->as_int() == 2 && sh.Find("count")->as_int() == 3 &&
            sh.Find("dialog")->as_string() == "list" && !sh.Find("filter_open")->as_bool() &&
            sh.Find("gold")->as_int() == 2600 && rows && rows->size() == 3,
        "menu.shop page 60: %s", json::Dump(r).c_str());
  if (rows && rows->size() == 3) {
    const Value& a = (*rows)[0];
    const Value& b = (*rows)[1];
    const Value& c = (*rows)[2];
    CHECK(a.Find("item")->as_int() == 0x80D && a.Find("price")->as_int() == 1000 && a.Find("owned")->as_int() == 2 &&
              a.Find("buyable")->as_bool() && a.Find("item_uuid")->is_null(),
          "row 0 buyable: %s", json::Dump(a).c_str());
    CHECK(b.Find("price")->as_int() == 3000 && !b.Find("buyable")->as_bool(), "row 1 too dear: %s", json::Dump(b).c_str());
    CHECK(c.Find("owned")->as_int() == 9 && !c.Find("buyable")->as_bool(), "row 2 owned 9: %s", json::Dump(c).c_str());
  }
  const GuestCallRec* own = FirstCall(0x82459238);
  CHECK(own && own->args.size() == 2 && own->args[0] == kInv && own->args[1] == 0x80D, "owned asks the page's inventory");
  CHECK(Ok(Call("menu.screen", Value::Object(), Grant::kRead)).Find("page")->Find("cursor")->as_int() == 2,
        "menu.screen gives the shop's cursor");
  g_mem.U32(kData + 0x210, 1);
  g_mem.U8(kData + 0x1C0, 1);
  g_mem.U32(kPage + 0x80, 61);   // (the sell page pays price >> 2; buyable is page 60's)
  r = Call("menu.shop", Value::Object(), Grant::kRead);
  rows = Ok(r).is_object() ? Ok(r).Find("rows") : nullptr;
  CHECK(Ok(r).is_object() && Ok(r).Find("mode")->as_string() == "sell" && Ok(r).Find("dialog")->as_string() == "count" &&
            Ok(r).Find("filter_open")->as_bool() && rows && rows->size() == 3 && (*rows)[0].Find("price")->as_int() == 250 &&
            (*rows)[0].Find("buyable")->is_null(),
        "menu.shop page 61: %s", json::Dump(r).c_str());
  g_mem.U32(kRows + 4, 0xFFFFFFFFu);   // (not an item id: no game call for it)
  ClearCalls();
  r = Call("menu.shop", Value::Object(), Grant::kRead);
  rows = Ok(r).is_object() ? Ok(r).Find("rows") : nullptr;
  CHECK(rows && rows->size() == 3 && (*rows)[1].Find("price")->is_null() && (*rows)[1].Find("owned")->is_null() &&
            CountCalls(0x823C9C98) == 2,
        "a row that is no item id gets no game call: %s", json::Dump(r).c_str());
  g_mem.U32(kData + 0x188, 0);
  r = Call("menu.shop", Value::Object(), Grant::kRead);
  CHECK(Ok(r).is_object() && Ok(r).Find("rows")->size() == 0, "an empty list: %s", json::Dump(r).c_str());
  Setup(false);
  g_mem.Map(kUi, 0x10);
  g_mem.Map(kBook, 0x400);
  g_mem.Map(kPage, 0x100);
  g_mem.Map(kData, 0x240);
  g_mem.Map(kRows, 0x10);
  g_mem.U32(G(Global::ui_holder), kUi);
  g_mem.U32(kUi, kBook);
  g_mem.U8(kBook + 0x394, 5);
  g_mem.U32(kBook + 0x340, 1);
  g_mem.U32(kBook + 0x320 + 8, kPage);
  g_mem.U32(kPage + 0x80, 60);
  g_mem.U32(kPage + 0x9C, kData);
  g_mem.U32(kData + 0x188, 1);
  g_mem.U32(kData + 0x194, kRows);
  g_mem.U32(kData + 0x198, kRows + 4);
  g_mem.U32(kRows, 0x80D);
  r = Call("menu.shop", Value::Object(), Grant::kRead);
  rows = Ok(r).is_object() ? Ok(r).Find("rows") : nullptr;
  CHECK(rows && rows->size() == 1 && (*rows)[0].Find("item")->as_int() == 0x80D && (*rows)[0].Find("price")->is_null() &&
            (*rows)[0].Find("buyable")->is_null(),
        "no guest calls: the rows without price: %s", json::Dump(r).c_str());
}

// A title that exits while a call runs in the game (rex::ThreadStop unwinds the drain): the API stays on for a title
// launched again in this process, and every waiting call still gets its answer (a pipe client's place in flight).
static void TestThreadStop() {
  Setup();
  std::vector<std::string> got(3, "none");
  for (int i = 0; i < 3; ++i)
    Queue("player.heal", Args({{"h", P()}, {"hp", 20 + i}}), Grant::kTest,
          [&got, i](const Value& r) { got[i] = Err(r).empty() ? "ok" : Err(r); });
  g_end_thread = true;
  bool ended = false;
  std::thread([&] {
    try {
      Drain();
    } catch (const rex::ThreadStop& stop) {
      ended = stop.exit_code == 3;
    }
  }).join();
  CHECK(ended, "the stop goes on through the drain");
  CHECK(got == std::vector<std::string>(3, "stopped"), "the waiting calls: %s, %s, %s", got[0].c_str(), got[1].c_str(),
        got[2].c_str());
  std::string next = "none";
  Queue("player.heal", Args({{"h", P()}, {"hp", 5}}), Grant::kTest,
        [&next](const Value& r) { next = Err(r).empty() ? "ok" : Err(r); });
  Drain();
  CHECK(next == "ok", "the API answers after a thread's end: %s", next.c_str());
}

int main() {
  TestGrants();
  TestHeal();
  TestCast();
  TestEquip();
  TestSave();
  TestItemExt();
  TestStageAndEnemies();
  TestInput();
  TestOnline();
  TestOrder();
  TestThreadStop();
  TestMembers();
  TestApi7();
  TestApi6();
  TestApi9();
  TestApi22Menus();
  TestApi10();
  TestSpawn();
  TestApi17();
  TestApi29();
  TestApi31();
  ResetForTest();
  bus::ResetForTest();
  std::printf("test_api_commands: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
