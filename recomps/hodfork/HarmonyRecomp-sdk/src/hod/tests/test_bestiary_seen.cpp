// OpenHoD: the Compendium's seen check, offline (row T-recomp-fork-uuid-bestiary-seen): bestiary_seen.cpp's core
// SeenNow on a fake guest image (the entity table, the player list, the map's room cells, enemy records): live
// enemies in a local player's room are seen, each record once; dead or dying ones, ones in other rooms, ones only a
// remote player shares a room with, and unknown record names are not.
// Build and run: src\hod\tests\run_tests.cmd.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <map>
#include <mutex>
#include <random>
#include <string>
#include <vector>

#include "../api/model/model.h"
#include "../bestiary_seen.h"

using namespace hod::api::model;

static int g_fail, g_pass;
#define CHECK(c, ...)                          \
  do {                                         \
    if (c) {                                   \
      g_pass++;                                \
    } else {                                   \
      g_fail++;                                \
      std::printf("FAIL line %d: ", __LINE__); \
      std::printf(__VA_ARGS__);                \
      std::printf("\n");                       \
    }                                          \
  } while (0)

// ---- a sparse big-endian guest image (as test_api_core.cpp's)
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

constexpr uint32_t kMgr = 0x40000000, kTable = 0x40001000, kCharTab = 0x40040000, kHandles = 0x40041000,
                   kWorld = 0x40080000, kMapHdr = 0x40081000, kCells = 0x40082000, kOverlay = 0x40090000,
                   kPlayers = 0x40100000, kEnemies = 0x40200000, kRecords = 0x40300000;
constexpr uint32_t kW = 64, kH = 64;   // cells; x < 32 is room 1, the rest room 2
constexpr uint32_t kSlots = 16;        // entity table entries

static uint32_t G(Global g) { return Info(g).addr; }

struct World {
  FakeMem m;
  uint32_t next_slot = 1;
  uint32_t players = 0;

  World() {
    for (int g = 0; g < kGlobalCount; g++) m.Map(kGlobals[g].addr, kGlobals[g].span);
    m.U32(G(Global::entity_manager), kMgr);
    m.U32(kMgr + 0xAC, kTable);
    m.U32(kMgr + 0xB0, kTable + 16 * kSlots);
    m.Map(kTable, 16 * kSlots);
    m.U32(G(Global::char_table), kCharTab);
    m.U32(kCharTab + 0x14, kHandles);
    m.Map(kHandles, 24);
    m.U32(G(Global::stage_world), kWorld);
    m.U32(kWorld + 0x10, kMapHdr);
    m.U32(kWorld + 0x14, kCells);
    m.U32(kWorld + 0x18, kOverlay);
    m.U16(kMapHdr + 4, kW);
    m.U16(kMapHdr + 6, kH);
    m.Map(kOverlay, kW * kH);
    for (uint32_t y = 0; y < kH; ++y)
      for (uint32_t x = 0; x < kW; ++x) m.U16(kCells + 2 * (y * kW + x), uint16_t(((x < 32 ? 1 : 2) << 8) | 1));
  }
  // an entity in the next table slot: its handle
  uint32_t Entity(uint32_t obj, uint32_t kind) {
    const uint32_t slot = next_slot++;
    const uint32_t h = 0x00010000u | slot;
    m.U32(kTable + 16 * slot, h);
    m.U32(kTable + 16 * slot + 4, obj);
    m.Map(obj, 0xC00);
    m.U32(obj + 4, h);
    m.U32(obj + 8, kind);
    return h;
  }
  void Player(float x, float y, bool local) {
    const uint32_t obj = kPlayers + players * 0x1000;
    const uint32_t h = Entity(obj, 0x2);
    m.F32(obj + 0x8D4, x);
    m.F32(obj + 0x8D8, y);
    m.U32(obj + 0x930, local ? 1 : 0);
    m.U32(kHandles + 4 * players, h);
    ++players;
  }
  void Enemy(uint32_t n, float x, float y, const char* record, bool dead = false, bool dying = false) {
    const uint32_t obj = kEnemies + n * 0x1000, rec = kRecords + n * 0x100;
    Entity(obj, 0x4);
    m.F32(obj + 0x58, x);
    m.F32(obj + 0x5C, y);
    m.U8(obj + 0x17, dead ? 1 : 0);
    m.U8(obj + 0x1D2, dying ? 1 : 0);
    m.U32(obj + 0xC0, rec);
    m.Map(rec, 0x100);
    m.Str(rec + 0x50, record);
  }
};

static bool IndexOf(const std::string& name, uint32_t* index) {
  static const std::map<std::string, uint32_t> kNames = {{"Zombie", 3}, {"Skeleton", 7}, {"Bat", 12},
                                                         {"ModGhost", 291}, {"Ghoul", 20}};
  auto it = kNames.find(name);
  if (it == kNames.end()) return false;
  *index = it->second;
  return true;
}

static bool Has(const std::vector<uint32_t>& v, uint32_t r) {
  for (uint32_t x : v)
    if (x == r) return true;
  return false;
}

// ---- the check as it was before it read the table in blocks (2026-12-22): SeenNow must answer the same
static std::optional<uint32_t> RefRoom(const Model& model, std::optional<float> x, std::optional<float> y) {
  if (!x || !y || !std::isfinite(*x) || !std::isfinite(*y)) return std::nullopt;
  const double fx = std::floor(*x / 16.0), fy = std::floor(*y / 16.0);
  if (fx < 0 || fy < 0 || fx > 0xFFFF || fy > 0xFFFF) return std::nullopt;
  const auto cell = model.Cell(static_cast<uint32_t>(fx), static_cast<uint32_t>(fy));
  if (!cell) return std::nullopt;
  return static_cast<uint32_t>(*cell >> 8);
}
static std::vector<uint32_t> RefSeen(const Model& model) {
  std::vector<uint32_t> out, rooms;
  for (const PlayerView& p : model.Players()) {
    const auto local = p.is_local();
    if (!local || *local != 1) continue;
    if (const auto room = RefRoom(model, p.x(), p.y())) rooms.push_back(*room);
  }
  if (rooms.empty()) return out;
  const EntityManagerView em = EntityManagerOf(model);
  const auto b = em.table_begin(), e = em.table_end();
  if (!b || !e || *e < *b || (*e - *b) % 16 || (*e - *b) / 16 > 65536) return out;
  for (uint32_t a = *b; a < *e; a += 16) {
    const auto h = EntityView(model, a - 4).handle();
    if (!h || !*h) continue;
    const uint32_t obj = model.EntityOf(*h);
    if (!obj) continue;
    const auto kind = EntityView(model, obj).kind();
    if (!kind || !(*kind & 0x4u) || (*kind & 0x2u)) continue;
    const EnemyView en(model, obj);
    const auto dead = en.dead(), dying = en.dying();
    if (!dead || *dead || !dying || *dying) continue;
    const auto room = RefRoom(model, en.x(), en.y());
    if (!room || std::find(rooms.begin(), rooms.end(), *room) == rooms.end()) continue;
    const auto name = en.record_view().name();
    uint32_t index = 0;
    if (!name || name->empty() || !IndexOf(*name, &index)) continue;
    if (std::find(out.begin(), out.end(), index) == out.end()) out.push_back(index);
  }
  return out;
}

static void Compare() {
  std::mt19937 rng(22);
  const char* names[] = {"Zombie", "Skeleton", "Bat", "ModGhost", "Ghoul", "Unknown", ""};
  size_t found = 0;
  for (int round = 0; round < 120; round++) {
    World w;
    const uint32_t slots = 600;   // (more than two blocks of rows)
    // (every third round the table runs into memory that is not there: a block that can't be read whole)
    const uint32_t table = round % 3 ? kTable : 0x40010000u - 16 * 200;
    w.m.U32(kMgr + 0xAC, table), w.m.U32(kMgr + 0xB0, table + 16 * slots + (round % 40 == 39 ? 8 : 0));
    if (round % 3) w.m.Map(table, 16 * slots);
    const uint32_t mapped = round % 3 ? slots : 200;
    if (round % 10 == 7) w.m.U32(kWorld + 0x10, 0);   // (no map)
    for (uint32_t y = 0; y < kH; y += 1 + rng() % 5)
      for (uint32_t x = 0; x < kW; x += 1 + rng() % 5) w.m.U16(kCells + 2 * (y * kW + x), uint16_t(rng() % 4 << 8 | 1));
    const auto entity = [&](uint32_t slot, uint32_t obj, uint32_t kind) {
      uint32_t h = (1 + rng() % 9) << 16 | slot;
      if (rng() % 30 == 0) h = (h & 0xFFFF0000u) | rng() % slots;   // (a row whose handle names another row)
      w.m.U32(table + 16 * slot, h), w.m.U32(table + 16 * slot + 4, rng() % 30 ? obj : rng() % 2 ? 0 : 0xFFFFFFF0u);
      if (rng() % 30 == 0) return h;   // (an object that is not there)
      w.m.Map(obj, 0xC00), w.m.U32(obj + 4, h), w.m.U32(obj + 8, kind);
      return h;
    };
    for (uint32_t p = 0; p < 3; p++) {
      const uint32_t obj = kPlayers + p * 0x1000;
      w.m.U32(kHandles + 4 * p, entity(1 + p, obj, 2));
      w.m.F32(obj + 0x8D4, float(rng() % 1100)), w.m.F32(obj + 0x8D8, float(rng() % 1100)), w.m.U32(obj + 0x930, rng() % 2);
    }
    for (uint32_t n = 0; n < 120; n++) {
      const uint32_t obj = kEnemies + n * 0x1000, rec = kRecords + n * 0x100;
      entity(4 + rng() % (mapped - 4), obj, rng() % 8 ? 4 : rng() % 64);
      w.m.F32(obj + 0x58, rng() % 40 ? float(rng() % 1100) - 20 : NAN), w.m.F32(obj + 0x5C, float(rng() % 1100) - 20);
      w.m.U8(obj + 0x17, rng() % 8 == 0), w.m.U8(obj + 0x1D2, rng() % 8 == 0);
      w.m.U32(obj + 0xC0, rng() % 20 ? rec : 0), w.m.Str(rec + 0x50, names[rng() % 7]);
    }
    Model model(&w.m);
    const auto now = hod::bestiary_seen::SeenNow(model, &IndexOf), before = RefSeen(model);
    CHECK(now == before, "round %d: %zu records, before %zu", round, now.size(), before.size());
    found += now.size();
  }
  CHECK(found > 100, "the random worlds hold hardly any seen enemy (%zu)", found);
}

int main() {
  Compare();
  {
    World w;
    w.Player(300.0f, 300.0f, true);    // room 1
    w.Player(700.0f, 300.0f, false);   // room 2, remote
    w.Enemy(0, 400.0f, 320.0f, "Zombie");                 // room 1: seen
    w.Enemy(1, 450.0f, 100.0f, "Zombie");                 // room 1 again: once
    w.Enemy(2, 600.0f, 300.0f, "Skeleton");               // room 2 (only the remote player): not seen
    w.Enemy(3, 310.0f, 300.0f, "Bat", true);              // dead: not seen
    w.Enemy(4, 320.0f, 300.0f, "Ghoul", false, true);     // dying: not seen
    w.Enemy(5, 200.0f, 500.0f, "ModGhost");               // room 1, an index above 255: seen
    w.Enemy(6, 100.0f, 100.0f, "Unknown");                // no record index: skipped
    Model model(&w.m);
    const auto seen = hod::bestiary_seen::SeenNow(model, &IndexOf);
    CHECK(seen.size() == 2 && Has(seen, 3) && Has(seen, 291), "seen: %zu records", seen.size());
    CHECK(!Has(seen, 7) && !Has(seen, 12) && !Has(seen, 20), "not seen: other room, dead, dying");
  }
  {
    World w;   // only a remote player: nothing is seen
    w.Player(300.0f, 300.0f, false);
    w.Enemy(0, 310.0f, 300.0f, "Zombie");
    Model model(&w.m);
    CHECK(hod::bestiary_seen::SeenNow(model, &IndexOf).empty(), "remote player only: nothing seen");
  }
  {
    World w;   // a local player off the map: nothing is seen
    w.Player(5000.0f, 300.0f, true);
    w.Enemy(0, 310.0f, 300.0f, "Zombie");
    Model model(&w.m);
    CHECK(hod::bestiary_seen::SeenNow(model, &IndexOf).empty(), "player off the map: nothing seen");
  }
  {
    World w;   // no stage: no players, nothing
    Model model(&w.m);
    CHECK(hod::bestiary_seen::SeenNow(model, &IndexOf).empty(), "no players: nothing seen");
  }
  std::printf("test_bestiary_seen: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
