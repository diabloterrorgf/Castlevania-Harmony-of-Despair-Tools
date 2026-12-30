// OpenHoD online: our side of the talk with the room server (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §4 in the HoD Tools
// repo): opening or joining a room, passing bytes between members, the relay's passes, and coming back after the line broke.
// It knows nothing of the key: door.h does. No SDK, no clock of its own; one thread drives it.
#pragma once

#include <cstdint>
#include <deque>
#include <memory>
#include <random>
#include <set>
#include <string>
#include <vector>

#include "message.h"
#include "socket.h"

namespace online::room {

struct ClientEvent {
  enum class Type : uint8_t {
    kOpened,    // we host: `room`, `member`
    kWaiting,   // we knocked: `member`
    kKnock,     // host: `member` is at the door
    kAdmitted,  // the host let us in: `members`
    kJoined,    // `member` is inside
    kMessage,   // `data` from `member`
    kPass,      // `pass`: the first or a new one
    kGone,      // `member` left for good
    kRefused,   // a request of ours was refused: `word`, `until`, `retry_s`; the line stays
    kAway,      // the line to the server broke: the client comes back by itself
    kBack,      // ... and is back: `members` = who is inside now (none: the server didn't say)
    kFailed,    // it is over: `word`, `until`, `retry_s`, `host_protocol`. The last event.
  };
  Type type = Type::kFailed;
  MemberId member = 0;
  std::string room;
  std::vector<MemberId> members;
  Bytes data;
  Pass pass;
  std::string word;
  int64_t until = 0;
  int retry_s = 0;
  int host_protocol = 0;
};

class Client {
 public:
  Client(Connector connect, std::string server, int protocol);

  // One of the two, once.
  void Open();
  void Join(const std::string& room_number);

  // Call often. now_ms: a steady clock, never 0.
  void Poll(uint64_t now_ms, std::vector<ClientEvent>* events);

  // Bytes for a member. False: too long, or no line to the server right now (what is sent here is repeated by whoever needs it).
  bool SendTo(MemberId member, const Bytes& data);
  // The host's. They wait while the line is broken.
  void Admit(MemberId member);
  void Refuse(MemberId member, const std::string& word);
  void Remove(MemberId member, const std::string& word);
  // Leaves; for the host it ends the room. Nothing more happens then.
  void Bye();

  bool Connected() const { return phase_ == Phase::kUp; }
  // Nobody else is inside, as far as the server said. Then no new pass is asked for: nobody could use it.
  bool Alone() const { return others_.empty(); }
  MemberId Self() const { return self_; }
  const std::string& Room() const { return room_; }

 private:
  enum class Phase : uint8_t { kIdle, kConnecting, kUp, kWaiting, kOver };

  void Connect(uint64_t now_ms);
  void Lost(uint64_t now_ms, int retry_s, std::vector<ClientEvent>* events);
  void Fail(const std::string& word, int64_t until, int retry_s, int host_protocol, std::vector<ClientEvent>* events);
  bool Read(const std::string& text, uint64_t now_ms, std::vector<ClientEvent>* events);
  void Command(std::string text);
  void Flush();

  Connector connect_;
  std::string server_;
  int protocol_;
  std::unique_ptr<Socket> socket_;
  Phase phase_ = Phase::kIdle;
  std::string first_path_;   // of the first connection; later ones resume
  std::string room_, resume_;
  MemberId self_ = 0;
  bool admitted_ = false;
  std::set<MemberId> others_;  // who else is inside, those with a broken line too
  bool away_said_ = false;
  bool moved_ = false;       // the server named another address, and we are there
  int tries_ = 0;            // since the line broke
  uint64_t next_try_ = 0;
  uint64_t opened_at_ = 0;   // when the running connection was begun
  uint64_t ping_at_ = 0, pong_by_ = 0;  // (pong_by_: 0 = no answer owed)
  uint64_t renew_at_ = 0;    // 0: no pass to renew
  uint64_t renew_ms_ = 0;    // how long after a pass the next is due
  int faults_ = 0;           // of this connection
  bool renew_asked_ = false;
  bool passed_ = false;      // we had a pass
  bool pass_due_ = false;    // one is on its way to us, or was when the line broke
  bool pass_may_come_ = false;  // the server may send one unasked: to the host with somebody it lets in, or late after a refusal
  std::deque<std::string> commands_;
  std::minstd_rand rng_{std::random_device{}()};
};

}  // namespace online::room
