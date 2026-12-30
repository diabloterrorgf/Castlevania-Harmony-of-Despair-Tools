// OpenHoD online: R1 H6 reliable game types, wire and queue (reltypes.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>

#include "../game/reltypes.h"

using namespace online::game::reltypes;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static Pending Msg(uint32_t from, uint8_t type, uint8_t byte) {
  Pending p;
  p.from = from;
  p.type = type;
  p.payload = {byte};
  return p;
}

int main() {
  // Wire.
  {
    const uint8_t data[] = {1, 2, 3};
    const auto w = Encode(9, data, sizeof(data));
    uint8_t type = 0;
    std::vector<uint8_t> payload;
    CHECK(w.size() == 4 && Decode(w.data(), w.size(), &type, &payload) && type == 9 && payload.size() == 3 &&
          payload[2] == 3);
    const auto empty = Encode(16, nullptr, 0);
    CHECK(Decode(empty.data(), empty.size(), &type, &payload) && type == 16 && payload.empty());
    CHECK(!Decode(nullptr, 0, &type, &payload));
    std::vector<uint8_t> big(2 + kMaxLen, 0);
    CHECK(!Decode(big.data(), big.size(), &type, &payload));
  }
  // Drain: mapped senders are delivered in order; an unmapped sender waits, and its later messages wait behind it.
  {
    Queue q;
    q.Push(Msg(1, 3, 10));
    q.Push(Msg(2, 3, 20));
    q.Push(Msg(1, 9, 11));
    bool two_known = false;
    std::vector<int> got;
    auto id_of = [&](uint32_t from, uint8_t* id) {
      if (from == 2 && !two_known) return false;
      *id = static_cast<uint8_t>(from + 100);
      return true;
    };
    auto deliver = [&](uint8_t id, const Pending& p) { got.push_back(id * 1000 + p.payload[0]); };
    q.Drain(id_of, deliver);
    CHECK(got.size() == 2 && got[0] == 101010 && got[1] == 101011 && q.Size() == 1);
    q.Push(Msg(2, 3, 21));  // (arrives while 20 still waits)
    q.Drain(id_of, deliver);  // still unknown: both wait, in order
    CHECK(got.size() == 2 && q.Size() == 2);
    two_known = true;
    q.Drain(id_of, deliver);
    CHECK(got.size() == 4 && got[2] == 102020 && got[3] == 102021 && q.Size() == 0 && q.Dropped() == 0);
  }
  // A sender that never gets a member id is dropped after kWaitFrames drains.
  {
    Queue q;
    q.Push(Msg(5, 3, 1));
    int delivered = 0;
    for (int i = 0; i < kWaitFrames; ++i)
      q.Drain([](uint32_t, uint8_t*) { return false; }, [&](uint8_t, const Pending&) { ++delivered; });
    CHECK(delivered == 0 && q.Size() == 0 && q.Dropped() == 1);
  }
  // Full queue.
  {
    Queue q;
    const size_t each = kPendingBytes + Msg(1, 3, 0).payload.size();
    size_t taken = 0;
    while (taken < 1000000 && q.Push(Msg(1, 3, 0))) ++taken;
    CHECK(taken == kQueueBytes / each && taken > 100000 && q.Dropped() == 1);
    int delivered = 0;
    q.Drain([](uint32_t, uint8_t* id) { return *id = 1, true; }, [&](uint8_t, const Pending&) { ++delivered; });
    CHECK(size_t(delivered) == taken && q.Push(Msg(1, 3, 0)));
    q.Clear();
    CHECK(q.Size() == 0);
  }

  std::printf(g_failures ? "test_reltypes: %d failure(s)\n" : "test_reltypes: all passed\n", g_failures);
  return g_failures ? 1 : 0;
}
