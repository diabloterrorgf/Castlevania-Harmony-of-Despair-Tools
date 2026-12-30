// OpenHoD online: the colors of custom palettes, the game side (palsync_game.h; palsync.h for the rules).
//
// - Ours: hod/chars/looks_net.h calls Stating each time this PC states its own look (type 5 sub-ops 0/1/4 going out), and the
//   picker's WornSender when an edit or a deletion changed what is worn: the worn palette's colors go to every member
//   that hasn't got them, ahead of the member record (on another lane: the order isn't given, either one may come first).
// - Theirs: kind 11 on the pump thread, stored in the palette set (palette_game.h), published as run-time looks; cards and
//   pickers show them at their next draw. A player whose colors come while the stage runs gets them there
//   (hod/ports/palette_late_game.h).
// - The roster: a new member, or one whose game started anew, gets ours; one gone offline is forgotten with its colors.

#include "palsync_game.h"

#include <atomic>
#include <chrono>
#include <map>
#include <mutex>
#include <optional>

#include <rex/logging/log_category.h>

#include "../../hod/bus.h"
#include "../../hod/chars/looks.h"
#include "../../hod/chars/looks_net.h"
#include "../../hod/chars/palette_game.h"
#include "../../hod/ports/looks_picker_game.h"
#include "game.h"
#include "palsync.h"
#include "side.h"
#include "vnet.h"
#include "xnet.h"

namespace online::game::palsync {
namespace {

namespace pal = hod::chars::palette;
namespace lk = hod::chars::looks;

constexpr int kRosterSlot = 11;  // vnet roster hook slot (0 lobby, 1 side channel, 2 chsync)

uint64_t NowMs() {
  return static_cast<uint64_t>(
      std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

bool SendTo(uint32_t vaddr, const std::vector<uint8_t>& m) {
  return side::SendKind(kKind, vaddr, m.data(), m.size(), side::Lane::kReliable);
}

struct State {
  std::atomic<bool> armed{false};
  std::atomic<bool> busy{false};  // something for the frame end: asks, a member not told, a message waiting
  hod::bus::Owner* owner = nullptr;
  std::mutex mu;  // sync
  Sync sync{&SendTo};
  std::atomic<uint64_t> in{0}, bad{0}, later{0}, asks_in{0};
};

State& S() {
  static State* s = new State();  // never destroyed: the pump or a game thread may still call in at exit
  return *s;
}

bool Have(const Uuid& content) {
  bool have = false;
  pal::Read([&](const pal::Set& set) { have = set.Content(content).has_value(); });
  return have;
}

void UpdateBusy() {  // (S().mu held)
  bool waiting = false;
  pal::Read([&](const pal::Set& set) { waiting = set.received.Waiting(); });
  S().busy.store(S().sync.Busy() || waiting);
}

// The colors of `look` when it is a custom palette this PC knows.
std::optional<Shared> ColorsOf(const Uuid& look) {
  if (!lk::IsCustom(look)) return std::nullopt;
  std::optional<Shared> s;
  pal::Read([&](const pal::Set& set) { s = set.Content(look); });
  return s;
}

void Wear(const Uuid& look) {
  if (!S().armed.load()) return;
  const std::optional<Shared> s = ColorsOf(look);
  std::lock_guard lock(S().mu);
  const Uuid before = S().sync.Worn() ? S().sync.Worn()->content : Uuid{};
  S().sync.Wear(s);
  if ((s ? s->content : Uuid{}) != before)
    ONLINE_LOG("palettes: this player wears {}", s ? "the custom palette " + hod::ids::Format(s->content) : "no custom palette");
  UpdateBusy();
}

// looks_net.h's hook (game thread): this PC states its look now.
void OnStating(uint8_t*, const Uuid& look) { Wear(look); }
// looks_picker_game.h's (game thread): an edit or a deletion changed what is worn, before the member record.
void OnWorn(PPCContext&, uint8_t*, const Uuid& look) { Wear(look); }

// (pump thread)
void OnMessage(uint32_t from, const uint8_t* data, size_t size) {
  if (!S().armed.load() || from == vnet::SelfAddress() || !vnet::IsMember(from)) return;
  const uint64_t now = NowMs();
  std::pair<const uint8_t*, size_t> wire{};
  Sync::In in;
  {
    std::lock_guard lock(S().mu);
    in = S().sync.Receive(from, data, size, now, &wire);
  }
  if (in == Sync::In::kBad) {
    S().bad.fetch_add(1, std::memory_order_relaxed);
    ONLINE_LOG("palettes: a malformed message from {} ({} bytes): ignored", IpText(from), size);
    return;
  }
  if (in == Sync::In::kAsk) {
    S().asks_in.fetch_add(1, std::memory_order_relaxed);
    return;
  }
  pal::Received::Take take = pal::Received::Take::Bad;
  const char* why = nullptr;
  pal::ChangeIf([&](pal::Set& set) {
    take = set.received.Put(from, wire.first, wire.second, now, &why);
    return take == pal::Received::Take::Kept;
  });
  if (take == pal::Received::Take::Bad) {
    S().bad.fetch_add(1, std::memory_order_relaxed);
    ONLINE_LOG("palettes: a palette from {} was dropped: {}", IpText(from), why ? why : "malformed");
    return;
  }
  S().in.fetch_add(1, std::memory_order_relaxed);
  if (take == pal::Received::Take::Later) S().later.fetch_add(1, std::memory_order_relaxed);
  std::lock_guard lock(S().mu);
  UpdateBusy();
}

// (pump thread)
void OnRoster() {
  if (!S().armed.load()) return;
  std::map<uint32_t, uint32_t> online;
  const uint32_t self = vnet::SelfAddress();
  for (const auto& m : vnet::Members())
    if (m.online && m.vaddr && m.vaddr != self) online[m.vaddr] = m.joins;
  std::vector<uint32_t> gone;
  {
    std::lock_guard lock(S().mu);
    gone = S().sync.Roster(online);
    UpdateBusy();
  }
  // (gone offline: its colors go too. A member that only left the room keeps them: it stays linked, and no table is sent
  // again when it comes back.)
  if (!gone.empty())
    pal::ChangeIf([&](pal::Set& set) {
      for (uint32_t v : gone) set.received.Forget(v);
      return true;
    });
}

bool Gate(const hod::bus::HookCall&, void*) { return S().busy.load(std::memory_order_relaxed); }

hod::bus::Result OnFrameEnd(hod::bus::HookCall&, void*) {  // (game thread, only while busy)
  const uint64_t now = NowMs();
  pal::ChangeIf([&](pal::Set& set) { return set.received.Tick(now); });
  std::lock_guard lock(S().mu);
  S().sync.Tick(now, &Have);
  UpdateBusy();
  return hod::bus::Result::kContinue;
}

}  // namespace

void Arm(bool on) {
  if (S().armed.load() || !on) return;
  if (!S().owner) S().owner = hod::bus::RegisterOwner("F7 online (custom palettes)");
  if (!hod::bus::Subscribe(hod::HookId::ApiFrameEnd, S().owner, 0, &OnFrameEnd, nullptr, &Gate)) {
    hod::bus::Unsubscribe(S().owner);
    REXLOG_WARN("[online] palettes: the frame-end hook could not be subscribed: custom palettes show their base colors");
    return;
  }
  {
    std::lock_guard lock(S().mu);
    S().sync.Clear();
    S().sync.Wear(std::nullopt);
  }
  pal::ChangeIf([](pal::Set& set) {
    set.received.Clear();
    return true;
  });
  S().busy.store(false);
  side::SetKindHandler(kKind, &OnMessage);
  S().armed.store(true);
  lk::SetStating(&OnStating);
  hod::chars::looks::picker::SetWornSender(&OnWorn);
  vnet::SetRosterHookSlot(kRosterSlot, &OnRoster);
  ONLINE_LOG("palettes: custom palettes go to the other players (side channel kind {})", kKind);
  OnRoster();
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  vnet::SetRosterHookSlot(kRosterSlot, nullptr);
  lk::SetStating(nullptr);
  hod::chars::looks::picker::SetWornSender(nullptr);
  side::SetKindHandler(kKind, nullptr);
  hod::bus::Unsubscribe(S().owner);
  {
    std::lock_guard lock(S().mu);
    S().sync.Clear();
    S().sync.Wear(std::nullopt);
  }
  pal::ChangeIf([](pal::Set& set) {
    set.received.Clear();
    return true;
  });
  S().busy.store(false);
  ONLINE_LOG("palettes: {} palettes in ({} waited for their turn), {} dropped, {} asks answered or not ours",
             S().in.load(), S().later.load(), S().bad.load(), S().asks_in.load());
}

void Stated(uint32_t vaddr, const Uuid& look) {
  if (!S().armed.load() || !vaddr) return;
  const bool custom = lk::IsCustom(look);
  const bool have = custom && Have(look);
  std::lock_guard lock(S().mu);
  S().sync.Stated(vaddr, custom ? look : Uuid{}, have, NowMs());
  UpdateBusy();
}

void AskedAll(uint32_t vaddr) {
  if (!S().armed.load()) return;
  std::lock_guard lock(S().mu);
  S().sync.Untell(vaddr);
  UpdateBusy();
}

}  // namespace online::game::palsync
