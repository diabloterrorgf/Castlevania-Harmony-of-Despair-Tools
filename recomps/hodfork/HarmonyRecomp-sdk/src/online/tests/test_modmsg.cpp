// OpenHoD online: what a script mod sends to the other PCs, of any size, the pure core (src/online/game/modmsg.h): two
// simulated players over a slow link, and damaged packets.
#include <cstdio>
#include <deque>
#include <random>
#include <string>
#include <vector>

#include "../game/modmsg.h"

using namespace online::game::modmsg;

static int g_fail = 0;
#define CHECK(x)                                               \
  do {                                                         \
    if (!(x)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); \
      ++g_fail;                                                \
    }                                                          \
  } while (0)

using Bytes = std::vector<uint8_t>;

static Message Msg(const std::string& name, size_t n, uint8_t seed = 1) {
  Message m;
  m.tag = 0x9234, m.stage = 0x89ABCDEF, m.name = name, m.value.resize(n);
  for (size_t i = 0; i < n; ++i) m.value[i] = static_cast<uint8_t>(i * 31 + seed);
  return m;
}
static bool Same(const Message& a, const Message& b) {
  return a.what == b.what && a.tag == b.tag && a.number == b.number && a.stage == b.stage && a.name == b.name && a.value == b.value;
}

// One player's end of a link to the other: `rate` bytes a frame arrive over there, the rest waits on the way.
struct Player {
  Outbox out;
  Inbox in;
  std::deque<Bytes> wire;  // to this player
  std::vector<Message> got;
  int bad = 0;
};
struct Pair {
  Player a, b;
  size_t rate = 1 << 20;
  uint64_t now = 1000;
  uint32_t most = 0;  // the most that was on the way
  void Send(Player& from, Player& to) {
    Bytes p;
    while (from.out.Next(&p)) to.wire.push_back(p), from.out.Sent(now);
    if (from.out.OnTheWay() > most) most = from.out.OnTheWay();
    if (from.in.Ack(true, &p)) to.wire.push_back(p);
  }
  void Take(Player& p) {
    for (size_t left = rate; !p.wire.empty() && left;) {
      const Bytes d = p.wire.front();
      if (d.size() > left && left != rate) break;
      left -= std::min(left, d.size());
      p.wire.pop_front();
      uint32_t n = 0;
      Bytes whole;
      if (d[0] == kAck) {
        CHECK(ReadAck(d.data() + 1, d.size() - 1, &n));
        p.out.Acked(n, now);
      } else if (const auto g = p.in.Part(d.data() + 1, d.size() - 1, &whole); g == Inbox::Got::kWhole) {
        Message m;
        if (Decode(whole.data(), whole.size(), &m)) p.got.push_back(m);
        else ++p.bad;
      } else if (g == Inbox::Got::kBad) {
        ++p.bad;
      }
    }
  }
  void Frame() { now += 16, Send(a, b), Send(b, a), Take(a), Take(b); }
};

static void TestWire() {
  Message m, back;
  for (const Message& w : {Msg("hp", 1), Msg("a_long-name_0123456789", 300), Msg(std::string(kMaxName, 'x'), 70000)}) {
    const Bytes e = Encode(w);
    CHECK(Decode(e.data(), e.size(), &back) && Same(w, back));
    for (size_t n = 0; n < 12 + w.name.size() + 1; ++n) CHECK(!Decode(e.data(), n, &back));
  }
  m = Msg("", 5), m.what = What::kValue, m.number = 0xFEDCBA98, m.stage = 0;
  Bytes e = Encode(m);
  CHECK(Decode(e.data(), e.size(), &back) && Same(m, back));
  e[1] &= 0x7F;
  CHECK(!Decode(e.data(), e.size(), &back));  // no mod's number
  e = Encode(m), e[0] = 3;
  CHECK(!Decode(e.data(), e.size(), &back));
  for (const char* bad : {"", "Name", "a b", "a.b"}) {
    e = Encode(Msg(bad, 4));
    CHECK(!Decode(e.data(), e.size(), &back));
  }
  m = Msg("n", 4), m.number = 1, e = Encode(m);
  CHECK(!Decode(e.data(), e.size(), &back));
  m = Msg("n", 4), m.stage = 0, e = Encode(m);  // (sent in no stage)
  CHECK(!Decode(e.data(), e.size(), &back));
  m = Msg("", 4), m.what = What::kValue, e = Encode(m);
  CHECK(!Decode(e.data(), e.size(), &back));
}

static void TestTwoPlayers() {
  Pair p;
  std::vector<Message> sent, answers;
  for (size_t n : {1, 100, 16 * 1024 - 13, 16 * 1024 - 12, 16 * 1024, 100000, 1000000}) {
    sent.push_back(Msg("m", n, static_cast<uint8_t>(n)));
    answers.push_back(Msg("answer", n / 2 + 1, 7));
    CHECK(p.a.out.Push(Encode(sent.back())) && p.b.out.Push(Encode(answers.back())));
    CHECK(!p.a.out.Push(Encode(Msg("more", 5))));  // (one waits already)
    for (int f = 0; f < 200 && (p.b.got.size() < sent.size() || p.a.got.size() < answers.size()); ++f) p.Frame();
  }
  CHECK(p.a.got.size() == answers.size() && p.b.got.size() == sent.size() && !p.a.bad && !p.b.bad);
  for (size_t k = 0; k < sent.size() && k < p.b.got.size(); ++k) CHECK(Same(sent[k], p.b.got[k]));
  for (size_t k = 0; k < answers.size() && k < p.a.got.size(); ++k) CHECK(Same(answers[k], p.a.got[k]));
  CHECK(p.most <= kWindow && p.most > kWindow / 2);
  for (int f = 0; f < 5; ++f) p.Frame();
  CHECK(p.a.out.OnTheWay() == 0 && p.b.out.OnTheWay() == 0);
}

// The link decides how much goes: a script that sends every frame gets through what fits, and hears when it doesn't.
static void TestRates() {
  size_t through[2] = {};
  for (int k = 0; k < 2; ++k) {
    Pair p;
    p.rate = k ? 200000 : 2000;
    int taken = 0;
    for (int f = 0; f < 600; ++f) {
      for (int i = 0; i < 20; ++i) taken += p.a.out.Push(Encode(Msg("tick", 100, static_cast<uint8_t>(f)))), p.Send(p.a, p.b);
      p.Frame();
      CHECK(p.a.out.OnTheWay() <= kWindow);
    }
    const size_t in_time = p.b.got.size();
    for (int f = 0; f < 200; ++f) p.Frame();
    CHECK(static_cast<int>(p.b.got.size()) == taken && !p.b.bad);  // what was taken came, all of it
    through[k] = in_time;
  }
  std::printf("  600 frames: %zu messages over 2,000 bytes a frame, %zu over 200,000\n", through[0], through[1]);
  CHECK(through[1] == 12000 && through[0] > 5000 && through[0] < 11000);
}

static void TestLostLink() {
  static_assert(!Past(5, 9, 1000) && !Past(1009, 9, 1000) && Past(1010, 9, 1000));  // (a time from later than now is not long ago)
  Pair p;
  CHECK(p.a.out.Push(Encode(Msg("big", 400000))));
  p.Send(p.a, p.b);
  p.b.wire.pop_back();  // the link breaks: a part of it never comes
  p.Take(p.b);
  p.b.in = {};
  CHECK(!p.a.out.Lost(p.now + kLostMs - 1) && p.a.out.OnTheWay() == kWindow && !p.a.out.Push(Encode(Msg("x", 1))));
  p.now += kLostMs + 1;
  CHECK(p.a.out.Lost(p.now) && p.a.out.OnTheWay() == 0 && !p.a.out.Lost(p.now));
  CHECK(p.a.out.Push(Encode(Msg("after", 50000))));
  for (int f = 0; f < 20; ++f) p.Frame();
  CHECK(p.b.got.size() == 1 && p.b.got[0].name == "after");
  // the other end still has half a message: the next first part starts anew
  Inbox in;
  Bytes w;
  const uint8_t half[] = {1, 0, 0, 0, 9, 1, 2, 3}, whole[] = {3, 0, 0, 0, 2, 5, 6};
  CHECK(in.Part(half, sizeof half, &w) == Inbox::Got::kMore);
  CHECK(in.Part(whole, sizeof whole, &w) == Inbox::Got::kWhole && w == (Bytes{5, 6}));
}

static void TestDamaged() {
  Bytes w;
  const std::vector<Bytes> bad = {
      {}, {1}, {3, 0, 0, 0, 2}, {0, 1, 2},                  // nothing in it; a later part with none before
      {3, 0, 0, 0, 0, 1}, {3, 0xFF, 0, 0, 0, 1},            // no size, more than a mod has
      {3, 0, 0, 0, 2, 1, 2, 3}, {3, 0, 0, 0, 5, 1, 2},      // more and less than it says
      {1, 0, 0, 0, 2, 1, 2}, {7, 0, 0, 0, 2, 1, 2},         // whole but not said to be; an unknown flag
      Bytes(5 + kPartBytes + 1, 1)};
  for (const Bytes& b : bad) {
    Inbox in;
    CHECK(in.Part(b.data(), b.size(), &w) == Inbox::Got::kBad);
    const uint8_t good[] = {3, 0, 0, 0, 1, 9};
    CHECK(in.Part(good, sizeof good, &w) == Inbox::Got::kWhole && w == Bytes{9});  // the next one is fine
  }
  uint32_t n = 0;
  CHECK(!ReadAck(w.data(), 0, &n) && !ReadAck(Bytes(5).data(), 5, &n));
  Outbox o;
  o.Acked(1000, 1);  // for nothing sent
  CHECK(o.OnTheWay() == 0 && !o.Push({}) && !o.Push(Bytes(size_t{kMaxMessage} + 1)) && o.Room());

  std::mt19937 rng(5);  // bytes changed, cut and added anywhere: nothing crashes, and the memory stays bounded
  Inbox in;
  int whole = 0, read = 0;
  for (int k = 0; k < 200000; ++k) {
    Outbox out;
    Bytes p;
    out.Push(Encode(Msg("n", rng() % 60 + 1)));
    out.Next(&p);
    p.erase(p.begin());
    for (uint32_t c = rng() % 4; c; --c) {
      if (!p.empty() && rng() % 2) p[rng() % p.size()] = static_cast<uint8_t>(rng());
      else if (!p.empty() && rng() % 2) p.resize(rng() % p.size());
      else p.push_back(static_cast<uint8_t>(rng()));
    }
    Message m;
    if (in.Part(p.data(), p.size(), &w) == Inbox::Got::kWhole) ++whole, read += Decode(w.data(), w.size(), &m);
  }
  CHECK(whole > 50000 && read > 40000 && read < whole);
}

int main() {
  TestWire();
  TestTwoPlayers();
  TestRates();
  TestLostLink();
  TestDamaged();
  std::printf("%s: mod messages of any size (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
