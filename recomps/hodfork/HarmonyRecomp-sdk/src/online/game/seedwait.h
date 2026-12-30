// OpenHoD online: a guest's wait for the stage's seed has an end (B-fork-online-guest-waits-seed).
//
// The stage loader (sub_82479998, its block's state +32) stays in state 1 until the host's seed is here (message type 4:
// lobby +235). Only a host makes one itself. The game has no time limit there, and it looks for a lost session only in
// state 11 (play; states 6 to 10 look at the profile's sign-in and the network's error only). So a guest whose seed never comes stood on the loading screen without end, with the link lost too.
//
// - The session is gone (this PC's link to the group, or the game's own session): the wait ends at once. A lost link is
//   never mended (mesh.h kLost is final).
// - The host is still there and the seed isn't after kLimit: the wait ends. Its lobby sends it as it starts the session,
//   and a guest's stage begins by that start: a slow host PC is no reason for a longer wait, and the whole room waits too.
// - The stage's host is left alone: it makes the seed in its first frame.
// - A guest that the game made the host since then (the host's game died or left) makes the seed only for others: the game
//   sends it to them. The game's network library drops a silent host after 5 to 9 s, long before this PC's link to him counts
//   as lost, at 20 to 22 s (B-fork-seed-wait-lost-host-alone), so the link alone doesn't tell. With nobody else in the room the
//   wait ends as lost. With others there the seed waits kSettle: players who died together are dropped one after the other.
//   If the group's host is not among them, the link may be the one that just died, and everyone's packets go through it:
//   then the seed waits up to kProve, until the link is lost or has proved to be there (Why::kHold).
// - The host may be gone before this PC's stage has its first frame (he closed his game right after Start). A PC that was a
//   guest up to kEarly before that frame is a guest of this stage too. That can't hold a rightful host, however short ago he was
//   a guest: one who starts a stage has made the seed in the lobby (824077B8) before his own stage begins, so he never waits.
// - A host who is only slow is still the game's host: nothing here ends the wait before kLimit.
// - The end is the game's own for a lost session: the loader goes to state 12 (what its states 6 to 11 do), with "lost"
//   in the lobby's two error words, so the menu opens its network error page. State 12 and what follows take a stage that has loaded
//   nothing. Never a seed of our own: the stage would start, alone, with whatever chapter the lobby showed last.
// - This PC leaves the game's room, never the group: the group's host can be a guest in the room, and its link is everyone's.
//
// Pure (unit-tested by src/online/tests/test_seedwait.cpp); seedwait_game.cpp runs it on the game.
#pragma once

#include <cstdint>

namespace online::game::seedwait {

inline constexpr uint64_t kLimit = 60'000;     // ms without the seed while the host is still there
inline constexpr uint64_t kLongFrame = 1'000;  // what one frame adds to that at most: a long frame is work, not a wait
inline constexpr uint64_t kProve = 20'000;     // ms a new host waits to see whether the link to the group's host is still there
inline constexpr uint64_t kSettle = 6'000;     // ms a new host waits in any case: others may be dropped a moment later
inline constexpr uint64_t kEarly = 30'000;     // ms before the stage's first frame in which a guest's part still counts
inline constexpr uint64_t kLeaveFor = 15'000;  // ms in which the game is asked again to leave its session
inline constexpr uint64_t kRefusedFor = kLeaveFor + 5'000;   // ms in which a refused stage may still begin

struct View {
  bool refused = false;       // this PC refused this stage (Refusal): the wait ends as lost, whoever is the host
  bool before = false;        // the loader is not in state 1 yet: who is the host is noted, nothing else
  bool waits = false;         // the loader stands in state 1 without the seed
  bool host = false;          // this PC is the game's host now
  bool was_guest = false;     // (read at the stage's first frame) it was a guest in the last kEarly
  bool game_session = false;  // the game has a session with this PC in it
  bool in_session = false;    // this PC is linked to the group
  bool others = false;        // (read while `host`) the game's room has other members
  bool group_host = false;    // (read while `host`) the group's host is this PC or one of them
};
enum class Why : uint8_t { kNone, kLost, kLate, kHold };   // kHold: go on waiting, and make no seed in this frame

class Wait {
 public:
  // Each frame of the stage task, before the loader runs. kLost, kLate: end the wait now.
  Why Step(const View& v, uint64_t now);
  void Clear() { running_ = false; }
  // This stage began with another host (`others` and `group_host` are wanted once this PC is the host).
  bool Guest() const { return running_ && !host_; }

 private:
  bool running_ = false, host_ = false;
  uint64_t looked_at_ = 0, waited_ = 0, held_ = 0;
};

// This PC refuses the stage being started or played: it leaves the room, and the loader ends the stage. It counts for that
// stage only. A stage that hasn't begun here yet is that one if it begins soon and not in another session.
class Refusal {
 public:
  void Begin(uint32_t session, uint64_t now) { on_ = true, begun_ = gone_ = false, session_ = session, at_ = now; }
  // Each frame of a stage's loader and of the leave. `session`: the game's session object now (0: none).
  void See(uint32_t session) { gone_ = gone_ || session != session_; }
  bool Counts(uint32_t session, uint64_t now) const {
    return on_ && (begun_ || (now - at_ < kRefusedFor && (!session || !gone_)));
  }
  void Begun() { begun_ = true; }   // the refused stage's loader runs: it stays refused to its end
  void Clear() { on_ = false; }

 private:
  bool on_ = false, begun_ = false, gone_ = false;
  uint32_t session_ = 0;
  uint64_t at_ = 0;
};

// The game's own leave of its session takes no call while the session is busy (being started, say): asked again until that
// session is gone, and never for another one (the player may open a room right after).
class Leave {
 public:
  void Begin(uint32_t session, uint64_t now) { session_ = session, since_ = now; }
  // Each frame. `session`: the game's session object now (0: none); `busy`: it takes no call now. True: ask now.
  bool Step(uint32_t session, bool busy, uint64_t now) {
    if (!session_ || session != session_ || now - since_ >= kLeaveFor) session_ = 0;
    return session_ && !busy;
  }
  bool Going() const { return session_ != 0; }

 private:
  uint32_t session_ = 0;
  uint64_t since_ = 0;
};

// The game's memory. `base`: guest address 0's host address; `block`: the loader's block (the stage task's +72).
bool Before(const uint8_t* base, uint32_t block);   // an online stage whose loader is in state 0
bool Waits(const uint8_t* base, uint32_t block);
// The loader ends the stage from here as one whose session is lost. False: it doesn't wait (any more), nothing is written.
bool Release(uint8_t* base, uint32_t block);
// The loader ends an online stage it loads or plays, the way the game does for a lost session. Asked before each run of the
// loader until true (state 12 or later: under way).
// - State 5 (loading): "the session is lost" is noted, and the game goes to state 12 by itself once all is loaded (8247A470).
// - States 6 to 11: noted, and state 12 (82479A84 to 82479AA0).
// - Before 5: not yet; the next states come by themselves.
// `no_players`: this PC has left the session before the players were made (its load stands still). State 3 would make none
// (or some, while the leave is under way): once the stage's files are there after all, state 12 comes in place of that.
bool EndStage(uint8_t* base, uint32_t block, bool no_players = false);
// A guest's: the host's "everybody is ready, go" (message type 6, 8247D240) would put the loader in state 7 whatever it does.
// Before state 6 this PC has not said that it is ready: the host goes without it, and the go would cut its load short.
bool GoTooEarly(const uint8_t* base, uint32_t block);
// The loader is on its way to state 5, or goes there with its next run. State 3 makes one player for each member of the
// session: the game must not leave its session before that.
bool MakesPlayers(const uint8_t* base, uint32_t block);

}  // namespace online::game::seedwait
