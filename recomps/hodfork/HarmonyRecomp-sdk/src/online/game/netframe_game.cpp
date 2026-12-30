// OpenHoD online: R1 H2 net frame, its wiring (netframe.h): the stage update starts the clock at the type-6
// countdown end and sends the clock pings, the stage leave stops it, the side channel's pump-thread handler answers
// pings and takes pongs.
//
// The countdown end (game RE, title update 2): the stage task's update (82479620, the stage_update hook, r3 = the
// task) runs the stage state machine 82479998 on the task's state block [task+72], whose state word is at +32. State
// 6 waits in 8247BE48 until every member is ready; the host then sends type 6 and sets the start time [block+112] =
// now + 1000 ms, a member that receives type 6 sets it to now + 1000 ms - min(rtt, 2000)/2 (8247D240); both go to
// state 7. State 7 waits until now >= [block+112] (online), stores the stage's start time at +16 and goes to state 8.
// So the 7 -> 8 step is the countdown end, at the same moment on every PC (within the game's rtt/2 estimate), while
// the stage enter (82479490) comes before the stage loads, seconds earlier and by a different amount on each PC. The
// update hook runs before 82479998, so the clock starts at the first update that sees state 8 or more: one game frame
// after the countdown end on every PC alike. A state of 8 or more counts only after a state below 8 was seen in this
// stage (a block left at 8 by an earlier stage would start the clock too early).

#include <atomic>
#include <chrono>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#include "../../hod/bus.h"
#include "game.h"
#include "members.h"
#include "netframe.h"
#include "room.h"
#include "side.h"
#include "vnet.h"

namespace online::game::netframe {
namespace {

constexpr uint32_t kTaskBlockAt = 72;   // the stage task's state block
constexpr uint32_t kBlockStateAt = 32;  // its state word
constexpr uint32_t kStatePlaying = 8;   // the state after the countdown (7)
constexpr uint32_t kStateAborted = 12;  // 82479998's abort path ([block+156]) jumps here from any state: no start

struct State {
  Clock clock;
  hod::bus::Owner* owner = nullptr;
  std::atomic<bool> armed{false};
  std::atomic<int64_t> last_ping_us{0};
  // (game thread only: the stage hooks)
  bool waiting = false;        // a stage entered, the countdown has not ended yet
  bool saw_loading = false;    // this stage's state block was seen below kStatePlaying
  bool warned_read = false;    // the state block could not be read (logged once per stage)
  int64_t enter_us = 0;
};

State& S() {
  static State* s = new State();  // never destroyed: a game thread or the pump may still call in at exit
  return *s;
}

int64_t SteadyUs() {
  return std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch())
      .count();
}

bool Be32(uint32_t address, uint32_t* out) {
  if (address == 0 || address > 0xFFFFFFFCu) return false;
  auto* memory = REX_GUEST_MEMORY();
  if (!memory) return false;
  const uint8_t* b = memory->GetView().TranslateVirtual<const uint8_t*>(address);
  if (!b) return false;
  *out = (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | b[3];
  return true;
}

// The clock's per-peer offsets, for the log (H2's check: both PCs give the other an offset; a frame round-trips).
void LogOffsets(const char* when) {
  const int64_t now = SteadyUs();
  Clock& c = S().clock;
  if (!c.Started()) return;
  const uint32_t frame = c.Frame(now);
  const uint32_t self = vnet::SelfAddress();
  int peers = 0;
  for (const auto& m : vnet::Members()) {
    if (m.vaddr == 0 || m.vaddr == self) continue;
    int64_t off = 0, rtt = 0;
    if (!c.OffsetUs(m.vaddr, &off) || !c.RttUs(m.vaddr, &rtt)) {
      ONLINE_LOG("R1 net frame {}: peer {:08X} no clock sample", when, m.vaddr);
      continue;
    }
    ++peers;
    // A frame of ours stamped by the peer and mapped back: their frame = ours + offset; MapFrame should give ours.
    const int64_t theirs = FrameOf(c.NetUs(now) + off);
    uint32_t back = 0;
    const bool mapped = theirs >= 0 && c.MapFrame(m.vaddr, static_cast<uint32_t>(theirs), &back);
    const int64_t diff = mapped ? static_cast<int64_t>(back) - static_cast<int64_t>(frame) : 0;
    ONLINE_LOG("R1 net frame {}: frame {}, peer {:08X} offset {} us ({:.2f} frames), best rtt {} us, their frame {} "
               "maps to {} ({})",
               when, frame, m.vaddr, off, static_cast<double>(off) * 60.0 / 1e6, rtt, theirs,
               mapped ? static_cast<int64_t>(back) : -1,
               !mapped ? "not mapped" : (diff >= -1 && diff <= 1 ? "within 1 frame" : "OFF"));
  }
  if (peers == 0) ONLINE_LOG("R1 net frame {}: frame {}, no peer offsets", when, frame);
}

hod::bus::Result OnStageEnter(hod::bus::HookCall&, void*) {
  S().clock.Stop();  // (the clock starts at the countdown end: OnStageUpdate)
  S().waiting = true;
  S().saw_loading = false;
  S().warned_read = false;
  S().enter_us = SteadyUs();
  return hod::bus::Result::kContinue;
}

hod::bus::Result OnStageLeave(hod::bus::HookCall&, void*) {
  LogOffsets("at stage leave");
  S().clock.Stop();
  S().waiting = false;
  return hod::bus::Result::kContinue;
}

// While waiting: start the clock at the first update after the countdown end (see the file header).
void WatchCountdown(uint32_t task) {
  uint32_t block = 0, state = 0;
  if (!Be32(task + kTaskBlockAt, &block) || !Be32(block + kBlockStateAt, &state)) {
    if (!S().warned_read) {
      S().warned_read = true;
      ONLINE_LOG("R1 net frame: the stage task's state could not be read (task {:08X}): no net frame yet", task);
    }
    return;
  }
  if (state >= kStateAborted) return;  // (the stage is ending without a countdown end; the leave hook comes next)
  if (state < kStatePlaying) {
    S().saw_loading = true;
    return;
  }
  if (!S().saw_loading) return;
  const int64_t now = SteadyUs();
  S().clock.Start(now);
  S().waiting = false;
  S().last_ping_us.store(0, std::memory_order_relaxed);  // (ping now)
  ONLINE_LOG("R1 net frame started at the countdown end (stage state {}), {} ms after the stage enter (gen {})", state,
             (now - S().enter_us) / 1000, S().clock.Gen());
  // R1 H3: the players exist now, so the member map gets their slots; its log line (the check's H3 part).
  if (!members::Refresh()) ONLINE_LOG("R1 member map: no refresh at the countdown end (no session)");
  for (const auto& m : members::All())
    ONLINE_LOG("R1 member map: id {} slot {} xuid {:016X} vaddr {:08X}{}{}", m.id, m.slot, m.xuid, m.vaddr,
               m.local ? " local" : "", m.host ? " host" : "");
}

hod::bus::Result OnStageUpdate(hod::bus::HookCall& call, void*) {
  if (S().waiting) WatchCountdown(call.reg(0).u32);
  const int64_t now = SteadyUs();
  KeepHost(static_cast<uint64_t>(now / 1000));
  if (now - S().last_ping_us.load(std::memory_order_relaxed) < kPingEveryUs) return hod::bus::Result::kContinue;
  S().last_ping_us.store(now, std::memory_order_relaxed);
  const std::vector<uint8_t> ping = S().clock.MakePing(now);
  if (ping.empty()) return hod::bus::Result::kContinue;
  const uint32_t self = vnet::SelfAddress();
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr != 0 && m.vaddr != self) side::SendKind(kKind, m.vaddr, ping.data(), ping.size());
  return hod::bus::Result::kContinue;
}

void OnClockMessage(uint32_t from, const uint8_t* data, size_t size) {
  const std::vector<uint8_t> reply = S().clock.OnMessage(from, data, size, SteadyUs());
  if (!reply.empty()) side::SendKind(kKind, from, reply.data(), reply.size());
}

}  // namespace

Clock& Get() { return S().clock; }

uint32_t Now() { return S().clock.Frame(SteadyUs()); }

int64_t NowUs() {
  const Clock& c = S().clock;
  return c.Started() ? c.NetUs(SteadyUs()) : -1;
}

void Arm(bool title_update) {
  if (S().armed.load()) return;
  if (!title_update) {
    ONLINE_LOG("R1 net frame not available: the stage hooks are compiled into title update 2 builds only");
    return;
  }
  using hod::bus::Subscribe;
  if (!S().owner) S().owner = hod::bus::RegisterOwner("F7 online (R1 net frame)");
  auto* o = S().owner;
  const bool ok = Subscribe(hod::HookId::StageEnter, o, 0, &OnStageEnter) &&
                  Subscribe(hod::HookId::StageLeave, o, 0, &OnStageLeave) &&
                  Subscribe(hod::HookId::StageUpdate, o, 0, &OnStageUpdate);
  if (!ok) {
    hod::bus::Unsubscribe(o);
    REXLOG_WARN("[online] the R1 net frame hooks could not be subscribed: no net frame this start");
    return;
  }
  side::SetKindHandler(kKind, &OnClockMessage);
  S().armed.store(true);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  LogOffsets("at shutdown");
  side::SetKindHandler(kKind, nullptr);
  hod::bus::Unsubscribe(S().owner);
  S().clock.Stop();
}

}  // namespace online::game::netframe
