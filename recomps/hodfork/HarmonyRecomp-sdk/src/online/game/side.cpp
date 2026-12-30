// OpenHoD online: the R1 side channel (side.h; R1_NETSYNC_DESIGN.md §8 H1, H4, H5 in the HoD Tools repo).

#include "side.h"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <deque>
#include <memory>
#include <mutex>

#include "vnet.h"

namespace online::side {
namespace {

constexpr uint8_t kKindPayload = 0;
constexpr uint8_t kKindCaps = 1;
constexpr uint8_t kAnswer = 0, kAskCaps = 1, kAskAll = 2;  // the first byte of a capability message (side.h)

struct State {
  std::mutex mu;
  bool enabled = false;
  std::map<std::string, uint16_t> mine;
  std::map<uint32_t, std::map<std::string, uint16_t>> theirs;  // by virtual address
  // Members we sent our capabilities to since they (re)appeared -> the Member::joins they had (another one: a new game there)
  std::map<uint32_t, uint32_t> told;
  std::deque<Message> queue;
  std::map<uint32_t, size_t> queued;  // bytes in it by sender
  std::atomic<uint64_t> dropped_full{0};
  std::function<void(uint32_t)> asked_all;
  std::map<uint8_t, std::shared_ptr<KindHandler>> kinds;  // internal kinds (2+), either lane
};

State& S() {
  static State* s = new State();  // never destroyed: the pump may still call in during process exit
  return *s;
}

void Enqueue(uint32_t from, Lane lane, const uint8_t* data, size_t size) {
  std::lock_guard lock(S().mu);
  if (!S().enabled) return;
  size_t& bytes = S().queued[from];
  const size_t counted = size > kLeastBytes ? size : kLeastBytes;
  if (bytes + counted > kSenderBytes) {
    S().dropped_full.fetch_add(1, std::memory_order_relaxed);
    return;
  }
  bytes += counted;
  S().queue.push_back(Message{from, lane, std::vector<uint8_t>(data, data + size)});
}

bool SendCaps(uint32_t dst, uint8_t ask) {
  std::vector<uint8_t> msg;
  {
    std::lock_guard lock(S().mu);
    msg = EncodeCaps(S().mine);
  }
  msg.insert(msg.begin(), {kKindCaps, ask});
  return vnet::SendApp(vnet::kChannelNetsync, dst, msg.data(), msg.size());
}

void OnCaps(uint32_t from, const uint8_t* data, size_t size) {
  if (size < 1) return;
  const uint8_t ask = data[0];
  std::map<std::string, uint16_t> caps;
  if (!DecodeCaps(data + 1, size - 1, &caps)) return;
  {
    std::lock_guard lock(S().mu);
    if (!S().enabled) return;
    S().theirs[from] = std::move(caps);
  }
  // (it asked: it may have missed ours, sent before its side channel was on; answer without asking back. Marked as
  // told only once the answer went out: a failed one is retried, as an ask, at the next roster change)
  if (ask == kAnswer) return;
  uint32_t joins = 0;
  for (const auto& m : vnet::Members())
    if (m.vaddr == from) joins = m.joins;
  if (SendCaps(from, kAnswer)) {
    std::lock_guard lock(S().mu);
    if (S().enabled) S().told[from] = joins;
  }
  if (ask != kAskAll) return;
  std::function<void(uint32_t)> fn;
  {
    std::lock_guard lock(S().mu);
    fn = S().asked_all;
  }
  if (fn) fn(from);
}

void OnInternal(uint32_t from, const uint8_t* data, size_t size);

void OnReliable(uint32_t from, const uint8_t* data, size_t size) {
  if (size < 1 || from == vnet::SelfAddress()) return;
  if (data[0] == kKindCaps) return OnCaps(from, data + 1, size - 1);
  if (data[0] == kKindPayload) return Enqueue(from, Lane::kReliable, data + 1, size - 1);
  if (data[0] >= kFirstInternalKind) OnInternal(from, data, size);
}

void OnUnreliable(uint32_t from, uint16_t, const uint8_t* data, size_t size) {
  if (size < 1 || from == vnet::SelfAddress()) return;
  if (data[0] == kKindPayload) return Enqueue(from, Lane::kUnreliable, data + 1, size - 1);
  if (data[0] >= kFirstInternalKind) OnInternal(from, data, size);
}

// (an internal kind's handler, either lane; data[0] = the kind)
void OnInternal(uint32_t from, const uint8_t* data, size_t size) {
  std::shared_ptr<KindHandler> fn;
  {
    std::lock_guard lock(S().mu);
    if (!S().enabled) return;
    auto it = S().kinds.find(data[0]);
    if (it == S().kinds.end()) return;
    fn = it->second;
  }
  if (fn && *fn) (*fn)(from, data + 1, size - 1);  // (on the pump thread, without our lock)
}

// AllHave of every online member, or only of those in `only`.
bool HaveIt(const std::vector<uint32_t>* only, const std::string& name, uint16_t version) {
  const uint32_t self = vnet::SelfAddress();
  const auto members = vnet::Members();
  std::lock_guard lock(S().mu);
  if (!S().enabled) return false;
  auto mine = S().mine.find(name);
  if (mine == S().mine.end() || mine->second != version) return false;
  for (const auto& m : members) {
    if (!m.online || m.vaddr == self || m.vaddr == 0) continue;
    if (only && std::find(only->begin(), only->end(), m.vaddr) == only->end()) continue;
    auto it = S().theirs.find(m.vaddr);
    if (it == S().theirs.end()) return false;
    auto c = it->second.find(name);
    if (c == it->second.end() || c->second != version) return false;
  }
  return true;
}

bool SendOne(Lane lane, uint32_t dst, const std::vector<uint8_t>& framed) {
  if (lane == Lane::kReliable) return vnet::SendApp(vnet::kChannelNetsync, dst, framed.data(), framed.size());
  return vnet::Send(dst, kUnreliablePort, kUnreliablePort, framed.data(), framed.size());
}

}  // namespace

std::vector<uint8_t> EncodeCaps(const std::map<std::string, uint16_t>& caps) {
  std::vector<uint8_t> out;
  const size_t n = caps.size() > 0xFFFF ? 0xFFFF : caps.size();
  out.push_back(static_cast<uint8_t>(n));
  out.push_back(static_cast<uint8_t>(n >> 8));
  size_t i = 0;
  for (const auto& [name, version] : caps) {
    if (i++ == n) break;
    const size_t len = name.size() > 255 ? 255 : name.size();
    out.push_back(static_cast<uint8_t>(len));
    out.insert(out.end(), name.begin(), name.begin() + static_cast<std::ptrdiff_t>(len));
    out.push_back(static_cast<uint8_t>(version));
    out.push_back(static_cast<uint8_t>(version >> 8));
  }
  return out;
}

bool DecodeCaps(const uint8_t* data, size_t size, std::map<std::string, uint16_t>* out) {
  if (size < 2) return false;
  const size_t n = data[0] | (data[1] << 8);
  size_t at = 2;
  std::map<std::string, uint16_t> caps;
  for (size_t i = 0; i < n; ++i) {
    if (at >= size) return false;
    const size_t len = data[at++];
    if (at + len + 2 > size) return false;
    std::string name(reinterpret_cast<const char*>(data + at), len);
    at += len;
    caps[name] = static_cast<uint16_t>(data[at] | (data[at + 1] << 8));
    at += 2;
  }
  if (at != size) return false;
  *out = std::move(caps);
  return true;
}

void SetCapabilities(const std::map<std::string, uint16_t>& caps) {
  bool on;
  {
    std::lock_guard lock(S().mu);
    S().mine = caps;
    S().told.clear();
    on = S().enabled;
  }
  if (on) OnRoster();  // (already on: every member hears the new list now, not at the next roster change)
}

void Enable() {
  {
    std::lock_guard lock(S().mu);
    S().enabled = true;
    S().theirs.clear();
    S().told.clear();
    S().queue.clear();
    S().queued.clear();
  }
  vnet::SetAppHandler(vnet::kChannelNetsync, OnReliable);
  vnet::Listen(kUnreliablePort, OnUnreliable);
  vnet::SetRosterHookSlot(1, OnRoster);
  OnRoster();  // (members already in: they hear ours, and are asked for theirs)
}

void Disable() {
  vnet::SetRosterHookSlot(1, nullptr);
  vnet::Unlisten(kUnreliablePort);
  vnet::SetAppHandler(vnet::kChannelNetsync, nullptr);
  std::lock_guard lock(S().mu);
  S().enabled = false;
  S().theirs.clear();
  S().told.clear();
  S().queue.clear();
  S().queued.clear();
}

bool Enabled() {
  std::lock_guard lock(S().mu);
  return S().enabled;
}

void OnRoster() {
  const uint32_t self = vnet::SelfAddress();
  std::vector<std::pair<uint32_t, uint32_t>> tell;
  std::map<uint32_t, uint32_t> online;  // address -> joins (read before our lock: never hold it while vnet/mesh take theirs)
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr != self && m.vaddr != 0) online[m.vaddr] = m.joins;
  {
    std::lock_guard lock(S().mu);
    if (!S().enabled) return;
    for (auto it = S().told.begin(); it != S().told.end();)
      it = online.count(it->first) ? std::next(it) : S().told.erase(it);
    for (auto it = S().theirs.begin(); it != S().theirs.end();)
      it = online.count(it->first) ? std::next(it) : S().theirs.erase(it);
    for (const auto& [v, joins] : online)
      if (auto t = S().told.find(v); t == S().told.end() || t->second != joins) tell.push_back({v, joins});
  }
  for (const auto& [v, joins] : tell) {
    if (!SendCaps(v, kAskCaps)) continue;  // (no route yet: the next roster change tries again)
    std::lock_guard lock(S().mu);
    if (S().enabled) S().told[v] = joins;
  }
}

bool AskAll(uint32_t member) {
  return Enabled() && member != 0 && member != vnet::SelfAddress() && SendCaps(member, kAskAll);
}

void SetAskedAllHandler(std::function<void(uint32_t)> fn) {
  std::lock_guard lock(S().mu);
  S().asked_all = std::move(fn);
}

void SetKindHandler(uint8_t kind, KindHandler fn) {
  if (kind < kFirstInternalKind) return;
  std::lock_guard lock(S().mu);
  if (fn) S().kinds[kind] = std::make_shared<KindHandler>(std::move(fn));
  else S().kinds.erase(kind);
}

bool SendKind(uint8_t kind, uint32_t dst, const void* data, size_t size, Lane lane) {
  if (kind < kFirstInternalKind || !Enabled() || dst == 0 || dst == kAll || dst == vnet::SelfAddress()) return false;
  std::vector<uint8_t> framed(1 + size);
  framed[0] = kind;
  if (size) std::memcpy(framed.data() + 1, data, size);
  return SendOne(lane, dst, framed);
}

bool Send(Lane lane, uint32_t dst, const void* data, size_t size) {
  if (!Enabled()) return false;
  std::vector<uint8_t> framed(1 + size);
  framed[0] = kKindPayload;
  if (size) std::memcpy(framed.data() + 1, data, size);
  const uint32_t self = vnet::SelfAddress();
  if (dst != kAll) return dst != self && dst != 0 && SendOne(lane, dst, framed);
  bool any = false;
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr != self && m.vaddr != 0) any = SendOne(lane, m.vaddr, framed) || any;
  return any;
}

void Drain(const std::function<void(const Message&)>& fn) {
  std::deque<Message> got;
  {
    std::lock_guard lock(S().mu);
    got.swap(S().queue);
    S().queued.clear();
  }
  for (const auto& m : got) fn(m);
}

uint64_t DroppedFull() { return S().dropped_full.load(std::memory_order_relaxed); }

bool Stats(uint32_t member, LinkStats* out) {
  if (member == 0 || member == vnet::SelfAddress()) return false;
  for (const auto& m : vnet::Members()) {
    if (m.vaddr != member) continue;
    out->rtt_ms = m.ping_ms;
    out->jitter_ms = m.jitter_ms;
    out->loss = m.loss;
    out->relayed = !m.direct;
    return true;
  }
  return false;
}

bool CapabilityOf(uint32_t member, const std::string& name, uint16_t* version) {
  std::lock_guard lock(S().mu);
  auto it = S().theirs.find(member);
  if (it == S().theirs.end()) return false;
  auto c = it->second.find(name);
  if (c == it->second.end()) return false;
  *version = c->second;
  return true;
}

bool AllHave(const std::string& name, uint16_t version) { return HaveIt(nullptr, name, version); }

bool TheyHave(const std::vector<uint32_t>& members, const std::string& name, uint16_t version) {
  return HaveIt(&members, name, version);
}

}  // namespace online::side
