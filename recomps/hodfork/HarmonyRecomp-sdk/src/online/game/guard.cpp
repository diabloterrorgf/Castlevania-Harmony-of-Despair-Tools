// OpenHoD online: R1 step 2, the net id + class + gen guard (guard.h).
#include "guard.h"

#include <bit>
#include <cmath>

namespace online::game::guard {
namespace {

constexpr size_t kTrailerEntry = 6;  // u32 class, u8 gen, u8 known

uint16_t NetId(const uint8_t* r) { return static_cast<uint16_t>((r[0] << 8) | r[1]); }

// The payload's record count, or -1 when it is not count * size records after the count byte.
int Count(uint8_t type, const uint8_t* payload, size_t len) {
  const size_t size = RecordSize(type);
  if (size == 0 || len < 1) return -1;
  const size_t n = payload[0];
  if (1 + n * size != len) return -1;
  return static_cast<int>(n);
}

}  // namespace

size_t RecordSize(uint8_t type) { return type == 3 ? 7 : type == 9 ? 10 : 0; }

std::vector<uint8_t> Trailer(uint8_t type, const uint8_t* payload, size_t len, const Lookup& lookup) {
  const int n = Count(type, payload, len);
  if (n < 0) return {};
  const size_t size = RecordSize(type);
  std::vector<uint8_t> out;
  out.reserve(1 + n * kTrailerEntry);
  out.push_back(static_cast<uint8_t>(n));
  for (int i = 0; i < n; ++i) {
    const Local l = lookup(NetId(payload + 1 + i * size));
    for (int b = 0; b < 4; ++b) out.push_back(static_cast<uint8_t>(l.cls >> (8 * b)));
    out.push_back(l.gen);
    out.push_back(l.found ? 1 : 0);
  }
  return out;
}

std::vector<Dropped> Filter(uint8_t type, std::vector<uint8_t>* payload, const std::vector<uint8_t>& trailer,
                            const Lookup& lookup) {
  std::vector<Dropped> dropped;
  const int n = Count(type, payload->data(), payload->size());
  if (n < 0 || trailer.size() != 1 + n * kTrailerEntry || trailer[0] != n) return dropped;
  const size_t size = RecordSize(type);
  std::vector<uint8_t> kept;
  kept.reserve(payload->size());
  kept.push_back(0);
  int left = 0;
  for (int i = 0; i < n; ++i) {
    const uint8_t* rec = payload->data() + 1 + i * size;
    const uint8_t* t = trailer.data() + 1 + i * kTrailerEntry;
    const uint32_t their_cls = t[0] | (t[1] << 8) | (t[2] << 16) | (uint32_t(t[3]) << 24);
    const uint8_t their_gen = t[4];
    const bool known = t[5] != 0;
    const uint16_t id = NetId(rec);
    const Local ours = known ? lookup(id) : Local{};
    if (known && ours.found && (ours.cls != their_cls || ours.gen != their_gen)) {
      dropped.push_back(Dropped{id, their_cls, ours.cls, their_gen, ours.gen});
      continue;
    }
    kept.insert(kept.end(), rec, rec + size);
    ++left;
  }
  if (dropped.empty()) return dropped;
  kept[0] = static_cast<uint8_t>(left);
  *payload = std::move(kept);
  return dropped;
}

void Struck(const std::vector<uint8_t>& payload, const std::function<void(uint16_t net_id)>& each) {
  const int n = Count(3, payload.data(), payload.size());
  for (int i = 0; i < n; ++i) {
    const uint8_t* r = payload.data() + 1 + i * RecordSize(3);
    const float hp = std::bit_cast<float>(uint32_t{r[2]} << 24 | uint32_t{r[3]} << 16 | uint32_t{r[4]} << 8 | r[5]);
    if (std::isfinite(hp) && hp > 0) each(NetId(r));
  }
}

bool Carried(uint8_t type, const uint8_t* payload, size_t len, uint64_t on) {
  if (type != 3 && type != 9 && type != 16 && (type >= 64 || !((on >> type) & 1))) return false;
  const size_t size = RecordSize(type);
  return size == 0 || (len >= 1 && len >= 1 + payload[0] * size);
}

void Lives::Reset() { e_.clear(); }

void Lives::Observe(uint16_t net_id, uint32_t cls, bool dead) {
  if (e_.size() <= net_id) e_.resize(size_t{net_id} + 1);
  Entry& e = e_[net_id];
  const bool fresh = !e.known;
  e.known = true;
  // A respawn (the spawner reuses the object and its net id): dead -> alive after a life was seen. An enemy first
  // seen dead (a spawner's enemy waiting for its first spawn) starts life 0 when it comes alive, whichever PC saw it
  // dead first.
  if (!fresh && e.dead && !dead && e.was_alive) ++e.gen;
  if (!dead) e.was_alive = true;
  e.cls = cls;
  e.dead = dead;
}

Local Lives::Get(uint16_t net_id) const {
  if (net_id >= e_.size() || !e_[net_id].known) return {};
  return Local{true, e_[net_id].cls, e_[net_id].gen};
}

}  // namespace online::game::guard
