// OpenHoD online: the words of script enemies (enemywords.h).

#include "enemywords.h"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <utility>

namespace online::game::enemywords {
namespace {

using ::hod::scriptenemy::Heard;
using ::hod::scriptenemy::kFirstWord;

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
constexpr size_t kHead = 6, kWordHead = 21;
std::vector<uint8_t> Payload(const std::vector<uint8_t>& packet) {
  std::vector<uint8_t> out = {kVersion, kKindWords};
  out.insert(out.end(), packet.begin(), packet.end());
  return out;
}
// Frames between two net frames; they may lie before a stage's beginning
int32_t Since(uint32_t now, int32_t frame) { return static_cast<int32_t>(now - static_cast<uint32_t>(frame)); }

}  // namespace

std::vector<uint8_t> Encode(uint32_t seed, const std::vector<Word>& words) {
  std::vector<uint8_t> out;
  Put(&out, seed);
  Put(&out, static_cast<uint16_t>(words.size()));
  for (const Word& w : words) {
    Put(&out, w.net_id), Put(&out, w.gen), Put(&out, w.epoch), Put(&out, w.id), Put(&out, static_cast<uint32_t>(w.frame));
    Put(&out, w.script), Put(&out, static_cast<uint32_t>(w.body.size()));
    out.insert(out.end(), w.body.begin(), w.body.end());
  }
  return out;
}

bool Decode(const uint8_t* data, size_t size, uint32_t* seed, std::vector<Word>* words) {
  Reader r{data, size};
  *seed = r.Get<uint32_t>();
  const size_t n = r.Get<uint16_t>();
  words->clear();
  if (!r.ok || n * kWordHead > r.left) return false;
  words->reserve(n);
  for (size_t i = 0; i < n; ++i) {
    Word w;
    w.net_id = r.Get<uint16_t>(), w.gen = r.Get<uint8_t>(), w.epoch = r.Get<uint16_t>(), w.id = r.Get<uint32_t>();
    w.frame = static_cast<int32_t>(r.Get<uint32_t>()), w.script = r.Get<uint32_t>();
    const size_t body = r.Get<uint32_t>();
    if (!r.ok || !w.id || body > kMaxBody || body > r.left) return false;
    w.body.assign(r.p, r.p + body);
    r.p += body, r.left -= body;
    words->push_back(std::move(w));
  }
  return r.left == 0;
}

void Words::StageEnter() {
  here_.clear();
  rows_.clear();
  seed_ = 0;
  for (auto& [v, p] : peers_) p.sent.clear(), p.words.clear(), p.bytes = 0, p.asked = false, p.clock = false;
}

void Words::Update(uint32_t seed, uint32_t self, uint32_t now, const std::vector<Row>& rows) {
  if (seed != seed_) {   // (another stage than the words here are from)
    for (auto& [v, p] : peers_) p.sent.clear(), p.words.clear(), p.bytes = 0, p.asked = false;
    seed_ = seed;
  }
  self_ = self;
  rows_.clear();
  for (const Row& r : rows) rows_.emplace(r.net_id, r);
  for (auto& [id, h] : here_) {
    h.settled = true;
    if (h.following && now - h.followed >= kGrace) h.following = false;
  }
}

void Words::Clock(uint32_t member, bool known, int32_t ahead) {
  Peer& p = peers_[member];
  p.clock = known, p.ahead = ahead;
}

// The next message to a member: words it doesn't have from this PC. False: none
bool Words::Fill(Peer& p) {
  std::vector<Word> batch;
  size_t bytes = kHead;
  auto it = here_.lower_bound(static_cast<uint16_t>(p.next));
  for (size_t n = here_.size(); n > 0; --n, ++it) {
    if (it == here_.end()) it = here_.begin();
    const Here& h = it->second;
    const auto row = rows_.find(it->first);
    if (!h.settled || !h.word.id || row == rows_.end() || row->second.owner != self_) continue;
    const Key key{row->second.gen, row->second.epoch, h.word.id};
    if (const auto s = p.sent.find(it->first); s != p.sent.end() && s->second == key) continue;
    if (!batch.empty() && bytes + kWordHead + h.word.body.size() > kBatch) break;   // (the next message begins with it)
    batch.push_back(h.word);
    batch.back().gen = key.gen, batch.back().epoch = key.epoch;
    bytes += kWordHead + h.word.body.size();
    p.sent[it->first] = key;
  }
  if (batch.empty()) return false;
  p.next = it == here_.end() ? 0 : it->first;
  n_.sent += batch.size();
  return p.out.Push(Encode(seed_, batch));
}

void Words::Flush(const std::vector<uint32_t>& members, uint64_t now_ms, const Send& send) {
  for (auto& [v, p] : peers_)   // (one that left the room has to hear everything when it is back)
    if (std::find(members.begin(), members.end(), v) == members.end()) p.sent.clear();
  std::vector<uint8_t> packet;
  for (const uint32_t v : members) {
    Peer& p = peers_[v];
    if (p.out.Lost(now_ms)) ++n_.lost, p.sent.clear();   // (what was on the way is gone)
    if (p.in.Ack(true, &packet)) send(v, Payload(packet));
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

void Words::Take(Peer& p, std::vector<Word> words) {
  for (Word& w : words) {
    ++n_.got;
    const auto it = p.words.find(w.net_id);
    const size_t old = it == p.words.end() ? 0 : it->second.body.size() + sizeof(Word), more = w.body.size() + sizeof(Word);
    if (p.bytes - old + more > kKeptBytes) {   // (no enemies say so much)
      ++n_.bad;
      continue;
    }
    p.bytes += more - old;
    p.words[w.net_id] = std::move(w);
  }
}

bool Words::Packet(uint32_t from, const uint8_t* data, size_t size, uint64_t now_ms) {
  const auto bad = [&] { return ++n_.bad, false; };
  if (size < 3 || data[0] != kVersion || data[1] != kKindWords) return bad();
  const uint8_t what = data[2];
  data += 3, size -= 3;
  Peer& p = peers_[from];
  if (what == kAgain) {
    Reader r{data, size};
    const uint32_t seed = r.Get<uint32_t>();
    if (!r.ok || r.left) return bad();
    if (seed == seed_) p.sent.clear();   // (else this PC's own words come when it is in that stage)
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
  std::vector<Word> words;
  if (got == modmsg::Inbox::Got::kBad || !Decode(whole.data(), whole.size(), &seed, &words)) return bad();
  if (seed == seed_ && seed_) Take(p, std::move(words));   // (of another stage: this PC asks again once it is there)
  return true;
}

void Words::Forget(uint32_t member) { peers_.erase(member); }

Words::Here& Words::At(uint16_t net_id, uint64_t instance) {
  Here& h = here_[net_id];
  if (h.instance != instance) h = Here{}, h.instance = instance, h.word.net_id = net_id;
  return h;
}

// The owner's word, when it counts
const Word* Words::Counting(const Here& h, const Row& row, int32_t* ahead) const {
  const auto p = peers_.find(row.owner);
  if (!row.fresh || p == peers_.end() || !p->second.clock) return nullptr;
  const auto w = p->second.words.find(row.net_id);
  if (w == p->second.words.end() || w->second.gen != row.gen || w->second.epoch != row.epoch || w->second.script != h.word.script)
    return nullptr;
  *ahead = p->second.ahead;
  return &w->second;
}

Heard Words::Ask(uint16_t net_id, uint64_t instance, uint32_t script, uint32_t have, uint32_t now) {
  Heard out;
  Here& h = At(net_id, instance);
  h.word.script = script;
  const auto row = rows_.find(net_id);
  if (!h.settled || row == rows_.end() || !row->second.owner || row->second.owner == self_) return h.following = false, out;
  int32_t ahead = 0;
  if (const Word* w = Counting(h, row->second, &ahead)) {
    h.following = true, h.followed = now;
    out.follow = true;
    if (w->id != have) {
      out.news = true, out.id = w->id, out.body = w->body;
      out.age = std::max(Since(now, w->frame - ahead), 0) / 60.0;
    }
  } else {
    h.following = h.following && now - h.followed < kGrace;
    out.follow = h.following;
  }
  return out;
}

void Words::Took(uint16_t net_id, uint64_t instance, uint32_t id) {
  Here& h = At(net_id, instance);
  const auto row = rows_.find(net_id);
  if (row == rows_.end()) return;
  const auto p = peers_.find(row->second.owner);
  if (p == peers_.end()) return;
  const auto w = p->second.words.find(net_id);
  if (w == p->second.words.end() || w->second.id != id) return;   // (a newer one is here: it is taken next)
  h.word = w->second;
  h.word.frame -= p->second.ahead;
  ++n_.taken;
}

uint32_t Words::Tell(uint16_t net_id, uint64_t instance, bool first, double age, std::vector<uint8_t> body, uint32_t now) {
  Here& h = At(net_id, instance);
  uint32_t id = kFirstWord;
  while (!first && id <= kFirstWord) {   // (two PCs' numbers never meet but by a chance of one in billions)
    id = salt_ + ++made_ * 0x9E3779B1u;
    id = (id ^ (id >> 15)) * 0x85EBCA6Bu;
  }
  h.word.id = id;
  h.word.frame = static_cast<int32_t>(now) - static_cast<int32_t>(std::lround(std::clamp(age, 0.0, 86400.0) * 60));
  h.word.body = std::move(body);
  if (h.word.body.size() > kMaxBody) h.word.id = 0;   // (none is; it would hold the others up)
  ++n_.told;
  return id;
}

void Words::End(uint16_t net_id, uint64_t instance) {
  const auto it = here_.find(net_id);
  if (it != here_.end() && it->second.instance == instance) here_.erase(it);
}

}  // namespace online::game::enemywords
