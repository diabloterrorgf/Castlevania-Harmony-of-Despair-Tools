// OpenHoD online: script enemies (row T-em-script-enemies, step 8; HoD Tools docs/research/SCRIPT_ENEMIES_PLAN.md). Every PC
// runs every script enemy; its owner (owners.h) decides its states. A state that begins on the owner's PC is a word to the
// others (hod/scriptenemy/wire.h), who take it and never choose one themselves while they follow. Places go by EST (est.h),
// damage and deaths as every enemy's.
//
// - Each enemy keeps its newest word only, on every PC, whoever decided it. A PC sends the words of the enemies it owns, to
//   each member what that member has not got from it yet: so a member that joins gets them all, a new owner tells everybody
//   what the enemy is in, and behind a slow link nothing queues (fewer changes arrive there; nobody else waits for it).
// - They go through an Outbox / Inbox (modmsg.h) of their own for each member, beside the mods' messages.
// - A word counts while its sender owns that life of the enemy at that epoch, both have the same script, and the owner's
//   place of it is fresh (its copy is active there). Else each PC decides for itself; for a moment (kGrace) without one it
//   still waits: the enemy changed hands, or a message is late.
// - The word's number says which state it is: a new owner tells the state the enemy is already in under the same number, and
//   nobody starts it again. kFirstWord: the first state of a life, which every PC begins by itself.
// - A PC in a stage asks each member once for everything (kAgain): what came before it was ready is not lost.
//
// Wire (the side channel's R1 payload, reliable lane): u8 version (kVersion), u8 kind (kKindWords), then a packet of modmsg.h
// (kPart, kAck), or u8 kAgain, u32 stage seed. A whole message, little-endian: u32 stage seed, u16 n, then n times u16 net_id,
// u8 gen, u16 epoch, u32 number, i32 net frame it began in (the sender's; before its stage began: below 0), u32 script,
// u32 size, body.
//
// Pure and not thread-safe (unit-tested by src/online/tests/test_enemywords.cpp); enemywords_game.cpp runs it on the game.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <unordered_map>
#include <vector>

#include "../../hod/scriptenemy/wire.h"
#include "modmsg.h"

namespace online::game::enemywords {

constexpr uint8_t kVersion = 1;
constexpr uint8_t kKindWords = 6;                 // (1 FP, 2 OWN, 3 EST, 5 grab)
constexpr uint8_t kAgain = 3;                     // beside modmsg's kPart, kAck
constexpr uint32_t kGrace = 60;                   // net frames an enemy goes on following without a word that counts
constexpr size_t kBatch = 16 * 1024;              // bytes of words in one message, or one word
constexpr uint32_t kBusy = 16 * 1024;             // so much on the way to a member: its next message waits, and takes the newest
constexpr size_t kMaxBody = 64 * 1024;
constexpr size_t kKeptBytes = 16 * 1024 * 1024;   // of one member's words

struct Word {
  uint16_t net_id = 0;
  uint8_t gen = 0;       // the enemy's life (guard.h Lives)
  uint16_t epoch = 0;    // of its owner
  uint32_t id = 0;       // 0: none
  int32_t frame = 0;
  uint32_t script = 0;
  std::vector<uint8_t> body;
};
std::vector<uint8_t> Encode(uint32_t seed, const std::vector<Word>& words);
bool Decode(const uint8_t* data, size_t size, uint32_t* seed, std::vector<Word>* words);

// A script enemy of the stage, as the owner table has it
struct Row {
  uint16_t net_id = 0;
  uint8_t gen = 0;
  uint16_t epoch = 0;
  uint32_t owner = 0;
  bool fresh = false;    // the owner's place of it came within the last second
};

struct Counts {
  uint64_t told = 0, sent = 0, got = 0, taken = 0, bad = 0, lost = 0;
};

class Words {
 public:
  explicit Words(uint32_t salt) : salt_(salt) {}   // (a number no other PC has: for the words' numbers)
  void StageEnter();       // the enemies and their words go; what is on the way to and from the members stays
  // Each stage frame. seed 0: not known yet. rows: empty while nobody follows (R1 is off)
  void Update(uint32_t seed, uint32_t self, uint32_t now, const std::vector<Row>& rows);
  // The clock of `member`: its net frame minus ours (netframe.h). Without one its words don't count.
  void Clock(uint32_t member, bool known, int32_t ahead);
  // What goes to `members` (the others of the room) now. False from send: it stays for the next time.
  using Send = std::function<bool(uint32_t member, const std::vector<uint8_t>& payload)>;
  void Flush(const std::vector<uint32_t>& members, uint64_t now_ms, const Send& send);
  bool Packet(uint32_t from, const uint8_t* data, size_t size, uint64_t now_ms);   // a payload of kKindWords; false: damaged
  void Forget(uint32_t member);   // gone, or its game started again

  // wire.h
  ::hod::scriptenemy::Heard Ask(uint16_t net_id, uint64_t instance, uint32_t script, uint32_t have, uint32_t now);
  void Took(uint16_t net_id, uint64_t instance, uint32_t id);
  uint32_t Tell(uint16_t net_id, uint64_t instance, bool first, double age, std::vector<uint8_t> body, uint32_t now);
  void End(uint16_t net_id, uint64_t instance);

  const Counts& Stats() const { return n_; }

 private:
  struct Here {
    uint64_t instance = 0;
    bool settled = false;      // a frame's Update has seen it: its row is this life's
    bool following = false;
    uint32_t followed = 0;     // the net frame a word last counted
    Word word;                 // what it is in (gen and epoch: its row's); id 0: nothing known
  };
  struct Key {
    uint8_t gen = 0;
    uint16_t epoch = 0;
    uint32_t id = 0;
    bool operator==(const Key&) const = default;
  };
  struct Peer {
    modmsg::Outbox out;
    modmsg::Inbox in;
    std::unordered_map<uint16_t, Key> sent;
    uint32_t next = 0;         // the enemy whose turn it is (they take turns on a slow link)
    bool asked = false;        // for everything, in this stage
    std::unordered_map<uint16_t, Word> words;   // what it said in this stage, the newest of each enemy
    size_t bytes = 0;
    bool clock = false;
    int32_t ahead = 0;
  };
  Here& At(uint16_t net_id, uint64_t instance);
  const Word* Counting(const Here& h, const Row& row, int32_t* ahead) const;
  void Take(Peer& p, std::vector<Word> words);
  bool Fill(Peer& p);

  std::map<uint16_t, Here> here_;
  std::unordered_map<uint16_t, Row> rows_;
  std::map<uint32_t, Peer> peers_;
  uint32_t seed_ = 0, self_ = 0, salt_ = 0, made_ = 0;
  Counts n_;
};

}  // namespace online::game::enemywords
