// OpenHoD online: the colors of custom palettes, the codec and the bookkeeping (palsync.h).
#include "palsync.h"

#include <algorithm>
#include <cstring>
#include <iterator>

namespace online::game::palsync {

namespace pal = hod::chars::palette;

std::vector<uint8_t> EncodePalette(const Shared& s) {
  std::vector<uint8_t> out{kOpPalette};
  const std::vector<uint8_t> w = pal::WriteWire(s);
  out.insert(out.end(), w.begin(), w.end());
  return out;
}

std::vector<uint8_t> EncodeAsk(const Uuid& content) {
  std::vector<uint8_t> out{kOpAsk};
  out.insert(out.end(), content.b, content.b + sizeof content.b);
  return out;
}

void Sync::Wear(const std::optional<Shared>& s) {
  std::optional<Shared> next = s;
  if (next) next->content = pal::ContentUuid(next->character, next->base, next->colors);
  const Uuid before = worn_ ? worn_->content : Uuid{}, after = next ? next->content : Uuid{};
  worn_ = std::move(next);
  if (before != after) wire_ = worn_ ? EncodePalette(*worn_) : std::vector<uint8_t>{};
  Flush();
}

void Sync::Flush() {
  if (!worn_) return;
  for (const auto& [v, joins] : members_) {
    const auto t = told_.find(v);
    if (t != told_.end() && t->second.joins == joins && t->second.content == worn_->content) continue;
    if (send_ && send_(v, wire_)) told_[v] = {joins, worn_->content};
  }
}

std::vector<uint32_t> Sync::Roster(const std::map<uint32_t, uint32_t>& online) {
  std::vector<uint32_t> gone;
  for (const auto& [v, joins] : members_)
    if (!online.count(v)) gone.push_back(v);
  for (uint32_t v : gone) Forget(v);
  members_ = online;
  Flush();  // (a new member, or a game started anew: its joins differ from what we told)
  return gone;
}

void Sync::Untell(uint32_t vaddr) {
  told_.erase(vaddr);
  Flush();
}

Sync::In Sync::Receive(uint32_t from, const uint8_t* data, size_t size, uint64_t now_ms,
                       std::pair<const uint8_t*, size_t>* palette) {
  if (!data || size < 1) return In::kBad;
  if (data[0] == kOpPalette) {
    if (size < 1 + pal::kWireHead || size > 1 + pal::kWireMax) return In::kBad;
    if (palette) *palette = {data + 1, size - 1};
    return In::kPalette;
  }
  if (data[0] != kOpAsk || size != 1 + sizeof(Uuid::b)) return In::kBad;
  Uuid asked;
  std::memcpy(asked.b, data + 1, sizeof asked.b);
  if (!worn_ || worn_->content != asked) return In::kAsk;  // (not ours, or no longer: nothing to say)
  const auto a = answered_.find(from);
  if (a != answered_.end() && now_ms - a->second < kAnswerEveryMs) return In::kAsk;
  if (send_ && send_(from, wire_)) answered_[from] = now_ms;
  return In::kAsk;
}

void Sync::Stated(uint32_t from, const Uuid& content, bool have, uint64_t now_ms) {
  // (what it wore before is no longer wanted from it)
  for (auto it = wants_.lower_bound({from, Uuid{}}); it != wants_.end() && it->first.first == from;)
    it = it->first.second == content ? std::next(it) : wants_.erase(it);
  if (content.IsNil() || have || !hod::chars::palette::IsContentUuid(content)) {
    wants_.erase({from, content});
    return;
  }
  // (the same content stated again keeps its asks: a member that keeps stating colors it never sends isn't asked anew)
  wants_.try_emplace({from, content}, Want{now_ms + kAskAfterMs, 0});
}

void Sync::Tick(uint64_t now_ms, const std::function<bool(const Uuid&)>& have) {
  Flush();
  for (auto it = wants_.begin(); it != wants_.end();) {
    const auto [from, content] = it->first;
    Want& w = it->second;
    if (have && have(content)) {
      it = wants_.erase(it);
      continue;
    }
    if (w.asks >= kAskMax || now_ms < w.next) {  // (asked enough: kept until it states something else or goes)
      ++it;
      continue;
    }
    if (send_) send_(from, EncodeAsk(content));
    w.next = now_ms + kAskAfterMs;
    ++w.asks, ++it;
  }
}

size_t Sync::Asking() const {
  return size_t(std::count_if(wants_.begin(), wants_.end(), [](const auto& w) { return w.second.asks < kAskMax; }));
}

bool Sync::Busy() const {
  if (Asking()) return true;
  if (!worn_) return false;
  for (const auto& [v, joins] : members_) {
    const auto t = told_.find(v);
    if (t == told_.end() || t->second.joins != joins || t->second.content != worn_->content) return true;
  }
  return false;
}

void Sync::Forget(uint32_t vaddr) {
  members_.erase(vaddr);
  told_.erase(vaddr);
  answered_.erase(vaddr);
  for (auto it = wants_.lower_bound({vaddr, Uuid{}}); it != wants_.end() && it->first.first == vaddr;) it = wants_.erase(it);
}

void Sync::Clear() {
  members_.clear();
  told_.clear();
  wants_.clear();
  answered_.clear();
}

}  // namespace online::game::palsync
