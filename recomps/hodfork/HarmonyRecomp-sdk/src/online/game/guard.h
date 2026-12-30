// OpenHoD online: R1 step 2, the net id + class + gen guard on the game's enemy damage (type 3) and death (type 9)
// messages (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §6 step 2).
//
// The game matches a type-3/9 record to an enemy by net id alone (+0x228) and checks nothing else, so with different
// enemy lists (R1 roster) or a record for an earlier life of a respawned enemy (a spawner reuses the object and its
// net id), the wrong enemy is hurt or killed. Once every member runs R1 (capability "r1" v2), these types go on the
// side channel's reliable lane (reltypes.h, R1 H6) with a trailer: per record the sender's class (vtable) and gen
// (lives of that net id seen in this stage). The receiver drops, and logs, every record whose class or gen differs
// from its own enemy's before the game sees the message. A record whose net id matches no enemy here is kept (the
// game ignores it, as it always did).
//
// Payloads (game RE, title update 2; sub_8224DCE8 builds them, sub_8224B5F0 / sub_8224B478 read them): u8 count,
// then count records, big-endian. Type 3: 7 bytes {u16 net id, f32 damage, u8 hit flags}. Type 9: 10 bytes {u16 net
// id, u32 handle, u32 handle}. Trailer (little-endian, ours): u8 count, then per record {u32 class, u8 gen, u8 known}
// (known = 0: the sender had no enemy with that net id; the record is then never dropped).
//
// gen: each PC counts, per net id, the enemy's dead -> alive changes (a respawn) in this stage (Lives); the first
// life is 0 whether a PC first saw the enemy alive or dead (waiting for its first spawn). Both PCs see
// the same deaths (type 9) and respawn on their own spawner timers (type 16 keeps them together), so the counts agree
// unless a death was lost: then the lives really differ, and the record is right to be dropped.
//
// Pure (unit-tested by src/online/tests/test_guard.cpp); desync_game.cpp feeds Lives from its per-frame scan and
// installs the trailer and filter in reltypes.
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace online::game::guard {

struct Local {
  bool found = false;
  uint32_t cls = 0;
  uint8_t gen = 0;
};
using Lookup = std::function<Local(uint16_t net_id)>;

// Record size of a guarded type (3 or 9), else 0.
size_t RecordSize(uint8_t type);

// The trailer for a payload of a guarded type (empty when the type is not guarded or the payload is malformed).
std::vector<uint8_t> Trailer(uint8_t type, const uint8_t* payload, size_t len, const Lookup& lookup);

struct Dropped {
  uint16_t net_id = 0;
  uint32_t their_cls = 0, our_cls = 0;
  uint8_t their_gen = 0, our_gen = 0;
};
// Removes from `payload` (in place, the count byte rewritten) each record whose class or gen differs from ours.
// Returns the records dropped. A trailer that does not fit the payload (count differs) drops nothing.
std::vector<Dropped> Filter(uint8_t type, std::vector<uint8_t>* payload, const std::vector<uint8_t>& trailer,
                            const Lookup& lookup);

// The enemies a type-3 payload takes HP from, each record in its order (one that only sets a flag, or heals: not).
void Struck(const std::vector<uint8_t>& payload, const std::function<void(uint16_t net_id)>& each);

// Lives per net id: Observe each enemy every frame; a dead -> alive change is a new life.
class Lives {
 public:
  void Reset();
  void Observe(uint16_t net_id, uint32_t cls, bool dead);
  Local Get(uint16_t net_id) const;

 private:
  struct Entry {
    uint32_t cls = 0;
    uint8_t gen = 0;
    bool dead = false;
    bool was_alive = false;
    bool known = false;
  };
  std::vector<Entry> e_;  // by net id (each enemy, every frame: no tree)
};

// A message from the reliable lane may go to the game: a type R1 carries there (3, 9, 16) or one of `on` (this PC's own set,
// a bit per type), and for 3 and 9 as many records as its count byte says (the game's handlers read by the count).
bool Carried(uint8_t type, const uint8_t* payload, size_t len, uint64_t on);

}  // namespace online::game::guard
