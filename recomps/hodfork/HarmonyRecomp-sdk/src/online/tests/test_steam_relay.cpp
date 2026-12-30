// OpenHoD online: Steam connections go over Valve's relays only, so no player's internet address reaches another player
// (F7_ONLINE.md §4; B-fork-steam-shares-address). Against the stand-in Steam library (fake_steam_api.cpp, its path as the
// first argument), which notes what the direct route (P2P_Transport_ICE_Enable) is set to at each listen, connect and accept.
// With the player's choice (SetAllowDirect) the direct route is asked for only with players who allow it, too.

#include "../link/steam/steam.h"

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <dlfcn.h>
#endif

#include <chrono>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

using namespace online::link;
namespace st = online::link::steam;

static int g_checks = 0, g_fail = 0;
#define CHECK(c)                                               \
  do {                                                         \
    ++g_checks;                                                \
    if (!(c)) {                                                \
      std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); \
      ++g_fail;                                                \
    }                                                          \
  } while (0)

static void* Export(const std::string& path, const char* name) {
#if defined(_WIN32)
  static HMODULE lib = LoadLibraryA(path.c_str());
  return lib ? reinterpret_cast<void*>(GetProcAddress(lib, name)) : nullptr;
#else
  static void* lib = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
  return lib ? dlsym(lib, name) : nullptr;
#endif
}

int main(int argc, char** argv) {
  const std::string path = argc > 1 ? argv[1] : "";
  auto refuse = reinterpret_cast<void (*)(bool)>(Export(path, "FakeSteam_RefuseIce"));
  auto seen = reinterpret_cast<int (*)(int)>(Export(path, "FakeSteam_Seen"));
  auto shutdowns = reinterpret_cast<int (*)()>(Export(path, "FakeSteam_Shutdowns"));
  auto other_direct = reinterpret_cast<void (*)(const char*)>(Export(path, "FakeSteam_SetOtherDirect"));
  auto said_direct = reinterpret_cast<int (*)(uint64_t)>(Export(path, "FakeSteam_SaidDirect"));
  auto mute_said = reinterpret_cast<void (*)(bool)>(Export(path, "FakeSteam_MuteSaid"));
  if (!refuse || !seen || !shutdowns || !other_direct || !said_direct || !mute_said) {
    std::printf("FAIL: no stand-in Steam library at '%s'\n", path.c_str());
    return 1;
  }
  const std::wstring dll(path.begin(), path.end());

  // Steam says no: Steam play does not start, and the player is told why.
  std::string error;
  refuse(true);
  CHECK(!st::Start(dll, &error));
  CHECK(!st::Started());
  CHECK(error.find("direct connections off") != std::string::npos);
  CHECK(shutdowns() == 1);
  CHECK(st::CreateSteamLink(&error) == nullptr);
  refuse(false);

  // Each start sets it again (a Leave shuts Steam down; the next online start begins anew).
  for (int start = 0; start < 2; ++start) {
    error.clear();
    CHECK(st::Start(dll, &error));
    if (!st::Started()) break;
    auto link = st::CreateSteamLink(&error);
    CHECK(link != nullptr);
    if (!link) break;
    CHECK(link->Listen(0, &error));
    CHECK(seen(0) == 0);  // process-wide, already set at the listen: what a joiner's connection to us takes
    CHECK(seen(1) == 0);  // and the listen socket's own
    CHECK(link->Connect("steam:" + std::to_string(st::MySteamId()), &error) != kNoConn);
    CHECK(seen(2) == 0);
    CHECK(seen(3) == 0);
    link.reset();
    CHECK(st::Shutdown());
  }

  // The player's choice (SetAllowDirect) and the other one's: the direct route needs both. The other one's comes from
  // the lobby (SaysDirect; no answer, or no lobby, counts as no) or from the host's list: with the address we connect to, and in
  // the answer of SetRouteCheck.
  constexpr int kAll = 0x7fffffff;
  for (const bool mine : {false, true}) {
    for (const std::string theirs : {"1", "0", "", "2"}) {
      const int want = mine && theirs == "1" ? kAll : 0;
      other_direct(theirs.c_str());
      error.clear();
      CHECK(st::Start(dll, &error));
      if (!st::Started()) break;
      CHECK(st::IsFriend(76561190000000007ull) && !st::IsFriend(76561190000000008ull));  // (fake_steam_api.cpp's one friend)
      if (mine) st::SetAllowDirect(true);  // (never called otherwise; the last start's choice is gone)
      auto link = st::CreateSteamLink(&error);
      CHECK(link != nullptr);
      if (!link) break;
      std::vector<Event> events;
      std::vector<st::SteamEvent> steam_events;
      auto poll = [&] {
        for (int i = 0; i < 5; ++i) link->Poll(&events, nullptr);
        st::TakeEvents(&steam_events);
      };
      const std::string me = "steam:" + std::to_string(st::MySteamId());
      CHECK(link->Listen(0, &error));
      CHECK(seen(0) == 0 && seen(1) == 0);  // off for the process and the listen socket, whatever is chosen

      CHECK(!st::SaysDirect(st::MySteamId()));          // in no lobby
      const ConnId alone = link->Connect(me, &error);  // nobody said yes
      CHECK(alone != kNoConn && seen(2) == 0 && seen(3) == 0);
      poll();
      CHECK(seen(4) == 0 && seen(5) == 0);
      link->Close(alone, 0, "");
      poll();

      CHECK(st::CreateLobby(st::LobbyType::kPrivate, 6, &error));
      poll();
      const uint64_t lobby = st::CurrentLobby();
      CHECK(lobby != 0);
      CHECK(said_direct(lobby) == (mine ? 1 : 0));  // our own choice is told to the lobby, a no too
      const bool says = st::SaysDirect(st::MySteamId());
      CHECK(says == (theirs == "1") && !st::SaysDirect(0) && !st::SaysDirect(st::MySteamId() + 1));

      // Who calls us gets it only when we know them (SetRouteCheck); nobody, while none is set.
      const uint64_t caller = st::MySteamId();
      for (const int known : {-1, 0, 1}) {
        uint64_t asked = 0;
        st::SetRouteCheck(known < 0 ? std::function<bool(uint64_t)>() : [&](uint64_t id) { return asked = id, known == 1 && st::SaysDirect(id); });
        const ConnId out = link->Connect(me + (says ? "+direct" : ""), &error);
        CHECK(out != kNoConn);
        CHECK(seen(2) == 0 && seen(3) == want);  // the end that connects
        poll();
        CHECK(seen(4) == 0 && seen(5) == (known == 1 ? want : 0));  // the end that accepts
        CHECK(asked == (known >= 0 && mine ? caller : 0));
        link->Close(out, 0, "");
        poll();
      }
      CHECK(link->Connect(me + "+other", &error) == kNoConn && link->Connect(me + "+direct+direct", &error) == kNoConn);
      st::LeaveLobby();
      CHECK(!st::SaysDirect(st::MySteamId()));
      link->Connect(me, &error);  // nobody said yes
      CHECK(seen(3) == 0);
      const ConnId out = link->Connect(me + "+direct", &error);  // out of the lobby the host's word does (a guest calls a guest)
      CHECK(out != kNoConn && seen(2) == 0 && seen(3) == (mine ? kAll : 0));
      st::SetRouteCheck([](uint64_t) { return true; });
      poll();
      CHECK(seen(4) == 0 && seen(5) == (mine ? kAll : 0));
      link.reset();
      CHECK(st::Shutdown());
    }
  }

  // A joiner hears that it is in the lobby once its choice has gone around, or after 2 s without; relay only: at once.
  for (const bool mine : {false, true}) {
    for (const bool mute : {false, true}) {
      CHECK(st::Start(dll, &error));
      if (!st::Started()) break;
      st::SetAllowDirect(mine);
      std::vector<st::SteamEvent> got;
      auto entered = [&] {
        st::Pump();
        st::TakeEvents(&got);
        int n = 0;
        for (const auto& e : got) n += e.type == st::SteamEvent::Type::kLobbyEntered;
        return n;
      };
      CHECK(st::CreateLobby(st::LobbyType::kPrivate, 6, &error));
      st::Pump();
      const uint64_t lobby = st::CurrentLobby();
      mute_said(mute);
      CHECK(st::JoinLobby(lobby, &error));
      const auto start = std::chrono::steady_clock::now();
      const auto passed = [&] { return std::chrono::steady_clock::now() - start; };
      int n = entered();
      if (mine && mute) {
        CHECK(n == 0);
        while (!(n = entered()) && passed() < std::chrono::seconds(10)) std::this_thread::sleep_for(std::chrono::milliseconds(20));
        CHECK(passed() >= std::chrono::milliseconds(1900));
      }
      CHECK(n == 1);
      CHECK(!got.empty() && got.back().lobby == lobby && got.back().user == st::MySteamId());
      CHECK(entered() == 1);  // told once
      if (mine && mute) {     // left while it was held: never told
        got.clear();
        CHECK(st::JoinLobby(lobby, &error));
        st::Pump();
        st::LeaveLobby();
        std::this_thread::sleep_for(std::chrono::milliseconds(2100));
        CHECK(entered() == 0);
      }
      mute_said(false);
      CHECK(st::Shutdown());
    }
  }
  std::printf("steam relay: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
