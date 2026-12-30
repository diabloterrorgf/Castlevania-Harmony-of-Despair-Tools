// OpenHoD online: R1 step 4b part 1, enemy ownership (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §3.1, §3.2, §9
// "4b split"). Every enemy has an owner, a member (by virtual address): the host at spawn (reason 3); the owner hands
// it to the best placed player's member (reason 1, OWN on the reliable lane); when a member leaves, the host takes
// what it owned (reason 2, every PC does this itself on the leave); when the host leaves and the stage goes on, the next
// host takes what was his (NewHost). Part 1 changes nothing in the game: it keeps the
// table, sends and applies OWN, and logs. Part 2 (EST + easing) and step 4c (host checks per enemy) act on it.
//
// Rules (§3.1), evaluated by the owner's PC every kEvalEvery net frames for each enemy it owns that is alive:
//   candidate = the nearest player in the enemy's map area (area > 0 and equal), else the nearest player overall;
//               ties go to the lower slot. Players are the stage's living players whose member is known.
//   handoff   = the same candidate (not the owner) has won for kHoldFrames, and: the candidate is in the enemy's area
//               and the owner's player is not; or both (or neither) are and the candidate is closer by more than
//               kCloserPx. An owner with no living player counts as "not in the area" and infinitely far.
// Only the owner gives ownership away; nobody takes it. epoch counts the changes of one enemy's owner; gen is its life
// (guard.h Lives): a new life starts owned by the host at epoch 0, and an OWN for another life is dropped.
//
// OWN wire (inside the side channel's R1 payload, kind 0; little-endian, the FP header of desync.h): u8 version
// (kVersion), u8 kind (kKindOwn), u16 seq, u32 frame; then u16 net_id, u8 gen, u16 epoch, u32 owner (virtual address),
// u8 reason, u16 last_cmd (§3.2 step 5; 0 until step 4c counts commands), u8 phase (version 2, R1 step 4c part 2c:
// for a Dracula form, the sender's controller phase + 1, else 0: the receiver waits until its own phase reaches it).
// Group handoff (part 2c): Dracula's three forms change owner together: the active form's OWN from Evaluate, its two
// siblings' from Give, all at once.
//
// Pure (unit-tested by src/online/tests/test_owners.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <set>
#include <vector>

namespace online::game::owners {

constexpr uint8_t kVersion = 2;  // 2: u8 phase (R1 step 4c part 2c)
constexpr uint8_t kKindOwn = 2;
constexpr uint32_t kEvalEvery = 15;   // net frames between evaluations
constexpr uint32_t kHoldFrames = 60;  // the candidate must win this long (~1 s)
constexpr float kCloserPx = 192.f;

enum Reason : uint8_t { kHandoff = 1, kFallback = 2, kSpawn = 3 };

struct PlayerPos {
  uint32_t member = 0;  // virtual address of the player's member
  int slot = 0;
  float x = 0.f, y = 0.f;
  int area = 0;  // map area at the position (0 = none / a stage without areas)
};

struct EnemyPos {
  uint16_t net_id = 0;
  uint8_t gen = 0;
  float x = 0.f, y = 0.f;
  int area = 0;
  bool alive = false;
  // R1 step 4c part 2b: false while the enemy may not change owner now (a boss outside its safe point, a Dracula form);
  // the candidate's hold still runs, so the handoff happens at the first movable evaluation after it.
  bool movable = true;
};

struct Own {
  uint16_t net_id = 0;
  uint8_t gen = 0;
  uint16_t epoch = 0;
  uint32_t owner = 0;
  uint8_t reason = 0;
  uint16_t last_cmd = 0;
  uint8_t phase = 0;  // (version 2) a Dracula form's group phase + 1; 0 = none
  uint32_t from = 0;  // (not on the wire) the member it came from; 0: none known
};
// An owner that is in the room no longer: Owners::Apply gives the enemy to the host. Never on the wire (Decode refuses it).
constexpr uint32_t kGone = 0;

std::vector<uint8_t> Encode(const Own& own, uint16_t seq, uint32_t frame);
bool Decode(const uint8_t* data, size_t size, Own* out, uint32_t* frame);
// The kind byte of an R1 payload (0 when too short).
uint8_t KindOf(const uint8_t* data, size_t size);

class Owners {
 public:
  // A new stage: forget every enemy; each starts owned by `host`.
  void Reset(uint32_t host);
  // The host has left and the game says who it is now: what the old one owned is the new one's, at the same epoch (as
  // MemberLeft: a handoff of his sent just before he left still wins), and so is every enemy nobody was given. Every PC does
  // it as it learns of the new host. Returns those changes. Call it only when the old host is gone.
  std::vector<Own> NewHost(uint32_t host);
  uint32_t Host() const { return host_; }

  // True when an evaluation is due at net frame `now` (the caller reads positions only then).
  bool Due(uint32_t now) const { return !evaluated_ || now < last_eval_ || now - last_eval_ >= kEvalEvery; }
  // At a due frame: notes each listed enemy's life and, for the alive ones `self` owns, decides handoffs. Returns the
  // OWN messages `self` must send (already applied here). A call when not Due() does nothing.
  std::vector<Own> Evaluate(uint32_t self, uint32_t now, const std::vector<EnemyPos>& enemies,
                            const std::vector<PlayerPos>& players);
  // A peer's OWN. True when it changed the table (a newer epoch of the same life, or a newer life; of two at one epoch the one that
  // names the lower address: a host's last one can cross the next host's first). An OWN naming a
  // member that has left in this stage gives the enemy to the host instead (as MemberLeft does on a PC that got the
  // OWN before the leave), so every PC ends on the same owner in either order.
  bool Apply(const Own& own);
  // Part 2c: `self` gives life `gen` of `net_id` to `owner` (a Dracula form following its group's active form). Applied
  // here; returns the OWN to send. False when `self` does not own it or `owner` already does.
  bool Give(uint32_t self, uint16_t net_id, uint8_t gen, uint32_t owner, Own* out);
  // A member left: every enemy it owned goes to the host (reason 2), at the same epoch, so a handoff the leaver sent
  // just before it left (epoch + 1) still wins on every PC whichever arrives first. Returns those changes (no OWN is
  // sent: every PC sees the leave and does the same). The host itself: its enemies wait for NewHost.
  std::vector<Own> MemberLeft(uint32_t member);

  // The enemies whose last change of owner came from `member`. It has left: what it said last may have reached only some of us,
  // and nobody else says it again (Given is the sender's), so each who has it tells the others. No news to who has it (Apply).
  std::vector<Own> From(uint32_t member) const;
  bool Left(uint32_t member) const { return left_.count(member) != 0; }   // (in this stage; its game may be back in the room)

  uint32_t OwnerOf(uint16_t net_id) const;
  // The owner and epoch of life `gen` of `net_id`: the table's when it holds that life; the host at epoch 0 for a
  // life the table has not seen yet (a new enemy, or a newer life than the table's). False for an older life.
  bool Info(uint16_t net_id, uint8_t gen, uint32_t* owner, uint16_t* epoch) const;
  size_t Owned(uint32_t member) const;  // enemies `member` owns now
  // Every enemy (its life, epoch and owner) whose owner is not the host now (R1 step 4c: their host checks answer per
  // enemy). Reason and last_cmd are 0.
  std::vector<Own> NotHost() const;
  uint64_t Handoffs() const { return handoffs_; }

 private:
  struct Entry {
    uint8_t gen = 0;
    uint16_t epoch = 0;
    uint32_t owner = 0;
    uint32_t from = 0;   // who told of its last change (0: this PC, or none yet)
    uint32_t said = 0;   // the owner that change named (he may have left since)
    uint32_t cand = 0;   // the candidate that has been winning (0: none)
    uint32_t since = 0;  // net frame it started winning
    bool seen = false;   // listed in the last evaluation
  };
  Entry& At(uint16_t net_id, uint8_t gen);
  std::map<uint16_t, Entry> table_;
  std::set<uint32_t> left_;  // members that left in this stage
  uint32_t host_ = 0;
  uint32_t last_eval_ = 0;
  bool evaluated_ = false;
  uint64_t handoffs_ = 0;
};

// The handoffs this PC sent in this stage, to send again what a member may have missed. An OWN goes once, on the reliable lane,
// but what is on the way when a direct link breaks is lost (a dead link looks alive for seconds), and so is one the link had no
// room for: the new owner would never decide, and the enemy would stand still on every PC. So a member hears those that still
// hold again once its link is another one or a send to it failed. One it has already is no news to it (Owners::Apply).
class Given {
 public:
  void Reset() { last_.clear(), links_.clear(), missed_.clear(); }
  // An OWN as it was sent.
  void Sent(const Own& own) { last_[own.net_id] = own; }
  void Missed(uint32_t member) { missed_.insert(member); }
  // The links to the online members now (address -> what tells one link from another): who must hear the handoffs again.
  // Call it before every Sent and at each evaluation. A member seen for the first time has missed nothing.
  std::vector<uint32_t> Again(const std::map<uint32_t, uint64_t>& links);
  // The handoffs of this PC's that `owners` still has: not passed on since, the same life. Also one to a player who
  // left since: whoever missed it still has the owner before, and gives the enemy to the host by it.
  std::vector<Own> Standing(const Owners& owners) const;

 private:
  std::map<uint16_t, Own> last_;  // by enemy
  std::map<uint32_t, uint64_t> links_;
  std::set<uint32_t> missed_;
};

}  // namespace online::game::owners
