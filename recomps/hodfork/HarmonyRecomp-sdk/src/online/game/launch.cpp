// OpenHoD online (F7.4): parses the one-start online options (launch.h).

#include "launch.h"

#include "test_gateway.h"

#include <cctype>
#include <cstdlib>

#include "../mesh/mesh.h"
#include "../room/code.h"
#include "../room/server.h"

namespace online::game {
namespace {

std::string Trim(std::string s) {
  while (!s.empty() && std::isspace(static_cast<unsigned char>(s.back()))) s.pop_back();
  size_t i = 0;
  while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i;
  return s.substr(i);
}

std::string Lower(std::string s) {
  for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

// "" -> `dflt`; true/false/1/0/yes/no -> the value; else false with an error.
bool ParseBool(const std::string& text, bool dflt, const char* what, bool* out, std::string* error) {
  const std::string v = Lower(Trim(text));
  if (v.empty()) {
    *out = dflt;
    return true;
  }
  if (v == "true" || v == "1" || v == "yes" || v == "on") {
    *out = true;
    return true;
  }
  if (v == "false" || v == "0" || v == "no" || v == "off") {
    *out = false;
    return true;
  }
  *error = std::string("hod.") + what + ": not true or false: " + text;
  return false;
}

bool AllDigits(const std::string& s) {
  if (s.empty()) return false;
  for (char c : s)
    if (!std::isdigit(static_cast<unsigned char>(c))) return false;
  return true;
}

}  // namespace

bool ParseIp4(const std::string& text, uint32_t* out) {
  uint32_t ip = 0;
  size_t at = 0;
  for (int part = 0; part < 4; ++part) {
    const size_t dot = part < 3 ? text.find('.', at) : text.size();
    if (dot == std::string::npos) return false;
    const std::string digits = text.substr(at, dot - at);
    if (digits.size() > 3 || !AllDigits(digits)) return false;
    const int v = std::atoi(digits.c_str());
    if (v > 255) return false;
    ip = ip << 8 | static_cast<uint32_t>(v);
    at = dot + 1;
  }
  *out = ip;
  return true;
}

const char* ModeName(vnet::Mode mode) {
  switch (mode) {
    case vnet::Mode::kIpHost: return "ip-host";
    case vnet::Mode::kIpJoin: return "ip-join";
    case vnet::Mode::kSteamHost: return "steam-host";
    case vnet::Mode::kSteamJoin: return "steam-join";
    case vnet::Mode::kCodeHost: return "code-host";
    case vnet::Mode::kCodeJoin: return "code-join";
    default: return "off";
  }
}

bool ParseLaunch(const LaunchArgs& args, const GetEnvFn& get_env, LaunchOptions* out, std::string* error,
                 const SavedOnline* saved) {
  if (saved && saved->only) {
    // (what isn't the choice itself still counts: where to listen, the address given out, the mod set's name)
    LaunchArgs rest;
    rest.online = "saved";
    rest.listen = args.listen;
    rest.roomserver = args.roomserver;
    SavedOnline choice = *saved;
    choice.only = false;
    const GetEnvFn env = [&](const char* name) {
      const std::string n = name;
      return get_env && (n == "HOD_LISTEN" || n == "HOD_ADVERTISE" || n == "HOD_MODSET" || n == "HOD_ROOM_SERVER") ? get_env(name) : std::string();
    };
    return ParseLaunch(rest, env, out, error, &choice);
  }
  *out = LaunchOptions{};
  std::string ignored;
  if (!error) error = &ignored;
  auto pick = [&](const std::string& arg, const char* env) {
    std::string v = Trim(arg);
    if (!v.empty()) {
      out->from_command_line = true;
      return v;
    }
    return env && get_env ? Trim(get_env(env)) : std::string();
  };
  std::string mode = Lower(pick(args.online, "HOD_ONLINE"));
  const std::string join = pick(args.join, "HOD_JOIN");
  std::string port = pick(args.port, "HOD_PORT");
  std::string name = pick(args.name, "HOD_NAME");
  std::string upnp = pick(args.upnp, nullptr);
  std::string ipjoin = pick(args.ipjoin, nullptr);
  std::string lobby = Lower(pick(args.lobby, nullptr));

  const bool nothing_said = mode.empty() && join.empty() && port.empty() && name.empty() && upnp.empty() &&
                            ipjoin.empty() && lobby.empty();
  if (saved && (mode == "saved" || (nothing_said && saved->plain_start))) {
    out->from_command_line = false;
    out->from_saved = true;
    mode = saved->play == "steam" ? "steam-host" : saved->play == "direct" ? "ip-host" : saved->play == "code" ? "code-host" : "off";
    lobby = saved->who;
    ipjoin = saved->direct_too ? "true" : "false";
    upnp = saved->router ? "true" : "false";
    port = Trim(saved->port);
    name = Trim(saved->name);
  } else if (saved && !Trim(args.online).empty()) {
    // One start's own choice (the Mod Loader, Discord's Join) is a whole one: only a port or name it doesn't give is the
    // player's saved one. A start by the HOD_* variables takes nothing.
    if (port.empty()) port = Trim(saved->port);
    if (name.empty()) name = Trim(saved->name);
  }

  // (not pick(): with the HOD_* variables, a kit's --hod.listen must not turn on what a Mod Loader start turns on)
  std::string listen = Trim(args.listen);
  if (listen.empty() && get_env) listen = Trim(get_env("HOD_LISTEN"));

  auto& n = out->net;
  if (mode.empty() || mode == "off") {
    n.mode = vnet::Mode::kOff;
    return true;
  }
  if (mode == "ip-host") n.mode = vnet::Mode::kIpHost;
  else if (mode == "ip-join") n.mode = vnet::Mode::kIpJoin;
  else if (mode == "steam-host") n.mode = vnet::Mode::kSteamHost;
  else if (mode == "steam-join") n.mode = vnet::Mode::kSteamJoin;
  else if (mode == "code-host") n.mode = vnet::Mode::kCodeHost;
  else if (mode == "code-join") n.mode = vnet::Mode::kCodeJoin;
  else {
    *error = "hod.online: not off, code-host, code-join, steam-host, steam-join, ip-host or ip-join: " + mode;
    return false;
  }

  if (!port.empty()) {
    char* end = nullptr;
    unsigned long v = std::strtoul(port.c_str(), &end, 10);
    if (!AllDigits(port) || v == 0 || v > 65535) {
      *error = "hod.port: not a port (1-65535): " + port;
      return false;
    }
    n.port = static_cast<uint16_t>(v);
  }

  n.join = join;
  if (n.mode == vnet::Mode::kIpJoin) {
    std::string address, key;
    if (!mesh::ParseJoinString(join, &address, &key)) {
      *error = "hod.join: not a join string (ip:port#KEY): " + join;
      return false;
    }
  } else if (n.mode == vnet::Mode::kSteamJoin) {
    std::string id = join;
    if (id.rfind("steam:", 0) == 0) id = id.substr(6);
    if (!AllDigits(id) || std::strtoull(id.c_str(), nullptr, 10) == 0) {
      *error = "hod.join: not a Steam lobby id: " + join;
      return false;
    }
    n.join = id;
  } else if (n.mode == vnet::Mode::kCodeJoin) {
    if (!room::ReadCode(join, &n.join)) {
      *error = "hod.join: not a room code (K7QM-4XTR-9BHD)";  // (never the text itself: it may be a code with one wrong sign)
      return false;
    }
  } else {
    n.join.clear();  // hosts join nobody
  }

  n.name = name;  // Steam modes use the persona name (steam_session.cpp), or the player's own when that is what is saved
  if (saved && (out->from_saved || !Trim(args.online).empty())) {
    if (saved->name_from == "own") out->steam_name = Trim(saved->name);
    out->steam_direct = saved->steam_direct && (n.mode == vnet::Mode::kSteamHost || n.mode == vnet::Mode::kSteamJoin);
  }
  if (get_env) {
    n.advertise = Trim(get_env("HOD_ADVERTISE"));
    n.modset = Trim(get_env("HOD_MODSET"));
  }

  if (vnet::IsCode(n.mode)) {
    // (whoever has the code comes in: a room by code can't know who is a friend. So Discord is told of it only on the player's word)
    if (saved && (out->from_saved || !Trim(args.online).empty())) out->code_discord = saved->code_discord;
    n.advertise.clear();  // (no address of ours goes anywhere)
    out->room_server = room::kRoomServer;
    std::string other = Trim(args.roomserver);
    if (other.empty() && get_env) other = Trim(get_env("HOD_ROOM_SERVER"));
    if (!other.empty()) {
      if (!room::GoodServerAddress(other)) {
        *error = "hod.roomserver: not https://<name>, nor http://127.0.0.1:<port>";
        return false;
      }
      out->room_server = other;
    }
  }

  const bool host = n.mode == vnet::Mode::kIpHost || n.mode == vnet::Mode::kSteamHost;
  if (!ParseBool(ipjoin, false, "ipjoin", &out->ipjoin, error)) return false;
  if (n.mode != vnet::Mode::kSteamHost) out->ipjoin = false;  // only a Steam host takes IP joiners besides
  // The router's port (PCP, NAT-PMP, UPnP) only where we listen on IP: an IP host or joiner, or a Steam host with IP joiners. Hosts default to on.
  const bool listens_ip = n.mode == vnet::Mode::kIpHost || n.mode == vnet::Mode::kIpJoin || out->ipjoin;
  // (0.0.0.0: every interface, as when not given. A start on Steam alone has no use for it: a bad one doesn't stop that)
  if (listens_ip && !listen.empty() && !ParseIp4(listen, &out->listen_ip4)) {
    *error = "hod.listen: not an IPv4 address (a.b.c.d): " + listen;
    return false;
  }
  // Default on for hosts started by the Mod Loader (command line); off for a start from the HOD_* test variables,
  // so a Game-sense kit never touches the router.
  if (!ParseBool(upnp, host && out->from_command_line, "upnp", &out->upnp, error)) return false;
  // (on 127.x.x.x only a kit's stand-in router can be asked: test_gateway.h)
  if (!listens_ip || (IsLoopbackIp4(out->listen_ip4) && !(get_env && ParseTestGateway(get_env("HOD_TEST_GATEWAY"))))) out->upnp = false;

  if (lobby.empty() || lobby == "friends") out->lobby = LobbyKind::kFriends;
  else if (lobby == "private") out->lobby = LobbyKind::kPrivate;
  else if (lobby == "public") out->lobby = LobbyKind::kPublic;
  else {
    *error = "hod.lobby: not friends, private or public: " + lobby;
    return false;
  }
  return true;
}

}  // namespace online::game
