// OpenHoD online (F7.3): one-account Steam smoke test (F7_ONLINE.md §10). Needs Steam running and signed in, and
// steam_api64.dll (path as the first argument, else beside this exe). Uses app 480 and a PRIVATE lobby, so nobody
// else sees it; the lobby is left at the end.
//   init -> SteamID + name -> listen P2P -> create lobby -> lobby data (allowed keys only) -> owner/members ->
//   connect to ourselves over P2P (if Steam allows it: both lanes, encrypted, authenticated) -> leave -> shutdown.
// With two accounts on two PCs: whether Steam links them while neither is in any lobby, as two guests of a room are
// (steam_session.cpp LookAtSession). Relay only, one word each way, at most 5 minutes; "PASS" or "FAIL" at the end.
//   PC 1: test_link_steam.exe <dll> --wait           (says its SteamID)
//   PC 2: test_link_steam.exe <dll> --call <SteamID of PC 1>

#include "../link/steam/steam.h"

#include <windows.h>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <thread>

using namespace online::link;
namespace st = online::link::steam;

static int g_fail = 0;
#define CHECK(c)                                                    \
  do {                                                              \
    if (!(c)) {                                                     \
      std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c);      \
      ++g_fail;                                                     \
    }                                                               \
  } while (0)

template <typename Pred>
static bool PollUntil(Link* link, double seconds, std::vector<Event>* evs, std::vector<Message>* msgs,
                      std::vector<st::SteamEvent>* sev, Pred done) {
  const auto end = std::chrono::steady_clock::now() + std::chrono::duration<double>(seconds);
  while (std::chrono::steady_clock::now() < end) {
    link->Poll(evs, msgs);
    st::TakeEvents(sev);
    if (done()) return true;
    std::this_thread::sleep_for(std::chrono::milliseconds(5));
  }
  return false;
}

// --wait (whom = 0) and --call.
static int WithoutLobby(Link* link, uint64_t whom) {
  std::string err;
  std::vector<Event> evs;
  std::vector<Message> msgs;
  std::vector<st::SteamEvent> sev;
  if (!link->Listen(0, &err)) return std::printf("FAIL listen: %s\n", err.c_str()), 1;
  ConnId conn = kNoConn;
  if (whom) {
    // (Steam's relays need a moment after the start; a call that fails is made again)
    const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(60);
    bool up = false;
    while (!up && std::chrono::steady_clock::now() < end) {
      evs.clear();
      conn = link->Connect("steam:" + std::to_string(whom), &err);
      if (conn == kNoConn) return std::printf("FAIL call: %s\n", err.c_str()), 1;
      const auto closed = [&] { return std::any_of(evs.begin(), evs.end(), [&](const Event& e) { return e.conn == conn && e.type == Event::Type::kClosed; }); };
      PollUntil(link, 20, &evs, &msgs, &sev, [&] {
        Info info;
        up = link->GetInfo(conn, &info) && info.connected;
        return up || closed();
      });
      if (!up) link->Close(conn, 0, "again");
    }
    if (!up) return std::printf("FAIL no link in 60 s\n"), 1;
    if (!link->Send(conn, Lane::kControl, "ask", 3)) return std::printf("FAIL send\n"), 1;
  }
  if (!PollUntil(link, whom ? 20 : 300, &evs, &msgs, &sev, [&] { return !msgs.empty(); })) return std::printf("FAIL no word came\n"), 1;
  const Message& m = msgs.front();
  Info info;
  const bool known = link->GetInfo(m.conn, &info);
  const bool right = std::string(m.data.begin(), m.data.end()) == (whom ? "answer" : "ask");
  if (!whom) {
    link->Send(m.conn, Lane::kControl, "answer", 6);
    PollUntil(link, 3, &evs, &msgs, &sev, [] { return false; });  // (until it is out)
  }
  const bool ok = known && right && info.encrypted && info.authenticated && info.relayed && st::CurrentLobby() == 0;
  std::printf("%s: linked with %s in no lobby, relayed %d, encrypted %d, ping %d ms\n", ok ? "PASS" : "FAIL", info.remote.c_str(),
              info.relayed, info.encrypted, info.ping_ms);
  return ok ? 0 : 1;
}

int main(int argc, char** argv) {
  std::wstring dll;
  if (argc > 1) {
    std::string a = argv[1];
    dll.assign(a.begin(), a.end());
  }
  std::string err;
  if (!st::Start(dll, &err)) {
    std::printf("FAIL start: %s\n", err.c_str());
    return 1;
  }
  const uint64_t me = st::MySteamId();
  std::printf("steam id %llu, name '%s'\n", static_cast<unsigned long long>(me), st::PersonaName().c_str());
  CHECK(me != 0);
  CHECK(!st::PersonaName().empty());

  auto link = st::CreateSteamLink(&err);
  CHECK(link != nullptr);
  if (!link) return 1;
  CHECK(link->kind() == Kind::kSteam);
  CHECK(st::CreateSteamLink(&err) == nullptr);  // one per process
  if (const std::string how = argc > 2 ? argv[2] : ""; how == "--wait" || (how == "--call" && argc > 3)) {
    std::fflush(stdout);
    const uint64_t whom = how == "--call" ? std::strtoull(argv[3], nullptr, 10) : 0;
    const int rc = g_fail || (how == "--call" && !whom) ? (std::printf("FAIL before the call\n"), 1) : WithoutLobby(link.get(), whom);
    link.reset();
    st::Shutdown();
    return rc;
  }
  CHECK(link->Listen(0, &err));
  CHECK(link->Connect("12345", &err) == kNoConn);  // not an individual SteamID64
  CHECK(link->Connect("steam:abc", &err) == kNoConn);

  std::vector<Event> evs;
  std::vector<Message> msgs;
  std::vector<st::SteamEvent> sev;

  // Lobby: private, so it is never listed.
  CHECK(st::CreateLobby(st::LobbyType::kPrivate, 4, &err));
  CHECK(st::LobbyCallPending());
  CHECK(!st::CreateLobby(st::LobbyType::kPrivate, 4, &err));  // one call at a time
  CHECK(!st::JoinLobby(109775241234567890ull, &err));
  uint64_t lobby = 0;
  bool created = PollUntil(link.get(), 20, &evs, &msgs, &sev, [&] {
    for (auto& e : sev) {
      if (e.type == st::SteamEvent::Type::kLobbyCreated) lobby = e.lobby;
      if (e.type == st::SteamEvent::Type::kLobbyCreateFailed) return true;
    }
    return lobby != 0;
  });
  CHECK(created && lobby != 0);
  std::printf("lobby %llu\n", static_cast<unsigned long long>(lobby));
  if (lobby) {
    CHECK(st::CurrentLobby() == lobby);
    CHECK(st::LobbyOwner(lobby) == me);
    std::vector<uint64_t> members;
    st::LobbyMembers(lobby, &members);
    CHECK(members.size() == 1 && members[0] == me);
    CHECK(st::SetLobbyData("game", "hod"));
    CHECK(st::SetLobbyData("hodfork", "test"));
    CHECK(st::SetLobbyData("build", "b1"));
    CHECK(st::SetLobbyData("modset", "m1"));
    CHECK(st::SetLobbyType(st::LobbyType::kFriendsOnly) && st::SetLobbyType(st::LobbyType::kPrivate));
    CHECK(!st::SetLobbyData("ip", "127.0.0.1:47661"));  // never an address or a join key
    CHECK(!st::SetLobbyData("join", "x#y"));
    CHECK(st::GetLobbyData(lobby, "game") == "hod");
    CHECK(st::GetLobbyData(lobby, "modset") == "m1");
    CHECK(st::GetLobbyData(lobby, "ip").empty());
    st::SetShowLobby(lobby);
  }

  // Connect to ourselves (Steam may refuse a P2P connection to the local identity; reported, not failed).
  evs.clear();
  ConnId out = link->Connect("steam:" + std::to_string(me), &err);
  if (out == kNoConn) {
    std::printf("note: self P2P refused at once: %s\n", err.c_str());
  } else {
    ConnId in = kNoConn;
    int up = 0;
    bool closed = false;
    PollUntil(link.get(), 30, &evs, &msgs, &sev, [&] {
      for (auto& e : evs) {
        if (e.type == Event::Type::kIncoming) in = e.conn;
        if (e.type == Event::Type::kConnected) ++up;
        if (e.type == Event::Type::kClosed) closed = true;
      }
      evs.clear();
      return up >= 2 || closed;
    });
    if (up >= 2 && in != kNoConn) {
      const char g[] = "game", c[] = "control";
      CHECK(link->Send(out, Lane::kGame, g, sizeof(g)));
      CHECK(link->Send(out, Lane::kControl, c, sizeof(c)));
      bool got_g = false, got_c = false;
      PollUntil(link.get(), 10, &evs, &msgs, &sev, [&] {
        for (auto& m : msgs) {
          if (m.conn == in && m.lane == Lane::kGame && m.data.size() == sizeof(g)) got_g = true;
          if (m.conn == in && m.lane == Lane::kControl && m.data.size() == sizeof(c)) got_c = true;
        }
        return got_g && got_c;
      });
      CHECK(got_g && got_c);
      for (ConnId id : {out, in}) {
        Info info;
        CHECK(link->GetInfo(id, &info));
        std::printf("conn %u: connected=%d encrypted=%d authenticated=%d relayed=%d ping=%d remote=%s\n", id,
                    info.connected, info.encrypted, info.authenticated, info.relayed, info.ping_ms,
                    info.remote.c_str());
        CHECK(info.connected);
        CHECK(info.encrypted);
        CHECK(info.authenticated);
      }
      link->Close(out, 0, "test done");
      // A send on a closed connection fails, and the library frees the message (bDeleteFailedMessages).
      for (int i = 0; i < 1000; ++i) CHECK(!link->Send(out, Lane::kGame, g, sizeof(g)));
    } else {
      std::printf("note: self P2P did not come up (up=%d closed=%d); Steam does not allow it, needs a 2nd account\n",
                  up, closed);
    }
  }

  // A second create leaves the first lobby (one lobby at a time).
  if (lobby) {
    sev.clear();
    CHECK(st::CreateLobby(st::LobbyType::kPrivate, 4, &err));
    uint64_t second = 0;
    PollUntil(link.get(), 20, &evs, &msgs, &sev, [&] {
      for (auto& e : sev)
        if (e.type == st::SteamEvent::Type::kLobbyCreated || e.type == st::SteamEvent::Type::kLobbyCreateFailed) {
          second = e.lobby;
          return true;
        }
      return false;
    });
    CHECK(second != 0 && second != lobby);
    CHECK(st::CurrentLobby() == second);
    std::vector<uint64_t> old_members;
    st::LobbyMembers(lobby, &old_members);
    CHECK(std::find(old_members.begin(), old_members.end(), me) == old_members.end());
  }

  st::LeaveLobby();
  CHECK(st::CurrentLobby() == 0);

  // LeaveLobby while a create is on its way: no event, and we are not left in the new lobby.
  sev.clear();
  CHECK(st::CreateLobby(st::LobbyType::kPrivate, 4, &err));
  st::LeaveLobby();
  CHECK(!st::LobbyCallPending());
  PollUntil(link.get(), 6, &evs, &msgs, &sev, [] { return false; });
  CHECK(sev.empty());
  CHECK(st::CurrentLobby() == 0);

  CHECK(!st::Shutdown());  // refused while the link exists
  CHECK(st::Started());
  link.reset();
  CHECK(st::Shutdown());
  CHECK(!st::Started());
  if (g_fail) {
    std::printf("STEAM SMOKE: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("STEAM SMOKE OK\n");
  return 0;
}
