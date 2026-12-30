// OpenHoD online: a cleared chapter leads the whole room into another, on the game's preparation pages (chain.h, chain_game.h).
//
// - The results page (hod/play/play_game.cpp) hands the host's choice over as it leaves for page 12: Begin.
// - The host's page 12 (sub_824077B8) and a guest's page 13 (sub_82405AD0) are wrapped: before the page's own update, one step. What a step does
//   is what the page's own rows do, by the same calls; Start is the page's own branch (hod/nextchapter/startpress.h).
#include "chain_game.h"

#include <atomic>
#include <chrono>
#include <mutex>
#include <string>
#include <utility>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>

#include "../../hod/bus.h"
#include "../../hod/chars/current.h"
#include "../../hod/ids/ids_game.h"
#include "../../hod/ids/registry.h"
#include "../../hod/levelrules/lr_mem.h"
#include "../../hod/nextchapter/nextchapter.h"
#include "../../hod/nextchapter/startpress.h"
#include "../../hod/play/play_game.h"
#include "../../hod/texts.h"
#include "../mesh/clean.h"
#include "chain.h"
#include "chsync_game.h"
#include "game.h"
#include "harmonyrecomp_funcs.h"
#include "members.h"
#include "side.h"
#include "vnet.h"

REX_EXTERN(openhod_port_sub_824077B8);
REX_EXTERN(__imp__sub_82405AD0);

namespace online::game::chain {
namespace {

using ::hod::levelrules::mem::L32;
using ::hod::levelrules::mem::L8;
using ::hod::levelrules::mem::Ptr;
using ::hod::levelrules::mem::S32;
using ::hod::levelrules::mem::S8;
using rex::ppc::HostToGuestCall;

constexpr uint32_t kGs = 0x82933588, kGsLobby = 19228, kGsStagePos = 4035, kGsHard = 4036, kGsChapter = 18196;
// The lobby: the room's stage list position, Hard; the picker's difficulty (1 Normal, 2 Hard) and chapter number (824073A0)
constexpr uint32_t kLobbyPos = 200, kLobbyHard = 208, kLobbyPick = 2353, kLobbyChapter = 2356;
constexpr uint32_t kGsPort = 4, kButtonBack = 14;   // (sub_82445228: 13 A, 14 B, the port)
constexpr uint32_t kSlotBook = 0x8291D954, kBookPhase = 916, kBookOpen = 5, kPageLeaving = 153;
constexpr uint32_t kSession = 0x829034E0 + 32;   // *: the game's session object
constexpr uint32_t kVtAllReady = 80, kVtState = 104, kStateLobby = 3;

struct State {
  std::atomic<bool> armed{false};
  std::atomic<bool (*)()> admitting{nullptr};
  std::atomic<void (*)(const std::string&)> screen{nullptr};
  ::hod::bus::Owner* owner = nullptr;
  std::mutex mu;             // around `guest` and its two (the pump's messages)
  Guest guest;
  uint32_t guest_room = 0, guest_of = 0;
  // The game's thread only
  Host host;
  uint32_t host_room = 0;
  ::hod::ids::Uuid chapter{};
  uint32_t number = 0;
  bool hard = false;
};
State& S() {
  static State* s = new State();   // never destroyed: the pump may still call in at exit
  return *s;
}

uint64_t NowMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                   std::chrono::steady_clock::now().time_since_epoch()).count());
}

void Tell(const Msg& m) {
  const std::vector<uint8_t> wire = Encode(m);
  for (const members::Member& p : members::All())
    if (!p.local && p.vaddr) side::SendKind(kKind, p.vaddr, wire.data(), wire.size(), side::Lane::kReliable);
}

void Notice(const std::string& text) {
  vnet::PostNotice(text);
  if (void (*fn)(const std::string&) = S().screen.load()) fn(text);
}
void Lacks(const std::string& who) { Notice(::hod::texts::Say(::hod::texts::Msg::kNextChapterPlayerLacks, {who})); }

// obj's virtual function, called with it alone
uint32_t Ask(uint8_t* base, uint32_t obj, uint32_t slot) {
  const uint32_t vt = Ptr(obj) ? L32(base, obj) : 0;
  auto* runtime = REX_RUNTIME();
  if (!runtime || !Ptr(vt)) return 0;
  const auto fn = runtime->FindFunction(L32(base, vt + slot));
  return fn && *fn ? HostToGuestCall<uint32_t>(*fn, obj) : 0;
}

// The results are over and this PC is the room's host: the whole room goes on, or nobody
void Begin(const ::hod::ids::Uuid& next, uint8_t* base) {
  State& s = S();
  if (!s.armed.load() || !vnet::InSession()) return;
  uint32_t number = 0;
  if (!::hod::ids::IndexOf(::hod::ids::Kind::Chapter, next, &number) ||
      int32_t(HostToGuestCall<uint32_t>(&sub_825926B0, number)) < 0) {
    Notice(::hod::texts::Say(::hod::texts::Msg::kNextChapterMissing));
    ONLINE_LOG("next chapter: {} isn't installed here", ::hod::ids::Format(next));
    return;
  }
  members::Refresh();
  for (const members::Member& p : members::All()) {
    if (p.local) continue;
    const chsync::PeerChapter has = p.vaddr ? chsync::PeerHas(p.vaddr, next) : chsync::PeerChapter::kNoTable;
    uint16_t version = 0;
    const bool knows = p.vaddr && side::CapabilityOf(p.vaddr, kCapability, &version) && version == kVersion;
    if (knows && has == chsync::PeerChapter::kMapped) continue;
    std::string who = "?";
    for (const mesh::Member& m : vnet::Members())
      if (p.vaddr && m.vaddr == p.vaddr && !m.name.empty()) who = m.name;
    ONLINE_LOG("next chapter: {} can't go on to {} (its table: {}, its build: {}): the room stays", who, ::hod::ids::Format(next), int(has), knows);
    Tell({What::kLacks, next, who});
    return Lacks(who);
  }
  s.chapter = next, s.number = number, s.hard = L8(base, kGs + kGsHard) != 0;
  s.host_room = members::Rooms();
  s.host.Begin(NowMs());
  Tell({What::kGo, next, {}});
  ONLINE_LOG("next chapter: the room goes on to chapter {} ({})", number, ::hod::ids::Format(next));
}

void OnMessage(uint32_t from, const uint8_t* data, size_t size) {   // (the pump thread)
  Msg m;
  members::Member host;
  if (!Decode(data, size, &m) || !members::Host(&host) || host.local || host.vaddr != from) return;
  State& s = S();
  if (m.what == What::kLacks) Lacks(mesh::CleanName(m.who));
  std::lock_guard lock(s.mu);
  if (m.what == What::kGo) s.guest.Begin(NowMs()), s.guest_room = members::Rooms(), s.guest_of = from;
  else s.guest.End();
}

::hod::bus::Result OnStageEnter(::hod::bus::HookCall&, void*) {   // (a stage starts, by the chain or not: it is over)
  State& s = S();
  s.host.End();
  std::lock_guard lock(s.mu);
  s.guest.End();
  return ::hod::bus::Result::kContinue;
}

// The page is open and at rest: `page` its book page
bool AtRest(uint8_t* base, uint32_t page) {
  const uint32_t holder = L32(base, kSlotBook), book = Ptr(holder) ? L32(base, holder) : 0;
  return Ptr(book) && L8(base, book + kBookPhase) == kBookOpen && Ptr(page) && L8(base, page + kPageLeaving) == 0;
}

View Look(uint8_t* base, uint32_t data) {
  View v;
  v.now = NowMs();
  v.page = data;
  v.lobby = Ask(base, L32(base, kSession), kVtState) == kStateLobby;
  return v;
}

// The page's data (r3): +100 the column (0: the first), +110 closing, +113 Ready, +114 it leaves the room, +132 its page
void HostStep(uint8_t* base, uint32_t data) {
  State& s = S();
  if (!s.host.On()) return;
  if (members::Rooms() != s.host_room) return s.host.End();
  const uint32_t lobby = L32(base, kGs + kGsLobby);
  const uint32_t pos = HostToGuestCall<uint32_t>(&sub_825926B0, s.number);
  if (!Ptr(lobby) || int32_t(pos) < 0) return s.host.End();
  View v = Look(base, data);
  v.idle = AtRest(base, L32(base, data + 132)) && !L32(base, data + 100) && !L8(base, data + 110) && !L8(base, data + 114);
  v.ready = L8(base, data + 113) != 0;
  members::Member self;
  v.host = members::Local(&self) && self.host;
  v.chosen = L32(base, lobby + kLobbyPos) == pos && ::hod::chars::GetWideByte(base, kGs + kGsStagePos) == pos &&
             (L8(base, lobby + kLobbyHard) != 0) == s.hard;
  v.all_ready = v.ready && Ask(base, L32(base, kSession), kVtAllReady) != 0;
  if (bool (*fn)() = s.admitting.load()) v.admitting = fn();
  switch (s.host.Step(v, ::hod::nextchapter::kRules.online_by_itself)) {
    case Do::kChoose: {   // (as the page's set-up does it, sub_824073A0: the pick, the room's state to all, the page's texts)
      using ::hod::chars::Narrow;
      S8(base, lobby + kLobbyPick, s.hard ? 2 : 1);
      ::hod::chars::PutWideByte(base, lobby + kLobbyChapter, s.number, Narrow::kChapter);
      S32(base, lobby + kLobbyPos, pos);
      S8(base, lobby + kLobbyHard, s.hard);
      ::hod::chars::PutWideByte(base, kGs + kGsStagePos, pos, Narrow::kStage);
      ::hod::chars::PutWideByte(base, kGs + kGsChapter, s.number, Narrow::kChapter);
      S8(base, kGs + kGsHard, s.hard);
      HostToGuestCall<void>(&sub_8247D6C8, 1u, uint32_t(-1));
      HostToGuestCall<void>(&sub_82408DC0, data, pos);
      break;
    }
    case Do::kReady:
      HostToGuestCall<void>(&sub_82441ED0, 1u);
      HostToGuestCall<void>(&sub_82408F58, data, 1u);
      break;
    case Do::kStart:
      ::hod::nextchapter::g_start = true;
      break;
    case Do::kDrop:
      Tell({What::kOff, {}, {}});
      ONLINE_LOG("next chapter: the room doesn't go on by itself any more");
      break;
    default: break;
  }
}

// The guest's page: +100, +106 closing, +109 Ready, +110 it leaves the room, +124 its page
void GuestStep(uint8_t* base, uint32_t data) {
  State& s = S();
  Do what;
  {
    std::lock_guard lock(s.mu);
    if (!s.guest.On()) return;
    if (members::Rooms() != s.guest_room) return s.guest.End();
  }
  View v = Look(base, data);   // (guest calls: not under the lock)
  v.idle = AtRest(base, L32(base, data + 124)) && !L32(base, data + 100) && !L8(base, data + 106) && !L8(base, data + 110);
  v.ready = L8(base, data + 109) != 0;
  v.back = v.ready && (HostToGuestCall<uint32_t>(&sub_82445228, kButtonBack, L32(base, kGs + kGsPort)) & 0xFF) != 0;
  {
    std::lock_guard lock(s.mu);
    what = s.guest.Step(v);
  }
  if (what == Do::kAgain) HostToGuestCall<void>(&sub_82441ED0, 0u);
  if (what == Do::kAgain || what == Do::kReady) HostToGuestCall<void>(&sub_82441ED0, 1u);
  if (what == Do::kReady) HostToGuestCall<void>(&sub_82406E28, data, 1u);
}

}  // namespace

void SetAdmitting(bool (*fn)()) { S().admitting.store(fn); }
void SetScreen(void (*fn)(const std::string&)) { S().screen.store(fn); }

void Arm(bool title_update) {
  if (!title_update || S().armed.load()) return;
  if (!S().owner) S().owner = ::hod::bus::RegisterOwner("online next chapter");
  if (!::hod::bus::Subscribe(::hod::HookId::StageEnter, S().owner, 0, &OnStageEnter)) {
    ::hod::bus::Unsubscribe(S().owner);
    REXLOG_WARN("[online] next chapter: the stage hook could not be subscribed: no chapter leads into another online");
    return;
  }
  side::SetKindHandler(kKind, &OnMessage);
  ::hod::play::SetNextChapterOnline(&Begin);
  S().armed.store(true);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  ::hod::play::SetNextChapterOnline(nullptr);
  side::SetKindHandler(kKind, nullptr);
  ::hod::bus::Unsubscribe(S().owner);
  S().host.End();
  std::lock_guard lock(S().mu);
  S().guest.End();
}

}  // namespace online::game::chain

REX_HOOK_RAW(sub_824077B8) {
  if (online::game::chain::S().armed.load(std::memory_order_relaxed)) online::game::chain::HostStep(base, ctx.r3.u32);
  openhod_port_sub_824077B8(ctx, base);
  hod::nextchapter::g_start = false;
}

REX_HOOK_RAW(sub_82405AD0) {
  if (online::game::chain::S().armed.load(std::memory_order_relaxed)) online::game::chain::GuestStep(base, ctx.r3.u32);
  __imp__sub_82405AD0(ctx, base);
}
