// OpenHoD online (F7.4): the one-start online options (launch.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <map>
#include <string>

#include "../game/launch.h"

using namespace online;
using online::game::LaunchArgs;
using online::game::LaunchOptions;
using online::game::LobbyKind;
using online::game::ParseLaunch;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static const char* kKey = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";  // 26 base32 characters, as MakeJoinKey makes

int main() {
  std::map<std::string, std::string> env;
  auto get_env = [&](const char* n) {
    auto it = env.find(n);
    return it == env.end() ? std::string() : it->second;
  };
  LaunchOptions o;
  std::string err;

  // Nothing given: off.
  CHECK(ParseLaunch({}, get_env, &o, &err) && o.net.mode == vnet::Mode::kOff && !o.from_command_line);
  CHECK(ParseLaunch({"off"}, get_env, &o, &err) && o.net.mode == vnet::Mode::kOff);

  // IP host from the command line: UPnP on by default, default port, no join.
  LaunchArgs a;
  a.online = "ip-host";
  a.name = "Alucard";
  CHECK(ParseLaunch(a, get_env, &o, &err));
  CHECK(o.net.mode == vnet::Mode::kIpHost && o.upnp && o.net.port == 47661 && o.net.name == "Alucard" &&
        o.from_command_line && !o.ipjoin && o.net.join.empty());
  a.upnp = "false";
  CHECK(ParseLaunch(a, get_env, &o, &err) && !o.upnp);
  a.upnp = "maybe";
  CHECK(!ParseLaunch(a, get_env, &o, &err) && err.find("hod.upnp") != std::string::npos);

  // A room by code: no port, no router, no address; the code in any spelling, kept plain.
  a = {};
  a.online = "code-join", a.join = " k7qm-4xtr 9bhd ", a.upnp = "true", a.ipjoin = "true", a.listen = "not an address", a.name = "Alucard";
  env["HOD_ADVERTISE"] = "203.0.113.9";
  CHECK(ParseLaunch(a, get_env, &o, &err));
  CHECK(o.net.mode == vnet::Mode::kCodeJoin && o.net.join == "K7QM4XTR9BHD" && !o.upnp && !o.ipjoin && o.listen_ip4 == 0 && o.net.advertise.empty() &&
        o.net.name == "Alucard");
  env.clear();
  a.join = "Z7QM-4XTR-9BH";
  CHECK(!ParseLaunch(a, get_env, &o, &err) && err.find("room code") != std::string::npos && err.find(a.join) == std::string::npos);
  a = {};
  a.online = "code-host", a.join = "K7QM-4XTR-9BHD", a.lobby = "private";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.net.mode == vnet::Mode::kCodeHost && o.net.join.empty() && !o.upnp && o.lobby == LobbyKind::kPrivate);
  env["HOD_ROOM_SERVER"] = "http://127.0.0.1:8787";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.room_server == "http://127.0.0.1:8787");
  a.roomserver = "https://rooms.example.org";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.room_server == "https://rooms.example.org");
  a.roomserver = "http://rooms.example.org";
  CHECK(!ParseLaunch(a, get_env, &o, &err) && err.find("hod.roomserver") != std::string::npos);
  env.clear();
  {
    game::SavedOnline saved;
    saved.play = "code", saved.plain_start = true, saved.who = "public", saved.name = "Maria", saved.router = true, saved.direct_too = true;
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kCodeHost && o.from_saved && !o.upnp && !o.ipjoin && o.net.name == "Maria" &&
          o.lobby == LobbyKind::kPublic && !o.code_discord);
    saved.code_discord = true;
    CHECK(ParseLaunch({"code-host"}, get_env, &o, &err, &saved) && o.code_discord);
  }
  CHECK(std::string(game::ModeName(vnet::Mode::kCodeHost)) == "code-host" && std::string(game::ModeName(vnet::Mode::kCodeJoin)) == "code-join");

  // IP join: the join string is checked; a joiner maps its port only when asked.
  a = {};
  a.online = "ip-join";
  a.join = std::string("127.0.0.1:47661#") + kKey;
  a.port = "47663";
  CHECK(ParseLaunch(a, get_env, &o, &err));
  CHECK(o.net.mode == vnet::Mode::kIpJoin && o.net.port == 47663 && !o.upnp && o.net.join == a.join);
  a.upnp = "true";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.upnp);
  a.join = "127.0.0.1:47661";
  CHECK(!ParseLaunch(a, get_env, &o, &err) && err.find("hod.join") != std::string::npos);
  a.join = std::string("127.0.0.1:47661#") + kKey;
  a.port = "70000";
  CHECK(!ParseLaunch(a, get_env, &o, &err) && err.find("hod.port") != std::string::npos);
  a.port = "12x";
  CHECK(!ParseLaunch(a, get_env, &o, &err));

  // Steam host: IP joiners only with ipjoin; UPnP only then.
  a = {};
  a.online = "steam-host";
  CHECK(ParseLaunch(a, get_env, &o, &err));
  CHECK(o.net.mode == vnet::Mode::kSteamHost && !o.ipjoin && !o.upnp && o.lobby == LobbyKind::kFriends);
  a.ipjoin = "true";
  a.lobby = "public";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.ipjoin && o.upnp && o.lobby == LobbyKind::kPublic);
  a.lobby = "everyone";
  CHECK(!ParseLaunch(a, get_env, &o, &err) && err.find("hod.lobby") != std::string::npos);

  // Steam join: a lobby id ("steam:" prefix allowed); ipjoin means nothing for a joiner.
  a = {};
  a.online = "steam-join";
  a.join = "steam:109775241234567890";
  a.ipjoin = "true";
  CHECK(ParseLaunch(a, get_env, &o, &err));
  CHECK(o.net.mode == vnet::Mode::kSteamJoin && o.net.join == "109775241234567890" && !o.ipjoin && !o.upnp);
  a.join = "not-a-lobby";
  CHECK(!ParseLaunch(a, get_env, &o, &err));

  CHECK(!ParseLaunch({"lan-party"}, get_env, &o, &err) && err.find("hod.online") != std::string::npos);

  // The F7.2 test variables (Game-sense kits): used when nothing is on the command line; UPnP stays off there.
  env["HOD_ONLINE"] = "ip-host";
  env["HOD_PORT"] = "47700";
  env["HOD_NAME"] = "Kit";
  env["HOD_ADVERTISE"] = "192.168.1.5";
  env["HOD_MODSET"] = "abc";
  CHECK(ParseLaunch({}, get_env, &o, &err));
  CHECK(o.net.mode == vnet::Mode::kIpHost && o.net.port == 47700 && o.net.name == "Kit" && !o.upnp &&
        !o.from_command_line && o.net.advertise == "192.168.1.5" && o.net.modset == "abc");
  // The command line wins over a variable, field by field.
  a = {};
  a.online = "ip-join";
  a.join = std::string("10.0.0.2:47661#") + kKey;
  CHECK(ParseLaunch(a, get_env, &o, &err));
  CHECK(o.net.mode == vnet::Mode::kIpJoin && o.net.port == 47700 && o.from_command_line);

  // The listen address: every interface unless given; on 127.x.x.x no UPnP, also when asked for.
  env.clear();
  a = {};
  a.online = "ip-host";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.listen_ip4 == 0 && o.upnp);
  a.listen = " 127.0.0.1 ";
  a.upnp = "true";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.listen_ip4 == 0x7F000001 && !o.upnp);
  env["HOD_TEST_GATEWAY"] = "127.0.0.1:5351";  // (a kit's stand-in router: asked there, too)
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.listen_ip4 == 0x7F000001 && o.upnp);
  CHECK(ParseLaunch(a, nullptr, &o, &err) && !o.upnp);  // (no variables at all)
  for (const char* bad : {"", "127.0.0.1", "127.0.0.1:", "127.0.0.1:0", "192.168.1.1:5351", "127.0.0.1:5351x", "127.0.0:5351", "127.0.0.1:70000"}) {
    env["HOD_TEST_GATEWAY"] = bad;  // (never a way to the real router)
    CHECK(ParseLaunch(a, get_env, &o, &err) && !o.upnp);
  }
  env.clear();
  a.listen = "192.168.1.5";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.listen_ip4 == 0xC0A80105 && o.upnp);
  a.listen = "0.0.0.0";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.listen_ip4 == 0);
  for (const char* bad : {"localhost", "::1", "127.0.0", "127.0.0.1.1", "127.0.0.256", "127..0.1", "127.0.0.1:5", "0x7F.0.0.1"}) {
    a.listen = bad;
    err.clear();
    CHECK(!ParseLaunch(a, get_env, &o, &err) && err.find("hod.listen") != std::string::npos);
  }
  // A Steam host with IP joiners, and a joiner, take it too.
  a = {};
  a.online = "steam-host";
  a.ipjoin = "true";
  a.listen = "127.0.0.1";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.ipjoin && o.listen_ip4 == 0x7F000001 && !o.upnp);
  a = {};
  a.online = "ip-join";
  a.join = std::string("127.0.0.1:47661#") + kKey;
  a.listen = "127.0.0.1";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.listen_ip4 == 0x7F000001);
  // Steam alone never listens on IP: a bad address doesn't stop it. With IP joiners it does.
  a = {};
  a.online = "steam-host";
  a.listen = "localhost";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.net.mode == vnet::Mode::kSteamHost && o.listen_ip4 == 0);
  a.ipjoin = "true";
  CHECK(!ParseLaunch(a, get_env, &o, &err) && err.find("hod.listen") != std::string::npos);
  a = {};
  a.online = "steam-join";
  a.join = "109775240000000001";
  a.listen = "localhost";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.net.mode == vnet::Mode::kSteamJoin && o.listen_ip4 == 0);
  // The variable; --hod.listen beside HOD_* variables does not make it a command-line start (UPnP stays off).
  env["HOD_ONLINE"] = "ip-host";
  env["HOD_LISTEN"] = "127.0.0.1";
  CHECK(ParseLaunch({}, get_env, &o, &err) && o.listen_ip4 == 0x7F000001);
  a = {};
  a.listen = "192.168.1.5";
  CHECK(ParseLaunch(a, get_env, &o, &err) && o.listen_ip4 == 0xC0A80105 && !o.from_command_line && !o.upnp);

  CHECK(std::string(online::game::ModeName(vnet::Mode::kSteamJoin)) == "steam-join");

  // The player's saved choice (the Online page): only a start that says nothing at all goes by it.
  {
    env.clear();
    online::game::SavedOnline saved;
    saved.play = "steam", saved.who = "public", saved.name_from = "own", saved.name = "Owl", saved.port = "50000";
    saved.direct_too = true, saved.plain_start = true;
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved));
    CHECK(o.net.mode == vnet::Mode::kSteamHost && o.from_saved && !o.from_command_line && o.ByPlayer() && o.ipjoin && o.upnp &&
          o.net.port == 50000 && o.lobby == LobbyKind::kPublic && o.steam_name == "Owl");
    saved.direct_too = false;
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && !o.ipjoin && !o.upnp);
    saved.name_from = "steam";
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.steam_name.empty());
    saved.play = "direct";
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kIpHost && o.upnp && o.net.name == "Owl");
    saved.router = false;
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && !o.upnp);
    a = {};
    a.listen = "127.0.0.1";  // (where to listen is no choice of a mode)
    CHECK(ParseLaunch(a, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kIpHost && o.listen_ip4 == 0x7F000001);
    saved.router = true;

    // Off by one word, from either side; a test's or a direct play's start never takes it
    CHECK(ParseLaunch({"off"}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kOff);
    env["HOD_ONLINE"] = "off";
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kOff);
    env.clear();
    for (const char* one : {"HOD_JOIN", "HOD_PORT", "HOD_NAME"}) {
      env[one] = "47700";
      CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kOff);
      env.clear();
    }
    saved.plain_start = false;
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kOff && !o.from_saved);
    CHECK(ParseLaunch({"saved"}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kIpHost && o.from_saved);  // (asked for)
    CHECK(!ParseLaunch({"saved"}, get_env, &o, &err));
    saved.plain_start = true;
    saved.play = "off";
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kOff);

    // One start's own choice is a whole one: from the saved settings only the name and the port it doesn't give
    saved.play = "steam", saved.name_from = "own", saved.direct_too = true, saved.who = "public";
    CHECK(ParseLaunch({"steam-host"}, get_env, &o, &err, &saved));
    CHECK(o.net.mode == vnet::Mode::kSteamHost && !o.from_saved && !o.ipjoin && !o.upnp && o.lobby == LobbyKind::kFriends &&
          o.steam_name == "Owl" && o.net.port == 50000);
    a = {};
    a.online = "ip-host", a.name = "Bat", a.port = "47701";
    CHECK(ParseLaunch(a, get_env, &o, &err, &saved) && o.net.name == "Bat" && o.net.port == 47701);
    // The Steam route is the player's for each Steam start, and for no other
    CHECK(ParseLaunch({"steam-host"}, get_env, &o, &err, &saved) && !o.steam_direct);
    saved.steam_direct = true;
    CHECK(ParseLaunch({"steam-host"}, get_env, &o, &err, &saved) && o.steam_direct);
    CHECK(ParseLaunch({"steam-join", "109775241234567890"}, get_env, &o, &err, &saved) && o.steam_direct);
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kSteamHost && o.steam_direct);
    CHECK(ParseLaunch({"ip-host"}, get_env, &o, &err, &saved) && !o.steam_direct);
    env["HOD_ONLINE"] = "steam-host";
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kSteamHost && !o.steam_direct);
    // The HOD_* variables take nothing
    env["HOD_ONLINE"] = "ip-host";
    CHECK(ParseLaunch({}, get_env, &o, &err, &saved));
    CHECK(o.net.mode == vnet::Mode::kIpHost && o.net.name.empty() && o.net.port == 47661 && !o.upnp && !o.ByPlayer() && o.steam_name.empty());

    // "Restart now": what the process was started with is over, but for where it listens and what it gives out
    saved.only = true, saved.plain_start = false, saved.play = "direct";
    env["HOD_ADVERTISE"] = "192.168.1.9";
    a = {};
    a.online = "steam-join", a.join = "109775241234567890", a.listen = "192.168.1.9";
    CHECK(ParseLaunch(a, get_env, &o, &err, &saved));
    CHECK(o.net.mode == vnet::Mode::kIpHost && o.from_saved && o.net.name == "Owl" && o.net.port == 50000 &&
          o.net.advertise == "192.168.1.9" && o.listen_ip4 == 0xC0A80109 && o.upnp);
    saved.play = "off";
    CHECK(ParseLaunch(a, get_env, &o, &err, &saved) && o.net.mode == vnet::Mode::kOff);
    env.clear();
  }

  if (g_failures) {
    std::printf("test_launch: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_launch: all passed\n");
  return 0;
}
