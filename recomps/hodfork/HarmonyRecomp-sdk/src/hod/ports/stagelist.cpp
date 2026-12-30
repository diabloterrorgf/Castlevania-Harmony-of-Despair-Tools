// openhod: Select a Chapter with room for every stage (stagelist.h).
#include "stagelist.h"

#include <algorithm>
#include <mutex>
#include <unordered_map>
#include <vector>

#include "port_common.h"

extern "C" REX_FUNC(sub_824760C0);  // a picture slot asks for its file (r3 the slot, r4 the path, r5 0)
extern "C" REX_FUNC(sub_82476198);  // ... and gives it back

namespace hod::stagelist {

namespace {

std::mutex g_mu;
std::unordered_map<uint32_t, uint32_t> g_slots;  // object -> slot count (only objects with more than 32)
std::unordered_map<uint32_t, std::vector<uint32_t>> g_shown;  // object -> stages with a picture, the last shown first
uint32_t g_pending = kStockSlots;                 // the last allocation's slot count, for the ctor after it

}  // namespace

uint32_t SlotsFor(uint32_t stages) { return stages > kStockSlots ? stages : kStockSlots; }

uint32_t BytesFor(uint32_t slots) { return kStockBytes + (slots - kStockSlots) * kSlotBytes; }

uint32_t StageCount(uint8_t* base) {
  const uint32_t mgr = port::L32(base, kStageMgrGlobal);
  if (mgr == 0) return 0;
  const uint32_t b = port::L32(base, mgr + kStagesBegin), e = port::L32(base, mgr + kStagesEnd);
  return e > b ? (e - b) / 4 : 0;
}

uint32_t Allocating(uint8_t* base) {
  const uint32_t slots = SlotsFor(StageCount(base));
  {
    std::lock_guard<std::mutex> lock(g_mu);
    g_pending = slots;
  }
  if (slots > kStockSlots)
    PORT_LOG("openhod: stage list: Select a Chapter made with %u slots (%u bytes) for %u stages", slots,
             BytesFor(slots), slots);
  return BytesFor(slots);
}

void Made(uint32_t object) {
  std::lock_guard<std::mutex> lock(g_mu);
  const uint32_t slots = g_pending;
  g_pending = kStockSlots;
  g_shown.erase(object);
  if (slots > kStockSlots)
    g_slots[object] = slots;
  else
    g_slots.erase(object);
}

void Released(uint32_t object) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_slots.erase(object);
  g_shown.erase(object);
}

uint32_t Slots(uint32_t object) {
  std::lock_guard<std::mutex> lock(g_mu);
  const auto it = g_slots.find(object);
  return it == g_slots.end() ? kStockSlots : it->second;
}

uint32_t Shift(uint32_t object) { return (Slots(object) - kStockSlots) * kSlotBytes; }

bool PicturesWhenShown(uint32_t object) { return Slots(object) > kStockSlots; }

void ShowPictures(const PPCContext& ctx, uint8_t* base, uint32_t object) {
  using port::L32;
  constexpr uint32_t kSlot0 = 120, kPicked = 92, kDifficulty = 96, kLists = 892, kPath = 20;
  if (!object || !PicturesWhenShown(object)) return;
  const uint32_t list = object + kLists + Shift(object) + 16 * L32(base, object + kDifficulty);
  const uint32_t rows = L32(base, list), end = L32(base, list + 4), picked = L32(base, object + kPicked);
  const uint32_t mgr = L32(base, kStageMgrGlobal), stages = std::min(StageCount(base), Slots(object));
  if (!mgr || !rows || end <= rows || picked >= (end - rows) / 8) return;
  std::vector<uint32_t> want;  // (stage list places; the picked row's first)
  for (const uint32_t row : {picked, picked + 1, picked - 1})
    if (row < (end - rows) / 8)
      if (const uint32_t stage = L32(base, rows + 8 * row + 4); stage < stages) want.push_back(stage);
  std::vector<uint32_t> ask, drop;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    auto& shown = g_shown[object];
    for (auto it = want.rbegin(); it != want.rend(); ++it) {
      const auto at = std::find(shown.begin(), shown.end(), *it);
      if (at != shown.end())
        shown.erase(at);
      else
        ask.push_back(*it);
      shown.insert(shown.begin(), *it);
    }
    for (; shown.size() > kPicturesKept; shown.pop_back()) drop.push_back(shown.back());
  }
  const auto call = [&](PPCFunc* fn, uint32_t stage, uint32_t path) {
    PPCContext c = ctx;  // (on the caller's stack, below its frame as any call)
    c.r3.u64 = object + kSlot0 + kSlotBytes * stage;
    c.r4.u64 = path;
    c.r5.u64 = 0;
    fn(c, base);
  };
  for (const uint32_t stage : drop) call(&sub_82476198, stage, 0);
  for (const uint32_t stage : ask) {
    const uint32_t record = L32(base, L32(base, mgr + kStagesBegin) + 4 * stage);
    if (const uint32_t path = record ? L32(base, record + kPath) : 0) call(&sub_824760C0, stage, path);
  }
}

uint32_t OpenDifficulty(uint8_t* base, uint32_t object, uint32_t game) {
  constexpr uint32_t kDifficulty = 4036, kLocal = 4038, kHardOpen = 112;
  const uint32_t d = port::L8(base, game + kDifficulty);
  if (d == 0 || port::L8(base, object + kHardOpen) != 0 || port::L8(base, game + kLocal) == 0) return d;
  port::S8(base, game + kDifficulty, 0);
  PORT_LOG("openhod: stage list: Hard was on but is not open in this save: Select a Chapter shows Normal");
  return 0;
}

void ResetForTest() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_slots.clear();
  g_shown.clear();
  g_pending = kStockSlots;
}

}  // namespace hod::stagelist
