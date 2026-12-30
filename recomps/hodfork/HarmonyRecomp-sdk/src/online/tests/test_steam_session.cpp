// OpenHoD online: who a Steam host lets in, and what a player shows of the room (steam_session.cpp), on the stand-in for Steam
// (fake_steam_api.cpp beside this program as steam_api64.dll) with a vnet of this file's own. The one account that can be a
// caller here is ourselves; the stand-in says whether it is a friend.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <deque>
#include <functional>
#include <mutex>
#include <thread>

#include "../game/game.h"
#include "../game/steam_session.h"
#include "../link/steam/steam.h"

#if defined(_WIN32)
#include <windows.h>
#else
#include <dlfcn.h>
#include <filesystem>
#endif

static int g_checks = 0, g_fail = 0;
#define CHECK(c)                                               \
  do {                                                         \
    ++g_checks;                                                \
    if (!(c)) {                                                \
      ++g_fail;                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); \
    }                                                          \
  } while (0)

using namespace online;
using namespace std::chrono_literals;
namespace steam = online::link::steam;

namespace {
vnet::Options g_options;
link::Link* g_link = nullptr;
std::mutex g_mu;
std::string g_failure;
std::vector<mesh::Member> g_members;
std::atomic<bool> g_open{false};  // the host's word to its guests (vnet::SetRoomOpen)
std::deque<std::function<void()>> g_jobs;  // run on the pump thread, which is Steam's
}  // namespace

namespace online::vnet {
bool Start(const Options& o, const mesh::Admission&, link::Link* link, std::string* error) {
  g_options = o, g_link = link;
  return link->Listen(0, error);  // (as the mesh does: who calls us is answered)
}
void Stop() { g_link = nullptr; }
void LeaveSession() {  // (as the real one: the reason is gone then)
  std::lock_guard lock(g_mu);
  g_failure.clear();
}
void SetManualPump(bool) {}
void SetRoomOpen(bool open) { g_open = open; }
bool RoomOpen() { return g_open; }
void PostNotice(const std::string&) {}
std::string Failure() {
  std::lock_guard lock(g_mu);
  return g_failure;
}
std::vector<mesh::Member> Members() {
  std::lock_guard lock(g_mu);
  return g_members;
}
void PumpOnce(uint64_t) {
  std::vector<link::Event> events;
  if (g_link) g_link->Poll(&events, nullptr);
  std::function<void()> job;
  {
    std::lock_guard lock(g_mu);
    if (g_jobs.empty()) return;
    job = std::move(g_jobs.front());
    g_jobs.pop_front();
  }
  job();
}
}  // namespace online::vnet
namespace online::link {
std::unique_ptr<Link> CreateGnsLink(std::string*) { return nullptr; }
}  // namespace online::link

namespace {

void* Export(const char* name) {
#if defined(_WIN32)
  return reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"steam_api64.dll"), name));
#else
  return dlsym(dlopen("libsteam_api.so", RTLD_NOW | RTLD_NOLOAD), name);
#endif
}
template <class F>
F* Fake(const char* name) {
  return reinterpret_cast<F*>(Export(name));
}

// On Steam's thread, and its answer.
template <class F>
auto Ask(F f) {
  std::atomic<bool> done{false};
  decltype(f()) out{};
  {
    std::lock_guard lock(g_mu);
    g_jobs.push_back([&] { out = f(), done = true; });
  }
  while (!done) std::this_thread::sleep_for(1ms);
  return out;
}
bool Soon(const std::function<bool()>& f) {
  for (int i = 0; i < 400; ++i) {
    if (Ask([&] { return f(); })) return true;
    std::this_thread::sleep_for(5ms);
  }
  return false;
}

}  // namespace

int main() {
  namespace ss = online::game::steam_session;
  using online::game::LobbyKind;
  online::game::LaunchOptions host;
  host.net.mode = vnet::Mode::kSteamHost;
  host.steam_name = "Host";
  host.steam_direct = true;
  std::string error;

  for (const LobbyKind first : {LobbyKind::kFriends, LobbyKind::kPrivate, LobbyKind::kPublic}) {
    host.lobby = first;
    CHECK(ss::Start(host, {}, &error));
    if (!ss::Running() && !Soon([] { return ss::Running(); })) return printf("no start: %s\n", error.c_str()), 1;
    const uint64_t me = Ask([] { return steam::MySteamId(); }), lobby = ss::Lobby();
    const auto friends = Fake<void(uint64_t, bool)>("FakeSteam_SetFriend");
    const auto shows = Fake<bool()>("FakeSteam_ShowsLobby");
    const auto seen = Fake<int(int)>("FakeSteam_Seen");
    const auto shown = Fake<uint64_t()>("FakeSteam_Shown");
    const auto in_lobby = Fake<bool(uint64_t)>("FakeSteam_InLobby");
    const auto other_direct = Fake<void(const char*)>("FakeSteam_SetOtherDirect");
    other_direct("1");  // (the caller allows the direct route, too)
    CHECK(g_options.steam_admit && g_options.steam_welcome && g_options.steam_seats == 6 && g_options.steam_direct);
    const auto welcome = [&](uint64_t id) { return Ask([&] { return g_options.steam_welcome(id); }); };
    // The route a caller gets, before the mesh has read one word of theirs: 0 is relay only.
    const auto route = [&] {
      return Ask([&] {
        std::string e;
        std::vector<link::Event> events;
        const auto c = g_link->Connect("steam:" + std::to_string(me), &e);
        for (int i = 0; i < 5; ++i) g_link->Poll(&events, nullptr);
        const int got = seen(5);
        g_link->Close(c, 0, "");
        for (int i = 0; i < 5; ++i) g_link->Poll(&events, nullptr);
        return got;
      });
    };

    // Each choice in turn, in the open room: it counts for whoever comes next, and Steam is asked each time.
    const auto look = [&](LobbyKind now) {
      const bool only_friends = now == LobbyKind::kFriends;
      for (const bool is_friend : {false, true, false}) {
        Ask([&] { return friends(me, is_friend), 0; });
        CHECK(welcome(me) == (is_friend || !only_friends));
        CHECK((route() != 0) == (is_friend || !only_friends));
      }
      CHECK(welcome(12345) == !only_friends);  // an account Steam tells us nothing about
      CHECK(ss::Who() == now);
      CHECK(ss::Open() == (now != LobbyKind::kPrivate) && Ask([&] { return shows(); }) == ss::Open());
      CHECK(g_open == (now == LobbyKind::kPublic));  // what a guest may show: a public room only
      CHECK(Ask([&] { return shown(); }) == (ss::Open() ? lobby : 0));
      Ask([&] { return other_direct("0"), friends(me, true), 0; });  // a player we would let in, who doesn't allow it
      CHECK(route() == 0);
      Ask([&] { return other_direct("1"), friends(me, false), 0; });
      CHECK(Ask([&] { return in_lobby(lobby); }));  // the host stays in: Steam's lobby is how others find the room
    };
    look(first);
    // A full room: who will be refused gets no direct route first; who has a seat and comes back does, and so does the next one
    // when a seat is free.
    Ask([&] { return friends(me, true), 0; });
    for (const int others : {5, 6}) {
      for (const bool seated : {false, true}) {
        std::vector<mesh::Member> now;
        for (int i = 0; i < others; ++i) {
          mesh::Member m;
          m.peer_id = 9000 + i, m.kind = link::Kind::kSteam, m.online = true;
          now.push_back(m);
        }
        if (seated) now.back().peer_id = me;
        now.emplace_back().online = true;  // (a player by internet address takes none)
        {
          std::lock_guard lock(g_mu);
          g_members = now;
        }
        CHECK((route() != 0) == (others < 6 || seated));
      }
    }
    {
      std::lock_guard lock(g_mu);
      g_members.clear();
    }
    Ask([&] { return friends(me, false), 0; });
    for (const LobbyKind next : {LobbyKind::kPublic, LobbyKind::kFriends, LobbyKind::kPrivate, LobbyKind::kFriends}) {
      ss::RequestWho(next);
      CHECK(Soon([&] { return ss::Who() == next; }));
      look(next);
    }
    // Steam refuses the change: "Friends" counts all the same, for it is our own check; a wider choice doesn't.
    const auto deaf = Fake<void(bool)>("FakeSteam_RefuseType");
    ss::RequestWho(LobbyKind::kPublic);
    CHECK(Soon([&] { return ss::Who() == LobbyKind::kPublic; }));
    Ask([&] { return deaf(true), 0; });
    ss::RequestWho(LobbyKind::kFriends);
    CHECK(Soon([&] { return ss::Who() == LobbyKind::kFriends; }) && !welcome(12345) && !g_open);
    ss::RequestWho(LobbyKind::kPublic);
    std::this_thread::sleep_for(50ms);
    CHECK(ss::Who() == LobbyKind::kFriends && !welcome(12345) && !g_open);
    Ask([&] { return deaf(false), 0; });
    CHECK(!Ask([&] { return g_options.steam_admit(12345); }));  // not in the lobby at all
    ss::Stop();
    CHECK(!ss::Running() && ss::Lobby() == 0 && !ss::Open());
  }

  // A guest: leaves Steam's lobby once the host has let it in, and not before; shows the room only while the host says it is public;
  // gives the direct route to nobody the host hasn't let in; shows nothing any more when the host has refused it.
  {
    CHECK(ss::Start(host, {}, &error));  // (the library has to be loaded to make somebody else's lobby in it)
    const uint64_t me = Ask([] { return steam::MySteamId(); });
    constexpr uint64_t kHost = 76561190000000099ull;
    const auto make = Fake<uint64_t(uint64_t)>("FakeSteam_MakeLobby");
    const auto shown = Fake<uint64_t()>("FakeSteam_Shown");
    const auto in_lobby = Fake<bool(uint64_t)>("FakeSteam_InLobby");
    const auto shows = Fake<bool()>("FakeSteam_ShowsLobby");
    const auto seen = Fake<int(int)>("FakeSteam_Seen");
    const uint64_t theirs = Ask([&] { return make(kHost); });
    ss::Stop();
#if defined(_WIN32)
    CHECK(GetModuleHandleW(L"steam_api64.dll") != nullptr);  // (it stays loaded, or the lobby above would be gone)
#endif
    online::game::LaunchOptions guest;
    guest.net.mode = vnet::Mode::kSteamJoin;
    guest.net.join = std::to_string(theirs);
    guest.steam_direct = true;
    CHECK(ss::Start(guest, {}, &error));
    if (!error.empty()) return printf("no join: %s\n", error.c_str()), 1;
    CHECK(g_options.join == "steam:" + std::to_string(kHost) + "+direct");  // (the host says there that it allows the direct route)
    CHECK(!g_options.steam_admit && !g_options.steam_welcome && !g_options.steam_seats && g_options.steam_direct);
    CHECK(!ss::Open() && !Ask([&] { return shows(); }));
    const auto list = [&](std::vector<mesh::Member> now) {  // the host's list of members, and time to look at it
      {
        std::lock_guard lock(g_mu);
        g_members = std::move(now);
      }
      std::this_thread::sleep_for(100ms);
    };
    g_open = true;
    list({});
    CHECK(Ask([&] { return in_lobby(theirs); }) && !ss::Open());  // not let in yet: the host still looks for us there
    const auto route = [&] {
      return Ask([&] {
        std::string e;
        std::vector<link::Event> events;
        const auto c = g_link->Connect("steam:" + std::to_string(me), &e);
        for (int i = 0; i < 5; ++i) g_link->Poll(&events, nullptr);
        const int got = seen(5);
        g_link->Close(c, 0, "");
        for (int i = 0; i < 5; ++i) g_link->Poll(&events, nullptr);
        return got;
      });
    };
    CHECK(route() == 0);  // in the lobby, not in the host's list
    mesh::Member m, h;
    m.index = 2, m.peer_id = me, m.kind = link::Kind::kSteam, m.online = m.allows_direct = true;
    h.index = mesh::kHostIndex, h.peer_id = kHost, h.kind = link::Kind::kSteam, h.online = true;
    list({m});  // (never the host's list: it isn't in it)
    CHECK(Ask([&] { return in_lobby(theirs); }));
    list({h});
    CHECK(!Ask([&] { return in_lobby(theirs) || steam::CurrentLobby(); }) && ss::Running());
    CHECK(ss::Lobby() == theirs && ss::Open() && Ask([&] { return shown(); }) == theirs);  // still the room it is in, and shows
    for (const bool open : {false, true}) {
      g_open = open;
      CHECK(Soon([&] { return ss::Open() == open && shown() == (open ? theirs : 0); }));
    }
    CHECK(route() == 0);
    m.allows_direct = false;
    list({h, m});
    CHECK(route() == 0);  // let in, but doesn't allow it
    m.allows_direct = true;
    list({h, m});
    CHECK(route() != 0);
    list({h});
    CHECK(route() == 0);
    {
      std::lock_guard lock(g_mu);
      g_failure = "the room is for the host's Steam friends";
    }
    CHECK(Soon([&] { return !in_lobby(theirs) && ss::Lobby() == 0 && !ss::Open() && !shows(); }));
    CHECK(vnet::Failure() == "the room is for the host's Steam friends");  // (the player still reads why)
    ss::Stop();
  }
  std::printf("steam session: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
