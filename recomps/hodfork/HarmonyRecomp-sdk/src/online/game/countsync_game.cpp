// OpenHoD online: one enemy count for every PC of a mod chapter's stage, on the game (countsync_game.h).
//
// Two of the game's functions are wrapped, both asked every frame on the game's thread:
// - sub_825935E8 (its one caller: the stage manager's state 1), "are the stage's files loaded?". Its yes becomes a no until
//   the number is settled; nothing of the stage's enemies is made before that yes. Asked again after it, it says yes again.
// - sub_8247BE48 (its one caller: the stage loader's state 6), "has every player said that its stage is ready?" on the
//   host; a guest says so and waits for the host's message. The host's answer has no time limit of its own.
//
// Lock order: the mesh's pump calls OnMessage with its pump lock held, and LeaveOnlineGame takes that lock. So S().mu is
// never held while anything is sent, told or left, and OnMessage never leaves.
#include "countsync_game.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <mutex>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../../hod/bus.h"
#include "../../hod/inputs.h"
#include "../../hod/levelrules/admit.h"
#include "../../hod/levelrules/levelrules.h"
#include "../../hod/levelrules/needed.h"
#include "../../hod/ports/port_common.h"
#include "../../hod/texts.h"
#include "chsync_game.h"
#include "seedwait_game.h"
#include "countsync.h"
#include "desync.h"
#include "game.h"
#include "xnet.h"
#include "harmonyrecomp_funcs.h"
#include "members.h"
#include "side.h"
#include "vnet.h"

namespace online::game::countsync {
namespace {

using ::hod::port::L32;
using ::hod::port::L8;

constexpr uint32_t kGsLocal = 0x82933588 + 4038;                // u8: a single-player game (sub_82223E18)
constexpr uint32_t kEnemyMgr = 0x8291D8F4, kNextNetId = 648;
// The loader's player list (sub_8247BE48): a vector of pointers; each has its member's id, "left the game", "is ready"
constexpr uint32_t kPlayersBegin = 48, kPlayersEnd = 52, kPlayerId = 4, kPlayerLeft = 16, kPlayerReady = 17;
// The stage manager's files (sub_825935E8): how many are still to come, and a bit for each that is there
constexpr uint32_t kFilesLeft = 48, kFilesHere = 72;
constexpr uint64_t kLookEvery = 250;                            // ms between two reads of the game's member list

struct State {
  std::mutex mu;  // around sync
  Sync sync;
  std::atomic<bool> armed{false};
  std::atomic<bool> told_gone{false};  // a GONE came since the last stage's end
  std::atomic<bool> left_out{false};   // the host's go came while this PC still loads: as a GONE (it may be on its way)
  ::hod::bus::Owner* owner = nullptr;
  // The game's thread only
  View view;
  uint64_t looked_at = 0;
  uint32_t seed = 0;
  bool running = false, have_own = false, settled = false, leaving = false, stalled = false;
  bool seen_game = false;  // the game's member list was not empty once in this stage
  uint64_t began = 0;
  uint64_t plays_since = 0;   // HOD_TEST_ENEMY_SHORT
  bool test_short = false;
  Stage own;
};
State& S() {
  static State* s = new State();   // never destroyed: the pump may still call in at exit
  return *s;
}

uint64_t NowMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                   std::chrono::steady_clock::now().time_since_epoch()).count());
}

// For the kits (ParseTest), off without them: HOD_TEST_ENEMY_COUNT=<who>=<entries|mute>: that PC offers at most so many entries, or
// says nothing at all. HOD_TEST_ENEMY_SHORT=<who>=<seconds>: so long into play an enemy finds no memory on that PC, as OnShort.
const TestRule& TestSetting() {
  static const TestRule t = ParseTest(::hod::ProcessEnv("HOD_TEST_ENEMY_COUNT"), ::hod::ProcessEnv("HOD_INSTANCE"));
  return t;
}
const TestRule& TestShort() {
  static const TestRule t = [] {
    TestRule r = ParseTest(::hod::ProcessEnv("HOD_TEST_ENEMY_SHORT"), ::hod::ProcessEnv("HOD_INSTANCE"));
    r.on = r.on && !r.mute;
    return r;
  }();
  return t;
}
bool Testing() { return TestSetting().on && TestSetting().host == S().view.host; }   // (the game's thread)

void Send(const std::vector<Out>& out) {
  for (const Out& o : out) {
    const std::vector<uint8_t> wire = Encode(o.msg);
    side::SendKind(kKind, o.to, wire.data(), wire.size(), side::Lane::kReliable);
  }
}

void OnMessage(uint32_t from, const uint8_t* data, size_t size) {   // (the pump thread)
  Msg m;
  if (!Decode(data, size, &m)) {
    static std::atomic<int> logged{0};
    if (logged.fetch_add(1) < 20) ONLINE_LOG("enemies: a malformed message from {:08X} ({} bytes): dropped", from, size);
    return;
  }
  Out back;
  bool answer;
  {
    std::lock_guard lock(S().mu);
    answer = S().sync.Take(from, m, NowMs(), &back);
  }
  if (m.what == What::kGone) S().told_gone.store(true);
  if (answer) Send({back});
}

// The session as it is now; the game's member list is read again every kLookEvery
const View& Look(uint64_t now, bool fresh) {
  State& s = S();
  if (!fresh && now - s.looked_at < kLookEvery) return s.view;
  s.looked_at = now;
  View v;
  v.known = members::Refresh();
  const std::vector<members::Member> game = members::All();
  s.seen_game = s.seen_game || !game.empty();
  v.in_session = vnet::InSession() && (!game.empty() || !s.seen_game);   // (emptied: the game has no session any more)
  const std::vector<mesh::Member> mesh = vnet::Members();
  for (const members::Member& m : game) {
    if (m.host && m.local) v.host = true;
    if (m.host && !m.local) v.host_addr = m.vaddr;
    if (m.local || !m.vaddr) continue;
    if (std::any_of(mesh.begin(), mesh.end(), [&](const mesh::Member& o) { return o.online && o.vaddr == m.vaddr; }))
      v.others.push_back(m.vaddr);
  }
  return s.view = std::move(v);
}

hod::texts::Line Text(Why w) {
  using hod::texts::Msg;
  Msg m = Msg::kStageNotOnline;
  switch (w) {
    case Why::kTooSmall: m = Msg::kNoMemory; break;
    case Why::kDiffers: m = Msg::kChapterNotSame; break;
    case Why::kHostLeft: m = Msg::kHostLeftLoading; break;
    case Why::kGone: m = Msg::kTooSlow; break;
    case Why::kStalled: m = Msg::kLoadStopped; break;
    case Why::kNoAnswer: m = Msg::kHostSilent; break;
    default: break;
  }
  return hod::texts::Both([&](int lang) {
    std::string s = hod::texts::In(lang, m) + " " + hod::texts::In(lang, Msg::kYouLeftRoom);
    if (w == Why::kStalled) s += " " + hod::texts::In(lang, Msg::kStartAgain);
    return s;
  });
}

// `at_once`: before the players are made (seedwait::LeaveRoom). `stalled`: this PC's files stopped coming; that can come after
// another reason, and is told then too.
void LeaveGame(const hod::texts::Line& line, bool at_once = false, bool stalled = false) {   // (the game's thread, S().mu not held)
  State& s = S();
  if (s.leaving && (!stalled || s.stalled)) return;
  s.leaving = true, s.stalled = stalled;
  REXLOG_WARN("[online] enemies: {}", line.log);
  vnet::PostNotice(line.text);
  if (!seedwait::LeaveRoom(at_once)) LeaveOnlineGame(line.log, line.text);   // (the stage and the room: the group's link stays)
}

void OnShort() {   // (admit::SetShort: an enemy the number allows found no memory here)
  if (vnet::InSession() && !Look(NowMs(), true).others.empty())   // (alone, fewer enemies trouble nobody)
    LeaveGame(hod::texts::Both([](int lang) {
      return hod::texts::In(lang, hod::texts::Msg::kOutOfMemory) + " " + hod::texts::In(lang, hod::texts::Msg::kYouLeftRoom);
    }));
}

// The stage may go on (its files are there and the number is settled). `stage`: the stage object.
bool Gate(PPCContext& ctx, uint8_t* base, uint32_t stage, bool loaded) {
  State& s = S();
  const uint64_t now = NowMs();
  const uint32_t seed = desync::StageSeed();
  if (!s.running || seed != s.seed) {
    if (s.running) s.leaving = s.stalled = false;   // (else cleared at the last stage's end: this PC may have left already)
    s.running = true, s.seed = seed, s.began = now;
    s.have_own = s.settled = s.seen_game = false;
    ONLINE_LOG("enemies: the stage {:08X} loads", seed);
    Look(now, true);
  }
  if (s.settled) return loaded;
  if (loaded && !s.have_own) {
    s.have_own = true;
    ctx.r3.u64 = stage;
    const ::hod::needed::Need need = ::hod::levelrules::StageNeed(ctx, base);
    ::hod::needed::Done();   // (counted again when the enemies are made)
    const uint32_t mgr = L32(base, kEnemyMgr);
    s.own = {::hod::admit::Offer(ctx, base, mgr ? L32(base, mgr + kNextNetId) : 0), need.objects + need.later, need.digest};
    if (Testing() && !TestSetting().mute) s.own.count = std::min(s.own.count, TestSetting().number);
    ONLINE_LOG("enemies: this PC can hold {}; the stage needs {} at least (its enemies: {:08X})", s.own.count, s.own.floor,
               s.own.digest);
  }
  const View& v = Look(now, false);
  std::vector<Out> out;
  Result r;
  {
    std::lock_guard lock(s.mu);
    const uint64_t files = uint64_t{L32(base, stage + kFilesHere)} << 32 | L32(base, stage + kFilesLeft);
    r = s.sync.Step(seed, v, s.have_own ? &s.own : nullptr, files, now, &out);
  }
  if (!s.leaving && (!Testing() || !TestSetting().mute)) Send(out);   // (left: the room isn't told any more)
  if (r.verdict == Verdict::kWait && s.left_out.load()) r = {Verdict::kLeave, Why::kGone, s.own.count};
  if (r.verdict == Verdict::kWait) return false;
  if (r.verdict == Verdict::kLeave) {
    LeaveGame(Text(r.why), r.why == Why::kStalled || s.left_out.load(), r.why == Why::kStalled);
    if (!s.have_own) return false;   // (its files never came: the stage itself can't go on, the others can)
  }
  s.settled = true;
  ::hod::admit::SetListMax(r.count);
  ONLINE_LOG("enemies: {} at most in this stage ({}; {} ms after the stage began)", r.count,
             r.why == Why::kAgreed ? "the lowest of all PCs" : "this PC's own number", now - s.began);
  return loaded;
}

// The loader's wait for the players' word. The host's: those out of time count as left, as the game marks one that left.
void Ready(uint8_t* base, uint32_t loader) {
  State& s = S();
  if (!s.settled || s.leaving) return;
  const uint64_t now = NowMs();
  const View& v = Look(now, false);
  std::vector<std::pair<uint32_t, uint32_t>> waits;   // address, its entry
  std::vector<uint32_t> not_ready;
  const uint32_t from = L32(base, loader + kPlayersBegin), to = L32(base, loader + kPlayersEnd);
  for (uint32_t at = from; v.host && at != to; at += 4) {
    const uint32_t player = L32(base, at);
    const uint8_t id = L8(base, player + kPlayerId);
    if (L8(base, player + kPlayerLeft) || L8(base, player + kPlayerReady)) continue;
    members::Member m, self;
    if (members::Local(&self) && self.id == id) continue;
    // (one without a mesh address can't be told, and is out all the same: no address is that high)
    const uint32_t addr = members::ById(id, &m) && m.vaddr ? m.vaddr : 0xFFFFFF00u | id;
    waits.emplace_back(addr, player), not_ready.push_back(addr);
  }
  std::vector<Out> out;
  Why leave = Why::kNone;
  std::vector<uint32_t> gone;
  {
    std::lock_guard lock(s.mu);
    gone = s.sync.Ready(v, not_ready, now, &out, &leave);
  }
  Send(out);
  for (const auto& [addr, player] : waits) {
    if (std::find(gone.begin(), gone.end(), addr) == gone.end()) continue;
    ::hod::port::S8(base, player + kPlayerLeft, 1);
    REXLOG_WARN("[online] enemies: the player with member id {} never said its stage is ready: the stage starts without it",
                L8(base, player + kPlayerId));
  }
  if (leave != Why::kNone) LeaveGame(Text(leave));
}

bool GoneGate(const ::hod::bus::HookCall&, void*) {
  return S().told_gone.load(std::memory_order_relaxed) || S().left_out.load(std::memory_order_relaxed) || TestShort().on;
}

// (the game's thread, after each frame, only once a GONE came: before the number is settled Step sees it)
::hod::bus::Result OnFrameEnd(::hod::bus::HookCall&, void*) {
  State& s = S();
  if (s.leaving) return ::hod::bus::Result::kContinue;
  // The others started without this PC. Before its files are asked for (state 2), or in a stage that isn't a mod chapter, Gate
  // doesn't see to it.
  if (s.left_out.load()) {
    LeaveGame(Text(Why::kGone), seedwait::LoaderState() <= 3);
    return ::hod::bus::Result::kContinue;
  }
  if (!s.running || !s.settled || !::hod::admit::Online()) return ::hod::bus::Result::kContinue;
  if (TestShort().on && seedwait::LoaderState() == 11) {
    const uint64_t now = NowMs();
    if (!s.plays_since) s.plays_since = now;
    if (now - s.plays_since >= uint64_t{TestShort().number} * 1000 && Look(now, false).host == TestShort().host && !s.test_short) {
      s.test_short = true;
      REXLOG_WARN("[online] enemies: out of memory on this PC (HOD_TEST_ENEMY_SHORT)");
      OnShort();
      return ::hod::bus::Result::kContinue;
    }
  }
  bool gone;
  {
    std::lock_guard lock(s.mu);
    gone = s.sync.ToldGone();
  }
  if (gone) LeaveGame(Text(Why::kGone));
  return ::hod::bus::Result::kContinue;
}

::hod::bus::Result OnStageLeave(::hod::bus::HookCall&, void*) {
  S().running = S().leaving = S().stalled = false;
  S().plays_since = 0, S().test_short = false;
  S().told_gone.store(false);
  S().left_out.store(false);
  std::lock_guard lock(S().mu);
  S().sync.StageOver();
  return ::hod::bus::Result::kContinue;
}

}  // namespace

bool InNetGame() {
  const uint8_t* local = G<uint8_t>(kGsLocal);
  return Enabled() && local && *local == 0;
}

void Arm(bool title_update) {
  if (!title_update || S().armed.load()) return;
  using ::hod::HookId;
  if (!S().owner) S().owner = ::hod::bus::RegisterOwner("online enemy count");
  if (!::hod::bus::Subscribe(HookId::ApiFrameEnd, S().owner, 0, &OnFrameEnd, nullptr, &GoneGate) ||
      !::hod::bus::Subscribe(HookId::StageLeave, S().owner, 0, &OnStageLeave)) {
    ::hod::bus::Unsubscribe(S().owner);
    REXLOG_WARN("[online] enemies: the frame or stage hook could not be subscribed: a custom chapter keeps {} online",
                ::hod::admit::kListUnagreed);
    return;
  }
  ::hod::admit::SetShort(&OnShort);
  side::SetKindHandler(kKind, &OnMessage);
  S().armed.store(true);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  side::SetKindHandler(kKind, nullptr);
  ::hod::bus::Unsubscribe(S().owner);
  ::hod::admit::SetShort(nullptr);
  S().told_gone.store(false);
  S().left_out.store(false);
  std::lock_guard lock(S().mu);
  S().sync.Clear();
}

void NewLaunch() {
  S().running = S().leaving = S().stalled = false;
  S().told_gone.store(false);
  S().left_out.store(false);
  std::lock_guard lock(S().mu);
  S().sync.Clear();
}

bool Armed() { return S().armed.load(std::memory_order_relaxed); }
bool OnDispatch(uint8_t sender, uint32_t type) {
  if (!Armed() || !InNetGame() || !seedwait::LeftOut(sender, type)) return false;   // (admit::Online() is not known in state 2)
  if (!S().left_out.exchange(true))
    REXLOG_WARN("[online] enemies: the host started without this PC, which still loads: its go is not used");
  return true;
}
bool StageMayGoOn(PPCContext& ctx, uint8_t* base, uint32_t stage, bool loaded) { return Gate(ctx, base, stage, loaded); }
void PlayersReady(uint8_t* base, uint32_t loader) { Ready(base, loader); }

}  // namespace online::game::countsync

namespace cs = ::online::game::countsync;

REX_EXTERN(__imp__sub_825935E8);
REX_HOOK_RAW(sub_825935E8) {
  const uint32_t stage = ctx.r3.u32;
  __imp__sub_825935E8(ctx, base);
  if (!cs::Armed() || !::hod::admit::Online()) return;
  const bool loaded = (ctx.r3.u32 & 0xFF) != 0;
  const PPCContext keep = ctx;
  const bool on = cs::StageMayGoOn(ctx, base, stage, loaded);
  ctx = keep;
  if (loaded && !on) ctx.r3.u64 = 0;
}

REX_EXTERN(__imp__sub_8247BE48);
REX_HOOK_RAW(sub_8247BE48) {
  const uint32_t loader = ctx.r3.u32;
  __imp__sub_8247BE48(ctx, base);
  if (!cs::Armed() || !::hod::admit::Online() || (ctx.r3.u32 & 0xFF) != 0) return;
  const PPCContext keep = ctx;
  cs::PlayersReady(base, loader);
  ctx = keep;
}
