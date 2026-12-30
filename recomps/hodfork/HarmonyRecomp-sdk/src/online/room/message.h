// OpenHoD online: the room server's messages, read strictly (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §4 in the HoD Tools
// repo). Every limit on what the server or, through it, another player can send us is here and is looked at before anything of the
// message is used: client.h gets a message that is whole and in range, or none. Pure functions, no SDK.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

#include "base64.h"
#include "socket.h"

namespace online::room {

using MemberId = uint16_t;
constexpr MemberId kHostMember = 1;

// What lets us use the relay for a while.
struct Pass {
  std::string host;    // the relay's name
  uint16_t port = 0;
  std::string user, password;
  int ttl_s = 0, renew_s = 0;  // from its arrival
};

constexpr int kMaxDepth = 4;               // of the JSON: message, pass, urls, and one to spare
constexpr size_t kMaxListed = 32;          // members in a list: 6 play, and those whose line broke keep their place for 10 minutes
constexpr size_t kMaxData = 12000;         // signs of "d"
constexpr size_t kMaxPassText = 512;       // of a pass's name or word; of the relay's address: 255
constexpr int kMaxSeconds = 86400;         // ttl, renew, retry
constexpr int64_t kMaxUnix = 100000000000; // until

struct ServerMessage {
  enum class Type : uint8_t { kOpened, kWaiting, kResumed, kKnock, kAdmitted, kJoined, kGone, kMessage, kPass, kError, kClosed };
  Type type = Type::kClosed;
  MemberId member = 0;             // kOpened, kWaiting, kResumed: ours; kMessage: who sent it
  std::string room, resume;        // kOpened (both), kWaiting (resume)
  bool admitted = false;           // kResumed
  std::vector<MemberId> members;   // kAdmitted, kResumed: who is inside
  Bytes data;                      // kMessage
  Pass pass;                       // kAdmitted, kPass
  std::string word;                // kError, kClosed: one of code.h's words
  int64_t until = 0;
  int retry_s = 0;
};

enum class Reading : uint8_t {
  kGood,
  kUnknown,  // a whole message of a kind this build doesn't know (a newer server's): nothing to us
  kBadData,  // whole, but the bytes a member wants us to get aren't base64: that member's fault, not the server's
  kBroken,   // too long, too deep, not JSON, a part missing, of the wrong type or out of range
};
Reading ReadServerMessage(std::string_view text, ServerMessage* out);

// Whether the brackets of a JSON text go no deeper than `most` (those inside texts don't count).
bool ShallowEnough(std::string_view text, int most);

// A word of the interface's table; any other one becomes "down".
std::string KnownWord(const std::string& w);

// The refusal of a connection (its HTTP headers), brought into range.
void CheckRefusal(SocketEvent* e);

}  // namespace online::room
