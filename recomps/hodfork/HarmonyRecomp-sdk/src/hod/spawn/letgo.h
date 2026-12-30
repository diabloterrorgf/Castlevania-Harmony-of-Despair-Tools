// openhod: an enemy lets go another one with a life of its own (openhod_enemies.json "lets_go", me:let_go; HoD Tools
// T-em-lets-go). What is made, and by whom; the making itself is the run-time spawn (spawn.h, spawn_game.cpp).
//
// - The PC that decides for the parent (its owner, owners.h) asks; on every other PC the call makes nothing. The room's host
//   makes the child. Is that another PC, the owner sends it a LET, again and again until the child is there (the host's SPN has
//   the asker and his number in it), the host says NO, or kGiveUp frames went by.
// - A row's `at_once` counts the children alive and those asked for, by the parent's net id: a parent that lives again (a
//   spawner's) still has the ones it let go before. Every PC knows them from the SPNs, so a new owner counts on. The host has
//   the last word.
// - A row with `ends_with_parent`: when the parent dies or is gone, its living children of that row end. Every PC does it for
//   itself (each hears of the parent's death, and knows the children from the SPNs), so there is no message for it and it
//   doesn't matter who owns or hosts. A child that comes after its parent's end goes in the next frame; an ask still out is
//   dropped. A parent that lives again (a spawner's) starts anew. The glue makes them die and give nothing (spawn/ended.h).
// - A child lets nobody go: two kinds that make each other would never end.
// - A stage's end forgets everything; a LET names its stage's run.
//
// Pure (src/hod/tests/test_letgo.cpp). Any thread; nothing is called back with the lock held but Env.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace hod::letgo {

inline constexpr uint16_t kNone = 0xFFFF;       // no parent (Spn::parent): an ordinary run-time spawn
inline constexpr uint32_t kAgain = 30;          // stage frames between two LETs of one ask
inline constexpr uint32_t kGiveUp = 600;        // ... after which the asker thinks it lost
inline constexpr uint8_t kLetByte = 0x81, kNoByte = 0x82;   // the first byte on the spawn's side kind (an SPN's is its version)

// One entry of a kind's "lets_go"
struct Row {
  std::string enemy;   // its record's name, or its UUID's text
  int at_once = 1;
  bool ends_with_parent = false;
};
using Rows = std::vector<Row>;

struct Place {
  int32_t x = 0, y = 0;
  uint8_t facing = 1;   // 0 left, 1 right
};
struct Let {
  uint32_t run = 0;     // the stage run's seed
  uint16_t parent = kNone, entry = 0;
  uint32_t number = 0;  // the asker's own
  Place at;
};
std::vector<uint8_t> EncodeLet(const Let& l);
bool DecodeLet(const uint8_t* data, size_t size, Let* out);
std::vector<uint8_t> EncodeNo(uint32_t run, uint32_t number);
bool DecodeNo(const uint8_t* data, size_t size, uint32_t* run, uint32_t* number);

// A child the host (or a PC alone) makes now
struct Make {
  uint16_t parent = kNone, entry = 0;
  uint32_t asker = 0, number = 0;
  std::string enemy;
  Place at;
};
struct Send {
  uint32_t to = 0;
  std::vector<uint8_t> data;
};
// A child whose parent is gone: it dies now, on this PC
struct End {
  uint32_t handle = 0, object = 0;
  uint16_t parent = kNone;
};
// Who plays this stage: `me` this PC, `host` the room's host (me: also when alone; 0: not known now)
struct Who {
  uint32_t me = 0, host = 0, run = 0;
};

class Core {
 public:
  using Alive = std::function<bool(uint32_t handle, uint32_t object)>;
  explicit Core(Alive alive) : alive_(std::move(alive)) {}

  void StageStart();
  // A parent of this stage and what its kind may let go (told on every PC, before its first ask, and again when it lives again)
  void Parent(uint16_t net_id, std::shared_ptr<const Rows> rows, uint32_t handle, uint32_t object);
  // me:let_go. decides: this PC decides for the parent. False: it can't, or at_once is reached
  bool Ask(uint16_t parent, uint16_t entry, const Place& at, bool decides);
  // me:let_go_alive: those alive and those asked for
  int Count(uint16_t parent, uint16_t entry);

  // Each playing stage frame. owner: who decides for an enemy now, 0: not known
  void Update(const Who& who, const std::function<uint32_t(uint16_t net_id)>& owner, std::vector<Make>* make, std::vector<Send>* send,
              std::vector<End>* end);
  void Got(uint32_t from, const Let& l);           // a LET (any thread; taken by the next Update)
  void GotNo(uint32_t run, uint32_t number);
  // What became of a Make (host), or of an SPN with a parent (the others)
  void Made(uint16_t parent, uint16_t entry, uint32_t asker, uint32_t number, uint32_t handle, uint32_t object, uint16_t net_id);
  void Refused(const Make& m);

 private:
  using Key = std::pair<uint16_t, uint16_t>;       // the parent's net id, the row
  using Mark = std::pair<uint32_t, uint32_t>;      // the asker, his number
  struct Child {
    uint32_t handle = 0, object = 0;
  };
  struct Open {   // this PC's own ask
    Key key;
    Place at;
    uint32_t asked = 0, sent = 0;   // frames
    bool out = false;               // sent at least once
  };
  struct Known {
    std::shared_ptr<const Rows> rows;
    Child self;
  };
  int CountLocked(const Key& key);
  bool Orphans(const Key& key) const;   // the row ends with its parent, and that is gone
  const Row* RowOf(const Key& key) const;

  std::mutex mu_;
  Alive alive_;
  std::map<uint16_t, Known> parents_;
  std::map<Key, std::vector<Child>> children_;
  std::set<uint16_t> born_;                         // the children's net ids
  std::map<uint32_t, Open> open_;                   // by number
  std::map<Mark, Key> making_;                      // the host: handed to the spawn, not there yet
  std::set<Mark> made_, refused_;
  std::vector<std::pair<uint32_t, Let>> got_;
  uint32_t next_ = 1, frame_ = 0, run_ = 0, me_ = 0;
};

}  // namespace hod::letgo
