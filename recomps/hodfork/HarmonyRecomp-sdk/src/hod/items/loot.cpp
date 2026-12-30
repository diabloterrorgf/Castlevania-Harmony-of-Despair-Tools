// OpenHoD: the chests and drops of format 2 mods (loot.h).
#include "loot.h"

#include <algorithm>

namespace hod::items::loot {
namespace {

// Far past any real sum, and low enough that no step below can overflow 64 bits.
constexpr uint64_t kCap = uint64_t{1} << 48;
constexpr uint32_t kMaxRings = 32;

uint64_t Splitmix(uint64_t* s) {
  uint64_t z = (*s += 0x9E3779B97F4A7C15ull);
  z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
  z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
  return z ^ (z >> 31);
}

uint32_t ByShare(const std::vector<Weighted>& items, uint64_t sum, uint64_t roll) {
  uint64_t at = roll % sum;
  for (const Weighted& w : items) {
    if (at < w.weight) return w.id;
    at -= w.weight;
  }
  return 0;
}

uint64_t Sum(const std::vector<Weighted>& items) {
  uint64_t s = 0;
  for (const Weighted& w : items) s += w.weight;
  return s;
}

}  // namespace

Rolls RollsFrom(uint32_t state, Roll kind) {
  uint64_t s = static_cast<uint64_t>(kind) ^ state;
  Rolls r;
  r.win = Splitmix(&s);
  r.share = Splitmix(&s);
  return r;
}

std::vector<Weighted> Usable(const std::vector<Pick>& add, const std::function<bool(uint32_t)>& can_use) {
  std::map<uint32_t, uint64_t> sums;
  for (const Pick& p : add)
    if (p.id && p.chance) sums[p.id] += p.chance;
  std::vector<Weighted> out;
  for (const auto& [id, chance] : sums)
    if (can_use(id)) out.push_back({id, chance});
  return out;
}

uint64_t ChestWeight(uint32_t type, uint64_t chance, const Opener& o) {
  if (!chance) return 0;
  uint64_t w = std::min(chance, kCap);
  if (type == 1 || type == 2 || type == 13 || type == 14) {
    const uint64_t rings = uint64_t{o.thief_rings} + o.soul_rings;
    return std::max<uint64_t>(w / (rings == 0 ? 1 : rings == 1 ? 2 : 4), 1);
  }
  w += o.luck;
  const uint32_t rings = std::min(type == 6 ? o.soul_rings : o.thief_rings, kMaxRings);
  for (uint32_t i = 0; i < rings; ++i) w = std::min((w + 20) * 12 / 10, kCap);
  return w;
}

uint32_t PickChest(std::vector<Weighted> items, const std::function<uint32_t(uint32_t)>& type_of, const Opener& o,
                   const Rolls& r) {
  for (Weighted& w : items) w.weight = ChestWeight(type_of(w.id), w.weight, o);
  const uint64_t sum = Sum(items);
  if (!sum || r.win % kWhole >= std::min<uint64_t>(sum, kMaxChestShare)) return 0;
  return ByShare(items, sum, r.share);
}

uint32_t DropChance(uint64_t sum, int32_t luck, uint32_t rings) {
  if (!sum) return 0;
  int64_t c = static_cast<int64_t>(std::min<uint64_t>(sum, kWhole)) + int64_t{luck} * 10;
  if (c <= 0) return 0;
  for (uint32_t i = 0; i < std::min(rings, kMaxRings) && c < kWhole; ++i) c = (c + 50) * 3 / 2;
  return static_cast<uint32_t>(std::min<int64_t>(c, kWhole));
}

uint32_t DropRoll(uint64_t win) {
  const uint32_t x = static_cast<uint32_t>(win);
  const uint32_t game = ((x & 0xFF) + (x >> 24)) * ((x >> 16) & 0xFF) % 1000;
  return game * 10 + static_cast<uint32_t>((win >> 32) % 10);
}

uint32_t PickDrop(const std::vector<Weighted>& items, int32_t luck, uint32_t rings, const Rolls& r) {
  const uint64_t sum = Sum(items);
  if (DropRoll(r.win) >= DropChance(sum, luck, rings)) return 0;
  return ByShare(items, sum, r.share);
}

void Places::Note(uint32_t object, Place p) {
  std::lock_guard<std::mutex> g(mu_);
  at_[object] = {++seq_, std::move(p)};
  if (at_.size() <= kMax) return;
  std::vector<uint64_t> seqs;   // (the older half goes at once, so that a full table costs no walk a note)
  for (const auto& a : at_) seqs.push_back(a.second.seq);
  std::nth_element(seqs.begin(), seqs.begin() + seqs.size() / 2, seqs.end());
  std::erase_if(at_, [mid = seqs[seqs.size() / 2]](const auto& a) { return a.second.seq < mid; });
}

bool Places::Find(uint32_t object, uint32_t handle, uint32_t words, Place* out) const {
  std::lock_guard<std::mutex> g(mu_);
  const auto it = at_.find(object);
  if (it == at_.end() || it->second.place.handle != handle || it->second.place.words != words) return false;
  *out = it->second.place;
  return true;
}

size_t Places::Size() const {
  std::lock_guard<std::mutex> g(mu_);
  return at_.size();
}

bool PeekState(const std::function<uint32_t(uint32_t)>& load32, uint32_t handle, uint32_t* state) {
  const auto ptr = [](uint32_t a) { return a >= 0x10000; };
  // a node: +0 left, +4 parent (the head: the root), +8 right, +12 key, +16 the generator, +21 "is the head"
  const auto nil = [&](uint32_t n) { return ((load32(n + 20) >> 16) & 0xFF) != 0; };
  const uint32_t map = load32(kGenerators);
  if (!ptr(map)) return false;
  const uint32_t head = load32(map + 4);
  if (!ptr(head)) return false;
  const int32_t key = static_cast<int32_t>(handle);
  uint32_t n = load32(head + 4), best = 0;
  for (int depth = 0; depth < 64 && ptr(n) && !nil(n); ++depth) {
    if (static_cast<int32_t>(load32(n + 12)) >= key) {
      best = n;
      n = load32(n);
    } else {
      n = load32(n + 8);
    }
  }
  if (!best || load32(best + 12) != handle) return false;
  const uint32_t gen = load32(best + 16);
  if (!ptr(gen)) return false;
  *state = load32(gen + 4);
  return true;
}

}  // namespace hod::items::loot
