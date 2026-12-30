// OpenHoD online: the game-side hooks R1 netsync uses (nettap.h).

#include "nettap.h"

#include <atomic>
#include <chrono>
#include <memory>
#include <mutex>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "../../hod/bus.h"
#include "game.h"
#include "chsync_game.h"
#include "idsync_game.h"
#include "looksync.h"
#include "members.h"
#include "netlimits.h"
#include "netframe.h"
#include "reltypes.h"
#include "unlocks.h"

namespace online::game::nettap {
namespace {

struct State {
  std::mutex mu;  // guards the three callbacks (copied out under it; called without it)
  std::shared_ptr<SendTap> send;
  std::shared_ptr<DispatchTap> dispatch;
  std::shared_ptr<LeaveHook> leave;
  std::atomic<int> depth{kStockQueueDepth};
  std::atomic<bool> armed{false};
  hod::bus::Owner* owner = nullptr;
  std::atomic<uint64_t> sends{0}, dispatches{0}, send_drops{0}, dispatch_drops{0}, fault_drops{0}, leaves{0},
      kept{0};
  std::atomic<int64_t> last_refresh_ms{-1000000};  // H3: the last member map refresh a hook asked for
  std::atomic<uint64_t> reliable{0};                // sends H6 took for the reliable lane
};

State& S() {
  static State* s = new State();  // never destroyed: a game thread may still be in a hook at exit
  return *s;
}

template <typename T>
std::shared_ptr<T> Get(std::shared_ptr<T> State::*field) {
  std::lock_guard lock(S().mu);
  return S().*field;
}

hod::bus::Result OnSend(hod::bus::HookCall& call, void*) {
  S().sends.fetch_add(1, std::memory_order_relaxed);
  const uint32_t type = call.reg(0).u32, data = call.reg(1).u32, len = call.reg(2).u32, dest = call.reg(3).u32;
  if (vnet::Faults().TakeDropType(static_cast<int>(type))) {  // H9 (kits: HOD_FAULTS type=T)
    S().fault_drops.fetch_add(1, std::memory_order_relaxed);
    ONLINE_LOG("test fault: dropped one sent game message of type {} ({} bytes, to {})", type, len,
               IsEveryone(dest) ? std::string("everyone") : std::to_string(dest));
    return hod::bus::Result::kConsume;
  }
  chsync::OnSend(type, data, len);  // (the host hears which members have not got the chapter it sends)
  if (auto tap = Get(&State::send); tap && *tap && (*tap)(type, data, len, dest)) {
    S().send_drops.fetch_add(1, std::memory_order_relaxed);
    return hod::bus::Result::kConsume;
  }
  // (H6 after R1's tap: the tap sees every send, the chosen types too)
  if (reltypes::OnGameSend(type, data, len, dest)) {
    S().reliable.fetch_add(1, std::memory_order_relaxed);
    return hod::bus::Result::kConsume;
  }
  return hod::bus::Result::kContinue;
}

// H3: a sender the member map does not know fully yet (absent, no mesh member yet, or no local or host member known)
// reads the game's member list again (at most every 250 ms).
void LearnMember(uint32_t id) {
  if (members::Complete(static_cast<uint8_t>(id))) return;
  const int64_t now = std::chrono::duration_cast<std::chrono::milliseconds>(
                          std::chrono::steady_clock::now().time_since_epoch()).count();
  int64_t last = S().last_refresh_ms.load(std::memory_order_relaxed);
  if (now - last < 250 || !S().last_refresh_ms.compare_exchange_strong(last, now)) return;
  members::Refresh();
}

// The room's host is another member, who is in the game. (A host that has gone may already have a follower this PC doesn't know.)
bool AnotherIsHost(uint8_t sender) {
  members::Member m, host;
  if (members::ById(sender, &m) && m.host) return false;
  members::Refresh();
  if (!members::ById(sender, &m) || m.host || !members::Host(&host) || host.vaddr == 0) return false;
  if (host.local) return true;
  for (const auto& at : vnet::Members())
    if (at.vaddr == host.vaddr) return at.online;
  return false;
}

// What honest play never sends (netlimits.h): true when the game must not see it.
bool PastTheLimits(uint8_t sender, uint32_t type, uint32_t data, uint32_t len) {
  uint8_t* bytes = const_cast<uint8_t*>(GuestBytes(data));
  static std::atomic<int> logged{0}, high_logged{0};
  if (type == 3) {
    bool high = false;
    if (const int bad = netlimits::CleanDamage(bytes, len, &high); bad && logged.fetch_add(1) < 20)
      ONLINE_LOG("limits: {} damage value(s) from member {} are no numbers: taken as 0", bad, sender);
    if (high && high_logged.fetch_add(1) < 20) ONLINE_LOG("limits: member {} sent an enemy damage over {}", sender, netlimits::kHighDamage);
    return false;
  }
  if (type == 9 && bytes && len && bytes[0] >= netlimits::kManyDeaths && high_logged.fetch_add(1) < 20)
    ONLINE_LOG("limits: member {} says {} enemies died at once", sender, bytes[0]);
  netlimits::Who who;
  who.sender = sender;
  if (type == 14) {
    members::Member self;
    if (members::Local(&self)) who.self = self.id;
  }
  who.not_host = netlimits::HostOnly(type) && AnotherIsHost(sender);
  const char* why = netlimits::Refuse(type, bytes, len, who);
  if (why && logged.fetch_add(1) < 20) REXLOG_WARN("[online] limits: a type-{} message from member {} ({} bytes) dropped: {}", type, sender, len, why);
  return why != nullptr;
}

hod::bus::Result OnDispatch(hod::bus::HookCall& call, void*) {
  S().dispatches.fetch_add(1, std::memory_order_relaxed);
  LearnMember(call.reg(0).u32 & 0xFF);
  const uint32_t sender = call.reg(0).u32, type = call.reg(1).u32 & 0xFFFF, data = call.reg(2).u32,
                 len = call.reg(3).u32;
  if (PastTheLimits(static_cast<uint8_t>(sender & 0xFF), type, data, len)) {
    S().dispatch_drops.fetch_add(1, std::memory_order_relaxed);
    return hod::bus::Result::kConsume;
  }
  // A mod character's number kept for an earlier message in this buffer is never this one's (idsync_game.h).
  if (idsync::OnArrive(static_cast<uint8_t>(sender & 0xFF), type, GuestBytes(data), len, data)) {
    S().dispatch_drops.fetch_add(1, std::memory_order_relaxed);
    return hod::bus::Result::kConsume;
  }
  // Chapters by UUID first (chsync.h): the sender's chapter number becomes ours, or the message waits / is refused.
  if (chsync::OnDispatch(sender, type, data, len)) {
    S().dispatch_drops.fetch_add(1, std::memory_order_relaxed);
    return hod::bus::Result::kConsume;
  }
  // What the sender has open (unlocks.h): after chsync, so a held message is read once, when it is handed over.
  unlocks::OnDispatch(sender, type, data, len);
  looksync::OnDispatch(sender, type, data, len);  // (the sender's look, looksync.h: after idsync too)
  auto tap = Get(&State::dispatch);
  if (!tap || !*tap) return hod::bus::Result::kContinue;
  if ((*tap)(sender, type, data, len)) {
    S().dispatch_drops.fetch_add(1, std::memory_order_relaxed);
    return hod::bus::Result::kConsume;
  }
  return hod::bus::Result::kContinue;
}

// OfferOrder's arguments and answer.
struct Offered {
  uint32_t sender, type, data, len;
  bool dropped;
};

hod::bus::Result OnQueueDepth(hod::bus::HookCall& call, void*) {
  const int depth = S().depth.load(std::memory_order_relaxed);
  const uint32_t waiting = call.reg(0).u32;
  // (the game compares r11 with 10 next and drops at 10 or more: under our depth, show it a count it keeps)
  if (depth > kStockQueueDepth && waiting >= static_cast<uint32_t>(kStockQueueDepth) &&
      waiting < static_cast<uint32_t>(depth)) {
    call.reg(0).u64 = kStockQueueDepth - 1;
    S().kept.fetch_add(1, std::memory_order_relaxed);
  }
  return hod::bus::Result::kContinue;
}

hod::bus::Result OnLeave(hod::bus::HookCall& call, void*) {
  S().leaves.fetch_add(1, std::memory_order_relaxed);
  const uint32_t id = call.reg(0).u32 & 0xFF;
  LearnMember(id);  // (so the leave hook can still look the member up)
  chsync::OnMemberLeft(static_cast<uint8_t>(id));
  unlocks::OnMemberLeft(static_cast<uint8_t>(id));
  looksync::OnMemberLeft(static_cast<uint8_t>(id));
  if (auto hook = Get(&State::leave); hook && *hook) (*hook)(id);
  members::Member left;
  if (members::ById(static_cast<uint8_t>(id), &left) && left.vaddr && !members::Twice(left.id)) netframe::Get().Forget(left.vaddr);  // (H2)
  members::Forget(static_cast<uint8_t>(id));
  return hod::bus::Result::kContinue;
}

// What OnDispatch does with a boss order, without the hook (idsync::OnArrive, unlocks and looksync read none).
void OfferUnderLock(void* user) {
  auto& o = *static_cast<Offered*>(user);
  S().dispatches.fetch_add(1, std::memory_order_relaxed);
  LearnMember(o.sender & 0xFF);
  if (!PastTheLimits(static_cast<uint8_t>(o.sender & 0xFF), o.type, o.data, o.len) &&
      !chsync::OnDispatch(o.sender, o.type, o.data, o.len)) {  // (behind what a held sender sent before; comes again with its tail)
    const auto tap = Get(&State::dispatch);
    o.dropped = tap && *tap && (*tap)(o.sender, o.type, o.data, o.len);
  } else {
    o.dropped = true;
  }
  if (o.dropped) S().dispatch_drops.fetch_add(1, std::memory_order_relaxed);
}

// The queue hook only does something above the stock depth.
bool QueueGate(const hod::bus::HookCall&, void*) {
  return S().depth.load(std::memory_order_relaxed) > kStockQueueDepth;
}

}  // namespace

void SetSendTap(SendTap tap) {
  std::lock_guard lock(S().mu);
  S().send = tap ? std::make_shared<SendTap>(std::move(tap)) : nullptr;
}

void SetDispatchTap(DispatchTap tap) {
  std::lock_guard lock(S().mu);
  S().dispatch = tap ? std::make_shared<DispatchTap>(std::move(tap)) : nullptr;
}

bool OfferOrder(uint32_t sender, uint32_t type, uint32_t data, uint32_t len) {
  Offered o{sender, type, data, len, false};
  hod::bus::RunAsOwner(S().owner, &OfferUnderLock, &o);  // (its lock stayed busy: not filtered, but never lost)
  return !o.dropped;
}

void SetLeaveHook(LeaveHook hook) {
  std::lock_guard lock(S().mu);
  S().leave = hook ? std::make_shared<LeaveHook>(std::move(hook)) : nullptr;
}

void SetQueueDepth(int depth) {
  if (depth < kStockQueueDepth) depth = kStockQueueDepth;
  if (depth > kMaxQueueDepth) depth = kMaxQueueDepth;
  const int was = S().depth.exchange(depth);
  if (was != depth) ONLINE_LOG("remote player record queue: {} deep (stock {})", depth, kStockQueueDepth);
}

int QueueDepth() { return S().depth.load(); }

const uint8_t* GuestBytes(uint32_t guest_address) {
  if (!guest_address) return nullptr;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().TranslateVirtual<const uint8_t*>(guest_address) : nullptr;
}

void Arm(bool title_update) {
  if (S().armed.load()) return;
  if (!title_update) {
    ONLINE_LOG("R1 game hooks not available: they are compiled into title update 2 builds only");
    return;
  }
  using hod::bus::Subscribe;
  if (!S().owner) S().owner = hod::bus::RegisterOwner("F7 online (R1 taps)");
  auto* o = S().owner;
  const bool ok = Subscribe(hod::HookId::NetSend, o, 0, &OnSend) && Subscribe(hod::HookId::NetDispatch, o, 0, &OnDispatch) &&
                  Subscribe(hod::HookId::NetQueueDepth, o, 0, &OnQueueDepth, nullptr, &QueueGate) &&
                  Subscribe(hod::HookId::NetLeave, o, 0, &OnLeave);
  if (!ok) {
    hod::bus::Unsubscribe(o);
    REXLOG_WARN("[online] the R1 game hooks could not be subscribed: no taps this start");
    return;
  }
  S().armed.store(true);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  hod::bus::Unsubscribe(S().owner);
  members::Clear();
  const Counts c = GetCounts();
  ONLINE_LOG("game messages: {} sent, {} received; dropped by taps {} sent / {} received, by test faults {}; {} "
             "leaves; {} records kept past the stock queue depth; {} sent on the reliable lane (H6)",
             c.sends, c.dispatches, c.send_drops, c.dispatch_drops, c.fault_drops, c.leaves, c.kept_past_stock,
             S().reliable.load());
}

Counts GetCounts() {
  Counts c;
  c.sends = S().sends.load();
  c.dispatches = S().dispatches.load();
  c.send_drops = S().send_drops.load();
  c.dispatch_drops = S().dispatch_drops.load();
  c.fault_drops = S().fault_drops.load();
  c.leaves = S().leaves.load();
  c.kept_past_stock = S().kept.load();
  return c;
}

}  // namespace online::game::nettap
