// OpenHoD online: how this start stands, for the game's Online page (src/online_page.h, HoD Tools
// OPENHOD_ONLINE_PAGE.md §3) and the Mod Loader's pipe. Any thread.
//
// No SDK headers.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "launch.h"

namespace online::game {

struct NowMember {
  enum class Way : uint8_t { kUnknown, kSteam, kSteamRelay, kDirect, kThroughHost, kCloud };  // kCloud: over Cloudflare's relay (a room by code)
  std::string name;
  bool self = false, host = false;
  Way way = Way::kUnknown;
  int ping_ms = -1;     // -1: unknown
  float loss = -1.f;    // 0-1; -1: unknown
};

struct Now {
  enum class State : uint8_t {
    kOff,        // this start is offline
    kStarting,
    kOpen,       // our room is open, nobody else is in it
    kIn,         // in a room with others, ours or another player's
    kJoining,
    kFailed,     // it did not start, or it ended: `why`
    kLeft,       // the player left
  };
  // A room by code: how our line to the room server stands. A game goes on without it, but nobody new can come.
  enum class Server : uint8_t { kNone, kOk, kAway, kLimit };  // kLimit: it gives no more passes, the game ends at `ends`
  State state = State::kOff;
  std::string why;
  bool host = false, steam = false;
  bool code = false;         // a room by code
  bool by_starter = false;   // the starter (the Mod Loader, Discord, a kit) chose this, not the saved settings
  bool takes_direct = false; // direct joiners can come
  bool lan_only = false;     // the join string has the LAN address: the router forwards nothing
  uint16_t port = 0;
  uint16_t outside_port = 0; // the router's port that leads to ours, when it opened one
  LobbyKind who = LobbyKind::kFriends;  // a Steam host's room
  std::string join;          // the direct code (only a host has it), or the room code, K7QM-4XTR-9BHD (a guest has it, too)
  uint64_t lobby = 0;        // the Steam room's number
  // A room by code (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §6 in the HoD Tools repo):
  std::string word;          // why it failed, or a warning while it runs (room/code.h, word::); `why` says it in English
  int64_t until = 0;         // the word's end: from when on it may work again (unix seconds, 0 = unknown)
  int64_t ends = 0;          // when the relay's last pass runs out if no new one comes (unix seconds, 0 = no pass yet)
  Server server = Server::kNone;
  bool ending = false;       // two tries for a new pass failed: without one the game ends at `ends`, and `word` says why
  std::vector<NowMember> members;  // those online, ourselves too
};

Now Look();

// A Steam host: who can join from now on. False when this start hosts no Steam room.
bool SetWho(LobbyKind who);

}  // namespace online::game
