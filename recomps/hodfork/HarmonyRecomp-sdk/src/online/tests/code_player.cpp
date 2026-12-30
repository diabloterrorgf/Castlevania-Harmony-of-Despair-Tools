// OpenHoD online: one player in a room by code, for a test with several processes (HoD Tools' tools/recompfork/test_code_rooms.py
// builds and starts it): the real session, mesh, link, network library and WebSocket. Only the game around them is missing, and the
// library's test network stands for the internet (addresses 127.0.x.x). Built with the library's test copy, never into the game.
//
//   code_player <host|join> <server> <code or -> <gateway> <adapter> <relay's address> <name> <number>
// Built without HOD_MOCK_HEADER it uses the system's own network, with the library as the game has it (Linux: inside one computer).
// Says a line for each thing that happens, takes commands on standard input: "leave", "quit".
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <thread>

#include "../game/code_session.h"
#include "../game/privacy.h"
#include "../game/vnet.h"
#include "../room/server.h"
#include "../room/code.h"
#include <steam/isteamnetworkingutils.h>
#include <steam/steamnetworkingsockets.h>
#if defined(HOD_MOCK_HEADER)
#include HOD_MOCK_HEADER
#endif

using namespace online;
namespace cs = online::game::code_session;

static std::mutex g_say;
static const auto g_start = std::chrono::steady_clock::now();
static void Say(const std::string& what) {
  std::lock_guard lock(g_say);
  std::printf("%.2f %s\n", std::chrono::duration<double>(std::chrono::steady_clock::now() - g_start).count(), what.c_str());
  std::fflush(stdout);
}

int main(int argc, char** argv) {
  if (argc != 9) return 2;
  const bool host = !std::strcmp(argv[1], "host");
  const std::string relay = argv[6], name = argv[7];

#if defined(HOD_MOCK_HEADER)
  TEST_mocknetwork_config_t mock;
  TEST_mocknetwork_gateway_t gateway;
  gateway.m_public_ip.ParseString(argv[4]);
  gateway.m_natType = TEST_mocknetwork_nat_type::Symmetric;
  mock.m_vecGateways.push_back(gateway);
  TEST_mocknetwork_interface_t adapter;
  adapter.m_ip.ParseString(argv[5]);
  adapter.m_iGateway = 0;
  mock.m_vecInterfaces.push_back(adapter);
  TEST_mocknetwork_init(mock);
#endif

  if (std::getenv("CODE_PLAYER_LIBRARY")) {  // (before a room: its link takes the place of these words)  // (looking for a fault: what the library says)
    SteamNetworkingUtils()->SetDebugOutputFunction(k_ESteamNetworkingSocketsDebugOutputType_Verbose, [](ESteamNetworkingSocketsDebugOutputType, const char* t) { Say(std::string("library ") + t); });
    SteamNetworkingUtils()->SetGlobalConfigValueInt32(k_ESteamNetworkingConfig_LogLevel_P2PRendezvous, k_ESteamNetworkingSocketsDebugOutputType_Verbose);
  }
  vnet::SetNoticeSink([](const std::string& s) { Say("notice " + s); });
  vnet::SetRefusedSink([](const std::string& s) { Say("refused " + s); });
  std::map<uint32_t, int> got;
  std::mutex mu;
  vnet::Listen(1000, [&](uint32_t from, uint16_t, const uint8_t*, size_t) { std::lock_guard lock(mu); ++got[from]; });
  cs::SetParts({{}, {}, [relay](const std::string&) { return relay; }});

  game::LaunchOptions launch;
  launch.room_server = argv[2];
  launch.net.mode = host ? vnet::Mode::kCodeHost : vnet::Mode::kCodeJoin;
  launch.net.name = name;
  launch.net.id_file = "peer_" + name + ".txt";
  launch.lobby = game::LobbyKind::kPrivate;
  if (!host && !room::ReadCode(argv[3], &launch.net.join)) return 2;
  std::string word, error;
  if (!cs::Start(launch, {"2.04", "", "0.1", ""}, &word, &error)) {
    Say("failed " + word + ": " + error);
    return 3;
  }
  Say("up " + cs::Look().code);

  std::atomic<int> command{0};
  std::thread([&] {
    char line[64];
    while (std::fgets(line, sizeof line, stdin)) command = line[0] == 'l' ? 1 : 2;
    command = 2;
  }).detach();

  std::string last_state;
  uint8_t packet[100] = {};
  for (int round = 0;; ++round, std::this_thread::sleep_for(std::chrono::milliseconds(50))) {
    if (command == 2) break;
    if (command == 1) command = 0, cs::RequestLeave(), Say("leaving");
    const uint32_t self = vnet::SelfAddress();
    std::string state = "state";
    for (const auto& m : vnet::Members()) {
      if (m.vaddr == self || !m.online) continue;
      vnet::Send(m.vaddr, 1000, 1000, packet, sizeof packet);
      state += " " + m.name + (m.direct ? "=direct" : "=over_host");
    }
    const auto room = cs::Look();
    state += std::string(" session=") + (vnet::InSession() ? "in" : "out") + " server=" + std::to_string(static_cast<int>(room.server)) +
             " word=" + (room.word.empty() ? "-" : room.word) + " why=" + (vnet::Failure().empty() ? "-" : vnet::Failure());
    if (state != last_state) Say(last_state = state);
    if (round % 40 == 0) {
      std::string text = "got";
      std::lock_guard lock(mu);
      for (const auto& m : vnet::Members()) if (m.vaddr != self) text += " " + m.name + "=" + std::to_string(std::exchange(got[m.vaddr], 0));
      Say(text + " ends_in=" + std::to_string(room.ends ? room.ends - std::time(nullptr) : 0));
    }
  }
  cs::Stop();
  Say("stopped");
  link::ShutdownGnsLibrary();
  std::_Exit(0);  // (a thread still waits in standard input, and Linux' exit would wait for that)
}
