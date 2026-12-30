// OpenHoD: mastery past the stock words (items_mastery.h).
#include "items_mastery.h"

#include <map>
#include <mutex>
#include <tuple>

#include "../ids/registry.h"
#include "items.h"

namespace hod::items::mastery {
namespace {

using Key = std::tuple<uint32_t, uint32_t, uint32_t>;  // model, character, id

std::mutex g_mu;
std::map<Key, uint32_t> g_points;  // zero is not kept

void SetLocked(const Key& k, uint32_t points) {
  if (points == 0) g_points.erase(k);
  else g_points[k] = points;
}

}  // namespace

bool Routed(uint32_t id, uint32_t index) {
  if (id == 0) return false;
  if (hod::items::IsExt(id) || index >= kStockIndexes) return true;
  // A mod item with a UUID this run: OHIT keeps its mastery by UUID. Its stock word is keyed by (character, index) only,
  // shared with every other kind's item at that index, so a word can't say which item it belongs to: the stock words
  // stay the official items' (and a mod item without a UUID, kept at its number as stock does).
  if (ids::IsOfficial(ids::Kind::Item, id)) return false;
  ids::Uuid u;
  return ids::UuidOf(ids::Kind::Item, id, &u);
}

uint32_t Get(uint32_t model, uint32_t character, uint32_t id) {
  std::lock_guard<std::mutex> lock(g_mu);
  auto it = g_points.find({model, character, id});
  return it == g_points.end() ? 0 : it->second;
}

void Set(uint32_t model, uint32_t character, uint32_t id, uint32_t points) {
  std::lock_guard<std::mutex> lock(g_mu);
  SetLocked({model, character, id}, points);
}

void Add(uint32_t model, uint32_t character, uint32_t id, uint32_t points) {
  std::lock_guard<std::mutex> lock(g_mu);
  const Key k{model, character, id};
  auto it = g_points.find(k);
  uint32_t v = (it == g_points.end() ? 0u : it->second) + points;  // `add r11,r11,r28`
  if (v > kCap) v = kCap;                                            // `cmplw cr6,r11,r10; ble; mr r11,r10`
  SetLocked(k, v);
}

std::vector<Entry> Snapshot(uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<Entry> out;
  for (auto it = g_points.lower_bound({model, 0, 0}); it != g_points.end() && std::get<0>(it->first) == model; ++it)
    out.push_back({std::get<1>(it->first), std::get<2>(it->first), it->second});
  return out;
}

std::vector<Entry> Of(uint32_t model, uint32_t character) {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<Entry> out;
  for (auto it = g_points.lower_bound({model, character, 0});
       it != g_points.end() && std::get<0>(it->first) == model && std::get<1>(it->first) == character; ++it)
    out.push_back({character, std::get<2>(it->first), it->second});
  return out;
}

void Restore(uint32_t model, const std::vector<Entry>& entries) {
  std::lock_guard<std::mutex> lock(g_mu);
  auto it = g_points.lower_bound({model, 0, 0});
  while (it != g_points.end() && std::get<0>(it->first) == model) it = g_points.erase(it);
  for (const auto& e : entries)
    if (e.points != 0 && e.character != 0 && e.id != 0) g_points[{model, e.character, e.id}] = e.points;
}

void Clear(uint32_t model) { Restore(model, {}); }

}  // namespace hod::items::mastery
