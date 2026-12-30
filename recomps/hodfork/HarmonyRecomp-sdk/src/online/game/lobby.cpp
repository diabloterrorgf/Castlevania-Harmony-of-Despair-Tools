// OpenHoD online (F7.2): session advertisements and QoS data between the members. See lobby.h.
//
// The advertisement encoding is HarmonyRecomp's (src/netplay/lobby.cpp WriteAd/ReadAd, Wrexxial and contributors,
// BSD-3-Clause; notice in OPENHOD.md), without its datagram size budget: the app lane is reliable and fragments.

#include "lobby.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <map>
#include <mutex>
#include <set>

#include "../../hod/drawnname.h"  // (CutAt)
#include "../mesh/clean.h"
#include "vnet.h"

namespace online::game::lobby {
namespace {

constexpr uint8_t kVersion = 1;
enum class Type : uint8_t { kState = 1, kAsk = 2 };

constexpr size_t kMaxProperties = 64, kMaxContexts = 32, kMaxName = 32;  // what WriteAd sends at most
constexpr size_t kMaxQosData = 1024;  // XNetQosListen limit

class Writer {
 public:
  void u8(uint8_t v) { buf_.push_back(v); }
  void u16(uint16_t v) {
    u8(static_cast<uint8_t>(v >> 8));
    u8(static_cast<uint8_t>(v));
  }
  void u32(uint32_t v) {
    u16(static_cast<uint16_t>(v >> 16));
    u16(static_cast<uint16_t>(v));
  }
  void u64(uint64_t v) {
    u32(static_cast<uint32_t>(v >> 32));
    u32(static_cast<uint32_t>(v));
  }
  void bytes(const void* p, size_t n) {
    auto* b = static_cast<const uint8_t*>(p);
    buf_.insert(buf_.end(), b, b + n);
  }
  std::vector<uint8_t>& data() { return buf_; }

 private:
  std::vector<uint8_t> buf_;
};

class Reader {
 public:
  Reader(const uint8_t* p, size_t n) : p_(p), n_(n) {}
  bool ok() const { return ok_; }
  uint8_t u8() { return need(1) ? p_[pos_++] : 0; }
  uint16_t u16() {
    uint16_t hi = u8();
    return static_cast<uint16_t>((hi << 8) | u8());
  }
  uint32_t u32() {
    uint32_t hi = u16();
    return (hi << 16) | u16();
  }
  uint64_t u64() {
    uint64_t hi = u32();
    return (hi << 32) | u32();
  }
  bool bytes(void* out, size_t n) {
    if (!need(n)) return false;
    std::copy_n(p_ + pos_, n, static_cast<uint8_t*>(out));
    pos_ += n;
    return true;
  }

 private:
  bool need(size_t n) {
    if (!ok_ || n > n_ - pos_) {
      ok_ = false;
      return false;
    }
    return true;
  }
  const uint8_t* p_;
  size_t n_;
  size_t pos_ = 0;
  bool ok_ = true;
};

void WriteAd(Writer& w, const SessionAd& ad) {
  w.u64(ad.id);
  w.bytes(ad.key, sizeof(ad.key));
  w.u32(ad.flags);
  w.u32(ad.max_public);
  w.u32(ad.max_private);
  w.u32(ad.filled_public);
  w.u32(ad.filled_private);
  w.u32(ad.state);
  std::string name = hod::drawnname::CutAt(ad.host_name, kMaxName);
  w.u8(static_cast<uint8_t>(name.size()));
  w.bytes(name.data(), name.size());
  size_t ctx_count = std::min(ad.contexts.size(), kMaxContexts);
  w.u8(static_cast<uint8_t>(ctx_count));
  for (size_t i = 0; i < ctx_count; ++i) {
    w.u32(ad.contexts[i].id);
    w.u32(ad.contexts[i].value);
  }
  std::vector<const Property*> props;
  for (const auto& p : ad.properties)
    if (props.size() < kMaxProperties && p.value.size() <= 0xFFFF) props.push_back(&p);
  w.u8(static_cast<uint8_t>(props.size()));
  for (const auto* p : props) {
    w.u32(p->id);
    w.u16(static_cast<uint16_t>(p->value.size()));
    w.bytes(p->value.data(), p->value.size());
  }
}

bool ReadAd(Reader& r, SessionAd* ad) {
  ad->id = r.u64();
  r.bytes(ad->key, sizeof(ad->key));
  ad->flags = r.u32();
  ad->max_public = r.u32();
  ad->max_private = r.u32();
  ad->filled_public = r.u32();
  ad->filled_private = r.u32();
  ad->state = r.u32();
  const uint8_t name_len = r.u8();
  if (name_len > kMaxName) return false;
  ad->host_name.assign(name_len, '\0');
  if (name_len) r.bytes(ad->host_name.data(), name_len);
  ad->host_name = mesh::CleanName(ad->host_name);
  const uint8_t contexts = r.u8();
  if (contexts > kMaxContexts) return false;
  ad->contexts.resize(contexts);
  for (auto& c : ad->contexts) {
    c.id = r.u32();
    c.value = r.u32();
  }
  const uint8_t properties = r.u8();
  if (properties > kMaxProperties) return false;
  ad->properties.resize(properties);
  for (auto& p : ad->properties) {
    p.id = r.u32();
    p.value.resize(r.u16());
    if (!p.value.empty()) r.bytes(p.value.data(), p.value.size());
    if (!r.ok()) break;
  }
  return r.ok();
}

struct QosListen {
  bool enabled = false;
  std::vector<uint8_t> data;
};

// What one member pushed.
struct PeerState {
  std::vector<SessionAd> ads;
  std::map<uint64_t, QosListen> qos;
};

struct State {
  std::mutex mu;
  std::condition_variable cv;  // a member's state arrived
  bool started = false;
  std::map<uint64_t, SessionAd> ads;  // ours
  std::map<uint64_t, QosListen> qos;  // ours
  std::map<uint32_t, PeerState> peers;  // by virtual address: what each member pushed
  // Held from reading our state until it is sent: the pump thread and a game thread push at once, and the older state must
  // never go out last (the others would keep a room that is gone, or miss a new one). Taken before `mu`.
  std::mutex push_mu;
};

State& S() {
  static State* s = new State();  // never destroyed: the pump thread may run during process exit
  return *s;
}

// s.mu held.
std::vector<uint8_t> EncodeState(State& s) {
  Writer w;
  w.u8(static_cast<uint8_t>(Type::kState));
  w.u8(kVersion);
  w.u8(static_cast<uint8_t>(std::min<size_t>(s.ads.size(), 255)));
  size_t n = 0;
  for (const auto& [id, ad] : s.ads) {
    if (n++ == 255) break;
    WriteAd(w, ad);
  }
  w.u8(static_cast<uint8_t>(std::min<size_t>(s.qos.size(), 255)));
  n = 0;
  for (const auto& [id, q] : s.qos) {
    if (n++ == 255) break;
    w.u64(id);
    w.u8(q.enabled ? 1 : 0);
    const size_t len = std::min(q.data.size(), kMaxQosData);
    w.u16(static_cast<uint16_t>(len));
    w.bytes(q.data.data(), len);
  }
  return std::move(w.data());
}

std::atomic<void (*)(uint32_t, size_t)> g_bad{nullptr};

bool DecodeState(Reader& r, PeerState* out) {
  out->ads.resize(r.u8());
  for (auto& ad : out->ads)
    if (!ReadAd(r, &ad)) return false;
  const uint8_t nq = r.u8();
  for (uint8_t i = 0; i < nq && r.ok(); ++i) {
    uint64_t id = r.u64();
    QosListen q;
    q.enabled = r.u8() != 0;
    const uint16_t len = r.u16();
    if (len > kMaxQosData) return false;
    q.data.resize(len);
    if (!q.data.empty()) r.bytes(q.data.data(), q.data.size());
    out->qos[id] = std::move(q);
  }
  return r.ok();
}

std::vector<uint32_t> OtherMembers() {
  std::vector<uint32_t> out;
  const uint32_t self = vnet::SelfAddress();
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr && m.vaddr != self) out.push_back(m.vaddr);  // not members who left or were lost
  return out;
}

void SendTo(uint32_t vaddr, const std::vector<uint8_t>& msg) {
  vnet::SendApp(vnet::kChannelLobby, vaddr, msg.data(), msg.size());
}

// Pushes our state to `targets` (all other members when empty).
void Push(std::vector<uint32_t> targets = {}) {
  std::lock_guard push_lock(S().push_mu);
  std::vector<uint8_t> msg;
  {
    std::lock_guard lock(S().mu);
    if (!S().started) return;
    msg = EncodeState(S());
  }
  if (targets.empty()) targets = OtherMembers();
  for (uint32_t t : targets) SendTo(t, msg);
}

void OnMessage(uint32_t src, const uint8_t* data, size_t size) {
  Reader r(data, size);
  const auto type = static_cast<Type>(r.u8());
  if (r.u8() != kVersion || !r.ok()) return;  // members passed the same admission: other versions never meet
  if (type == Type::kAsk) {
    Push({src});
    return;
  }
  if (type != Type::kState) return;
  PeerState state;
  if (!DecodeState(r, &state)) {
    if (auto* fn = g_bad.load()) fn(src, size);
    return;
  }
  {
    std::lock_guard lock(S().mu);
    S().peers[src] = std::move(state);
  }
  S().cv.notify_all();
}

void OnRoster() {
  // Forget members that left; everyone pushes again, so a member that joined (or came back) hears from all.
  const auto others = OtherMembers();
  {
    std::lock_guard lock(S().mu);
    for (auto it = S().peers.begin(); it != S().peers.end();) {
      if (std::find(others.begin(), others.end(), it->first) == others.end())
        it = S().peers.erase(it);
      else
        ++it;
    }
  }
  Push(others);
}

// s.mu held via `lock`. Waits until every member in `wanted` was heard from, or the timeout.
void WaitHeard(std::unique_lock<std::mutex>& lock, const std::vector<uint32_t>& wanted, int timeout_ms) {
  auto all_heard = [&] {
    for (uint32_t v : wanted)
      if (!S().peers.count(v)) return false;
    return true;
  };
  if (all_heard() || timeout_ms <= 0) return;
  // Ask the ones we have not heard from (their push may still be on the way; a second one is harmless).
  std::vector<uint32_t> missing;
  for (uint32_t v : wanted)
    if (!S().peers.count(v)) missing.push_back(v);
  lock.unlock();
  const uint8_t ask[2] = {static_cast<uint8_t>(Type::kAsk), kVersion};
  for (uint32_t v : missing) vnet::SendApp(vnet::kChannelLobby, v, ask, sizeof(ask));
  lock.lock();
  S().cv.wait_for(lock, std::chrono::milliseconds(timeout_ms), all_heard);
}

}  // namespace

void SetBadHandler(void (*fn)(uint32_t from, size_t size)) { g_bad.store(fn); }

void Start() {
  {
    std::lock_guard lock(S().mu);
    S().started = true;
    S().peers.clear();
  }
  vnet::SetAppHandler(vnet::kChannelLobby, OnMessage);
  vnet::SetRosterHook(OnRoster);
}

void Stop() {
  vnet::SetRosterHook(nullptr);
  vnet::SetAppHandler(vnet::kChannelLobby, nullptr);
  std::lock_guard lock(S().mu);
  S().started = false;
  S().ads.clear();
  S().qos.clear();
  S().peers.clear();
}

void Advertise(const SessionAd& ad) {
  {
    std::lock_guard lock(S().mu);
    S().ads[ad.id] = ad;
  }
  Push();
}

void Withdraw(uint64_t session_id) {
  {
    std::lock_guard lock(S().mu);
    if (!S().ads.erase(session_id)) return;
  }
  Push();
}

void SetQosListen(uint64_t session_id, std::optional<bool> enabled, const std::vector<uint8_t>* data) {
  {
    std::lock_guard lock(S().mu);
    auto& q = S().qos[session_id];
    if (enabled) q.enabled = *enabled;
    if (data) q.data.assign(data->begin(), data->begin() + std::min(data->size(), kMaxQosData));
  }
  Push();
}

void ReleaseQosListen(uint64_t session_id) {
  {
    std::lock_guard lock(S().mu);
    if (!S().qos.erase(session_id)) return;
  }
  Push();
}

std::vector<Found> Search(int timeout_ms, std::optional<uint64_t> session_id) {
  const auto others = OtherMembers();
  std::vector<Found> out;
  std::unique_lock lock(S().mu);
  WaitHeard(lock, others, timeout_ms);
  for (const auto& [vaddr, state] : S().peers) {
    if (std::find(others.begin(), others.end(), vaddr) == others.end()) continue;
    for (const auto& ad : state.ads) {
      if (session_id && ad.id != *session_id) continue;
      out.push_back({ad, vaddr, -1});
    }
  }
  lock.unlock();
  for (auto& f : out) f.rtt_ms = vnet::PingMs(f.host);
  return out;
}

QosResult Qos(uint32_t vaddr, uint64_t session_id, int timeout_ms) {
  QosResult result;
  const bool self = vaddr != 0 && vaddr == vnet::SelfAddress();
  if (!self && !vnet::IsMember(vaddr)) return result;
  std::unique_lock lock(S().mu);
  const QosListen* q = nullptr;
  if (self) {
    auto it = S().qos.find(session_id);
    if (it != S().qos.end()) q = &it->second;
  } else {
    WaitHeard(lock, {vaddr}, timeout_ms);
    auto p = S().peers.find(vaddr);
    if (p != S().peers.end()) {
      auto it = p->second.qos.find(session_id);
      if (it != p->second.qos.end()) q = &it->second;
    }
  }
  if (!q) return result;  // not listening for that session: no answer, as XNet
  result.contacted = true;
  result.enabled = q->enabled;
  if (q->enabled) result.data = q->data;
  lock.unlock();
  const int ping = self ? 0 : vnet::PingMs(vaddr);
  result.rtt_ms = static_cast<uint32_t>(ping < 0 ? 1 : std::max(ping, 1));
  return result;
}

std::vector<uint8_t> EncodeAdForTest(const SessionAd& ad) {
  Writer w;
  WriteAd(w, ad);
  return std::move(w.data());
}

bool DecodeAdForTest(const std::vector<uint8_t>& data, SessionAd* ad) {
  Reader r(data.data(), data.size());
  return ReadAd(r, ad);
}

}  // namespace online::game::lobby
