// OpenHoD: the Monster Compendium's "seen" flag (bestiary_seen.h).
#include "bestiary_seen.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <optional>
#include <unordered_map>

#include "api/model/model.h"

#if !defined(HOD_BESTIARY_SEEN_CORE_ONLY)
#include <mutex>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "api/model/model_game.h"
#include "bestiary.h"
#include "bus.h"
#include "ids/registry.h"
#endif

namespace hod::bestiary_seen {

namespace {

namespace m = ::hod::api::model;

// The room of a point in pixels (cells are 16 px, as stage.room_at): nullopt off the map.
std::optional<uint32_t> RoomAt(const m::Model& model, const m::Model::CellGrid& grid, std::optional<float> x,
                               std::optional<float> y) {
  if (!x || !y || !std::isfinite(*x) || !std::isfinite(*y)) return std::nullopt;
  const double fx = std::floor(*x / 16.0), fy = std::floor(*y / 16.0);
  if (fx < 0 || fy < 0 || fx > 0xFFFF || fy > 0xFFFF) return std::nullopt;
  const auto cell = model.Cell(grid, static_cast<uint32_t>(fx), static_cast<uint32_t>(fy));
  if (!cell) return std::nullopt;
  return static_cast<uint32_t>(*cell >> 8);
}

uint32_t Be32(const uint8_t* p) {
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}

}  // namespace

std::vector<uint32_t> SeenNow(const m::Model& model,
                              const std::function<bool(const std::string& name, uint32_t* index)>& index_of) {
  std::vector<uint32_t> out;
  const auto grid = model.Grid();
  if (!grid) return out;  // (no map: nobody stands in a room)
  // the rooms local players stand in (at most six)
  std::vector<uint32_t> rooms;
  for (const m::PlayerView& p : model.Players()) {
    const auto local = p.is_local();
    if (!local || *local != 1) continue;  // (1: local, as the game tests it)
    if (const auto room = RoomAt(model, *grid, p.x(), p.y())) rooms.push_back(*room);
  }
  if (rooms.empty()) return out;
  // the live enemies in the entity table (the game's own table, as the API's enemies read walks it)
  const m::EntityManagerView em = m::EntityManagerOf(model);
  const auto b = em.table_begin(), e = em.table_end();
  if (!b || !e || *e < *b || (*e - *b) % 16 || (*e - *b) / 16 > 65536) return out;
  if (!model.On(m::Field::entity_handle) || !model.mem()) return out;
  // The table is read in blocks of 4 KB, not entry by entry: it has a row for each of thousands of objects. A block
  // that can't be read whole is read by entries.
  constexpr uint32_t kBlock = 4096;
  uint8_t rows[kBlock];
  uint32_t rows_at = 0, rows_end = 0;
  const uint32_t entries = (*e - *b) / 16;
  for (uint32_t i = 0; i < entries; i++) {
    const uint32_t a = *b + i * 16;
    if (a >= rows_end) {
      rows_at = a, rows_end = a + std::min(kBlock, *e - a);
      if (!model.mem()->Read(rows_at, rows, rows_end - rows_at)) {
        rows_end = a + 16;
        if (!model.mem()->Read(a, rows, 8)) continue;
      }
    }
    const uint8_t* row = rows + (a - rows_at);
    const uint32_t h = Be32(row);
    if (!h) continue;
    // (EntityOf's answer: this row's object when the handle names this row, as every live one does)
    const uint32_t own = Be32(row + 4);
    const uint32_t obj = (h & 0xFFFFu) == i ? (m::IsGuestPtr(own) ? own : 0) : model.EntityOf(h);
    if (!obj) continue;
    const auto kind = m::EntityView(model, obj).kind();
    if (!kind || !(*kind & 0x4u) || (*kind & 0x2u)) continue;
    const m::EnemyView en(model, obj);
    const auto dead = en.dead(), dying = en.dying();
    if (!dead || *dead || !dying || *dying) continue;
    const auto room = RoomAt(model, *grid, en.x(), en.y());
    if (!room || std::find(rooms.begin(), rooms.end(), *room) == rooms.end()) continue;
    const auto name = en.record_view().name();
    uint32_t index = 0;
    if (!name || name->empty() || !index_of(*name, &index)) continue;
    if (std::find(out.begin(), out.end(), index) == out.end()) out.push_back(index);
  }
  return out;
}

#if !defined(HOD_BESTIARY_SEEN_CORE_ONLY)

namespace {

constexpr uint32_t kGameData = 0x82933588;  // sub_82223348's static (fields.toml game_data)
constexpr uint32_t kKills = kGameData + 4120 + bestiary::kKillsOffset;

// Under the owner's lock (the bus runs the handlers under it)
uint32_t g_frame = 0;
bool g_names_read = false;   // the record map was read since the stage started
bool g_reread_used = false;  // a missing name already re-read it this stage
std::unordered_map<std::string, uint32_t> g_names;

bool Read(uint32_t addr, void* out, uint32_t n) {
  const m::Mem* mem = m::Live().mem();
  return mem && mem->Read(addr, out, n);
}

void ReadNames() {
  std::vector<ids::LoadedRecord> recs;
  std::string why;
  g_names.clear();
  if (!ids::ReadRecordMap(&Read, &recs, &why)) return;
  // (two records with one name: the lower index, as the game's lookup by name walks the map in index order)
  std::sort(recs.begin(), recs.end(), [](const auto& x, const auto& y) { return x.index < y.index; });
  for (const auto& r : recs) g_names.emplace(r.name, r.index);
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  g_frame = 0;
  g_names_read = false;
  g_reread_used = false;
  g_names.clear();
  return bus::Result::kContinue;
}

bus::Result OnStageUpdateEnd(bus::HookCall&, void*) {
  if (++g_frame % kEvery != 0) return bus::Result::kContinue;
#if defined(_WIN32)
  const m::Model& model = m::LiveFast();  // (every enemy: no question to the heap for each read)
#else
  const m::Model& model = m::Live();  // (there a guarded read asks the kernel twice: the heap is the cheaper one to ask)
#endif
  if (!model.Checked() || !model.mem()) return bus::Result::kContinue;
  if (!g_names_read) {
    ReadNames();
    g_names_read = true;
  }
  const auto index_of = [](const std::string& name, uint32_t* index) {
    auto it = g_names.find(name);
    if (it == g_names.end() && !g_reread_used) {  // a record made after the first read: one re-read per stage
      g_reread_used = true;
      ReadNames();
      it = g_names.find(name);
    }
    if (it == g_names.end()) return false;
    *index = it->second;
    return true;
  };
  const std::vector<uint32_t> seen = SeenNow(model, index_of);
  if (seen.empty()) return bus::Result::kContinue;
  auto* memory = REX_GUEST_MEMORY();
  if (!memory) return bus::Result::kContinue;
  // the generated code's base: every guest address the game's code reads is base + address
  uint8_t* base = memory->GetView().TranslateVirtual<uint8_t*>(kGameData) - kGameData;
  for (const uint32_t r : seen) bestiary::MarkSeen(base, kKills, r);
  return bus::Result::kContinue;
}

}  // namespace

void Arm(bool title_update) {
  static std::once_flag once;
  if (!title_update) return;  // (the record map's and the model's addresses are title update 2's)
  std::call_once(once, [] {
    bus::Owner* owner = bus::RegisterOwner("bestiary-seen");
    // (order 50: after the ids registry's stage start refresh, 5)
    bus::Subscribe(HookId::StageEnter, owner, 50, &OnStageEnter);
    bus::Subscribe(HookId::StageUpdateEnd, owner, 50, &OnStageUpdateEnd);
    REXLOG_INFO("openhod: bestiary: seen check armed (every {} stage frames)", kEvery);
  });
}

#endif

}  // namespace hod::bestiary_seen
