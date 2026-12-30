// OpenHoD game API model, offline test (no game): the generated views (model_gen.h, from fields.toml) read the right
// offsets of a fake guest image, big-endian, with their ranges; the boot check (Model::Check) reads only and a broken
// fact turns off only the names that depend on it; writes keep to a writable row's limits.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../api/model/model.h"
#include "../chars/current.h"
#include "../chars/rowblocks.h"
#include "../api/model/model_game.h"   // (FastGuestMem: header-only)

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

using namespace hod::api::model;

static int g_fail, g_pass;
#define CHECK(c, what)                               \
  do {                                               \
    if (c) {                                         \
      g_pass++;                                      \
    } else {                                         \
      g_fail++;                                      \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                \
  } while (0)

// A sparse guest image: 4 KiB pages made by Put; any other address reads and writes nothing. Counts writes (the boot
// check must make none).
class FakeMem final : public Mem {
 public:
  bool Read(uint32_t addr, void* out, uint32_t n) const override {
    for (uint32_t k = 0; k < n; k++) {
      if (denied_.count((addr + k) & ~3u)) return false;
      auto it = pages_.find((addr + k) >> 12);
      if (it == pages_.end()) return false;
      static_cast<uint8_t*>(out)[k] = it->second[(addr + k) & 0xFFF];
    }
    return true;
  }
  bool Write(uint32_t addr, const void* in, uint32_t n) const override {
    for (uint32_t k = 0; k < n; k++)
      if (!pages_.count((addr + k) >> 12)) return false;
    for (uint32_t k = 0; k < n; k++) pages_[(addr + k) >> 12][(addr + k) & 0xFFF] = static_cast<const uint8_t*>(in)[k];
    writes++;
    return true;
  }
  void Map(uint32_t addr, uint32_t n) {
    for (uint64_t p = addr >> 12; p <= (uint64_t(addr) + n - 1) >> 12; p++) pages_[uint32_t(p)].resize(0x1000);
  }
  void Deny(uint32_t addr) { denied_.insert(addr & ~3u); }   // (a word the title can't read)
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
  uint32_t Get32(uint32_t a) const {
    uint8_t b[4] = {};
    Read(a, b, 4);
    return uint32_t(b[0]) << 24 | b[1] << 16 | b[2] << 8 | b[3];
  }
  mutable int writes = 0;

 private:
  void Raw(uint32_t a, const void* p, uint32_t n) {
    Map(a, n);
    for (uint32_t k = 0; k < n; k++) pages_[(a + k) >> 12][(a + k) & 0xFFF] = static_cast<const uint8_t*>(p)[k];
  }
  mutable std::map<uint32_t, std::vector<uint8_t>> pages_;
  std::set<uint32_t> denied_;
};

// The fake world (addresses of the objects the globals point to)
constexpr uint32_t kMgr = 0x40000000, kTable = 0x40001000, kPlayer = 0x40010000, kCtrl = 0x40020000,
                   kStats = 0x40030000, kCharTab = 0x40040000, kHandles = 0x40041000, kEnemy = 0x40050000,
                   kRecord = 0x40060000, kStageMgr = 0x40070000, kWorld = 0x40080000, kMapHdr = 0x40081000,
                   kCells = 0x40082000, kOverlay = 0x40083000, kAreas = 0x40090000, kList = 0x400A0000,
                   kVec = 0x400B0000, kRec0 = 0x400C0000, kRec1 = 0x400C0100, kShape = 0x400C0800,
                   kCamera = 0x400D0000, kUi = 0x400D1000, kBook = 0x400E0000, kPage = 0x400F0000,
                   kMsg = 0x400F1000;
constexpr uint32_t kPlayerHandle = 0x00010003, kEnemyHandle = 0x00020005;

static void Build(FakeMem& m) {
  // every global's own memory (the image's data: slots 0 until set, statics as far as their fields read)
  for (int g = 0; g < kGlobalCount; g++) m.Map(kGlobals[g].addr, kGlobals[g].span);
  m.U32(0x8291D9F0, kMgr);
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
  m.F32(kPlayer + 0x980, -10.0f);
  m.F32(kPlayer + 0x98C, 0.0f);
  m.U32(kPlayer + 0x924, kCtrl);
  m.U32(kPlayer + 0x930, 1);
  m.U32(kPlayer + 0x938, 0);
  m.U8(kPlayer + 0x9A0, 1);
  m.U32(kPlayer + 0xB38, 7);
  m.U32(kCtrl + 0x58, kStats);
  m.U32(kCtrl + 0x23C, 1);
  m.U32(kCtrl + 0x250, 1);
  m.F32(kStats + 4, 320.0f);
  m.F32(kStats + 8, 40.0f);
  m.F32(kStats + 0x10, 300.0f);
  m.F32(kStats + 0x1C, 20.0f);
  m.U32(0x8291D968, kCharTab);
  m.U32(kCharTab + 0x14, kHandles);
  m.Map(kHandles, 24);
  m.U32(kHandles + 0, kPlayerHandle);
  m.U32(kHandles + 4, kEnemyHandle);   // (not a player: Players() skips it)
  m.Map(kEnemy, 0x300);
  m.U32(kEnemy + 4, kEnemyHandle);
  m.U32(kEnemy + 8, 0x4);
  m.F32(kEnemy + 0x58, 744.0f);
  m.F32(kEnemy + 0x5C, 736.0f);
  m.F32(kEnemy + 0x80, -30.0f);
  m.F32(kEnemy + 0x78, 1.0f);
  m.F32(kEnemy + 0x98, 50.0f);
  m.F32(kEnemy + 0x9C, 60.0f);
  m.U32(kEnemy + 0xC0, kRecord);
  m.U8(kEnemy + 0x17, 0);
  m.U8(kEnemy + 0x1D2, 1);
  m.U16(kEnemy + 0x228, 0x1234);
  m.F32(kEnemy + 0x240, 12.5f);
  m.Str(kRecord + 0x50, "Zombie");
  m.U32(0x8291D9C8, kStageMgr);
  m.U32(kStageMgr + 4, 3);
  m.U32(kStageMgr + 0x0C, 2);
  m.U32(kStageMgr + 0x4C, 0);
  m.F32(kStageMgr + 0x50, 12.5f);
  m.F32(kStageMgr + 0x60, 0.0f);
  m.F32(kStageMgr + 0x64, 600.0f);
  m.U32(0x8291D918, kWorld);
  m.U32(kWorld + 4, kAreas);
  m.U32(kWorld + 8, kAreas + 4);
  m.U32(kWorld + 0x10, kMapHdr);
  m.U32(kWorld + 0x14, kCells);
  m.U32(kWorld + 0x18, kOverlay);
  m.U16(kMapHdr + 4, 4);
  m.U16(kMapHdr + 6, 3);
  m.Map(kCells, 24);
  m.U16(kCells + 2 * (2 * 4 + 1), 0x0702);   // (x 1, y 2): room 7, code 2
  m.U16(kCells + 2 * (1 * 4 + 2), 0x0500);   // (x 2, y 1): room 5, code 0; the overlay gives 9
  m.Map(kOverlay, 12);
  m.U8(kOverlay + 1 * 4 + 2, 0x09);
  m.U32(kAreas, kList);
  m.U32(kList + 0x24, kVec);
  m.U32(kList + 0x28, kVec + 8);
  m.U32(kList + 0x34, kVec + 8);   // (probe side: empty)
  m.U32(kList + 0x38, kVec + 8);
  m.U32(kVec, kRec0);
  m.U32(kVec + 4, kRec1);
  m.U32(kRec0 + 4, 0x80020021);
  m.U8(kRec0 + 8, 3);
  m.U32(kRec0 + 12, kShape);
  m.U32(kRec0 + 20, kPlayerHandle);
  m.U32(kRec1 + 4, 0x80000008);
  m.U32(kShape + 4, 1);
  m.F32(kShape + 8, 290.0f);
  m.F32(kShape + 20, 736.0f);
  m.U32(0x8291D9B8, kCamera);
  m.F32(kCamera + 664, 2.0f);
  m.F32(kCamera + 736, 100.0f);
  m.F32(kCamera + 740, -416.0f);
  m.U32(0x8291CFAC, 720);
  m.U32(0x8291CFAC + 0xC, 1280);
  m.U8(0x82933588 + 0x1013, 5);
  m.U8(0x82933588 + 0xFC1, 6);
  m.U32(0x829345A0 + 0x28 + 5 * 60 + 8 * 4, 0x80D);   // (Shanoa, id 6: slot 8 = glyph 0x80D)
  m.U8(0x829345A0 + 0x3E8 + 0x80D, 0x13);
  m.U32(0x829345A0 + 0x2474, 12345);
  m.U8(0x829345A0 + 0x2628 + 5, 1);
  m.U32(0x8291D954, kUi);
  m.U32(kUi, kBook);
  m.U8(kBook + 916, 5);
  m.U32(kBook + 832, 1);
  m.U32(kBook + 800 + 8, kPage);
  m.U32(kPage + 128, 37);
  m.U8(kPage + 153, 1);
  m.U32(0x8291D8EC, kMsg);
  m.U32(kMsg + 40, 0xFFFFFFFE);
}

static bool Has(const std::vector<std::string>& log, const char* what) {
  for (const auto& l : log)
    if (l.find(what) != std::string::npos) return true;
  return false;
}

static Model::Env AllFunctions(std::set<uint32_t> missing = {}) {
  Model::Env e;
  e.function_exists = [missing](uint32_t fn) { return !missing.count(fn); };
  return e;
}

// The fields a global or a field turns off with it: those reached through it, transitively.
static bool ReachesGlobal(int f, int g) {
  for (int k = f; k >= 0; k = kFields[k].parent >= 0 ? kFields[k].parent : -1) {
    if (kFields[k].root == g) return true;
    if (kFields[k].via >= 0 && ReachesGlobal(kFields[k].via, g)) return true;
  }
  return false;
}
static bool ReachesField(int f, int target) {
  if (f == target) return true;
  if (kFields[f].parent >= 0 && ReachesField(kFields[f].parent, target)) return true;
  return kFields[f].via >= 0 && ReachesField(kFields[f].via, target);
}

static void TestViews() {
  FakeMem mem;
  Build(mem);
  Model m(&mem);
  const auto log = m.Check(AllFunctions());
  char ok[64];
  snprintf(ok, sizeof ok, "api model ok (%d fields)", kFieldCount);
  CHECK(log.size() == 1 && log[0] == ok, "boot: one line, all fields ok");
  CHECK(m.FieldsOn() == kFieldCount && m.Checked(), "every field on");
  CHECK(mem.writes == 0, "the boot check writes nothing");
  CHECK(kFieldCount >= 60, "at least the step-1 set");

  // players
  const auto players = m.Players();
  CHECK(players.size() == 1 && players[0].addr() == kPlayer, "Players(): the list's one player entity");
  const PlayerView p = m.Player(0);
  CHECK(p.x() == 300.0f && p.y() == 736.0f, "player x/y (feet) +0x8D4/+0x8D8");
  CHECK(p.hurt_x0() == -10.0f && p.hurt_y1() == 0.0f, "player hurt box");
  CHECK(p.is_local() == 1u && p.number() == 0 && p.hit_lock() == uint8_t(1) && p.invulnerable() == 7u,
        "player local / number / hit lock / invulnerable");
  for (uint32_t n : {32u, 63u, 64u, 65u, 255u, 100000u, 0x7FFFFFFFu}) {   // (a member who joins again gets a new number)
    mem.U32(kPlayer + 0x938, n);
    CHECK(m.Player(0).number() == static_cast<int32_t>(n), "any player number, as the game gives it");
  }
  mem.U32(kPlayer + 0x938, 0xFFFFFFFFu);
  CHECK(!m.Player(0).number(), "a negative player number is none");
  mem.U32(kPlayer + 0x938, 0);
  const PlayerCtrlView c = p.ctrl_view();
  CHECK(c.addr() == kCtrl && c.state() == 1u && c.facing_left() == 1u, "player ctrl: state, facing");
  const PlayerStatsView s = c.stats_view();
  CHECK(s.hp() == 320.0f && s.mp() == 40.0f && m.HpMax(s) == 320.0f, "player HP, MP, max HP = base + bonus");
  CHECK(!m.Player(1), "seat 1 is the enemy's handle: not a player");
  CHECK(!m.Player(6), "seat 6 is outside the list");
  CHECK(m.EntityOf(kPlayerHandle) == kPlayer && m.EntityOf(kPlayerHandle + 0x10000) == 0,
        "EntityOf: a stale generation is no entity");
  CHECK(m.EntityOf(0x00000009) == 0, "EntityOf: an index past the table");

  // enemies
  const EnemyView e = m.Enemy(kEnemyHandle);
  CHECK(e.addr() == kEnemy && !m.Enemy(kPlayerHandle), "Enemy(): kind 0x4 only");
  CHECK(e.x() == 744.0f && e.y() == 736.0f && e.vx() == -30.0f && e.facing() == 1.0f, "enemy x/y/vx/facing");
  CHECK(e.hp() == 50.0f && e.hp_max() == 60.0f, "enemy HP / max");
  CHECK(e.dead() == uint8_t(0) && e.dying() == uint8_t(1) && e.net_id() == uint16_t(0x1234) &&
            e.pending_damage() == 12.5f,
        "enemy dead / dying / net id / pending damage");
  CHECK(e.record_view().name() == std::string("Zombie"), "enemy kind name through its record");

  // stage manager, camera, back buffer, GameData, save, menus
  const StageManagerView sm = StageManagerOf(m);
  CHECK(sm.state() == 3u && sm.stage_index() == 2 && sm.result() == 0 && sm.elapsed() == 12.5f &&
            sm.penalty() == 0.0f && sm.limit() == 600.0f,
        "stage manager state / index / result / elapsed / penalty / limit");
  for (const int32_t r : {-4, -2, -1, 255}) {
    mem.U32(kStageMgr + 0x4C, static_cast<uint32_t>(r));
    CHECK(sm.result() == r, "a stage's result, also below -1 (Quit Stage: -2)");
  }
  mem.U32(kStageMgr + 0x4C, static_cast<uint32_t>(-5));
  CHECK(!sm.result(), "no result there is");
  mem.U32(kStageMgr + 0x4C, 0);
  CHECK(CameraOf(m).zoom() == 2.0f && CameraOf(m).scroll_x() == 100.0f && CameraOf(m).scroll_y() == -416.0f,
        "camera zoom / scroll");
  CHECK(BackbufferOf(m).width() == 1280 && BackbufferOf(m).height() == 720, "back buffer size");
  CHECK(GameOf(m).presence() == uint8_t(5) && GameOf(m).local_character() == uint8_t(6), "presence, local character");
  const SaveView sv = SaveOf(m);
  CHECK(sv.equip(6, 8) == 0x80Du && sv.equip(6, 7) == 0u, "save equip (character 6, slot 8)");
  CHECK(!sv.equip(0, 0) && !sv.equip(17, 0) && !sv.equip(1, 15), "save equip: index bounds");
  {
    // a mod character (chars/current.h, rowblocks.h): the wide current and selected id, its rows in its own block
    namespace ch = hod::chars;
    const uint32_t run = ch::RunIdAt(299), gd = GameOf(m).addr(), kBlock = 0x40F00000;
    const auto gd_byte = GameOf(m).local_character();
    CHECK(ch::kSaveModel == sv.addr() && ch::kGameData == gd, "the rows' save model and GameData are the model's");
    CHECK(!sv.equip(run, 0) && !sv.playtime(run) && !sv.set_slot14_count(run, 1), "no row block: no rows");
    mem.Map(kBlock, ch::kRowBlockBytes);
    ch::SetRowBlock(run, kBlock);
    mem.U32(kBlock + 4 * 8, 0x00A00123);
    mem.U32(kBlock + 60, 777);
    mem.U8(kBlock + 87, 1);
    mem.U32(kBlock + 88 + 4 * 49, 55);
    mem.U8(kBlock + 288, 9);
    CHECK(sv.equip(run, 8) == 0x00A00123u && sv.equip(run, 0) == 0u && !sv.equip(run, 15), "a mod character's equip row");
    CHECK(sv.playtime(run) == 777u && sv.equip_initialised(run) == uint8_t(1) && sv.mastery(run, 49) == 55u &&
              !sv.mastery(run, 50) && sv.slot14_count(run) == uint8_t(9),
          "a mod character's play time, initialised flag, mastery and slot-14 count");
    CHECK(sv.set_equip(run, 3, 0x77) && sv.equip(run, 3) == 0x77u && sv.set_slot14_count(run, 4) &&
              sv.slot14_count(run) == uint8_t(4),
          "written to its block");
    CHECK(!sv.equip(run + 1, 8), "another number: none");
    // (the wide values as current.h keeps them beside the bytes; no base pointer here, so set directly)
    CHECK(GameOf(m).local_character() == gd_byte, "nothing kept: the byte");
    {
      std::lock_guard lock(ch::current_detail::g_mu);
      ch::current_detail::g_id = {true, gd, run, ch::kNarrowId};
      ch::current_detail::g_bytes[sv.addr() + 0x32C8] = {true, 0, run, ch::kNarrowId};
    }
    CHECK(GameOf(m).local_character() == gd_byte, "the byte changed under it: the byte");
    mem.U8(gd + 0xFC1, ch::kNarrowId);
    mem.U8(sv.addr() + 0x32C8, ch::kNarrowId);
    CHECK(GameOf(m).local_character() == run && sv.selected_character() == run, "the wide current and selected id");
    mem.U8(gd + 0xFC1, *gd_byte);
    mem.U8(sv.addr() + 0x32C8, 6);
    CHECK(sv.selected_character() == 6u, "a stock write of the selected byte: the byte");
    ch::ResetCurrent();
    ch::ClearRowBlocks();
  }
  CHECK(sv.inventory(0x80D) == uint8_t(0x13) && !sv.inventory(8331), "save inventory byte, bounds");
  CHECK(sv.gold() == 12345u && sv.equip_initialised(6) == uint8_t(1), "gold, equipment initialised");
  CHECK(MsgboxOf(m).state() == -2, "message box open (-2)");
  const MenuBookView book = UiOf(m).book_view();
  CHECK(book.state() == uint8_t(5) && book.slot() == 1u && book.page_view(1).type() == 37u &&
            book.page_view(1).done() == uint8_t(1),
        "menu book state / slot / page type");
  CHECK(!book.page(4), "menu page slot bound");

  // collision world, cells, records, shapes
  const StageWorldView w = StageWorldOf(m);
  CHECK(w.map_view().width() == uint16_t(4) && w.map_view().height() == uint16_t(3), "map size in cells");
  CHECK(m.Cell(1, 2) == uint16_t(0x0702), "cell: room high byte, code low byte");
  CHECK(m.Cell(2, 1) == uint16_t(0x0509), "cell: the overlay byte wins");
  CHECK(!m.Cell(4, 0) && !m.Cell(0, 3), "cell: off the map");
  const CollListView L = w.area_list_view(0);
  CHECK(L.addr() == kList, "area list 0");
  const auto recs = m.Records(L, 0);
  CHECK(recs.size() == 2 && recs[0].flags() == 0x80020021u && recs[0].area() == uint8_t(3) &&
            recs[0].owner() == kPlayerHandle,
        "attack-side records: flags, area, owner");
  CHECK(recs.size() == 2 && recs[0].shape_view().kind() == 1u && recs[0].shape_view().p(0) == 290.0f &&
            recs[0].shape_view().p(3) == 736.0f && !recs[0].shape_view().p(8),
        "a record's shape: kind, points, index bound");
  CHECK(recs.size() == 2 && !recs[1].shape_view(), "a record without a shape");
  CHECK(m.Records(L, 1).empty() && m.Records(L, 3).empty(), "empty side, unknown side");

  // ranges: a read outside the row's range or not finite is refused
  mem.F32(kPlayer + 0x8D4, 5e7f);
  CHECK(!p.x(), "player x outside its range: refused");
  mem.F32(kPlayer + 0x8D4, NAN);
  CHECK(!p.x(), "player x NaN: refused");
  mem.F32(kPlayer + 0x8D4, 300.0f);
  mem.U32(kPlayer + 0x924, 0x5);
  CHECK(!p.ctrl() && !p.ctrl_view() && !p.ctrl_view().state(), "a pointer that is not a guest pointer: no view");
  mem.U32(kPlayer + 0x924, kCtrl);
  mem.U32(kStageMgr + 4, 999);
  CHECK(!sm.state(), "stage manager state outside its range: refused");
  mem.U32(kStageMgr + 4, 3);
  CHECK(!PlayerView().x() && !EnemyView(m, 0).hp(), "a null view reads nothing");

  // writes: only writable rows, inside their limits, big-endian
  const int before = mem.writes;
  CHECK(e.set_hp(10.0f) && e.hp() == 10.0f && mem.Get32(kEnemy + 0x98) == 0x41200000u, "enemy set_hp, big-endian");
  CHECK(!e.set_hp(-1.0f) && !e.set_hp(2e7f) && !e.set_hp(NAN) && e.hp() == 10.0f, "enemy set_hp outside its limits");
  CHECK(sm.set_limit(900.0f) && sm.limit() == 900.0f && !sm.set_limit(1e6f), "stage limit write, limit");
  CHECK(mem.writes == before + 2, "only the accepted writes reached memory");
  CHECK(!WriteU(&m, Field::player_is_local, kPlayer + 0x930, 0), "a row that is not writable refuses a write");
}

static void TestBrokenFacts() {
  // 1. a field's source function missing from the build: only the rows read from it go off
  {
    FakeMem mem;
    Build(mem);
    Model m(&mem);
    const uint32_t fn = 0x8244A450;
    const auto log = m.Check(AllFunctions({fn}));
    int expect_off = 0;
    bool only = true;
    for (int f = 0; f < kFieldCount; f++) {
      const bool own = kFields[f].check_fn == fn;
      expect_off += own;
      if (m.On(Field(f)) == own) only = false;
    }
    CHECK(expect_off == 7 && only, "sub_8244A450 missing: exactly its 7 rows off (x, y, hurt box, invulnerable)");
    CHECK(Has(log, "api model: player.x off: its source function sub_8244A450 is not in this build"), "log names it");
    CHECK(Has(log, "fields on (the rest are unavailable; the game is not changed)"), "log: a summary, not ok");
    const PlayerView p = m.Player(0);
    CHECK(!p.x() && p.hit_lock() == uint8_t(1) && p.ctrl_view().stats_view().hp() == 320.0f, "the others still read");
    CHECK(mem.writes == 0, "no writes");
  }
  // 2. a pointer field's fact fails: what is reached through it goes off with it
  {
    FakeMem mem;
    Build(mem);
    Model m(&mem);
    m.Check(AllFunctions({0x8244E268}));   // (player.ctrl's source)
    const int ctrl = int(Field::player_ctrl);
    bool only = true;
    for (int f = 0; f < kFieldCount; f++)
      if (m.On(Field(f)) == ReachesField(f, ctrl)) only = false;
    CHECK(only, "player.ctrl off: ctrl and stats rows off, nothing else");
    CHECK(!m.Player(0).ctrl_view().state() && m.Player(0).x() == 300.0f, "ctrl rows unavailable, x still reads");
  }
  // 3. a global's address unreadable: the objects reached from it go off, nothing else
  {
    FakeMem mem;
    Build(mem);
    mem.Deny(0x8291D918);
    Model m(&mem);
    const auto log = m.Check(AllFunctions());
    bool only = true, globals_ok = true;
    for (int g = 0; g < kGlobalCount; g++)
      if (m.On(Global(g)) == (g == int(Global::stage_world))) globals_ok = false;
    int off = 0;
    for (int f = 0; f < kFieldCount; f++) {
      const bool want_off = ReachesGlobal(f, int(Global::stage_world));
      off += want_off;
      if (m.On(Field(f)) == want_off) only = false;
    }
    CHECK(globals_ok && only && off >= 20, "stage world unreadable: the collision, map and shape rows off, nothing else");
    CHECK(Has(log, "api model: stage_world (0x8291D918) off: its address is not readable guest memory"), "log");
    CHECK(Has(log, "api model: off with what they are reached through: stage_world.area_lists"), "log lists them");
    CHECK(!m.Cell(1, 2) && m.Player(0).x() == 300.0f && SaveOf(m).gold() == 12345u, "the rest still reads");
  }
  // 4. a slot holding a value that is not a guest pointer (a wrong address for this build)
  {
    FakeMem mem;
    Build(mem);
    mem.U32(0x8291D9B8, 0x00000005);
    Model m(&mem);
    const auto log = m.Check(AllFunctions());
    bool only = true;
    for (int f = 0; f < kFieldCount; f++)
      if (m.On(Field(f)) == ReachesGlobal(f, int(Global::camera))) only = false;
    CHECK(!m.On(Global::camera) && only, "camera slot out of range: camera rows off, nothing else");
    CHECK(Has(log, "api model: camera (0x8291D9B8) off: its slot holds a value that is not a guest pointer (0x00000005)"),
          "log names the value");
  }
  // 5. a global's dependency: GameData's source missing turns the save model off with it
  {
    FakeMem mem;
    Build(mem);
    Model m(&mem);
    m.Check(AllFunctions({0x82223348}));
    CHECK(!m.On(Global::game_data) && !m.On(Global::save) && !SaveOf(m).gold() && StageManagerOf(m).limit() == 600.0f,
          "GameData off: the save model off too; the stage manager still reads");
  }
  // 6. [guess] rows are never in the check set
  {
    int guesses = 0;
    bool none_checked = true;
    for (int f = 0; f < kFieldCount; f++)
      if (kFields[f].guess) {
        guesses++;
        none_checked = none_checked && kFields[f].check_fn == 0;
      }
    CHECK(guesses >= 1 && none_checked, "guess rows carry no check");
    FakeMem mem;
    Build(mem);
    Model m(&mem);
    m.Check(AllFunctions());
    CHECK(m.On(Field::stage_world_area_lists_end), "a guess row is on (flagged, not checked)");
  }
  // 6b. another build: rows that don't list it are off
  {
    FakeMem mem;
    Build(mem);
    Model m(&mem);
    Model::Env env = AllFunctions();
    env.build = "base";
    const auto log = m.Check(env);
    CHECK(m.FieldsOn() == 0 && !m.Player(0) && Has(log, "facts are not known to hold for this build (base)"),
          "a build the facts don't list: every tu2 row off");
    env.build = "tu2";
    m.Check(env);
    CHECK(m.FieldsOn() == kFieldCount, "build tu2: all on");
  }
  // 7. no memory at all: everything off, the check still returns
  {
    Model m(nullptr);
    m.Check(AllFunctions());
    CHECK(m.FieldsOn() == 0 && !m.Player(0) && !StageManagerOf(m).state(), "no memory: every name off");
  }
  // 8. every row has a source with a tag and a build
  {
    bool ok = true;
    for (int f = 0; f < kFieldCount; f++)
      ok = ok && kFields[f].source && strchr(kFields[f].source, '[') && kFields[f].builds && *kFields[f].builds;
    for (int g = 0; g < kGlobalCount; g++) ok = ok && kGlobals[g].source && strchr(kGlobals[g].source, '[');
    CHECK(ok, "sources and builds");
  }
}

// model_game.h's FastGuestMem (the behaviour engine's reads): a fault on a reserved-but-uncommitted page or a write to a
// read-only page is a refused access, never a host fault; ranges the title can never use are refused untouched.
static uint8_t* g_fast_base;
static uint8_t* FastBase() { return g_fast_base; }
static void TestFastMem() {
  // guest 0x10000..0x40000 reserved; 0x10000..0x20000 committed read-write, 0x20000..0x21000 read-only, the rest not
  uint8_t* r = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x30000, MEM_RESERVE, PAGE_NOACCESS));
  CHECK(r && VirtualAlloc(r, 0x10000, MEM_COMMIT, PAGE_READWRITE) && VirtualAlloc(r + 0x10000, 0x1000, MEM_COMMIT, PAGE_READWRITE),
        "fast mem: the fake guest pages");
  if (!r) return;
  g_fast_base = r - 0x10000;
  const FastGuestMem none(nullptr), mem(&FastBase);
  uint32_t v = 0x11223344, got = 0;
  CHECK(mem.Write(0x10010, &v, 4) && mem.Read(0x10010, &got, 4) && got == v, "fast mem: a committed page reads and writes");
  CHECK(!none.Read(0x10010, &got, 4), "fast mem: no guest base: refused");
  got = 7;
  CHECK(!mem.Read(0x21000, &got, 4) && got == 7, "fast mem: an uncommitted page is refused (the guard, no fault)");
  CHECK(!mem.Read(0x20FFE, &got, 4), "fast mem: a read running onto an uncommitted page is refused");
  DWORD old = 0;
  VirtualProtect(r + 0x10000, 0x1000, PAGE_READONLY, &old);
  CHECK(mem.Read(0x20000, &got, 4), "fast mem: a read-only page reads");
#if defined(_WIN32)   // (elsewhere a write to a page that is read-only for good can't be caught: platform/guarded.h)
  CHECK(!mem.Write(0x20000, &v, 4), "fast mem: a write to it is refused");
#endif
  CHECK(!mem.Read(0x8000, &got, 4) && !mem.Read(0x10000, &got, 0) && !mem.Read(0x10000, &got, 0x1001) &&
            !mem.Read(0xFFFFFFFEu, &got, 4) && !mem.Read(0x7EFFFFFEu, &got, 4),
        "fast mem: below 64 KiB, empty, over a page, past 4 GiB, into the 0x7F000000 gap: refused");
  // a model over it reads the same views
  Model m(&mem);
  const uint8_t be[4] = {0x42, 0xC8, 0, 0};
  memcpy(r + 0x100, be, 4);
  CHECK(ReadF(&m, Field::player_x, 0x10100) == std::optional<float>(100.0f), "fast mem: a model's read through it");
  VirtualFree(r, 0, MEM_RELEASE);
  g_fast_base = nullptr;
}

int main() {
  TestViews();
  TestBrokenFacts();
  TestFastMem();
  printf("test_api_model: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
