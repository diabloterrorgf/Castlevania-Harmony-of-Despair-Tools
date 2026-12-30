// OpenHoD online: R1 step 4b part 2, enemy state (EST) and easing (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §2
// kind 3, §3.3, §3.4, §4, §9 step 4b). For the local-copy classes (every PC runs the whole AI), the owner of an enemy
// (owners.h) sends its copy's state; every other PC keeps running its own AI and nudges its copy's position toward
// the owner's, extrapolated to now, a few pixels a frame at most: no snaps, never a position set outright.
//
// Sending (the owner, per owned enemy that is alive and active): every kNearEvery net frames (10 Hz) while a remote
// player is within one screen (kNearDx, kNearDy) of it, else every kFarEvery (2 Hz); at most kNearMax enemies at 10 Hz
// (the nearest; the rest fall to 2 Hz). Those at 2 Hz share kFarPerSecond records a second: up to 500 enemies get 2 Hz as
// asked, more take turns, the ones near a player first and then the one longest unsent. So EST stays under ~31 KB/s per
// peer however many enemies a stage has (8,000 at 2 Hz would be 416 KB/s).
//
// Easing (the others, each frame, for an enemy whose last EST came from its current owner at the current life and
// epoch and is at most kStaleFrames old): p = est + v * min(now - est_frame, kExtrapCap) / 60; e = |p - local|;
//   e < kDeadZone + |v| * (the frames past kExtrapCap) / 60
//                                       nothing (at 2 Hz an EST is up to 30 frames old: the owner's copy went on from p,
//                                       so a copy that far ahead of p is not pulled back toward where the enemy was)
//   e <= kNearErr and the same map area  move min(0.1 e, kStepNear) toward p
//   else                                 move min(0.1 e, kStepFar) toward p
// A flier (no collision step, +293 clear) never moves more than kStepNear a frame: no wall clamps it. A walker (+293
// set) moves at most kStepWalker a frame (its own step is up to 8 px, the floor and wall tests cover 16), never
// sideways against its own vx (the collision step tests walls only on the side vx points to: 82244240..8224427C),
// and never up while on the ground (+294 clear: a lift would make it airborne and float; Opus max review 2026-12-12).
//
// A walker's copy ahead of its owner's (Walk; B-fork-est-walker-runs-ahead): the rules above only ever bring a walking copy
// forward, and at each turn that took one in front further on. So it walks slower until the owner's is level: it gives back
// a part of the way its own step just took it (never more: the place between the last frame's and this one's needs no wall
// test, and it never walks backwards). How far ahead it is comes from the two copies' places at the EST's own frame, not from
// p, which runs on through a wall the owner's has turned at: copies in step are left alone at any speed and delay. And a
// copy that walks toward the owner's one, which walks the other way (one of them turned first), is not pulled to it.
// An enemy that sets out from its home again and again (the Zombie: rises there, walks at most ten seconds, sinks, and is home
// again) is eased only while both copies walk the same way and are nearer than half a round (SameRound): an EST doesn't say which round it
// is from, and a copy at its home was dragged to where the owner's still walked its last one (B-fork-est-zombie-dragged-from-home).
// The easing's way counts on its round's clock (RoundClock): the copy sinks where the owner's does, and as soon.
// The owner's velocity is clamped to kMaxSpeed (the integrate step's cap) for the extrapolation.
//
// Enemies on a patrol path (hod/levelrules/paths.cpp): the path moves them inside the integrate, their own +128 / +132
// stay the class's (0 for a Skeleton). So the owner sends the path's velocity (levelrules::PathMotion), and the others do
// not ease such a copy by its position: every PC walks the same path at the same speed, so the copy's own place at the
// EST's frame (Track) tells how far behind or ahead it is, and it walks a little faster or slower until that is made up
// (levelrules::PathCatchUp), with steps along the path when it is too far behind for that (PathPull). Only while no EST could be compared for kPathHold frames does the easing above run, its
// dead zone wider by the way the path may have taken either copy since the EST.
//
// EST wire (inside the side channel's R1 payload; little-endian; the FP header of desync.h): u8 version (kVersion),
// u8 kind (kKindEst), u16 seq, u32 frame; u16 n; then per enemy u16 net_id, u8 gen, u16 epoch, f32 x, f32 y, f32 vx,
// f32 vy (px/s), u8 facing (1 right, 0 left), f32 hp. (§2's u16 state is left out: nothing reads it in 4b.)
//
// Pure (unit-tested by src/online/tests/test_est.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>
#include <map>
#include <vector>

namespace online::game::est {

constexpr uint8_t kVersion = 1;
constexpr uint8_t kKindEst = 3;
constexpr uint32_t kNearEvery = 6;    // net frames between ESTs of an enemy near a remote player (10 Hz)
constexpr uint32_t kFarEvery = 30;    // otherwise (2 Hz)
constexpr size_t kNearMax = 19;       // enemies at 10 Hz at most (26 B x 19 x 10 Hz ~ 5 KB/s, + far ones)
constexpr uint32_t kFarPerSecond = 1000;  // records a second for all the others (26 KB/s)
constexpr float kNearDx = 704.f, kNearDy = 416.f;  // "within one screen" of a remote player (640x360 + margin)
constexpr size_t kPerMessage = 36;    // records per message (~950 bytes)
constexpr uint32_t kExtrapCap = 15;   // frames of extrapolation at most
constexpr uint32_t kStaleFrames = 60; // an EST older than this is not eased toward
constexpr float kDeadZone = 24.f, kNearErr = 256.f, kStepNear = 3.f, kStepFar = 8.f, kGain = 0.1f;
constexpr float kStepWalker = 4.f, kMaxSpeed = 480.f;
constexpr float kHoldFrom = kDeadZone;     // px ahead before a walker is held back,
constexpr float kHoldTo = 8.f;             //   and until it is only so much ahead (a frame or two of a fast one's way)
constexpr float kHoldLeast = 0.5f;         // the part of its step it gives back, up to kHoldMost the further ahead it is
constexpr float kHoldMost = 0.75f;         //   (all of it would be walking on the spot)
constexpr float kHoldAll = 96.f;
constexpr float kOtherWay = 160.f;          // px apart from which two that walk opposite ways count as doing different things
constexpr float kOneWayNear = 160.f;        // px apart from which two that cross one way may be in different crossings
constexpr float kRoundHalf = 5.f;           // s: half the longest round of the Zombie (ten seconds of walking)
constexpr float kStill = 0.5f;             // px/s: slower than this, it stands
constexpr size_t kTrackMax = 90;           // frames of its own places a copy on a path keeps (more than kStaleFrames)
constexpr uint32_t kPathHold = 120;        // frames without a comparison before such a copy is eased by position again
constexpr uint32_t kPathTurn = 30;         // frames a copy may have turned before the owner's and only be ahead of it
constexpr float kPathDead = 3.f;           // px along the path, or kPathDeadFrames of its speed: not made up (the two
constexpr float kPathDeadFrames = 1.5f;    //   PCs' frames are matched to about one)

struct Est {
  uint16_t net_id = 0;
  uint8_t gen = 0;
  uint16_t epoch = 0;
  float x = 0.f, y = 0.f, vx = 0.f, vy = 0.f;
  uint8_t facing = 0;
  float hp = 0.f;
};

// One or more messages of at most kPerMessage records each (seq counts up from `seq`, which is advanced).
std::vector<std::vector<uint8_t>> Encode(const std::vector<Est>& records, uint16_t* seq, uint32_t frame);
// A well-formed message gives true; a record with an out-of-range field is left out of `out` (the rest are kept).
bool Decode(const uint8_t* data, size_t size, std::vector<Est>* out, uint32_t* frame);
// The fields are in range (position and velocity under 1e7, hp finite): the sender skips any other record.
bool Sendable(const Est& e);

// The send schedule of the owner.
struct Candidate {
  uint16_t net_id = 0;
  float near_dist = 0.f;  // distance to the nearest remote player
  bool near = false;      // a remote player within kNearDx/kNearDy
};
class Schedule {
 public:
  void Reset() { last_.clear(), credit_ = kCreditMax; }
  // The indexes into `c` whose EST is due at net frame `now` (and marks them sent).
  std::vector<size_t> Due(uint32_t now, const std::vector<Candidate>& c);

 private:
  // The 2 Hz records allowed now, in sixtieths of one: kFarPerSecond a net frame, half a second saved up at most
  static constexpr uint64_t kCreditMax = kFarPerSecond * 30ull;
  std::map<uint16_t, uint32_t> last_;  // net id -> net frame of its last EST
  uint64_t credit_ = kCreditMax;
  uint32_t credit_at_ = 0;
};

struct EaseIn {
  float x = 0.f, y = 0.f;  // the local copy
  Est est;                 // the owner's last EST
  uint32_t est_frame = 0;  // its frame, mapped to our net frame
  uint32_t now = 0;
  bool same_area = false;  // p and the local copy are in the same map area (both > 0)
  bool flier = false;      // no collision step (+293 clear)
  float vx_local = 0.f;    // the local copy's own vx (+128), for a walker
  bool on_ground = false;  // a walker on the ground (+294 clear)
  float path_speed = 0.f;  // on a patrol path: its speed (px/s; 0: not on one)
  float ahead = 0.f;       // a walker: px ahead of its owner's on their way (Walk::ahead)
  bool pit_left = false, pit_right = false;  // as SettleIn's
  bool one_way = false;    // a flier that crosses the room one way and starts over at either edge (medusa): eased only
                           // while the owner's copy crosses the same way, and never backwards
};
struct EaseOut {
  bool move = false;
  float dx = 0.f, dy = 0.f;
  float err = 0.f;  // e
  float dead = 0.f;  // the dead zone it was held against
};
// The extrapolated point p (false when the EST is stale).
bool Target(const EaseIn& in, float* px, float* py);
EaseOut Ease(const EaseIn& in);

// An enemy that sets out from its home again and again: the owner's is taken to walk the same round as this copy.
bool SameRound(const EaseIn& in);
// The seconds it has walked in this round, once the easing has moved it by dx (vx: its own, not 0).
float RoundClock(float clock, float dx, float vx);

// A walker's copy on this PC against its owner's ESTs: how far ahead on their way it is, and what it gives back a frame.
class Walk {
 public:
  void Add(uint32_t frame, float x, float vx);  // its place, one a net frame
  void Compare(const Est& e, uint32_t est_frame);  // an EST (the same one again changes nothing)
  // step: the way its own walk took it this frame (x now minus x at the last frame's end); vx: its own now. What to add to x:
  // 0, or against the step and smaller than it.
  float Hold(float step, float vx);
  // What a copy behind goes on along vx a frame (a Trail kind's; the others are eased toward p). 0 up to kHoldFrom px behind.
  float Hurry(float vx);
  void Pushed(float dx, float vx);  // the easing moved it by dx
  float ahead() const { return ahead_; }

 private:
  struct Place {
    uint32_t frame;
    float x, vx;
    float made_up;  // px on its way the easing had given it by then
  };
  std::deque<Place> places_;
  float made_up_ = 0.f, ahead_ = 0.f;
  bool holding_ = false, hurrying_ = false, any_ = false;
  uint32_t looked_ = 0;                      // the last EST's frame
};

// The kinds that joined later (DLC enemies, copies with settings of their own): eased by what the two copies' places in the
// EST's own frame are apart, never by p. A DLC enemy dives, dashes and jumps, where p runs on past the turn: copies in step
// would be moved for it. Here they are left alone at any speed and delay, so a fight in which nobody's game stops is the
// module's own.
class Trail {
 public:
  void Add(uint32_t frame, float x, float y, float vx, float vy);  // our copy's place, one a net frame
  void Compare(const Est& e, uint32_t est_frame);
  void Moved(float dx, float dy);                                  // the easing did
  bool known() const { return known_; }
  float ex() const { return ex_; }  // from our copy to the owner's
  float ey() const { return ey_; }
  bool Pulling();                   // from kDeadZone px on until kHoldTo

 private:
  struct Place {
    uint32_t frame;
    float x, y, vx, vy, given_x, given_y;
  };
  std::deque<Place> places_;
  float given_x_ = 0.f, given_y_ = 0.f, ex_ = 0.f, ey_ = 0.f;
  bool known_ = false, pulling_ = false;
  uint32_t looked_ = 0;
};
struct SettleIn {
  float step = 0.f;        // the way its own walk took it this frame (x now minus x at the last frame's end)
  float vx = 0.f;          // its own
  bool flier = false;      // no collision step
  bool on_ground = false;
  bool falls = true;       // gravity pulls it (a jump or fall is left alone: moved, it would end somewhere else)
  bool one_way = false;    // as EaseIn's
  bool turns = false;      // a flier that goes to and fro: while the two fly opposite ways it is not pulled back against its
                           // own flight (kStepNear is more than it flies: it would never reach its wall and turn)
  float half_way = kOneWayNear;  // half the way it crosses: further apart, one of the two has started over already
  bool pit_left = false, pit_right = false;  // no floor under the foot on that side kStepWalker further on: not moved there
  float est_vx = 0.f;      // the owner's
};
struct SettleOut {
  bool move = false;
  float dx = 0.f, dy = 0.f, err = 0.f;
};
// A walker that runs on the spot at a wall it doesn't see, while its owner's runs the other way (at the other wall, on the
// spot as well, or back already). Not moved against its own way, it would stay there: B-fork-panther-wrong-wall-online
constexpr float kSpotStep = 1.f, kSpotSpeed = 60.f;   // (px a frame: the wall push keeps the fraction of its place, so it jitters by 0.5)
// way: from where the last frame left it, after the wall, to where the one before did (SettleIn's step is taken before the
// wall gives it back: 2.5 px a frame)
constexpr bool OnTheSpot(const SettleIn& in, float way) {
  return in.on_ground && !in.flier && way < kSpotStep && way > -kSpotStep &&
         ((in.vx > kSpotSpeed && in.est_vx < -kSpotSpeed) || (in.vx < -kSpotSpeed && in.est_vx > kSpotSpeed));
}
// What to move the copy by this frame; walk and trail are told.
SettleOut Settle(const SettleIn& in, Walk* walk, Trail* trail);

// The places of this PC's copy of an enemy on a path, one a net frame, against its owner's ESTs.
struct PathPlace {
  uint32_t frame = 0;
  float x = 0.f, y = 0.f, vx = 0.f, vy = 0.f;  // vx, vy: the path's velocity (0 at a point)
  float made_up = 0.f;                         // px along the path made up so far (levelrules::PathMove)
};
class Track {
 public:
  void Add(const PathPlace& p);
  // An EST of frame est_frame: true with *behind = px along the path still to make up now (+ behind the owner's, 0 inside
  // the dead zone). False: can't be told from this one (no place kept near that frame, one of the two stood at a point,
  // walked another way or is not on this path). *apart (may be null): both walk at the path's speed, but another way: the
  // PCs' records of the path differ, or the owner's has turned first (levelrules::PathTurn). A copy that only turned
  // first, at most kPathTurn frames ago, is ahead of the owner's by its way since then, not apart.
  bool Behind(const Est& e, uint32_t est_frame, float path_speed, float* behind, bool* apart = nullptr) const;

 private:
  std::deque<PathPlace> places_;
};

}  // namespace online::game::est
