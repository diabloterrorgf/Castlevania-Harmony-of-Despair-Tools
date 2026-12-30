// OpenHoD online: a code room as the game sees it: client.h's talk with the server, and on top of it the proof of the key and
// the sealing of all that the members tell each other through the server (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §5 in the
// HoD Tools repo). The server learns neither the key nor what is said. No SDK; one thread drives it.
#pragma once

#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <vector>

#include "client.h"
#include "seal.h"

namespace online::room {

// The steps of §5 that both sides have to do alike (door.cpp; test_seal.cpp has another program's answers for them).
namespace steps {
seal::Key Generator(const std::string& plain_code);
seal::Key SharedKey(const seal::Key& s, const seal::Key& yj, const seal::Key& yh);
seal::Key Proof(const seal::Key& k, const seal::Key& yj, const seal::Key& yh);
seal::Key SignalKey(const seal::Key& secret, MemberId from, MemberId to);
}  // namespace steps

struct DoorEvent {
  enum class Type : uint8_t {
    kReady,    // host: the room stands; guest: we are inside. Code(), JoinKey() and Party() are there
    kPass,     // `pass`: for the relay (a guest's first one comes before kReady)
    kSignal,   // `data`: a connection message of `member`, for the network library
    kGone,     // `member` left the room for good
    kAway,     // the line to the server broke / is back (client.h)
    kBack,
    kWarning,  // no new pass, for example: `word`, `until`
    kShut,     // host: too many wrong keys, nobody is let in for a minute
    kFailed,   // over: `word`, `until`, `retry_s`, `host_protocol`. The last event.
  };
  Type type = Type::kFailed;
  MemberId member = 0;
  Bytes data;
  Pass pass;
  std::string word;
  int64_t until = 0;
  int retry_s = 0;
  int host_protocol = 0;
};

class Door {
 public:
  Door(Connector connect, std::string server, int protocol) : client_(std::move(connect), std::move(server), protocol) {}

  void Host();
  void Join(const std::string& plain_code);  // code.h: the 12 signs
  void Poll(uint64_t now_ms, std::vector<DoorEvent>* events);

  // A connection message of the library for a member. False: it couldn't go (the library sends it again).
  bool SendSignal(MemberId member, const Bytes& data);
  void Remove(MemberId member, const std::string& word);  // host
  void Bye();

  bool Connected() const { return client_.Connected(); }
  bool Alone() const { return client_.Alone(); }  // nobody else is inside
  MemberId Self() const { return client_.Self(); }
  const std::string& Code() const { return code_; }  // plain form
  std::string JoinKey() const;                       // the mesh's: the room's secret in base32
  const std::array<uint8_t, 8>& Party() const { return party_; }

 private:
  // One who knocked, at the host's; the joiner has one for the host.
  struct Knock {
    enum class State : uint8_t { kNew, kAnswered, kAdmitted, kInside } state = State::kNew;
    seal::Key k{}, yj{}, yh{};
    uint64_t say_again = 0;  // the joiner: when to repeat its last word (a broken line loses some)
    int said = 0;            // the joiner: words to the host so far; the host: answers it gave again
  };

  void GiveSecret(MemberId to, Knock* k);
  void OnMessage(MemberId from, const Bytes& data, uint64_t now_ms, std::vector<DoorEvent>* events);
  void OnSealed(MemberId from, const Bytes& data, std::vector<DoorEvent>* events);
  void Fail(const std::string& word, std::vector<DoorEvent>* events);

  Client client_;
  bool host_ = false, ready_ = false, over_ = false;
  std::string code_;
  seal::Key secret_{};
  std::array<uint8_t, 8> party_{};
  std::map<MemberId, Knock> knocks_;
  seal::Key scalar_{};  // the joiner's
  int wrong_ = 0;
  uint64_t shut_until_ = 0;
  std::map<MemberId, int> faults_;  // sealed messages of each member that didn't open or weren't honest
  std::map<MemberId, uint64_t> sent_, heard_;  // the counters of the sealed messages, to and from each member
};

}  // namespace online::room
