// OpenHoD online: R1 H2, the net frame (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §3 header `frame`, §8 H2).
//
// The net frame is a 60 Hz counter of this PC: it starts at 0 at the stage's type-6 countdown end (R1_NETSYNC_DESIGN.md
// §3; the stage task's state 7 -> 8, read by the stage update hook, netframe_game.cpp; the stage enter is seconds
// earlier, before the stage loads) and counts real time at a fixed 1/60 s, whatever the frame rate. Each PC
// starts its own; a received `frame` is mapped to ours with the sender's offset, which a clock exchange on the side
// channel's unreliable lane measures (NTP style):
//   ping  {kind 2, sub 0, u16 gen_a, i64 t_a}                      A's net time in microseconds when sent
//   pong  {kind 2, sub 1, u16 gen_a, i64 t_a, u16 gen_b, i64 t_b}  B's net time when it answered
// A then has rtt = now_a - t_a and offset(B) = t_b + rtt/2 - now_a (B's clock minus ours). Of the last kSamples
// samples from one peer the one with the smallest rtt wins (queueing only ever adds delay). `gen` counts this PC's
// stage starts: a pong for an earlier start of ours is dropped, and a peer's samples are forgotten when its gen
// changes (it started a new stage), so offsets never mix two stages.
//
// Clock is the pure part (times passed in; unit-tested by src/online/tests/test_netframe.cpp). netframe_game.cpp
// runs it: the stage hooks, steady_clock, a ping to every member every kPingEveryUs, and the side channel.
#pragma once

#include <cstdint>
#include <map>
#include <mutex>
#include <vector>

namespace online::game::netframe {

constexpr uint8_t kKind = 2;           // the side channel kind of a clock message
constexpr int kSamples = 8;
constexpr int64_t kPingEveryUs = 500000;
constexpr int64_t kMaxNetUs = int64_t{30} * 24 * 3600 * 1000000;  // a stage of 30 days: no real net time is longer
constexpr int64_t kFrameUs = 1000000 / 60;  // (16666: frames are floor(us * 60 / 1e6), not us / kFrameUs)

int64_t FrameOf(int64_t net_us);  // floor(net_us * 60 / 1e6); negative before the start

class Clock {
 public:
  // A stage started here at now_us (steady time); Stop: no stage.
  void Start(int64_t now_us);
  void Stop();
  bool Started() const;
  uint16_t Gen() const;
  // This PC's net time / net frame at now_us (0 when not started).
  int64_t NetUs(int64_t now_us) const;
  uint32_t Frame(int64_t now_us) const;

  // A ping to send now (empty when not started).
  std::vector<uint8_t> MakePing(int64_t now_us) const;
  // A received clock message (the side channel kind byte stripped: data[0] = sub). A ping gives a pong to send back
  // to `from` (returned; empty when we have nothing to answer with); a pong adds a sample.
  std::vector<uint8_t> OnMessage(uint32_t from, const uint8_t* data, size_t size, int64_t now_us);

  // The peer's clock minus ours, in microseconds / whole frames (false until a sample).
  bool OffsetUs(uint32_t peer, int64_t* out) const;
  // A frame the peer stamped, in our net frames (false until a sample).
  bool MapFrame(uint32_t peer, uint32_t their_frame, uint32_t* out) const;
  // The best sample's rtt (diagnostics).
  bool RttUs(uint32_t peer, int64_t* out) const;
  void Forget(uint32_t peer);

 private:
  struct Sample {
    int64_t rtt_us;
    int64_t offset_us;
  };
  struct Peer {
    uint16_t gen = 0;
    bool have_gen = false;
    std::vector<Sample> samples;  // newest last, at most kSamples
  };
  const Sample* Best(uint32_t peer) const;  // (mu_ held)

  mutable std::mutex mu_;
  bool started_ = false;
  uint16_t gen_ = 0;
  int64_t start_us_ = 0;
  std::map<uint32_t, Peer> peers_;
};

// netframe_game.cpp: the clock R1 uses (its Frame() and MapFrame()), and its wiring.
Clock& Get();
uint32_t Now();  // our net frame now (0 when no stage)
int64_t NowUs();  // our net time now in microseconds (-1 when no stage; R1 step 6's stamps and measurements)
// startup.cpp: arm with the stage hooks once online is up (title update 2 builds only), disarm at shutdown.
void Arm(bool title_update);
void Disarm();

}  // namespace online::game::netframe
