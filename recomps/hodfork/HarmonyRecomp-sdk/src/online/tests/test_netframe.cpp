// OpenHoD online: R1 H2 net frame clock (netframe.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>

#include "../game/netframe.h"

using namespace online::game::netframe;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

// One exchange A -> B -> A over a link with the given one-way delays (both PCs share one steady time base here).
static void Exchange(Clock& a, Clock& b, uint32_t a_addr, uint32_t b_addr, int64_t t, int64_t there_us,
                     int64_t back_us) {
  const auto ping = a.MakePing(t);
  const auto pong = b.OnMessage(a_addr, ping.data(), ping.size(), t + there_us);
  a.OnMessage(b_addr, pong.data(), pong.size(), t + there_us + back_us);
}

int main() {
  CHECK(FrameOf(0) == 0 && FrameOf(16666) == 0 && FrameOf(16667) == 1 && FrameOf(1000000) == 60);
  CHECK(FrameOf(-1) == -1);

  const uint32_t A = 0x0A000001, B = 0x0A000002;
  // Not started: no ping, no frame, no answer.
  {
    Clock a;
    CHECK(a.MakePing(5).empty() && a.Frame(5) == 0 && !a.Started());
    const uint8_t ping[] = {0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0};
    CHECK(a.OnMessage(B, ping, sizeof(ping), 10).empty());
  }
  // B started 2 s after A (its clock is 2 s behind): offset -2 s; symmetric 30 ms each way -> exact.
  {
    Clock a, b;
    a.Start(1000000);
    b.Start(3000000);
    CHECK(a.Frame(1000000 + 1000000) == 60);
    Exchange(a, b, A, B, 5000000, 30000, 30000);
    int64_t off = 0, rtt = 0;
    CHECK(a.OffsetUs(B, &off) && off == -2000000);
    CHECK(a.RttUs(B, &rtt) && rtt == 60000);
    uint32_t mapped = 0;
    // B's frame 60 (B's net 1 s) = our net 3 s = our frame 180.
    CHECK(a.MapFrame(B, 60, &mapped) && mapped == 180);
    CHECK(!a.MapFrame(A, 60, &mapped));
    // Asymmetric delay on a slower sample does not win over the fast one.
    Exchange(a, b, A, B, 6000000, 200000, 10000);
    CHECK(a.OffsetUs(B, &off) && off == -2000000);
  }
  // A pong for our earlier start is dropped; our restart forgets the samples.
  {
    Clock a, b;
    a.Start(0);
    b.Start(0);
    const auto ping = a.MakePing(100000);
    const auto pong = b.OnMessage(A, ping.data(), ping.size(), 110000);
    a.Start(150000);  // (a new stage here)
    a.OnMessage(B, pong.data(), pong.size(), 160000);
    int64_t off = 0;
    CHECK(!a.OffsetUs(B, &off));
    Exchange(a, b, A, B, 200000, 1000, 1000);
    CHECK(a.OffsetUs(B, &off) && off == 150000);
  }
  // The peer's new stage (its gen changes) drops the samples taken against its earlier one.
  {
    Clock a, b;
    a.Start(0);
    b.Start(0);
    Exchange(a, b, A, B, 100000, 1000, 1000);  // rtt 2000, offset 0
    b.Start(500000);                            // B's new stage: its clock jumps back 0.5 s
    Exchange(a, b, A, B, 600000, 5000, 5000);  // rtt 10000 (slower), offset -500000
    int64_t off = 0;
    CHECK(a.OffsetUs(B, &off) && off == -500000);  // (the faster old sample is gone)
  }
  // A pong whose times no stage can have (damaged, or a modified game) is no sample: its frames would overflow.
  {
    Clock a;
    a.Start(1000);
    const auto pong = [&](int64_t t_a, int64_t t_b) {
      auto p = a.MakePing(1000);
      p[0] = 1;
      for (int i = 0; i < 8; ++i) p[3 + i] = static_cast<uint8_t>(static_cast<uint64_t>(t_a) >> (8 * i));
      p.push_back(1), p.push_back(0);
      for (int i = 0; i < 8; ++i) p.push_back(static_cast<uint8_t>(static_cast<uint64_t>(t_b) >> (8 * i)));
      a.OnMessage(B, p.data(), p.size(), 2000);
    };
    int64_t off = 0;
    for (const int64_t bad : {INT64_MIN, INT64_MIN / 60, int64_t{-1}, kMaxNetUs + 1, INT64_MAX / 60, INT64_MAX}) {
      pong(0, bad);
      CHECK(!a.OffsetUs(B, &off));
    }
    pong(INT64_MIN, 5000);
    pong(-1, 5000);
    CHECK(!a.OffsetUs(B, &off));
    pong(0, kMaxNetUs);  // (the longest one: taken, and its frames are still in range)
    uint32_t f = 1;
    CHECK(a.OffsetUs(B, &off) && a.MapFrame(B, 0xFFFFFFFFu, &f) && a.MapFrame(B, 0, &f) && f == 0);
  }
  // Truncated and unknown messages do nothing; Stop clears; Forget drops a peer.
  {
    Clock a, b;
    a.Start(0);
    b.Start(0);
    const uint8_t junk[] = {1, 0, 0};
    CHECK(a.OnMessage(B, junk, sizeof(junk), 10).empty());
    const uint8_t other[] = {7, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
    CHECK(a.OnMessage(B, other, sizeof(other), 10).empty());
    Exchange(a, b, A, B, 1000, 100, 100);
    int64_t off = 0;
    CHECK(a.OffsetUs(B, &off));
    a.Forget(B);
    CHECK(!a.OffsetUs(B, &off));
    Exchange(a, b, A, B, 2000, 100, 100);
    a.Stop();
    CHECK(!a.OffsetUs(B, &off) && a.MakePing(3000).empty());
  }

  std::printf(g_failures ? "test_netframe: %d failure(s)\n" : "test_netframe: all passed\n", g_failures);
  return g_failures ? 1 : 0;
}
