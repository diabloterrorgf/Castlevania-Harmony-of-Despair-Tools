// OpenHoD online (F7.4): the one-start online options (docs/research/F7_ONLINE.md §8, §9 in the HoD Tools repo).
//
// The Mod Loader passes them on the command line, never saved: --hod.online=off|steam-host|steam-join|ip-host|
// ip-join|code-host|code-join, --hod.join=<steam lobby id>|<ip:port#key>|<room code>, --hod.port=<n>, --hod.upnp=true|false, --hod.name=<name>,
// --hod.ipjoin=true|false, --hod.lobby=friends|private|public, --hod.listen=<IPv4 address of this PC>. They are settings of the "hod" scope (src/settings.h,
// no_save), so REX_HOD_ONLINE etc. work too. A value not given falls back to the F7.2 test variable (HOD_ONLINE,
// HOD_JOIN, HOD_PORT, HOD_NAME, HOD_LISTEN), which Game-sense kits still use. HOD_ADVERTISE and HOD_MODSET stay variables.
//
// A start that says nothing of these takes the player's saved choice, the online.* settings of the game's Online page
// (SavedOnline, HoD Tools OPENHOD_ONLINE_PAGE.md §4): it can only open a room, never join one. --hod.online=off (or
// HOD_ONLINE=off) keeps a start offline whatever is saved; "saved" asks for the saved choice in a start that would not take
// it (a test of the page).
//
// No SDK headers: unit-tested natively (src/online/tests/test_launch.cpp).
#pragma once

#include <cstdint>
#include <functional>
#include <string>

#include "vnet.h"

namespace online::game {

// The raw texts of the hod.* settings; "" = not given.
struct LaunchArgs {
  std::string online, join, port, upnp, name, ipjoin, lobby, listen, roomserver;
};

enum class LobbyKind : uint8_t { kFriends, kPrivate, kPublic };

// The saved online.* settings (src/settings.h), as the Online page and the Mod Loader write them.
struct SavedOnline {
  std::string play;       // "off", "code", "steam" or "direct"
  std::string who;        // "friends", "private" or "public": a Steam room
  std::string name_from;  // "steam" or "own": the name in Steam rooms
  std::string name;       // the player's own
  std::string port;       // "" = the default
  bool steam_direct = false;  // online.steam_direct: also straight to players who allow it, not only through the relays
  bool code_discord = false;  // harmony.discord_codes: Discord offers Join for our room by code
  bool direct_too = false;  // a Steam room that takes direct joiners, too
  bool router = true;       // ask the router for the port
  bool plain_start = false;  // a start that says nothing about online takes `play` (never a test's or a direct play)
  bool only = false;         // "Restart now" on the page: what this process was started with doesn't count any more
};

struct LaunchOptions {
  vnet::Options net;          // mode, join, port, name, advertise, modset
  bool upnp = false;          // ask the router for a port mapping (hosts: on unless --hod.upnp=false)
  bool ipjoin = false;        // a Steam host that also listens on IP (--hod.ipjoin=true)
  LobbyKind lobby = LobbyKind::kFriends;
  // The only address that takes IP joiners, host byte order; 0 = every interface, or a start that takes none. With a 127.x.x.x address only games
  // on this PC can join: no UPnP, no LAN address in the join string, no "forward the port" notice.
  uint32_t listen_ip4 = 0;
  bool from_command_line = false;  // a hod.* setting besides hod.listen was given (else the HOD_* variables, or nothing)
  bool from_saved = false;         // the mode is the player's saved one
  // A Steam start may connect straight to players who allow it too (they see this PC's address). Only the player's own word
  // turns it on: never a start by the HOD_* variables.
  bool steam_direct = false;
  bool code_discord = false;       // Discord offers Join for our room by code: only on the player's own word
  std::string room_server;         // a code room's server, room/server.h ("": there is none yet)
  std::string steam_name;          // the player's own name for a Steam game; "" = the Steam name
  // Started by the player, by either way (not by the HOD_* variables): the join string has the LAN address when the router
  // gave none, and the player hears that the port needs forwarding.
  bool ByPlayer() const { return from_command_line || from_saved; }
};

using GetEnvFn = std::function<std::string(const char*)>;

// False with `error` on a bad value (the start then plays offline and says why). Mode off: true, net.mode kOff.
bool ParseLaunch(const LaunchArgs& args, const GetEnvFn& get_env, LaunchOptions* out, std::string* error,
                 const SavedOnline* saved = nullptr);

// "a.b.c.d" in host byte order. False when it is not such an address.
bool ParseIp4(const std::string& text, uint32_t* out);
inline bool IsLoopbackIp4(uint32_t ip4) { return ip4 >> 24 == 127; }

const char* ModeName(vnet::Mode mode);  // "off", "ip-host", ... as on the command line

}  // namespace online::game
