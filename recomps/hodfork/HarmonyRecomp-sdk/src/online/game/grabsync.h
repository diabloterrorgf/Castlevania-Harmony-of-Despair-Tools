// OpenHoD online: grabbing, holding, throwing and releasing an enemy (row T-recomp-fork-enemy-grab, step 4; HoD Tools
// docs/research/OPENHOD_ENEMY_GRAB.md §5). The rules and the wire; grabsync_game.cpp runs them on the game.
//
// - One PC decides: the holder's. It must own the enemy (owners.h), so a grab of somebody else's enemy asks first:
//     1. The grabber holds the enemy at once on its own PC, as a grab that waits ("pending": no damage, no events, a
//        throw made meanwhile waits too), and sends REQ to the owner.
//     2. The owner gives the enemy away with a stock OWN (the first REQ wins), or answers DENY: it is held, dead or not
//        grabbable there. A PC that does not own it says nothing: the grabber asks the new owner, and again every
//        kAskEvery frames, for kAskFor frames; then the grab ends as "taken".
//     3. Once the owner table names the grabber, its grab counts. It sends HOLD to all, and later HOLD again (the enemy
//        moved in the hand, at most every kOffsetEvery frames), THROW (again when the flight turned at an enemy) and END.
//   So everything about one grab comes from one sender on the reliable lane, in order.
// - The others stick their copy of the enemy to their own copy of the player and fly the same flight; nothing is sent per
//   frame. Their copy never ends a grab by itself (but for a death), never hurts anybody, and goes to END's place.
// - The four damage moments (§2.4) exist on the holder's PC only, after step 3: hod::grab gives a remote entry's events
//   no damage, and a waiting grab has no events.
// - A grab that counts stays its holder's until its END, whoever the owner table names meanwhile: the new owner knows the
//   grab, gives the enemy to nobody and decides nothing about it. Only a HOLD of a newer epoch (the new owner had not heard
//   of the grab yet) takes it: the older holder ends its grab as "taken" and says so (that END places nothing).
// - Two holders of one enemy on a third PC (the first one's END still on its way): the newer ownership epoch wins.
// - Every message names the stage (its seed, new at each start), the enemy's life and the holder's number of the grab:
//   what is left of an earlier stage, life or grab is dropped.
// - Needs the capability kCapability and R1 ("r1") on every member; else no grab online (grab::Why::kOnline).
//
// Wire (the side channel's R1 payload; little-endian): u8 version (kVersion), u8 kind (kKindGrab), u32 seed, u8 what,
// u16 net_id, u8 gen, u32 grab, u16 epoch, then
//   REQ, DENY  nothing
//   HOLD       u8 flags (1 ride, 2 freeze, 4 keep_on_hurt), f32 x, y, time left
//   THROW      u8 flags (1 through, 2 bounced already), f32 x, y, vx, vy, gravity, time left, bounce
//   END        u8 reason (grab::End), u8 surface of the landing (kNoSurface: none), f32 x, y
//   GIVE       nothing (things only: `grab` is the member that has it now, `epoch` the new one)
//
// The game's breakable things (hod::grab Entry::thing: candles, urns ...) go by the same rules in a second Sync with
// the same messages as kind kKindThing: net_id is the thing's place in the stage's list of gimmicks, gen 0. They have no
// owner table of the game's, so ThingOwners is theirs: the host's until it gives one away. A grab that counted breaks the
// thing at its end, on every PC its own copy (so also where the holder left: "left"); nothing is told about it twice.
//
// Pure (unit-tested by src/online/tests/test_grabsync.cpp). Not thread-safe: grabsync_game.cpp locks it.
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <vector>

#include "../../hod/grab/grab.h"

namespace online::game::grabsync {

inline constexpr const char* kCapability = "grab";   // side.h H5
inline constexpr uint16_t kCapabilityVersion = 1;
inline constexpr uint8_t kVersion = 1;
inline constexpr uint8_t kKindGrab = 5;              // (1 FP, 2 OWN, 3 EST)
inline constexpr uint8_t kKindThing = 7;             // (6 enemywords.h)
inline constexpr uint8_t kNoSurface = 0xFF;
inline constexpr uint32_t kAskFor = 60;              // frames a grab waits for the owner
inline constexpr uint32_t kAskEvery = 15;
inline constexpr uint32_t kOffsetEvery = 6;          // (at most 10 a second)
inline constexpr float kMaxPlace = 1e6f;             // px: a place past this is no place

enum class What : uint8_t { kReq = 1, kDeny, kHold, kThrow, kEnd, kGive };

struct Msg {
  What what = What::kReq;
  uint32_t seed = 0;
  uint16_t net_id = 0;
  uint8_t gen = 0;       // the enemy's life (guard.h Lives)
  uint32_t grab = 0;     // the holder's number of this grab
  uint16_t epoch = 0;    // the enemy's ownership the holder holds it under (HOLD, THROW, END)
  hod::grab::HoldArgs hold;                     // kHold (never its damage)
  hod::grab::Flight flight;                     // kThrow
  bool through = true;                          // kThrow
  hod::grab::End why = hod::grab::End::kReleased;   // kEnd
  uint8_t surface = kNoSurface;                 // kEnd
  float x = 0, y = 0;                           // kEnd
};
std::vector<uint8_t> Encode(const Msg& m, uint8_t kind = kKindGrab);
// false: not one of ours, or a value out of range
bool Decode(const uint8_t* data, size_t size, Msg* out, uint8_t kind = kKindGrab);

// Who owns each thing of the stage
class ThingOwners {
 public:
  void Reset() { given_.clear(); }
  // The one it was given to while `here` says that member is still in the session, else the host
  void Info(uint16_t id, uint32_t host, bool (*here)(uint32_t member), uint32_t* owner, uint16_t* epoch) const;
  // self gives it away; the epoch to tell
  uint16_t Give(uint16_t id, uint32_t member);
  void Apply(uint16_t id, uint32_t member, uint16_t epoch);   // another PC's GIVE; an older one changes nothing.
  // One of the same epoch does: its sender became the host before the last host's own GIVE of it had reached him

 private:
  struct Row {
    uint32_t owner = 0;
    uint16_t epoch = 0;
  };
  std::map<uint16_t, Row> given_;
};

// What the rules need of the game. Members are virtual addresses; a serial is an entry of hod::grab's table.
struct Game {
  virtual ~Game() = default;
  virtual uint32_t Self() = 0;
  virtual bool Present(uint32_t member) = 0;   // still in the session
  // The enemy's life here: false = no such enemy. alive: not dead or dying
  virtual bool Life(uint16_t net_id, uint8_t* gen, bool* alive) = 0;
  virtual bool Owner(uint16_t net_id, uint8_t gen, uint32_t* owner, uint16_t* epoch) = 0;
  virtual bool Give(uint16_t net_id, uint8_t gen, uint32_t member) = 0;   // the owner table and its OWN to all
  virtual bool CanGive(uint16_t net_id) = 0;   // grabbable here now, and in nobody's hand
  virtual void Send(uint32_t member, const std::vector<uint8_t>& wire) = 0;   // side::kAll: to every other member
  // This PC's own grabs
  virtual bool Holding(uint32_t serial, hod::grab::HoldArgs* now, float* time_left) = 0;   // held, not thrown
  virtual void Confirm(uint32_t serial) = 0;
  virtual void Cancel(uint32_t serial, hod::grab::End why) = 0;
  // Copies of the others' grabs. HoldCopy: the new entry's serial (0: not possible now)
  virtual uint32_t HoldCopy(uint16_t net_id, uint32_t member, const hod::grab::HoldArgs& a) = 0;
  virtual bool CopyThere(uint32_t serial) = 0;
  virtual void MoveCopy(uint32_t serial, const hod::grab::HoldArgs& a) = 0;
  virtual void ThrowCopy(uint32_t serial, const hod::grab::Flight& f, bool through) = 0;
  // place: put down at x, y; else where the copy is
  virtual void EndCopy(uint32_t serial, hod::grab::End why, uint8_t surface, bool place, float x, float y) = 0;
  virtual void PlaceFree(uint16_t net_id, float x, float y) = 0;   // an enemy without a copy's entry, to x, y
  // The holder is gone or every grab ends, and its copy was never made here (a thing breaks all the same, as for the others)
  virtual void NeverMade(uint16_t net_id) {}
  // The END of a grab that has no copy's entry here, or whose HOLD never came (never one that was "taken")
  virtual void EndMissed(uint16_t net_id, float x, float y) {}
  // It asks for what it owns already: our word of that was lost
  virtual void GiveAgain(uint16_t net_id, uint32_t member) {}
};

struct Counts {
  uint32_t asked = 0, given = 0, denied = 0;   // REQ sent for; given away here; own grabs ended as "taken"
  uint32_t holds = 0, copies = 0, dropped = 0; // own grabs that counted; the others'; messages not used
};

class Sync {
 public:
  explicit Sync(Game* game) : g_(game) {}
  // The stage began (its seed) or ended (0). Forgets everything; the entries go with the stage.
  void Reset(uint32_t seed);
  uint32_t Seed() const { return seed_; }

  // ---- this PC's player. False: it can't be grabbed now (a grab of it by another is known)
  bool MayGrab(uint16_t net_id) const;
  // It is in the hand (hod::grab's entry, waiting). Confirms it at once when this PC owns the enemy.
  void Grabbed(uint32_t serial, uint16_t net_id, uint8_t gen, uint32_t now);
  // hod::grab's own news about an entry that counts: thrown (or turned at an enemy), landed, over
  void Thrown(uint32_t serial, const hod::grab::Flight& f, bool through);
  void Landed(uint32_t serial, hod::grab::Surface s);
  void Ended(uint32_t serial, hod::grab::End why, float x, float y);

  // ---- a message, in arrival order
  void Take(uint32_t from, const Msg& m);
  // Each stage frame, after the messages. now: a frame count that only grows.
  void Tick(uint32_t now);
  // A member lacks grabs now: every grab ends. kTaken: they were never of this stage (a thing goes back to where it stood)
  void StopAll(hod::grab::End why = hod::grab::End::kReleased);

  // A grab of it is known here, this PC's or another's: its owner keeps it and sends no places
  bool Known(uint16_t net_id) const;
  const Counts& Stats() const { return n_; }

 private:
  struct Mine {
    uint16_t net_id = 0, epoch = 0;
    uint8_t gen = 0, surface = kNoSurface;
    uint32_t grab = 0;
    bool counts = false, thrown = false;
    uint32_t asked = 0, since = 0, last = 0;   // the owner asked; first and last REQ
    uint32_t sent_at = 0;
    hod::grab::HoldArgs sent;
  };
  struct Copy {
    uint32_t holder = 0, grab = 0, serial = 0;
    uint16_t epoch = 0;
    uint8_t gen = 0;
    bool thrown = false;
    bool lost = false;      // its entry ended here by itself: not made again
    hod::grab::HoldArgs hold;
  };
  Msg Of(What what, const Mine& m) const;
  bool Try(uint32_t serial, Mine& m, uint32_t now);   // false: the owner did not answer in time
  void Make(uint16_t net_id, Copy& c);
  void Drop(std::map<uint16_t, Copy>::iterator it, hod::grab::End why);
  void Cancel(uint32_t serial, hod::grab::End why);
  void OnReq(uint32_t from, const Msg& m);
  void OnHold(uint32_t from, const Msg& m);

  Game* g_;
  uint32_t seed_ = 0, next_ = 1;
  std::map<uint32_t, Mine> mine_;     // by serial
  std::map<uint16_t, Copy> copies_;   // by net id
  Counts n_;
};

}  // namespace online::game::grabsync
