// OpenHoD online: blows on the parts of script enemies (enemyblows.h).

#include "enemyblows.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <utility>

namespace online::game::enemyblows {
namespace {

template <typename T>
void Put(std::vector<uint8_t>* out, T v) {
  for (size_t i = 0; i < sizeof(T); ++i) out->push_back(static_cast<uint8_t>(static_cast<uint64_t>(v) >> (8 * i)));
}
struct Reader {
  const uint8_t* p;
  size_t left;
  bool ok = true;
  template <typename T>
  T Get() {
    if (left < sizeof(T)) return ok = false, T{};
    uint64_t v = 0;
    for (size_t i = 0; i < sizeof(T); ++i) v |= uint64_t{p[i]} << (8 * i);
    p += sizeof(T), left -= sizeof(T);
    return static_cast<T>(v);
  }
};
constexpr size_t kHead = 6, kEnemyHead = 7, kBlow = 12;
std::vector<uint8_t> Payload(const std::vector<uint8_t>& packet) {
  std::vector<uint8_t> out = {kVersion, kKindBlows};
  out.insert(out.end(), packet.begin(), packet.end());
  return out;
}

}  // namespace

std::vector<uint8_t> Encode(uint32_t seed, const std::vector<Enemy>& enemies) {
  std::vector<uint8_t> out;
  Put(&out, seed);
  Put(&out, static_cast<uint16_t>(enemies.size()));
  for (const Enemy& e : enemies) {
    Put(&out, e.net_id), Put(&out, e.gen), Put(&out, static_cast<uint32_t>(e.blows.size()));
    for (const Blow& b : e.blows) Put(&out, b.part), Put(&out, b.dealt.round), Put(&out, std::bit_cast<uint32_t>(b.dealt.hp));
  }
  return out;
}

bool Decode(const uint8_t* data, size_t size, uint32_t* seed, std::vector<Enemy>* enemies) {
  Reader r{data, size};
  *seed = r.Get<uint32_t>();
  const size_t n = r.Get<uint16_t>();
  enemies->clear();
  for (size_t i = 0; r.ok && i < n; ++i) {
    Enemy e;
    e.net_id = r.Get<uint16_t>(), e.gen = r.Get<uint8_t>();
    const size_t m = r.Get<uint32_t>();
    if (!r.ok || m > r.left / kBlow) return false;
    e.blows.reserve(m);
    for (size_t k = 0; k < m; ++k) {
      Blow b;
      b.part = r.Get<uint32_t>(), b.dealt.round = r.Get<uint32_t>(), b.dealt.hp = std::bit_cast<float>(r.Get<uint32_t>());
      if (b.part > kMostPart || !std::isfinite(b.dealt.hp) || b.dealt.hp < 0) return false;
      e.blows.push_back(b);
    }
    enemies->push_back(std::move(e));
  }
  return r.ok && r.left == 0;
}

void Blows::StageEnter() {
  here_.clear();
  theirs_.clear();
  seed_ = 0;
  for (auto& [v, p] : peers_) p.sent.clear(), p.asked = false;
}

void Blows::Update(uint32_t seed, const std::unordered_map<uint16_t, uint8_t>& lives) {
  if (seed && seed != seed_) {   // (another stage than what is here is from)
    theirs_.clear();
    for (auto& [v, p] : peers_) p.sent.clear(), p.asked = false;
    seed_ = seed;
  }
  for (auto& [id, h] : here_) {
    if (const auto it = lives.find(id); it != lives.end()) h.settled = true, h.gen = it->second;   // (none for a while: what was dealt stays dealt)
  }
}

// The next message to a member: enemies whose newest sums it doesn't have. False: none
bool Blows::Fill(Peer& p) {
  std::vector<Enemy> batch;
  size_t bytes = kHead;
  auto it = here_.lower_bound(static_cast<uint16_t>(p.next));
  for (size_t n = here_.size(); n > 0; --n, ++it) {
    if (it == here_.end()) it = here_.begin();
    const Here& h = it->second;
    if (!h.settled || !h.version) continue;
    const Said said{h.gen, h.version};
    if (const auto s = p.sent.find(it->first); s != p.sent.end() && s->second == said) continue;
    Enemy e{it->first, h.gen, {}};
    for (size_t i = 0; i < h.mine.size(); ++i) e.blows.push_back({static_cast<uint32_t>(i), h.mine[i]});
    const size_t size = kEnemyHead + kBlow * e.blows.size();
    if (!batch.empty() && bytes + size > kBatch) break;   // (the next message begins with it)
    batch.push_back(std::move(e));
    bytes += size;
    p.sent[it->first] = said;
  }
  if (batch.empty()) return false;
  p.next = it == here_.end() ? 0 : it->first;
  n_.sent += batch.size();
  return p.out.Push(Encode(seed_, batch));
}

void Blows::Flush(const std::vector<uint32_t>& members, uint64_t now_ms, const Send& send) {
  for (auto& [v, p] : peers_)   // (one that left the room has to hear everything when it is back)
    if (std::find(members.begin(), members.end(), v) == members.end()) p.sent.clear();
  std::vector<uint8_t> packet;
  for (const uint32_t v : members) {
    Peer& p = peers_[v];
    if (p.out.Lost(now_ms)) ++n_.lost, p.sent.clear();   // (what was on the way is gone)
    if (p.in.Ack(true, &packet) && !send(v, Payload(packet))) p.in.NotSaid(packet);
    if (here_.empty()) continue;   // (no enemy with parts here: nothing to ask for or to say)
    if (seed_ && !p.asked) {
      packet = {kAgain};
      Put(&packet, seed_);
      p.asked = send(v, Payload(packet));
    }
    for (;;) {
      while (p.out.Next(&packet)) {
        if (!send(v, Payload(packet))) break;
        p.out.Sent(now_ms);
      }
      if (!seed_ || !p.out.Room() || p.out.OnTheWay() >= kBusy || !Fill(p)) break;
    }
  }
}

bool Blows::Packet(uint32_t from, const uint8_t* data, size_t size, uint64_t now_ms) {
  const auto bad = [&] { return ++n_.bad, false; };
  if (size < 3 || data[0] != kVersion || data[1] != kKindBlows) return bad();
  const uint8_t what = data[2];
  data += 3, size -= 3;
  Peer& p = peers_[from];
  if (what == kAgain) {
    Reader r{data, size};
    const uint32_t seed = r.Get<uint32_t>();
    if (!r.ok || r.left) return bad();
    if (seed == seed_) p.sent.clear();   // (else this PC tells all when it is in that stage)
    return true;
  }
  if (what == modmsg::kAck) {
    uint32_t bytes = 0;
    if (!modmsg::ReadAck(data, size, &bytes)) return bad();
    p.out.Acked(bytes, now_ms);
    return true;
  }
  if (what != modmsg::kPart) return bad();
  std::vector<uint8_t> whole;
  const auto got = p.in.Part(data, size, &whole);
  if (got == modmsg::Inbox::Got::kMore) return true;
  uint32_t seed = 0;
  std::vector<Enemy> enemies;
  if (got == modmsg::Inbox::Got::kBad || !Decode(whole.data(), whole.size(), &seed, &enemies)) return bad();
  if (seed != seed_ || !seed_) return true;   // (of another stage: this PC asks again once it is there)
  for (Enemy& e : enemies) {
    ++n_.got;
    Theirs& t = theirs_[from][e.net_id];
    if (t.gen != e.gen) t.blows.clear();
    t.gen = e.gen;
    for (const Blow& b : e.blows) {
      const auto [it, first] = t.blows.try_emplace(b.part, b.dealt);
      // (nothing dealt in a new round yet: this PC may still be in the one before, where the old sum counts)
      if (!first && (b.dealt.hp > 0 || b.dealt.round <= it->second.round)) it->second = b.dealt;
    }
  }
  return true;
}

void Blows::Forget(uint32_t member) { peers_.erase(member); }

std::vector<float> Blows::Count(uint16_t net_id, uint64_t instance, const std::vector<Dealt>& mine) {
  Here& h = here_[net_id];
  if (h.instance != instance) h = Here{}, h.instance = instance;
  h.mine.resize(mine.size());
  for (size_t i = 0; i < mine.size(); ++i) {
    // (the next round alone is no news: the sum of the one before counts nowhere once the others are there too. One before: the owner's word
    // took this PC back, and what it told of the later round must go)
    const Dealt &now = mine[i], &was = h.mine[i];
    if ((now.hp > 0 && (now.hp != was.hp || now.round != was.round)) || now.round < was.round) {
      ++h.version;
      break;
    }
  }
  h.mine = mine;
  std::vector<float> out(mine.size());
  if (!h.settled) return out;
  for (const auto& [member, enemies] : theirs_) {
    const auto t = enemies.find(net_id);
    if (t == enemies.end() || t->second.gen != h.gen) continue;
    for (const auto& [part, dealt] : t->second.blows)
      if (part < mine.size() && dealt.round == mine[part].round) out[part] += dealt.hp;
  }
  return out;
}

void Blows::End(uint16_t net_id, uint64_t instance) {
  const auto it = here_.find(net_id);
  if (it != here_.end() && it->second.instance == instance) here_.erase(it);
}

}  // namespace online::game::enemyblows
