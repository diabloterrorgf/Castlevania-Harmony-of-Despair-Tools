// OpenHoD: script enemies online, what their brain (behaviour/bh_enemybrain.h) asks and tells about the other PCs. Every PC
// runs every enemy's script; one of them, the enemy's owner, decides its states. What it says is a "word": the state an enemy
// went into, with what the script had set by then. The online side: src/online/game/enemywords.h.
#pragma once

#include <cstdint>
#include <vector>

#include "brain.h"

namespace hod::scriptenemy {

inline constexpr uint32_t kFirstWord = 1;   // the number of every enemy's first word: the same on every PC

struct Heard {
  bool follow = false;         // another PC decides about it now
  bool news = false;           // ... and it is in another state than `have` (below); not taken yet
  uint32_t id = 0;             // that word's number
  double age = 0;              // seconds since that state began
  std::vector<uint8_t> body;   // as Tell got it there
};

// Any thread; the calls for one enemy never overlap. `instance` as Body::instance, `script`: a hash of the script's code (PCs
// with another version of it never steer each other). An enemy is known from its first Ask on.
class Wire {
 public:
  virtual ~Wire() = default;
  // `have`: the number of the word it is in (Took, Tell; kFirstWord at first)
  virtual Heard Ask(uint16_t net_id, uint64_t instance, uint32_t script, uint32_t have) = 0;
  // It went into the state of word `id`, which Ask gave
  virtual void Took(uint16_t net_id, uint64_t instance, uint32_t id) = 0;
  // A state began here, `age` seconds ago: said to the others when this PC decides, kept in case it will. The word's number
  virtual uint32_t Tell(uint16_t net_id, uint64_t instance, bool first, double age, std::vector<uint8_t> body) = 0;
  virtual void End(uint16_t net_id, uint64_t instance) = 0;   // gone, or it starts over as another instance
  // An enemy with parts, before each think: what this PC's players have dealt to each of them in its round. Gives what the players
  // of all the other PCs have dealt in those rounds (as many). Whoever owns the enemy: each PC tells its own players' blows.
  // src/online/game/enemyblows.h
  virtual std::vector<float> Blows(uint16_t net_id, uint64_t instance, const std::vector<Dealt>& mine) { (void)net_id, (void)instance; return std::vector<float>(mine.size()); }
  // How often another PC's player struck it since the last call of this; the damage came with it. (Brain::Hurt comes only on the PC whose
  // player struck)
  virtual int Struck(uint16_t net_id) { (void)net_id; return 0; }
};

}  // namespace hod::scriptenemy
