// OpenHoD online: test faults for kits (R1_NETSYNC_DESIGN.md §8 H9 in the HoD Tools repo; kits K1b, K3, K6).
//
// Off unless the start has HOD_FAULTS (kits only; never a --hod.* argument, never in the Mod Loader). Example:
//   HOD_FAULTS=drop=10,burst=20,burst_every=5000,delay=80,jitter=40,to=10.1.2.3,type=3
//     drop=P          drop P % of outgoing game datagrams (0-100)
//     burst=N         every burst_every ms (default 5000), drop N outgoing game datagrams in a row
//     delay=MS        hold every outgoing game datagram MS ms before sending it
//     jitter=MS       plus or minus up to MS ms on top of delay (datagrams may then arrive out of order, as on UDP)
//     rdelay=MS       hold every outgoing reliable side-channel message (side.h Lane::kReliable) MS ms, kept in order
//     rkind=K         rdelay holds only the side kind K (side.h SendKind's first byte, e.g. 7 = the host's spawns, SPN):
//                     every other message goes at once and so overtakes the held ones (needs rdelay)
//     to=A.B.C.D      only to this member's virtual address, datagrams and rdelay alike (default: to every member)
//     type=T          the game layer drops the next game message of type T once (H7 send tap; TakeDropType)
//     knock=PX        on this PC, each enemy copy that is eased toward its owner's (est.h) is pushed PX px sideways once,
//                     to see it ease back (knock=300 to the right, knock=-300 to the left). Nothing is sent or dropped
//     cutlink=NAME    at this PC's next handoff of an enemy to the player NAME (R1's OWN), once: that player doesn't get the
//                     message and the direct link to it closes, as when a link breaks with the message on the way. Both stay
//                     in the game through the host, and no other link is touched. It waits for a handoff while there is a
//                     direct link, so not on the host's PC (its links are everybody's way). The log says when it strikes
// "Outgoing game datagrams" are everything on the unreliable lane: the game's own datagrams and the R1 side
// channel's unreliable records. On the reliable lane only rdelay acts, and only on the side channel: the lobby's and the
// control features' messages are never touched, and nothing there is ever dropped or reordered, but for cutlink's one message.
//
// No SDK or game headers: unit-tested natively (src/online/tests/test_faults.cpp).

#pragma once

#include <cstdint>
#include <mutex>
#include <random>
#include <string>

namespace online::faults {

struct Config {
  int drop_pct = 0;
  int burst = 0;
  int burst_every_ms = 5000;
  int delay_ms = 0;
  int jitter_ms = 0;
  int rdelay_ms = 0;
  int rdelay_kind = -1;  // rkind: the only side kind rdelay holds; -1 = every kind
  uint32_t to = 0;  // virtual address, host byte order; 0 = every member
  int drop_type = -1;
  int knock_px = 0;
  std::string cut_link;  // the player's name; empty: none

  bool Any() const {
    return drop_pct > 0 || burst > 0 || delay_ms > 0 || jitter_ms > 0 || rdelay_ms > 0 || drop_type >= 0 ||
           knock_px != 0 || !cut_link.empty();
  }
};

// Parses the HOD_FAULTS text. False with `error` on a bad item (the start then runs without faults).
bool Parse(const std::string& text, Config* out, std::string* error);
std::string Describe(const Config& c);

struct Counts {
  uint64_t seen = 0, dropped = 0, delayed = 0, type_drops = 0, rdelayed = 0;
};

class Engine {
 public:
  Engine() = default;
  void Configure(const Config& c, uint64_t seed);
  bool Active() const;

  // One outgoing game datagram to `dst` at `now_ms`: false = drop it; true = send it at *release_ms (== now_ms when
  // there is no delay). Thread-safe.
  bool Decide(uint32_t dst, uint64_t now_ms, uint64_t* release_ms);
  // One outgoing reliable side-channel message to `dst`, of side kind `kind` (its first byte; -1: unknown): how long
  // to hold it (ms), 0 = send it now. Thread-safe.
  int HoldReliable(uint32_t dst, int kind = -1);
  // True exactly once for the configured type (then the type fault is used up). Thread-safe.
  bool TakeDropType(int type);
  // The push of knock=PX (0: none), for the easing (desync_game.cpp). Thread-safe.
  int KnockPx() const;
  // cutlink=NAME, not used up yet, and this is the player. UseCutLink: it struck. Thread-safe.
  bool CutsLink(const std::string& name) const;
  void UseCutLink();
  Counts counts() const;

 private:
  mutable std::mutex mu_;
  Config c_;
  std::mt19937_64 rng_;
  uint64_t next_burst_ = 0;
  int burst_left_ = 0;
  bool type_used_ = false;
  bool cut_used_ = false;
  Counts n_;
};

}  // namespace online::faults
