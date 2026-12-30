// OpenHoD online: a guest's wait for the stage's seed has an end, on the game (seedwait.h, seedwait_game.h).
//
// The game's thread only: the stage task's update entry (before its loader runs), and each frame while a leave is under way.
// The group's link is left as it is (seedwait.h).
#include "seedwait_game.h"

#include <atomic>
#include <chrono>
#include <string>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "../../hod/bus.h"
#include "../../hod/inputs.h"
#include "../../hod/ports/port_common.h"
#include "../../hod/texts.h"
#include "chsync_game.h"
#include "game.h"
#include "members.h"
#include "seedwait.h"
#include "vnet.h"
#include "xnet.h"

extern "C" REX_FUNC(sub_82441B00);  // this PC's session member id (0: no session)
extern "C" REX_FUNC(sub_82441F48);  // member r3 is the session's host
extern "C" REX_FUNC(sub_8245C808);  // releases the character modules loaded for this stage (the players hold their own)
extern "C" REX_FUNC(sub_826147C8);  // (session manager, 1): leave the game's session; a host hands it to another PC (0: closes it for all)

namespace online::game::seedwait {
namespace {

using ::hod::port::L32;
using ::hod::port::L8;

constexpr uint32_t kTaskBlockAt = 72;
constexpr uint32_t kSessions = 0x829034E0, kSessionAt = 32, kBusyAt = 61;   // the session manager; its session (0: none)
constexpr uint32_t kRegistry = 0x8291D9F0, kRegistryCount = 204;               // (state 22 waits until it is empty: logged)

struct State {
  std::atomic<bool> armed{false};
  ::hod::bus::Owner* owner = nullptr;
  Wait wait;
  Leave leave;
  std::atomic<bool> leaving{false};   // leave.Going(), for the gate
  bool held = false;                  // the last frame was kHold (logged once)
  std::atomic<bool> asked{false};     // LeaveRoom(): begin a leave at the next frame's end
  Refusal refusal;                      // (the game's thread)
  std::atomic<uint32_t> block{0};       // the running stage's loader block (0: no stage)
  std::atomic<bool> at_once{false};     // LeaveRoom(true): the leave doesn't wait for the players
  uint64_t role_at = 0, guest_at = 0;   // when the role was read last, and when this PC was a guest last (0: never)
  bool leave_due = false;               // the leave of a refused stage has not begun (MakesPlayers)
  bool called = false;                   // the game was asked to leave in this leave
};
State& S() {
  static State* s = new State();
  return *s;
}

// Set while this thread runs a stage update in which this PC may make no seed: the loader's question "is this PC the host" gets
// "no", as a guest's does, and it goes on waiting. In state 1 it asks nothing else.
thread_local bool t_hold = false;

uint64_t NowMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                   std::chrono::steady_clock::now().time_since_epoch()).count());
}

uint8_t* Base() {
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().TranslateVirtual<uint8_t*>(0x82000000) - 0x82000000 : nullptr;
}

hod::texts::Line Text(Why w) {
  return hod::texts::Both(w == Why::kLate ? hod::texts::Msg::kStartNotHeard : hod::texts::Msg::kLostBeforeStart);
}

// Who is in the game's room, for a guest the game has just made the host.
void ReadRoom(View* v) {
  if (!members::Refresh()) return;   // (no session: nobody)
  uint32_t group_host = 0;
  for (const auto& m : vnet::Members())
    if (m.index == mesh::kHostIndex) group_host = m.vaddr;
  v->group_host = vnet::IsHost();
  for (const auto& m : members::All()) {
    if (m.local) continue;
    v->others = true;
    if (m.vaddr && m.vaddr == group_host) v->group_host = true;
  }
}

// The game leaves its session as at a stage's end (82479998's state 21), once it can.
void StepLeave(uint8_t* base) {
  State& s = S();
  const uint32_t session = L32(base, kSessions + kSessionAt);
  if (s.leave.Step(session, L8(base, kSessions + kBusyAt) != 0, NowMs())) {
    s.called = true;
    ::rex::ppc::HostToGuestCall<void>(sub_826147C8, kSessions, 1u);
  }
  if (!s.leave.Going() && s.leaving.load() && !s.called && session)
    REXLOG_WARN("[online] stage start: the game's session stayed busy for {} s: this PC didn't leave its room", kLeaveFor / 1000);
  s.leaving.store(s.leave.Going());
}

// LeaveRoom()'s part on the game's thread.
void TakeAsked(uint8_t* base) {
  State& s = S();
  if (!s.asked.exchange(false)) return;
  s.refusal.Begin(L32(base, kSessions + kSessionAt), NowMs());
  s.leave_due = true;
}

::hod::bus::Result OnStageUpdate(::hod::bus::HookCall& call, void*) {
  State& s = S();
  t_hold = false;
  uint8_t* base = Base();
  PPCContext* ctx = ::rex::ppc::GetBoundThread().ctx;
  const uint32_t task = call.reg(0).u32;
  if (!base || !ctx || !task) return ::hod::bus::Result::kContinue;
  const uint32_t block = L32(base, task + kTaskBlockAt);
  s.block = block;
  TakeAsked(base);
  const uint32_t session = L32(base, kSessions + kSessionAt);
  s.refusal.See(session);
  const bool refused = s.refusal.Counts(session, NowMs());
  if (refused) {
    s.refusal.Begun();
    const bool in_files = LoaderState() == 3;
    if (EndStage(base, block, s.at_once.load())) {
      if (in_files && LoaderState() == 12) ::rex::ppc::HostToGuestCall<void>(sub_8245C808);   // (the end of state 3 does it, and that is skipped)
      s.refusal.Clear();
      REXLOG_WARN("[online] stage start: this PC's stage ends (it left the room)");
    }
  }
  View v;
  v.waits = Waits(base, block);
  v.before = Before(base, block);
  v.refused = refused;
  const bool left = LeftOnlineGame() || refused;   // (this PC refused the stage: it has had its notice)
  if (v.waits || v.before) {
    PPCContext c = *ctx;   // (the stage task's own registers stay as they are)
    sub_82441B00(c, base);
    v.game_session = (c.r3.u32 & 0xFF) != 0;
    if (v.game_session) {
      sub_82441F48(c, base);
      v.host = (c.r3.u32 & 0xFF) != 0;
    }
    v.in_session = vnet::InSession() && !left;
    v.was_guest = s.guest_at && NowMs() - s.guest_at < kEarly;
    if (v.waits && v.host && s.wait.Guest()) ReadRoom(&v);
  }
  const Why why = s.wait.Step(v, NowMs());
  const bool hold = why == Why::kHold;
  // (a guest's too: the game's network thread can make this PC the host between this look and the loader's)
  t_hold = hold || (why == Why::kNone && v.waits && !v.host);
  if (hold != s.held) {
    s.held = hold;
    if (hold)
      REXLOG_WARN("[online] stage start: the host is gone and this PC is the host now: up to {} s to see who is still there",
                  (v.group_host ? kSettle : kProve) / 1000);
  }
  if (hold) return ::hod::bus::Result::kContinue;
  if (why == Why::kNone || !Release(base, block)) return ::hod::bus::Result::kContinue;
  const uint32_t registry = L32(base, kRegistry);
  REXLOG_WARN("[online] stage start: {} (group {}, the game's session {}, registry {})", Text(why).log,
              v.in_session ? "up" : left ? "left" : "lost", v.game_session ? "up" : "gone",
              registry ? L32(base, registry + kRegistryCount) : 0);
  if (!left) vnet::PostNotice(Text(why).text);
  s.wait.Clear();
  s.leave_due = false;
  s.leave.Begin(L32(base, kSessions + kSessionAt), NowMs());
  s.called = false;
  StepLeave(base);
  return ::hod::bus::Result::kContinue;
}

bool HoldGate(const ::hod::bus::HookCall&, void*) { return t_hold; }
::hod::bus::Result OnHostCheck(::hod::bus::HookCall& call, void*) {
  call.reg(0).u64 = 0;
  return ::hod::bus::Result::kConsume;
}
::hod::bus::Result OnStageUpdateEnd(::hod::bus::HookCall&, void*) {
  t_hold = false;
  return ::hod::bus::Result::kContinue;
}

// Who is the host, a few times a second: a guest whose host goes just before the stage begins was a guest (kEarly).
bool RoleGate(const ::hod::bus::HookCall&, void*) { return NowMs() - S().role_at >= 250; }
::hod::bus::Result OnRole(::hod::bus::HookCall&, void*) {
  State& s = S();
  s.role_at = NowMs();
  members::Member host;   // (read as a list: a PC that is just joining or leaving may not be in it)
  if (members::Refresh() && members::Host(&host) && !host.local) s.guest_at = s.role_at;
  return ::hod::bus::Result::kContinue;
}

bool LeavingGate(const ::hod::bus::HookCall&, void*) {
  return S().leaving.load(std::memory_order_relaxed) || S().asked.load(std::memory_order_relaxed) || S().leave_due;
}

::hod::bus::Result OnFrameEnd(::hod::bus::HookCall&, void*) {
  State& s = S();
  uint8_t* base = Base();
  if (!base) return ::hod::bus::Result::kContinue;
  TakeAsked(base);
  s.refusal.See(L32(base, kSessions + kSessionAt));
  if (s.leave_due && (s.at_once.load() || !MakesPlayers(base, s.block))) {   // (the session there is now)
    s.leave_due = false;
    s.leave.Begin(L32(base, kSessions + kSessionAt), NowMs());
    s.called = false;
    s.leaving.store(s.leave.Going());
  }
  if (s.leaving.load()) StepLeave(base);
  return ::hod::bus::Result::kContinue;
}

::hod::bus::Result OnStageLeave(::hod::bus::HookCall&, void*) {
  S().wait.Clear();
  S().refusal.Clear();
  S().block = 0;
  S().at_once = false;
  return ::hod::bus::Result::kContinue;
}

}  // namespace

void Arm(bool title_update) {
  if (!title_update || S().armed.load()) return;
  using ::hod::HookId;
  if (!S().owner) S().owner = ::hod::bus::RegisterOwner("online stage start");
  // (order 90: the others see the loader's state as the game left it)
  if (!::hod::bus::Subscribe(HookId::StageUpdate, S().owner, 90, &OnStageUpdate) ||
      !::hod::bus::Subscribe(HookId::StageUpdateEnd, S().owner, 0, &OnStageUpdateEnd, nullptr, &HoldGate) ||
      !::hod::bus::Subscribe(HookId::HostCheck, S().owner, 0, &OnHostCheck, nullptr, &HoldGate) ||
      !::hod::bus::Subscribe(HookId::ApiFrameEnd, S().owner, 0, &OnFrameEnd, nullptr, &LeavingGate) ||
      !::hod::bus::Subscribe(HookId::ApiFrameEnd, S().owner, 0, &OnRole, nullptr, &RoleGate) ||
      !::hod::bus::Subscribe(HookId::StageLeave, S().owner, 0, &OnStageLeave)) {
    ::hod::bus::Unsubscribe(S().owner);
    REXLOG_WARN("[online] stage start: a hook could not be subscribed: a guest's wait for the host has no time limit");
    return;
  }
  S().armed.store(true);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  ::hod::bus::Unsubscribe(S().owner);
  S().wait.Clear();
  S().leaving.store(false);
  S().asked.store(false);
  S().leave_due = false;
  S().refusal.Clear();
  S().block = 0;
  S().at_once = false;
  S().guest_at = 0;
}

uint32_t LoaderState() {
  uint8_t* base = Base();
  const uint32_t block = S().block.load();
  return base && block ? L32(base, block + 32) : 0;
}

bool LeaveRoom(bool at_once) {
  if (!S().armed.load()) return false;
  REXLOG_WARN("[online] this PC leaves the game's room (the group's link stays)");
  if (at_once) S().at_once.store(true);
  S().asked.store(true);
  return true;
}

bool LeftOut(uint8_t sender, uint32_t type) {
  uint8_t* base = Base();
  PPCContext* ctx = ::rex::ppc::GetBoundThread().ctx;
  if (type != 6 || !ctx || !GoTooEarly(base, S().block.load())) return false;
  // (as 8247D240 asks: this PC a guest, the sender the host)
  PPCContext c = *ctx;
  sub_82441B00(c, base);
  const uint32_t self = c.r3.u32 & 0xFF;
  if (self) {
    sub_82441F48(c, base);
    if (c.r3.u32 & 0xFF) return false;
  }
  c = *ctx;
  c.r3.u64 = sender;
  sub_82441F48(c, base);
  return (c.r3.u32 & 0xFF) != 0;
}

bool TestDrops(uint32_t type) {
  static const bool on = ::hod::ProcessEnv("HOD_TEST_STAGE_SEED") == "drop";
  if (!on || type != 4) return false;
  REXLOG_WARN("[online] stage start: the host's message dropped (HOD_TEST_STAGE_SEED)");
  return true;
}

}  // namespace online::game::seedwait
