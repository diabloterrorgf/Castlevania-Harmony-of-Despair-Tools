// OpenHoD online: the link of a code room: Valve's library (as direct play), but every connection goes through Cloudflare's
// relay, and the messages that set it up go through the room server (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §6 in the HoD
// Tools repo). No player's address reaches another player: the library may use relay places only, and our patch
// (gns-relay-only.patch) keeps it from answering anything that doesn't come from the relay. A connection that isn't relayed all
// the same is closed.
//
// Addresses are "code:<member number>", for Connect() and in Info::remote. The part of it that is in link_gns.cpp.
#pragma once

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "link.h"

namespace online::link {

// The description of a kClosed event of a connection that found no place at the relay (room/code.h, word::kRelayUnreachable).
inline constexpr char kNoRelayPlace[] = "relay_unreachable";

class CodeLink : public Link {
 public:
  struct Signal {
    uint16_t to = 0;
    std::vector<uint8_t> data;
  };
  // The relay for every open and later connection: "a.b.c.d:port" (a number: the library would look a name up while it holds
  // its own lock), and the pass. Again with each new pass: the open connections take it over without a break.
  virtual void SetRelay(const std::string& address, const std::string& user, const std::string& password) = 0;
  // What the library wants another member to get, since the last call; and what one sent (already known to be from that member).
  virtual void TakeSignals(std::vector<Signal>* out) = 0;
  virtual void OnSignal(uint16_t from, const std::vector<uint8_t>& data) = 0;
  // What the library said since the last call that is worth a line in the log: that a link which broke in one direction builds its
  // way through the relay anew (our patch of the library; no address is in it).
  virtual void TakeLines(std::vector<std::string>* out) { out->clear(); }
};

// `self`: our number in the room. One at a time in a process, and no other GNS link beside it: the library has one name for
// itself, which this sets (and which ends all its connections).
std::unique_ptr<CodeLink> CreateCodeLink(uint16_t self, std::string* error);

}  // namespace online::link
