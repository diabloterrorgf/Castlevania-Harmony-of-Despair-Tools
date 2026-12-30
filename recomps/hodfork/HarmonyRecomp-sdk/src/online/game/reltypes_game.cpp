// OpenHoD online: R1 H6, the send and the injection (reltypes.h).

#include <array>
#include <atomic>
#include <cstring>
#include <memory>
#include <mutex>
#include <string>

#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "../../hod/bus.h"
#include "game.h"
#include "guard.h"
#include "members.h"
#include "nettap.h"
#include "reltypes.h"
#include "side.h"
#include "vnet.h"
#include "xnet.h"

namespace online::game::reltypes {
namespace {

constexpr uint32_t kReceive = 0x82613B68;  // the session's receive callback (sender member id, type, data, len)

struct State {
  std::atomic<uint64_t> types{0};      // bit per game message type (the game's header keeps 6 bits)
  std::atomic<bool> in_stage{false};   // sends are taken only while a stage runs here
  std::atomic<bool> armed{false};
  hod::bus::Owner* owner = nullptr;
  Queue queue;
  std::atomic<uint64_t> sent{0}, received{0}, delivered{0}, send_failed{0}, outside{0};
  // (diagnostics for the Disarm line, kits: every game send by type, and why a chosen type stayed on the datagrams)
  std::array<std::atomic<uint64_t>, 64> by_type{};
  std::atomic<uint64_t> type_over{0};   // (a type above 63: never one of ours)
  std::atomic<uint64_t> chosen{0}, no_stage{0}, too_long{0}, no_bytes{0}, no_target{0};
  std::atomic<uint64_t> enters{0}, leaves{0};
  // R1 step 2 (game thread: the send tap and the stage_update drain)
  std::atomic<uint64_t> bad{0};  // received ones the game never got: another type, or shorter than its count
  std::mutex fn_mu;
  std::shared_ptr<Annotate> annotate;
  std::shared_ptr<Filter> filter;
};

State& S() {
  static State* s = new State();  // never destroyed: a game thread or the pump may still call in at exit
  return *s;
}

bool Sound(const Pending& p) { return guard::Carried(p.type, p.payload.data(), p.payload.size(), S().types.load()); }

void Bad(uint32_t from, size_t size) {
  if (S().bad.fetch_add(1, std::memory_order_relaxed) < 20)
    ONLINE_LOG("reliable game messages: a bad one from {:08X} ({} bytes): dropped", from, size);
}

void OnWire(uint32_t from, const uint8_t* data, size_t size) {  // (pump thread)
  // (no stage here: dropped, as the game's own handlers drop these types outside a stage; never kept for the next)
  if (!S().in_stage.load()) {
    S().outside.fetch_add(1, std::memory_order_relaxed);
    return;
  }
  Pending p;
  p.from = from;
  if (!Decode(data, size, &p.type, &p.payload) || !Sound(p)) return Bad(from, size);
  S().received.fetch_add(1, std::memory_order_relaxed);
  S().queue.Push(std::move(p));
}

void OnWireAnnotated(uint32_t from, const uint8_t* data, size_t size) {  // (pump thread)
  if (!S().in_stage.load()) {
    S().outside.fetch_add(1, std::memory_order_relaxed);
    return;
  }
  Pending p;
  p.from = from;
  if (!DecodeAnnotated(data, size, &p.type, &p.payload, &p.trailer) || !Sound(p)) return Bad(from, size);
  S().received.fetch_add(1, std::memory_order_relaxed);
  S().queue.Push(std::move(p));
}

std::shared_ptr<Filter> FilterFn() {
  std::lock_guard lock(S().fn_mu);
  return S().filter;
}

void Deliver(uint8_t id, const Pending& in) {  // (game thread)
  const Pending* use = &in;
  Pending filtered;
  if (!in.trailer.empty()) {
    if (auto f = FilterFn(); f && *f) {
      filtered = in;
      (*f)(in.from, in.type, &filtered.payload, in.trailer);
      // (every record dropped: nothing for the game; a count byte of 0 alone is not handed over)
      if (filtered.payload.size() == 1 && filtered.payload[0] == 0) return;
      use = &filtered;
    }
  }
  const Pending& p = *use;
  auto* runtime = REX_RUNTIME();
  if (!runtime) return;
  auto found = runtime->FindFunction(kReceive);
  PPCFunc* fn = found ? *found : nullptr;
  if (!fn) return;
  const uint32_t len = static_cast<uint32_t>(p.payload.size());
  const uint32_t buf = SystemAlloc(len ? len : 4);
  uint8_t* host = buf ? G<uint8_t>(buf) : nullptr;
  if (!host) {
    SystemFree(buf);
    return;
  }
  if (len) std::memcpy(host, p.payload.data(), len);
  rex::ppc::HostToGuestCall<void>(fn, static_cast<uint32_t>(id), static_cast<uint32_t>(p.type), buf, len);
  SystemFree(buf);
  S().delivered.fetch_add(1, std::memory_order_relaxed);
}

hod::bus::Result OnStageEnter(hod::bus::HookCall&, void*) {
  S().queue.Clear();  // (what came in while the last stage was ending belongs to it)
  S().in_stage.store(true);
  S().enters.fetch_add(1, std::memory_order_relaxed);
  return hod::bus::Result::kContinue;
}

hod::bus::Result OnStageLeave(hod::bus::HookCall&, void*) {
  S().in_stage.store(false);
  S().leaves.fetch_add(1, std::memory_order_relaxed);
  S().queue.Clear();  // (nothing of a stage is handed to the next one)
  return hod::bus::Result::kContinue;
}

hod::bus::Result OnStageUpdate(hod::bus::HookCall&, void*) {
  if (S().queue.Size() == 0) return hod::bus::Result::kContinue;
  bool refreshed = false;
  S().queue.Drain(
      [&](uint32_t from, uint8_t* id) {
        members::Member m;
        if (!members::ByVaddr(from, &m) && !refreshed) {
          refreshed = true;  // (one read of the game's member list per frame at most)
          members::Refresh();
        }
        if (!members::ByVaddr(from, &m)) return false;
        *id = m.id;
        return true;
      },
      &Deliver);
  return hod::bus::Result::kContinue;
}

}  // namespace

void SetTypes(const std::set<int>& types) {
  uint64_t bits = 0;
  for (int t : types)
    if (t >= 0 && t < 64) bits |= uint64_t(1) << t;
  if (S().types.exchange(bits) != bits) ONLINE_LOG("reliable game message types: {:#x} (bit per type)", bits);
}

uint64_t Types() { return S().types.load(); }

void SetAnnotate(Annotate fn) {
  std::lock_guard lock(S().fn_mu);
  S().annotate = fn ? std::make_shared<Annotate>(std::move(fn)) : nullptr;
}

void SetFilter(Filter fn) {
  std::lock_guard lock(S().fn_mu);
  S().filter = fn ? std::make_shared<Filter>(std::move(fn)) : nullptr;
}

bool On(int type) { return type >= 0 && type < 64 && (S().types.load() >> type) & 1; }

bool OnGameSend(uint32_t type, uint32_t data, uint32_t len, uint32_t dest) {
  if (type < 64) S().by_type[type].fetch_add(1, std::memory_order_relaxed);
  else S().type_over.fetch_add(1, std::memory_order_relaxed);
  if (!On(static_cast<int>(type))) return false;
  S().chosen.fetch_add(1, std::memory_order_relaxed);
  if (!S().in_stage.load()) {
    S().no_stage.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  if (len > kMaxLen) {
    S().too_long.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  const uint8_t* bytes = len ? nettap::GuestBytes(data) : nullptr;
  if (len && !bytes) {
    S().no_bytes.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  std::vector<uint32_t> targets;
  if (nettap::IsEveryone(dest)) {
    const uint32_t self = vnet::SelfAddress();
    for (const auto& m : vnet::Members())
      if (m.online && m.vaddr != 0 && m.vaddr != self) targets.push_back(m.vaddr);
  } else {
    members::Member m;
    if (dest > 0xFF || !members::ById(static_cast<uint8_t>(dest), &m) || m.vaddr == 0 || m.local) {
      S().no_target.fetch_add(1, std::memory_order_relaxed);
      return false;  // (the game sends it)
    }
    targets.push_back(m.vaddr);
  }
  if (targets.empty()) {
    S().no_target.fetch_add(1, std::memory_order_relaxed);
    return false;
  }
  std::shared_ptr<Annotate> annotate;
  {
    std::lock_guard lock(S().fn_mu);
    annotate = S().annotate;
  }
  std::vector<uint8_t> trailer;
  if (annotate && *annotate) trailer = (*annotate)(static_cast<uint8_t>(type), bytes, len);
  const uint8_t kind = trailer.empty() ? kKind : kKindAnnotated;
  const std::vector<uint8_t> wire = trailer.empty() ? Encode(static_cast<uint8_t>(type), bytes, len)
                                                    : EncodeAnnotated(static_cast<uint8_t>(type), bytes, len, trailer);
  bool any = false;
  for (uint32_t v : targets) {
    if (side::SendKind(kind, v, wire.data(), wire.size(), side::Lane::kReliable)) any = true;
    else S().send_failed.fetch_add(1, std::memory_order_relaxed);
  }
  if (any) S().sent.fetch_add(1, std::memory_order_relaxed);
  return any;  // (none went: the game's own send goes ahead)
}

void Arm(bool title_update) {
  if (S().armed.load() || !title_update) return;
  using hod::bus::Subscribe;
  if (!S().owner) S().owner = hod::bus::RegisterOwner("F7 online (R1 reliable types)");
  auto* o = S().owner;
  const bool ok = Subscribe(hod::HookId::StageEnter, o, 0, &OnStageEnter) &&
                  Subscribe(hod::HookId::StageLeave, o, 0, &OnStageLeave) &&
                  Subscribe(hod::HookId::StageUpdate, o, 0, &OnStageUpdate);
  if (!ok) {
    hod::bus::Unsubscribe(o);
    REXLOG_WARN("[online] the R1 reliable-type hooks could not be subscribed: types stay on the game's datagrams");
    return;
  }
  side::SetKindHandler(kKind, &OnWire);
  side::SetKindHandler(kKindAnnotated, &OnWireAnnotated);
  S().armed.store(true);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  side::SetKindHandler(kKind, nullptr);
  side::SetKindHandler(kKindAnnotated, nullptr);
  SetAnnotate(nullptr);
  SetFilter(nullptr);
  hod::bus::Unsubscribe(S().owner);
  S().queue.Clear();
  S().in_stage.store(false);
  S().types.store(0);
  const Counts c = GetCounts();
  ONLINE_LOG("reliable game messages: {} sent, {} received, {} handed to the game, {} dropped", c.sent, c.received,
             c.delivered, c.dropped);
  // (always, for kits: why a chosen type stayed on the game's datagrams, and every type the game sent)
  std::string seen;
  for (size_t t = 0; t < S().by_type.size(); ++t)
    if (const uint64_t n = S().by_type[t].load())
      seen += (seen.empty() ? "" : " ") + std::to_string(t) + ":" + std::to_string(n);
  ONLINE_LOG("reliable game types diag: chosen-type sends {}: no stage {}, too long {}, unreadable {}, no target {}, "
             "send failed {}; stage enters {}, leaves {}; game sends by type [{}]{}",
             S().chosen.load(), S().no_stage.load(), S().too_long.load(), S().no_bytes.load(), S().no_target.load(),
             S().send_failed.load(), S().enters.load(), S().leaves.load(), seen,
             S().type_over.load() ? ", over 63: " + std::to_string(S().type_over.load()) : std::string());
}

Counts GetCounts() {
  Counts c;
  c.sent = S().sent.load();
  c.received = S().received.load();
  c.delivered = S().delivered.load();
  c.dropped = S().queue.Dropped() + S().outside.load();
  return c;
}

}  // namespace online::game::reltypes
