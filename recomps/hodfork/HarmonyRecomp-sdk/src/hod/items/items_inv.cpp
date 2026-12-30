// OpenHoD: the inventory bytes of extension ids (items_inv.h).
#include "items_inv.h"

#include <algorithm>
#include <map>
#include <mutex>

namespace hod::items::inv {
namespace {

std::mutex g_mu;
// (model, id) -> byte; a zero byte is not kept (the game's "never seen")
std::map<std::pair<uint32_t, uint32_t>, uint8_t> g_bytes;

}  // namespace

uint8_t Get(uint32_t model, uint32_t id) {
  std::lock_guard<std::mutex> lock(g_mu);
  auto it = g_bytes.find({model, id});
  return it == g_bytes.end() ? 0 : it->second;
}

void Set(uint32_t model, uint32_t id, uint8_t value) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (value == 0) g_bytes.erase({model, id});
  else g_bytes[{model, id}] = value;
}

std::vector<std::pair<uint32_t, uint8_t>> Snapshot(uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<std::pair<uint32_t, uint8_t>> out;
  for (auto it = g_bytes.lower_bound({model, 0}); it != g_bytes.end() && it->first.first == model; ++it)
    out.emplace_back(it->first.second, it->second);
  return out;
}

void Restore(uint32_t model, const std::vector<std::pair<uint32_t, uint8_t>>& bytes) {
  std::lock_guard<std::mutex> lock(g_mu);
  auto it = g_bytes.lower_bound({model, 0});
  while (it != g_bytes.end() && it->first.first == model) it = g_bytes.erase(it);
  for (const auto& [id, v] : bytes)
    if (v != 0 && hod::items::IsExt(id)) g_bytes[{model, id}] = v;
}

void Clear(uint32_t model) { Restore(model, {}); }

uint32_t CountOwned(uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  uint32_t n = 0;
  for (auto it = g_bytes.lower_bound({model, 0}); it != g_bytes.end() && it->first.first == model; ++it)
    if (it->second & 2) ++n;
  return n;
}

}  // namespace hod::items::inv
