// OpenHoD online: a room by code, over Cloudflare's relay (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md in the HoD Tools repo).
//
// As steam_session.h: this module owns a thread that is also the online pump. It asks our room server for a room (or knocks at
// one), proves the key, starts vnet with a code link and then keeps the line to the server, the relay's passes and the links
// going until Stop(). No player's address reaches another player, and nothing falls back to another kind of play by itself.
#pragma once

#include <cstdint>
#include <functional>
#include <memory>
#include <string>

#include "../link/link_code.h"
#include "../mesh/mesh.h"
#include "../room/socket.h"
#include "launch.h"
#include "now.h"

namespace online::game::code_session {

// Blocks until online is up (host: the room stands; joiner: the host let us in and the mesh is joining) or failed; `word` then
// says why for the pages (room/code.h), `error` in English.
bool Start(const LaunchOptions& launch, const mesh::Admission& admission, std::string* word, std::string* error);
void Stop();
void RequestLeave();

struct Status {
  std::string code;            // as it is shown; "" while there is none
  std::string word;            // a failure or a warning ("" = none)
  int64_t until = 0, ends = 0; // unix seconds (now.h)
  Now::Server server = Now::Server::kNone;
  bool ending = false;         // no new pass came: the game ends at `ends` (now.h)
  // For Discord's Join: the host's room takes players and the player lets Discord offer it (harmony.discord_codes); and the room's name there (never made from the code).
  // Guests don't offer Join: that is the host's to say.
  bool open = false;
  uint64_t party = 0;
};
Status Look();

// For tests: other parts than the real ones (an empty one stays the real one). Before Start.
struct Parts {
  room::Connector connect;
  std::function<std::unique_ptr<link::CodeLink>(uint16_t self, std::string* error)> link;
  std::function<std::string(const std::string& host)> resolve;  // a name -> "a.b.c.d", "" = no answer; on a thread of its own
  int late_ms = 0;  // how long after a pass's renewal is due the game counts as ending (0: the real time)
};
void SetParts(Parts parts);

}  // namespace online::game::code_session
