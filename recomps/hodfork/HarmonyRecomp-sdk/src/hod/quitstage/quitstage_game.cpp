// openhod: "Quit Stage", the game side (quitstage.h): who may, the press, and online the host's END and what a guest
// does with it. The guest's part runs at the stage task's update entry (hook stage_update, the game's own thread).
#include "quitstage_game.h"

#include <format>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "../../online/game/game.h"
#include "../../online/game/members.h"
#include "../../online/game/side.h"
#include "../../online/game/vnet.h"
#include "../bus.h"
#include "../ports/port_common.h"
#include "../spawn/spawn.h"
#include "quitstage.h"

extern "C" REX_FUNC(sub_82441B00);  // this PC's session member id (0: none)
extern "C" REX_FUNC(sub_82441F48);  // member r3 is the session's host

namespace hod::quitstage {
namespace {

using hod::port::L32;
using hod::port::L8;
using hod::port::S32;
using hod::port::S8;

constexpr uint32_t kGameData = 0x82933588;
constexpr uint32_t kNoSessionAt = 4038;       // set: the stage is not a session's (state 11 decides here)
constexpr uint32_t kLobbyAt = 19228, kSeedAt = 240;   // the stage run's seed (message 4; spawn_game.cpp StageRun)
constexpr uint32_t kManagerPtr = 0x8291D9C8;  // the stage manager
constexpr uint32_t kManagerFlags = 8, kManagerResult = 76;
constexpr uint32_t kRunning = 0x40, kOver = 0xEE00;   // (825950B0 checks the end only with 0x40 and none of 0xEE00)
constexpr uint32_t kTaskBlockAt = 72;         // the stage task's state block (netframe_game.cpp)
constexpr uint32_t kBlockState = 32, kBlockDone = 140, kBlockResult = 148;
constexpr uint32_t kStatePlaying = 11;
constexpr uint32_t kModeAt = 4024, kModeSurvival = 2;

struct End {
  uint32_t from = 0, run = 0;
  PointList points;
};
struct Asked {            // hod.end_survival
  bool open = false, has_points = false;
  PointList points;
};
std::mutex g_mu;
std::vector<End> g_held;        // (pump thread -> game thread) ENDs not yet judged
Asked g_script;                 // (a script's thread -> game thread)
bool g_applied = false;         // (game thread) the host ended this stage
uint32_t g_waited = 0;
bool g_report = false;          // (game thread) the stage's end was asked for: its result goes to the log

void Log(const std::string& line) { REXLOG_INFO("openhod: quit stage: {}", line); }

uint8_t* Base() {
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().TranslateVirtual<uint8_t*>(0x82000000) - 0x82000000 : nullptr;
}

uint32_t StageRun(uint8_t* base) {
  const uint32_t lobby = L32(base, kGameData + kLobbyAt);
  return lobby ? L32(base, lobby + kSeedAt) : 0;
}

// What the stage ends as, for the log.
const char* EndsAs(uint8_t* base) {
  return base && L32(base, kGameData + kModeAt) == kModeSurvival ? "as its time running out (Survival)" : "as failed";
}

// The stage ends now by this PC's word: every guest is told.
void OnFail() {
  uint8_t* base = Base();
  if (!base || !::online::game::ApiInGroup()) {
    Log(std::format("the stage ends {}", EndsAs(base)));
    return;
  }
  const uint32_t run = StageRun(base);
  const std::vector<uint8_t> wire = EncodeEnd(run, PointsAsked());
  const uint32_t self = ::online::vnet::SelfAddress();
  int sent = 0, members = 0;
  for (const auto& m : ::online::vnet::Members()) {
    if (!m.online || !m.vaddr || m.vaddr == self) continue;
    members++;
    if (::online::side::SendKind(kSideKind, m.vaddr, wire.data(), wire.size(), ::online::side::Lane::kReliable)) sent++;
  }
  Log(std::format("the stage ends {} for everyone (seed {:08X}, told {} of {} members)", EndsAs(base), run, sent, members));
}

// The pump thread: an END. Judged on the game thread, where the game's member list can be read.
void OnEnd(uint32_t from, const uint8_t* data, size_t size) {
  End e;
  e.from = from;
  if (!DecodeEnd(data, size, &e.run, &e.points)) {
    Log(std::format("a bad END from {:08X} ({} bytes): dropped", from, size));
    return;
  }
  std::lock_guard lock(g_mu);
  for (const End& h : g_held)
    if (h.from == e.from && h.run == e.run) return;   // (said twice)
  // (one a sender: an END of an earlier run is of no use any more, so a sender can't fill the list)
  std::erase_if(g_held, [&](const End& h) { return h.from == from; });
  g_held.push_back(std::move(e));
}

bool FromHost(uint32_t from) {
  ::online::game::members::Member m;
  ::online::game::members::Refresh();   // (a guest thread; the host may have changed)
  return ::online::game::members::ByVaddr(from, &m) && m.host;
}

uint8_t OwnMember(PPCContext ctx, uint8_t* base) {   // (a copy: the caller's registers stay)
  sub_82441B00(ctx, base);
  return static_cast<uint8_t>(ctx.r3.u32);
}

bool SurvivalMode(uint8_t* base) { return L32(base, kGameData + kModeAt) == kModeSurvival; }

// What a script asked for: once the round plays, on the PC that decides.
void TakeScript(PPCContext& ctx, uint8_t* base) {
  const uint32_t manager = L32(base, kManagerPtr);
  const uint32_t flags = manager ? L32(base, manager + kManagerFlags) : 0;
  const bool over = !manager || L32(base, manager + kManagerResult) || (flags & kOver);
  if (!over && !(flags & kRunning)) return;   // (the stage's intro: later)
  Asked ask;
  {
    std::lock_guard lock(g_mu);
    ask = std::exchange(g_script, {});
  }
  PPCContext c = ctx;
  if (!ask.open || over || Requested() || !SurvivalMode(base)) return;
  if (!MayQuit(c, base)) return Log("the script's end of the round dropped: this PC is not the host any more");
  std::string text = ask.has_points ? "the script's points" : "the players' scores";
  for (const Points& p : ask.points) text += std::format(", player {}: {}", p.member, p.points);
  Log("the level's script ends the round by " + text);
  SetPoints(std::move(ask.points), OwnMember(ctx, base));
  Request(true);
  g_report = true;
}

void TakeEnds(PPCContext& ctx, uint8_t* base) {
  std::vector<End> held;
  {
    std::lock_guard lock(g_mu);
    held.swap(g_held);
  }
  for (const End& e : held) {
    const uint32_t here = StageRun(base);
    PPCContext c = ctx;   // (MayQuit's calls: the stage task's own registers stay as they are)
    const bool we = MayQuit(c, base);
    switch (Judge(e.run, here, !we && e.run == here && FromHost(e.from), we)) {
      case Take::kApply:
        Log(std::format("the host ended the stage (seed {:08X})", e.run));
        g_applied = true;
        g_waited = 0;
        g_report = true;
        SetPoints(e.points, OwnMember(ctx, base));
        Request(false);
        break;
      case Take::kOtherRun:
        Log(std::format("END of another stage run dropped (seed {:08X}, here {:08X})", e.run, here));
        break;
      case Take::kNotFromHost: Log(std::format("END from {:08X}, not the host: dropped", e.from)); break;
      case Take::kWeDecide: Log(std::format("END from {:08X} dropped: this PC is the host", e.from)); break;
    }
  }
}

void ClearStage() {
  Reset();
  g_applied = false;
  g_waited = 0;
  g_report = false;
  std::lock_guard lock(g_mu);
  g_script = {};
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  NewRound();
  ClearStage();   // (held ENDs stay: a guest still loading may have this stage's already; another run's are dropped)
  return bus::Result::kContinue;
}

bus::Result OnStageLeave(bus::HookCall&, void*) {
  ClearStage();
  std::lock_guard lock(g_mu);
  g_held.clear();
  return bus::Result::kContinue;
}

bus::Result OnStageUpdate(bus::HookCall& call, void*) {
  uint8_t* base = Base();
  const uint32_t task = call.reg(0).u32;
  if (!base || !task) return bus::Result::kContinue;
  if (const uint32_t m = g_report ? L32(base, kManagerPtr) : 0)
    if (const int32_t result = static_cast<int32_t>(L32(base, m + kManagerResult))) {
      g_report = false;
      Log(std::format("the stage's result on this PC is {}", result));
    }
  const uint32_t block = L32(base, task + kTaskBlockAt);
  // (from state 11 on: message 7 may have moved the task to 12 before the END is read, and this PC's manager still runs)
  const uint32_t state = block ? L32(base, block + kBlockState) : 0;
  if (state < kStatePlaying) return bus::Result::kContinue;
  bool any = false, script = false;
  {
    std::lock_guard lock(g_mu);
    any = !g_held.empty();
    script = g_script.open && state == kStatePlaying;
  }
  if (any || script)
    if (PPCContext* ctx = rex::ppc::GetBoundThread().ctx) {
      if (any) TakeEnds(*ctx, base);
      if (script) TakeScript(*ctx, base);
    }
  if (!g_applied || state != kStatePlaying || L8(base, block + kBlockDone)) return bus::Result::kContinue;
  const uint32_t manager = L32(base, kManagerPtr);
  const uint32_t own = manager ? L32(base, manager + kManagerResult) : 0;
  if (manager && !own && ++g_waited < kTaskWait) return bus::Result::kContinue;
  // (what message 7's handler 8247D3A0 writes; TaskResult: in Survival each PC has its own)
  const bool survival = L32(base, kGameData + kModeAt) == kModeSurvival;
  S32(base, block + kBlockResult, static_cast<uint32_t>(TaskResult(survival, static_cast<int32_t>(own))));
  S8(base, block + kBlockDone, 1);
  return bus::Result::kContinue;
}

}  // namespace

bool MayQuit(PPCContext& ctx, uint8_t* base) {
  if (L8(base, kGameData + kNoSessionAt)) return true;
  sub_82441B00(ctx, base);
  if (!(ctx.r3.u32 & 0xFF)) return false;
  sub_82441F48(ctx, base);
  return (ctx.r3.u32 & 0xFF) != 0;
}

bool Quit(PPCContext& ctx, uint8_t* base) {
  const uint32_t manager = L32(base, kManagerPtr);
  if (!manager || L32(base, manager + kManagerResult)) return false;
  const uint32_t flags = L32(base, manager + kManagerFlags);
  if (!(flags & kRunning) || (flags & kOver)) return false;
  if (!MayQuit(ctx, base)) return false;
  Request(true);
  g_report = true;
  return true;
}

const char* WhyText(Why w) {
  switch (w) {
    case Why::kOk: return "ok";
    case Why::kNoStage: return "not in a stage";
    case Why::kNotSurvival: return "not a Survival round";
    case Why::kNotHost: return "online: only the host does this";
    case Why::kOver: return "the round is ending already";
    case Why::kNoPlayer: return "none of these players is in the round (a key is a player's p.index)";
  }
  return "?";
}

Why EndSurvival(bool has_points, PointList points) {
  const ::hod::spawn::Facts f = ::hod::spawn::GetFacts();
  uint8_t* base = Base();
  if (!f.in_stage || !base) return Why::kNoStage;
  if (!SurvivalMode(base)) return Why::kNotSurvival;
  if (f.online && !f.host) return Why::kNotHost;
  if (has_points && points.empty()) points = Nobody(base);
  else if (has_points && !AnyMember(base, points)) return Why::kNoPlayer;
  const uint32_t manager = L32(base, kManagerPtr);
  std::lock_guard lock(g_mu);
  if (g_script.open || Requested() || (manager && L32(base, manager + kManagerResult))) return Why::kOver;
  g_script = {true, has_points, std::move(points)};
  return Why::kOk;
}

void Arm(bool title_update) {
  static std::once_flag once;
  if (!title_update) return;   // (the hooks and the addresses are title update 2's)
  std::call_once(once, [] {
    bus::Owner* owner = bus::RegisterOwner("quitstage");
    // (order 20: after the net frame's (0) and the desync check's (10) stage update)
    bus::Subscribe(HookId::StageEnter, owner, 20, &OnStageEnter);
    bus::Subscribe(HookId::StageLeave, owner, 20, &OnStageLeave);
    bus::Subscribe(HookId::StageUpdate, owner, 20, &OnStageUpdate);
    SetFailHook(&OnFail);
    ::online::side::SetKindHandler(kSideKind, &OnEnd);   // (kept by side's Disable: once per process)
  });
}

}  // namespace hod::quitstage
