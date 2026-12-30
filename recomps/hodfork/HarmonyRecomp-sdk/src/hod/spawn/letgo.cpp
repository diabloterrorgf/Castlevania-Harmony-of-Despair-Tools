// openhod: an enemy lets go another one, the core (letgo.h). No SDK or game headers.
#include "letgo.h"

#include <algorithm>

namespace hod::letgo {
namespace {

void Put(std::vector<uint8_t>& o, uint32_t v, int bytes) {
  for (int s = 8 * (bytes - 1); s >= 0; s -= 8) o.push_back(static_cast<uint8_t>(v >> s));
}
uint32_t Take(const uint8_t*& p, int bytes) {
  uint32_t v = 0;
  while (bytes--) v = v << 8 | *p++;
  return v;
}
constexpr size_t kLetBytes = 1 + 4 + 2 + 2 + 4 + 4 + 4 + 1, kNoBytes = 1 + 4 + 4;

}  // namespace

std::vector<uint8_t> EncodeLet(const Let& l) {
  std::vector<uint8_t> o{kLetByte};
  Put(o, l.run, 4), Put(o, l.parent, 2), Put(o, l.entry, 2), Put(o, l.number, 4);
  Put(o, static_cast<uint32_t>(l.at.x), 4), Put(o, static_cast<uint32_t>(l.at.y), 4), Put(o, l.at.facing, 1);
  return o;
}
bool DecodeLet(const uint8_t* p, size_t size, Let* out) {
  if (!p || size != kLetBytes || *p++ != kLetByte) return false;
  Let l;
  l.run = Take(p, 4), l.parent = static_cast<uint16_t>(Take(p, 2)), l.entry = static_cast<uint16_t>(Take(p, 2)), l.number = Take(p, 4);
  l.at.x = static_cast<int32_t>(Take(p, 4)), l.at.y = static_cast<int32_t>(Take(p, 4)), l.at.facing = static_cast<uint8_t>(Take(p, 1));
  if (l.parent == kNone || l.at.facing > 1) return false;
  *out = l;
  return true;
}
std::vector<uint8_t> EncodeNo(uint32_t run, uint32_t number) {
  std::vector<uint8_t> o{kNoByte};
  Put(o, run, 4), Put(o, number, 4);
  return o;
}
bool DecodeNo(const uint8_t* p, size_t size, uint32_t* run, uint32_t* number) {
  if (!p || size != kNoBytes || *p++ != kNoByte) return false;
  *run = Take(p, 4), *number = Take(p, 4);
  return true;
}

void Core::StageStart() {
  std::lock_guard lock(mu_);
  parents_.clear(), children_.clear(), born_.clear(), open_.clear(), making_.clear(), made_.clear(), refused_.clear(), got_.clear();
  frame_ = run_ = 0;   // (the numbers go on: an answer of the run before finds none of this one's)
}

void Core::Parent(uint16_t net_id, std::shared_ptr<const Rows> rows, uint32_t handle, uint32_t object) {
  std::lock_guard lock(mu_);
  parents_[net_id] = {std::move(rows), {handle, object}};
}

const Row* Core::RowOf(const Key& key) const {
  const auto it = parents_.find(key.first);
  return it != parents_.end() && it->second.rows && key.second < it->second.rows->size() ? &(*it->second.rows)[key.second] : nullptr;
}

bool Core::Orphans(const Key& key) const {
  const Row* row = RowOf(key);   // (none: its parent was never seen here, so nobody knows that it is gone)
  if (!row || !row->ends_with_parent) return false;
  const Child& self = parents_.at(key.first).self;
  return !alive_(self.handle, self.object);
}

int Core::CountLocked(const Key& key) {
  int n = 0;
  if (const auto it = children_.find(key); it != children_.end()) {
    std::erase_if(it->second, [&](const Child& c) { return !alive_(c.handle, c.object); });
    n = static_cast<int>(it->second.size());
  }
  for (const auto& [number, o] : open_) n += o.key == key;
  for (const auto& [mark, k] : making_) n += k == key;
  return n;
}

int Core::Count(uint16_t parent, uint16_t entry) {
  std::lock_guard lock(mu_);
  return CountLocked({parent, entry});
}

bool Core::Ask(uint16_t parent, uint16_t entry, const Place& at, bool decides) {
  std::lock_guard lock(mu_);
  const Key key{parent, entry};
  const Row* row = RowOf(key);
  if (!row || born_.count(parent) || CountLocked(key) >= row->at_once || Orphans(key)) return false;
  if (decides) open_[next_++] = Open{key, at, frame_, 0, false};
  return true;
}

void Core::Got(uint32_t from, const Let& l) {
  std::lock_guard lock(mu_);
  got_.emplace_back(from, l);
}

void Core::GotNo(uint32_t run, uint32_t number) {
  std::lock_guard lock(mu_);
  if (!run_ || !run || run == run_) open_.erase(number);
}

void Core::Update(const Who& who, const std::function<uint32_t(uint16_t)>& owner, std::vector<Make>* make, std::vector<Send>* send,
                  std::vector<End>* end) {
  std::lock_guard lock(mu_);
  ++frame_;
  run_ = who.run, me_ = who.me;
  // the children whose parent is gone (whoever hosts, also while nobody is known to)
  for (auto& [key, list] : children_) {
    if (list.empty() || !Orphans(key)) continue;
    for (const Child& c : std::exchange(list, {}))
      if (alive_(c.handle, c.object)) end->push_back({c.handle, c.object, key.first});
  }
  if (!who.me || !who.host) return;   // (nobody known as the host: everything waits)
  const auto hand = [&](const Mark& mark, const Key& key, const Place& at) {
    making_[mark] = key;
    make->push_back({key.first, key.second, mark.first, mark.second, RowOf(key)->enemy, at});
  };
  // what this PC asked for
  for (auto it = open_.begin(); it != open_.end();) {
    Open& o = it->second;
    const uint32_t by = owner(o.key.first);
    if (frame_ - o.asked > kGiveUp || (by && by != who.me) || Orphans(o.key)) {   // (another PC decides for it now: it asks if it wants to)
      it = open_.erase(it);
      continue;
    }
    if (who.host == who.me) {
      const Open now = o;
      const uint32_t number = it->first;
      it = open_.erase(it);
      hand({who.me, number}, now.key, now.at);
      continue;
    }
    if (!o.out || frame_ - o.sent >= kAgain) {
      o.out = true, o.sent = frame_;
      send->push_back({who.host, EncodeLet({who.run, o.key.first, o.key.second, it->first, o.at})});
    }
    ++it;
  }
  // what others asked this PC for
  for (const auto& [from, l] : std::exchange(got_, {})) {
    if (who.host != who.me || (l.run && who.run && l.run != who.run)) continue;
    const Mark mark{from, l.number};
    if (made_.count(mark) || making_.count(mark)) continue;    // (said again; the child's SPN is on its way)
    const Key key{l.parent, l.entry};
    if (!refused_.count(mark)) {
      if (owner(l.parent) != from) continue;                   // (not his here, or not yet: he says it again)
      if (!parents_.count(l.parent) && !born_.count(l.parent)) continue;   // (its script hasn't begun here: he says it again)
      const Row* row = RowOf(key);
      if (row && !born_.count(l.parent) && CountLocked(key) < row->at_once && !Orphans(key)) {
        hand(mark, key, l.at);
        continue;
      }
      refused_.insert(mark);
    }
    send->push_back({from, EncodeNo(who.run, l.number)});
  }
}

void Core::Made(uint16_t parent, uint16_t entry, uint32_t asker, uint32_t number, uint32_t handle, uint32_t object, uint16_t net_id) {
  std::lock_guard lock(mu_);
  const Mark mark{asker, number};
  making_.erase(mark);
  if (asker == me_) open_.erase(number);
  else made_.insert(mark);   // (only the others say theirs again; a script may ask in every frame)
  children_[{parent, entry}].push_back({handle, object});
  if (object) born_.insert(net_id);
}

void Core::Refused(const Make& m) {
  std::lock_guard lock(mu_);
  const Mark mark{m.asker, m.number};
  making_.erase(mark);
  if (m.asker != me_) refused_.insert(mark);   // (a LET said again gets its NO; this PC's own is never looked up)
}

}  // namespace hod::letgo
