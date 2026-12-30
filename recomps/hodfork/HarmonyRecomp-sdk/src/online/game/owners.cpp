// OpenHoD online: R1 step 4b part 1, enemy ownership (owners.h).
#include "owners.h"

#include <cmath>
#include <limits>

namespace online::game::owners {
namespace {

void Put16(std::vector<uint8_t>* b, uint16_t v) {
  b->push_back(static_cast<uint8_t>(v));
  b->push_back(static_cast<uint8_t>(v >> 8));
}
void Put32(std::vector<uint8_t>* b, uint32_t v) {
  for (int i = 0; i < 4; ++i) b->push_back(static_cast<uint8_t>(v >> (8 * i)));
}
uint16_t Get16(const uint8_t* p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); }
uint32_t Get32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}

constexpr size_t kOwnSize = 8 + 2 + 1 + 2 + 4 + 1 + 2 + 1;

// a is newer than b (wrapping counters)
bool Newer16(uint16_t a, uint16_t b) { return static_cast<int16_t>(a - b) > 0; }
bool Newer8(uint8_t a, uint8_t b) { return static_cast<int8_t>(a - b) > 0; }

float Dist(float ax, float ay, float bx, float by) { return std::hypot(ax - bx, ay - by); }

}  // namespace

std::vector<uint8_t> Encode(const Own& own, uint16_t seq, uint32_t frame) {
  std::vector<uint8_t> b;
  b.reserve(kOwnSize);
  b.push_back(kVersion);
  b.push_back(kKindOwn);
  Put16(&b, seq);
  Put32(&b, frame);
  Put16(&b, own.net_id);
  b.push_back(own.gen);
  Put16(&b, own.epoch);
  Put32(&b, own.owner);
  b.push_back(own.reason);
  Put16(&b, own.last_cmd);
  b.push_back(own.phase);
  return b;
}

bool Decode(const uint8_t* data, size_t size, Own* out, uint32_t* frame) {
  if (!data || size < kOwnSize || data[0] != kVersion || data[1] != kKindOwn) return false;
  Own o;
  if (frame) *frame = Get32(data + 4);
  const uint8_t* p = data + 8;
  o.net_id = Get16(p);
  o.gen = p[2];
  o.epoch = Get16(p + 3);
  o.owner = Get32(p + 5);
  o.reason = p[9];
  o.last_cmd = Get16(p + 10);
  o.phase = p[12];
  if (o.owner == 0 || o.reason < kHandoff || o.reason > kSpawn) return false;
  *out = o;
  return true;
}

uint8_t KindOf(const uint8_t* data, size_t size) { return data && size >= 2 ? data[1] : 0; }

void Owners::Reset(uint32_t host) {
  table_.clear();
  left_.clear();
  host_ = host;
  evaluated_ = false;
  last_eval_ = 0;
}

Owners::Entry& Owners::At(uint16_t net_id, uint8_t gen) {
  auto [it, fresh] = table_.try_emplace(net_id);
  Entry& e = it->second;
  if (fresh || e.gen != gen) {  // (a new enemy, or a new life: the host owns it, epoch 0)
    e = Entry{};
    e.gen = gen;
    e.owner = host_;
  }
  return e;
}

std::vector<Own> Owners::Evaluate(uint32_t self, uint32_t now, const std::vector<EnemyPos>& enemies,
                                  const std::vector<PlayerPos>& players) {
  std::vector<Own> out;
  if (!Due(now)) return out;
  evaluated_ = true;
  last_eval_ = now;
  const PlayerPos* mine = nullptr;
  for (const auto& p : players)
    if (p.member == self) mine = &p;
  for (auto& [id, e] : table_) e.seen = false;
  for (const auto& en : enemies) {
    // (a life we have not seen in an OWN yet starts with the host; an older life's entry is replaced)
    auto found = table_.find(en.net_id);
    if (found != table_.end() && found->second.gen != en.gen && !Newer8(en.gen, found->second.gen)) continue;
    Entry& e = At(en.net_id, en.gen);
    e.seen = true;
    if (e.owner != self || !en.alive || players.empty()) {
      e.cand = 0;
      continue;
    }
    // Candidate: nearest in the area, else nearest overall; ties to the lower slot.
    const PlayerPos* best = nullptr;
    bool best_in = false;
    float best_d = std::numeric_limits<float>::infinity();
    for (const auto& p : players) {
      const bool in = en.area > 0 && p.area == en.area;
      const float d = Dist(p.x, p.y, en.x, en.y);
      const bool better = !best || (in && !best_in) ||
                          (in == best_in && (d < best_d || (d == best_d && p.slot < best->slot)));
      if (better) {
        best = &p;
        best_in = in;
        best_d = d;
      }
    }
    if (!best || best->member == self) {
      e.cand = 0;
      continue;
    }
    if (e.cand != best->member) {
      e.cand = best->member;
      e.since = now;
    }
    if (now - e.since < kHoldFrames) continue;
    const bool own_in = mine && en.area > 0 && mine->area == en.area;
    const float own_d = mine ? Dist(mine->x, mine->y, en.x, en.y) : std::numeric_limits<float>::infinity();
    const bool better_place = (best_in && !own_in) || (best_in == own_in && own_d - best_d > kCloserPx);
    if (!better_place || !en.movable) continue;  // (not movable now: a boss mid-action; the candidate keeps winning)
    e.owner = e.said = best->member;
    e.from = 0;
    ++e.epoch;
    e.cand = 0;
    ++handoffs_;
    out.push_back(Own{en.net_id, e.gen, e.epoch, e.owner, kHandoff, 0});
  }
  // (an enemy missing from this scan starts its candidate's hold again when it is back)
  for (auto& [id, e] : table_)
    if (!e.seen) e.cand = 0;
  return out;
}

bool Owners::Apply(const Own& own) {
  auto it = table_.find(own.net_id);
  if (it != table_.end()) {
    Entry& e = it->second;
    if (own.gen == e.gen) {
      // (two said so at one epoch: the old host just before he left, and the next one: the lower address counts on every PC)
      if (!Newer16(own.epoch, e.epoch) && !(own.epoch == e.epoch && e.said && own.owner != kGone && own.owner < e.said)) return false;
    } else if (!Newer8(own.gen, e.gen)) {
      return false;  // (an earlier life's OWN, late)
    }
  }
  Entry& e = At(own.net_id, own.gen);
  e.epoch = own.epoch;
  e.owner = own.owner == kGone || left_.count(own.owner) ? host_ : own.owner;
  e.from = own.from;
  e.said = own.owner;
  e.cand = 0;
  return true;
}

bool Owners::Give(uint32_t self, uint16_t net_id, uint8_t gen, uint32_t owner, Own* out) {
  auto it = table_.find(net_id);
  if (it != table_.end() && it->second.gen != gen && !Newer8(gen, it->second.gen)) return false;  // (an older life)
  Entry& e = At(net_id, gen);
  if (e.owner != self || owner == self || owner == 0) return false;
  e.owner = e.said = owner;
  e.from = 0;
  ++e.epoch;
  e.cand = 0;
  ++handoffs_;
  *out = Own{net_id, e.gen, e.epoch, e.owner, kHandoff, 0, 0};
  return true;
}

std::vector<Own> Owners::MemberLeft(uint32_t member) {
  std::vector<Own> out;
  if (member == 0) return out;
  left_.insert(member);
  if (member == host_) return out;  // (his go to the next host once the game names one: NewHost)
  for (auto& [id, e] : table_) {
    if (e.owner != member) continue;
    e.owner = host_;  // (same epoch: a handoff the leaver sent just before leaving is newer and still wins on every PC)
    e.cand = 0;
    out.push_back(Own{id, e.gen, e.epoch, host_, kFallback, 0});
  }
  return out;
}

std::vector<Own> Owners::NewHost(uint32_t host) {
  std::vector<Own> out;
  if (host == 0 || host == host_) return out;
  const uint32_t old = host_;
  left_.insert(old);
  left_.erase(host);
  host_ = host;
  for (auto& [id, e] : table_) {
    if (e.owner != old) continue;
    e.owner = host;
    e.cand = 0;
    out.push_back(Own{id, e.gen, e.epoch, host, kFallback, 0});
  }
  return out;
}

std::vector<Own> Owners::From(uint32_t member) const {
  std::vector<Own> out;
  if (member == 0) return out;
  for (const auto& [id, e] : table_)
    if (e.from == member && e.epoch != 0) out.push_back(Own{id, e.gen, e.epoch, e.said ? e.said : e.owner, kHandoff, 0});
  return out;
}

uint32_t Owners::OwnerOf(uint16_t net_id) const {
  const auto it = table_.find(net_id);
  return it == table_.end() ? host_ : it->second.owner;
}

bool Owners::Info(uint16_t net_id, uint8_t gen, uint32_t* owner, uint16_t* epoch) const {
  const auto it = table_.find(net_id);
  if (it == table_.end() || (it->second.gen != gen && Newer8(gen, it->second.gen))) {
    *owner = host_;
    *epoch = 0;
    return true;
  }
  if (it->second.gen != gen) return false;
  *owner = it->second.owner;
  *epoch = it->second.epoch;
  return true;
}

std::vector<Own> Owners::NotHost() const {
  std::vector<Own> out;
  for (const auto& [id, e] : table_)
    if (e.owner != host_) out.push_back(Own{id, e.gen, e.epoch, e.owner, 0, 0});
  return out;
}

size_t Owners::Owned(uint32_t member) const {
  size_t n = 0;
  for (const auto& [id, e] : table_) n += e.owner == member ? 1 : 0;
  return n;
}

std::vector<uint32_t> Given::Again(const std::map<uint32_t, uint64_t>& links) {
  std::vector<uint32_t> out;
  for (const auto& [member, link] : links) {
    const auto [at, fresh] = links_.try_emplace(member, link);
    const bool other = !fresh && at->second != link;
    at->second = link;
    if (missed_.erase(member) || other) out.push_back(member);
  }
  return out;
}

std::vector<Own> Given::Standing(const Owners& owners) const {
  std::vector<Own> out;
  for (const auto& [id, own] : last_) {
    uint32_t owner = 0;
    uint16_t epoch = 0;
    if (owners.Info(id, own.gen, &owner, &epoch) && epoch == own.epoch) out.push_back(own);
  }
  return out;
}

}  // namespace online::game::owners
