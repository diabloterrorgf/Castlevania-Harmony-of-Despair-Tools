// OpenHoD online: blows on the parts of script enemies (hod/scriptenemy/brain.h Parts; HoD Tools T-em-enemy-parts). An enemy may have many
// bodies of its own, each with HP. Where they are is not sent: every PC runs the enemy's script, and the owner's word (enemywords.h) says
// how they were when a state began. What a player strikes is counted on that player's PC alone, and told to the others:
//
// - What a PC tells of an enemy is the sum its players have dealt to each part in that part's round (a round ends when the script makes
//   the part whole again). A sum replaces the one before, so only the newest goes, in any order and as often as need be: nothing counts
//   twice, and behind a slow link nothing queues. A part's HP = its full HP less everybody's sums, the same on every PC once all are here.
// - A sum of another round, or of another life of the enemy, doesn't count. One of a later round waits: this PC gets there in a moment. The
//   newest one with something in it is kept, so a PC that is still in the round before goes on counting that one.
// - What a member dealt stays when it leaves.
// - A PC in a stage asks each member once for everything (kAgain), as for the words.
//
// Wire (the side channel's R1 payload, reliable lane): u8 version (kVersion), u8 kind (kKindBlows), then a packet of modmsg.h (kPart,
// kAck), or u8 kAgain, u32 stage seed. A whole message, little-endian: u32 stage seed, u16 n, then n times u16 net_id, u8 gen, u32 m, then
// m times u32 part, u32 round, f32 hp.
//
// Pure and not thread-safe (unit-tested by src/online/tests/test_enemyblows.cpp); enemywords_game.cpp runs it on the game.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <unordered_map>
#include <vector>

#include "../../hod/scriptenemy/wire.h"
#include "modmsg.h"

namespace online::game::enemyblows {

using ::hod::scriptenemy::Dealt;

constexpr uint8_t kVersion = 1;
constexpr uint8_t kKindBlows = 8;                 // (1 FP, 2 OWN, 3 EST, 5 grab, 6 words, 7 thing)
constexpr uint8_t kAgain = 3;                     // beside modmsg's kPart, kAck
constexpr size_t kBatch = 16 * 1024;              // bytes in one message, or one enemy's
constexpr uint32_t kBusy = 16 * 1024;             // so much on the way to a member: its next message waits, and takes the newest
constexpr uint32_t kMostPart = 1 << 20;           // a part's number in a message: past it the message is damaged

struct Blow {
  uint32_t part = 0;
  Dealt dealt;
};
struct Enemy {
  uint16_t net_id = 0;
  uint8_t gen = 0;       // the enemy's life (guard.h Lives)
  std::vector<Blow> blows;
};
std::vector<uint8_t> Encode(uint32_t seed, const std::vector<Enemy>& enemies);
bool Decode(const uint8_t* data, size_t size, uint32_t* seed, std::vector<Enemy>* enemies);

struct Counts {
  uint64_t sent = 0, got = 0, bad = 0, lost = 0;   // enemies told of; damaged messages; links that lost what was on them
};

class Blows {
 public:
  void StageEnter();
  // Each stage frame, the lives of the stage's script enemies: net id -> gen
  void Update(uint32_t seed, const std::unordered_map<uint16_t, uint8_t>& lives);
  using Send = std::function<bool(uint32_t member, const std::vector<uint8_t>& payload)>;
  void Flush(const std::vector<uint32_t>& members, uint64_t now_ms, const Send& send);
  bool Packet(uint32_t from, const uint8_t* data, size_t size, uint64_t now_ms);   // a payload of kKindBlows; false: damaged
  void Forget(uint32_t member);   // gone, or its game started again: its link starts anew, what it dealt stays
  // wire.h
  std::vector<float> Count(uint16_t net_id, uint64_t instance, const std::vector<Dealt>& mine);
  void End(uint16_t net_id, uint64_t instance);

  const Counts& Stats() const { return n_; }

 private:
  struct Here {
    uint64_t instance = 0;
    bool settled = false;      // a frame's Update has seen it: its life's number is known
    uint8_t gen = 0;
    uint32_t version = 0;      // grows with each blow and round
    std::vector<Dealt> mine;
  };
  struct Said {
    uint8_t gen = 0;
    uint32_t version = 0;
    bool operator==(const Said&) const = default;
  };
  struct Peer {
    modmsg::Outbox out;
    modmsg::Inbox in;
    std::unordered_map<uint16_t, Said> sent;
    uint32_t next = 0;         // the enemy whose turn it is
    bool asked = false;
  };
  struct Theirs {
    uint8_t gen = 0;
    std::map<uint32_t, Dealt> blows;   // by part
  };
  bool Fill(Peer& p);

  std::map<uint16_t, Here> here_;
  std::map<uint32_t, Peer> peers_;
  std::map<uint32_t, std::unordered_map<uint16_t, Theirs>> theirs_;   // by member
  uint32_t seed_ = 0;
  Counts n_;
};

}  // namespace online::game::enemyblows
