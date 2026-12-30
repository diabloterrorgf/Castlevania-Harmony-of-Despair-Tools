// OpenHoD online (F7.4): Steam host and Steam join (steam_session.h).

#include "steam_session.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <set>
#include <thread>
#include <vector>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#include "../link/steam/steam.h"
#include "../mesh/clean.h"
#include "../../hod/texts.h"
#include "game.h"
#include "vnet.h"

namespace online::game::steam_session {
namespace {

namespace steam = ::online::link::steam;

constexpr int kSetupTimeoutMs = 20000;
constexpr int kMaxMembers = 6;  // the game makes 6+0 sessions (room ctor 82401DE8, host clamp 8240F870)

enum class Phase { kStarting, kUp, kFailed };

struct Session {
  std::mutex mu;
  std::condition_variable cv;
  Phase phase = Phase::kStarting;
  std::string error;
  std::thread thread;
  std::atomic<bool> stop{false};
  std::atomic<uint64_t> lobby{0};  // the room's number; a guest keeps it when it has left Steam's lobby (LookAtSession)
  std::atomic<bool> open{false};  // others may enter the lobby by id (Open())
  std::atomic<bool> running{false};
  std::atomic<bool> leave{false};
  std::atomic<LobbyKind> who_now{LobbyKind::kFriends};
  std::set<uint64_t> direct;  // a joiner's: the Steam players the host let in who allow the direct route; the pump thread's only
  std::atomic<int> who{-1};  // a LobbyKind to change our lobby to (RequestWho); -1: none
};

Session& S() {
  static Session* s = new Session();  // never destroyed: a hook may ask during process exit
  return *s;
}

void Report(Phase phase, const std::string& error) {
  {
    std::lock_guard lock(S().mu);
    S().phase = phase;
    S().error = error;
  }
  S().cv.notify_all();
}

// Pumps Steam until `want` returns true for one of its events, the time runs out or Stop() is asked.
bool WaitForEvent(const std::function<bool(const steam::SteamEvent&)>& want, steam::SteamEvent* out) {
  const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(kSetupTimeoutMs);
  while (!S().stop.load() && std::chrono::steady_clock::now() < deadline) {
    steam::Pump();
    std::vector<steam::SteamEvent> events;
    steam::TakeEvents(&events);
    for (auto& e : events) {
      if (want(e)) {
        *out = e;
        return true;
      }
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(5));
  }
  return false;
}

bool InOurLobby(mesh::PeerId id) {
  std::vector<uint64_t> members;
  steam::LobbyMembers(steam::CurrentLobby(), &members);
  return std::find(members.begin(), members.end(), id) != members.end();
}

// "Friends" is kept here, not by Steam: a friends-only lobby is only hidden from others, and its number lets anybody in (checked
// with two accounts, 2026-12-26). The host's game alone decides, for everybody who comes new, by the choice of that moment; who is
// in stays in. Steam is asked each time: an unknown or blocked account is no friend.
bool Welcome(mesh::PeerId id) { return S().who_now.load() != LobbyKind::kFriends || steam::IsFriend(id); }

// A seat for them, as the mesh counts (Config::steam_seats): asked before the direct route is given, so a player who will be told that
// the room is full doesn't see our internet address first. (Only while the link is polled: the mesh holds no lock then.)
bool HasSeat(mesh::PeerId id) {
  int taken = 0;
  for (const auto& m : vnet::Members()) {
    if (!m.online || m.kind != link::Kind::kSteam) continue;
    if (m.peer_id == id) return true;
    ++taken;
  }
  return taken < kMaxMembers;
}

// Whether this player shows the lobby's number to friends (Open()): Steam's "Join game" and Discord's Join.
void Show(bool open) {
  S().open.store(open);
  steam::SetShowLobby(open ? S().lobby.load() : 0);
}

steam::LobbyType TypeOf(LobbyKind k) {
  switch (k) {
    case LobbyKind::kPrivate: return steam::LobbyType::kPrivate;
    case LobbyKind::kPublic: return steam::LobbyType::kPublic;
    default: return steam::LobbyType::kFriendsOnly;
  }
}

void Tell(const hod::texts::Line& line) {
  ONLINE_LOG("steam: {}", line.log);
  vnet::PostNotice(line.text);
}

// Steam's events while in the game: invites and "Join game" can't move a running game to another lobby (the Mod
// Loader starts a new game for that), so they become notices.
void HandleEvent(const steam::SteamEvent& e) {
  switch (e.type) {
    case steam::SteamEvent::Type::kLobbyMemberChanged: {  // (the host's log shows that guests don't stay: whoever enters sees as many)
      std::vector<uint64_t> members;
      steam::LobbyMembers(e.lobby, &members);
      ONLINE_LOG("steam: {} in Steam's lobby now", members.size());
      break;
    }
    case steam::SteamEvent::Type::kInviteAccepted:
    case steam::SteamEvent::Type::kJoinRequested:
      Tell(hod::texts::Both(hod::texts::Msg::kSteamJoin, {mesh::CleanName(steam::FriendName(e.user))}));
      break;
    default:
      break;
  }
}

// A joiner, now and then.
//   * Once the host's game has let us in (its list of members is here) we leave Steam's lobby: whoever enters that by its number sees
//     the accounts in it. Our links don't need it, and the host's word of who may show the room and who allows the direct route
//     comes by the mesh. The room's number stays ours to show, if the host says so.
//   * Who in the host's list allows the direct route, for a call to us (SetRouteCheck; the link can't ask the mesh, which dials with
//     its lock held).
//   * Once the host has refused us or is gone the room's number is no longer ours to show. vnet keeps the reason.
void LookAtSession() {
  if (S().lobby.load() == 0) return;
  if (!vnet::Failure().empty()) {
    S().lobby.store(0);
    S().direct.clear();
    Show(false);
    steam::LeaveLobby();
    ONLINE_LOG("steam: left the room");
    return;
  }
  S().direct.clear();
  bool let_in = false;
  for (const auto& m : vnet::Members()) {
    if (!m.online || m.kind != link::Kind::kSteam) continue;
    let_in |= m.index == mesh::kHostIndex;
    if (m.allows_direct) S().direct.insert(m.peer_id);
  }
  if (!let_in) return;
  if (steam::CurrentLobby()) {
    steam::LeaveLobby();
    ONLINE_LOG("steam: left Steam's lobby: the host has let us in");
  }
  Show(vnet::RoomOpen());
}

// The online pump while up (as vnet's own pump thread: about 0.5 ms between polls).
void PumpLoop(bool host) {
  auto look_at = std::chrono::steady_clock::now();
#if defined(_WIN32)
  HANDLE timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
  if (!timer) timer = CreateWaitableTimerExW(nullptr, nullptr, 0, TIMER_ALL_ACCESS);
#endif
  while (!S().stop.load(std::memory_order_acquire)) {
    if (S().leave.exchange(false)) {
      vnet::LeaveSession();
      steam::LeaveLobby();
      S().lobby.store(0);
      Show(false);
    }
    if (const int who = S().who.exchange(-1); who >= 0 && S().lobby.load()) {
      const auto kind = static_cast<LobbyKind>(who);
      const bool open = kind != LobbyKind::kPrivate;
      const bool typed = steam::SetLobbyType(TypeOf(kind));
      if (typed || kind == LobbyKind::kFriends) {  // ("Friends" is our own check: it counts whatever Steam says to its part)
        Show(open);
        S().who_now.store(kind);
        vnet::SetRoomOpen(kind == LobbyKind::kPublic);  // (only a public room is the guests' to show)
        ONLINE_LOG("steam: who can join: {}{}", open ? kind == LobbyKind::kPublic ? "public" : "friends" : "private",
                   typed ? "" : " (Steam didn't take the change; this game checks)");
      } else {
        Tell(hod::texts::Both(hod::texts::Msg::kWhoNotChanged));
      }
    }
    vnet::PumpOnce();  // the Steam link's Poll runs steam::Pump
    if (S().lobby.load() == 0) steam::Pump();  // after a Leave the mesh polls no link: keep Steam's callbacks moving
    std::vector<steam::SteamEvent> events;
    steam::TakeEvents(&events);
    for (auto& e : events) HandleEvent(e);
    if (const auto now = std::chrono::steady_clock::now(); !host && now >= look_at) {
      look_at = now + std::chrono::milliseconds(20);
      LookAtSession();
    }
#if defined(_WIN32)
    if (timer) {
      LARGE_INTEGER due;
      due.QuadPart = -5000;
      if (SetWaitableTimer(timer, &due, 0, nullptr, nullptr, FALSE)) {
        WaitForSingleObject(timer, 5);
        continue;
      }
    }
#endif
    std::this_thread::sleep_for(std::chrono::microseconds(500));
  }
#if defined(_WIN32)
  if (timer) CloseHandle(timer);
#endif
}

void Run(LaunchOptions launch, mesh::Admission admission) {
  std::string error;
  std::unique_ptr<link::Link> dual;
  auto fail = [&](const std::string& why) {
    dual.reset();
    steam::Shutdown();
    S().lobby.store(0);
    S().open.store(false);
    Report(Phase::kFailed, why);
  };

  if (!steam::Start(L"", &error)) return fail(error);
  steam::SetAllowDirect(launch.steam_direct);  // before the lobby: the choice is told there
  if (launch.steam_direct)
    ONLINE_LOG("steam: direct route allowed (online.steam_direct): players who allow it too can see this PC's internet address");
  else
    ONLINE_LOG("steam: relay only: direct connections are off, so Steam gives no player's internet address to another player");
  auto steam_link = steam::CreateSteamLink(&error);
  if (!steam_link) return fail(error);
  std::unique_ptr<link::Link> ip_link;
  if (launch.ipjoin) {
    ip_link = link::CreateGnsLink(&error);
    if (!ip_link) {
      steam_link.reset();  // before steam::Shutdown (it refuses while a Steam link exists)
      return fail("IP joiners: " + error);
    }
  }
  dual = link::CreateDualLink(std::move(steam_link), std::move(ip_link));

  vnet::Options net = launch.net;
  net.steam_id = steam::MySteamId();
  net.steam_direct = launch.steam_direct;
  net.name = launch.steam_name.empty() ? steam::PersonaName() : launch.steam_name;
  steam::SteamEvent e;
  if (net.mode == vnet::Mode::kSteamHost) {
    if (!steam::CreateLobby(TypeOf(launch.lobby), kMaxMembers, &error)) return fail(error);
    if (!WaitForEvent([](const steam::SteamEvent& ev) {
          return ev.type == steam::SteamEvent::Type::kLobbyCreated ||
                 ev.type == steam::SteamEvent::Type::kLobbyCreateFailed;
        }, &e))
      return fail("the Steam lobby was not made in time");
    if (e.type != steam::SteamEvent::Type::kLobbyCreateFailed) {
      S().lobby.store(e.lobby);
    } else {
      return fail("Steam could not make the lobby (EResult " + std::to_string(e.result) + ")");
    }
    // Only these keys (§8); never an IP address or join key.
    steam::SetLobbyData("game", "hod");
    steam::SetLobbyData("hodfork", admission.fork);
    steam::SetLobbyData("build", admission.build);
    steam::SetLobbyData("modset", admission.modset);
    Show(launch.lobby != LobbyKind::kPrivate);
    net.steam_admit = &InOurLobby;
    net.steam_welcome = &Welcome;
    net.steam_seats = kMaxMembers;
    steam::SetRouteCheck([](uint64_t id) { return InOurLobby(id) && Welcome(id) && HasSeat(id) && steam::SaysDirect(id); });
  } else {
    const uint64_t lobby = std::strtoull(net.join.c_str(), nullptr, 10);
    if (!steam::JoinLobby(lobby, &error)) return fail(error);
    if (!WaitForEvent([](const steam::SteamEvent& ev) {
          return ev.type == steam::SteamEvent::Type::kLobbyEntered ||
                 ev.type == steam::SteamEvent::Type::kLobbyEnterFailed;
        }, &e))
      return fail("the Steam lobby did not answer in time");
    if (e.type == steam::SteamEvent::Type::kLobbyEnterFailed)
      return fail("could not enter the Steam lobby (response " + std::to_string(e.result) + ")");
    S().lobby.store(e.lobby);
    const uint64_t owner = e.user ? e.user : steam::LobbyOwner(e.lobby);
    if (owner == 0 || owner == net.steam_id) return fail("the Steam lobby has no other owner to join");
    if (steam::GetLobbyData(e.lobby, "game") != "hod")
      return fail("that Steam lobby is not a Harmony of Despair game");
    S().direct.clear();
    steam::SetRouteCheck([](uint64_t id) { return S().direct.count(id) > 0; });
    net.join = "steam:" + std::to_string(owner) + (steam::SaysDirect(owner) ? "+direct" : "");
  }

  vnet::SetManualPump(true);
  if (!vnet::Start(net, admission, dual.get(), &error)) {
    vnet::SetManualPump(false);
    return fail(error);
  }
  if (net.mode == vnet::Mode::kSteamHost) vnet::SetRoomOpen(launch.lobby == LobbyKind::kPublic);
  S().running.store(true);
  Report(Phase::kUp, "");

  PumpLoop(net.mode == vnet::Mode::kSteamHost);

  S().running.store(false);
  vnet::Stop();  // the mesh leaves and shuts the links down, on this thread
  vnet::SetManualPump(false);
  dual.reset();
  steam::Shutdown();
  S().lobby.store(0);
  S().open.store(false);
}

}  // namespace

bool Start(const LaunchOptions& launch, const mesh::Admission& admission, std::string* error) {
  auto& s = S();
  Stop();
  {
    std::lock_guard lock(s.mu);
    s.phase = Phase::kStarting;
    s.error.clear();
  }
  s.stop.store(false);
  s.leave.store(false);
  s.who.store(-1);
  s.who_now.store(launch.lobby);
  s.thread = std::thread(Run, launch, admission);
  std::unique_lock lock(s.mu);
  // Run() reports within its own timeouts (20 s per lobby call; Steam's start fails fast).
  s.cv.wait(lock, [&] { return s.phase != Phase::kStarting; });
  if (s.phase == Phase::kUp) return true;
  if (error) *error = s.error;
  lock.unlock();
  if (s.thread.joinable()) s.thread.join();
  return false;
}

void Stop() {
  auto& s = S();
  s.stop.store(true, std::memory_order_release);
  if (s.thread.joinable()) s.thread.join();
}

bool Running() { return S().running.load(); }

void RequestLeave() { S().leave.store(true); }

void RequestWho(LobbyKind who) { S().who.store(static_cast<int>(who)); }

LobbyKind Who() { return S().who_now.load(); }

uint64_t Lobby() { return S().lobby.load(); }

bool Open() { return S().lobby.load() != 0 && S().open.load(); }

}  // namespace online::game::steam_session
