// OpenHoD online: the colors of custom palettes, the codec and the bookkeeping (src/online/game/palsync.h), with the
// receiver's store (hod/chars/palette.h Received) as the game side uses them. Two and three PCs over a fake lane.
#include <cstdio>
#include <cstring>
#include <deque>
#include <map>
#include <string>
#include <vector>

#include "../game/palsync.h"

using namespace online::game::palsync;
namespace pal = hod::chars::palette;

static int g_fail = 0;
#define CHECK(x)                                               \
  do {                                                         \
    if (!(x)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); \
      ++g_fail;                                                \
    }                                                          \
  } while (0)

static Uuid U(int n) {
  char t[40];
  std::snprintf(t, sizeof t, "00000000-0000-4000-8000-%012d", n);
  Uuid u;
  hod::ids::Parse(t, &u);
  return u;
}

static Shared Pal(int character, int shade, int rows = 1) {
  Shared s;
  s.character = U(character), s.base = 2;
  for (int r = 0; r < rows; ++r)
    for (int c = 1; c < pal::kRowColors; ++c) s.colors[{uint8_t(r), uint8_t(c)}] = {uint8_t(shade), uint8_t(c), uint8_t(r)};
  s.content = pal::ContentUuid(s.character, s.base, s.colors);
  return s;
}

// One PC: its Sync, its store of what others sent, and what it sent (to, message).
struct Pc {
  uint32_t self;
  std::vector<std::pair<uint32_t, std::vector<uint8_t>>> out;
  bool lane_up = true;
  Sync sync{[this](uint32_t to, const std::vector<uint8_t>& m) {
    if (!lane_up) return false;
    out.push_back({to, m});
    return true;
  }};
  pal::Received received;
  explicit Pc(uint32_t a) : self(a) {}
  size_t SentTo(uint32_t v, uint8_t op) const {
    size_t n = 0;
    for (const auto& [to, m] : out) n += to == v && !m.empty() && m[0] == op;
    return n;
  }
  // As palsync_game.cpp's OnMessage.
  Sync::In Take(uint32_t from, const std::vector<uint8_t>& m, uint64_t now, pal::Received::Take* take = nullptr) {
    std::pair<const uint8_t*, size_t> wire{};
    const Sync::In in = sync.Receive(from, m.data(), m.size(), now, &wire);
    if (in == Sync::In::kPalette) {
      const auto t = received.Put(from, wire.first, wire.second, now);
      if (take) *take = t;
    }
    return in;
  }
  bool Have(const Uuid& c) const { return received.Find(c) != nullptr; }
};

// Delivers everything `a` sent to `b` (in order), then clears a's list of those.
static void Deliver(Pc& a, Pc& b, uint64_t now) {
  std::vector<std::pair<uint32_t, std::vector<uint8_t>>> keep;
  for (auto& [to, m] : a.out)
    if (to == b.self) b.Take(a.self, m, now);
    else keep.push_back({to, m});
  a.out = std::move(keep);
}

static void TestCodec() {
  const Shared s = Pal(12, 40);
  const auto m = EncodePalette(s);
  CHECK(m.size() == 1 + pal::kWireHead + pal::kWireRowMax && m[0] == kOpPalette);
  Pc pc(2);
  std::pair<const uint8_t*, size_t> w{};
  CHECK(pc.sync.Receive(1, m.data(), m.size(), 0, &w) == Sync::In::kPalette && w.first == m.data() + 1 &&
        w.second == m.size() - 1);
  pal::Shared back;
  CHECK(pal::ReadWire(w.first, w.second, &back) && back.content == s.content && back.colors == s.colors);
  // (s.content isn't read: what goes is the hash of the colors)
  Shared wrong = s;
  wrong.content = U(5);
  CHECK(EncodePalette(wrong) == m);
  const auto a = EncodeAsk(s.content);
  CHECK(a.size() == 17 && a[0] == kOpAsk && std::memcmp(a.data() + 1, s.content.b, 16) == 0);
  CHECK(pc.sync.Receive(1, a.data(), a.size(), 0) == Sync::In::kAsk);
  // malformed: empty, unknown op, ask of the wrong length, a palette too short or too long
  const std::vector<uint8_t> none, op9{9, 1, 2}, short_ask(a.begin(), a.end() - 1), long_ask = [&] {
    auto x = a;
    x.push_back(0);
    return x;
  }();
  CHECK(pc.sync.Receive(1, none.data(), 0, 0) == Sync::In::kBad);
  CHECK(pc.sync.Receive(1, op9.data(), op9.size(), 0) == Sync::In::kBad);
  CHECK(pc.sync.Receive(1, short_ask.data(), short_ask.size(), 0) == Sync::In::kBad);
  CHECK(pc.sync.Receive(1, long_ask.data(), long_ask.size(), 0) == Sync::In::kBad);
  const std::vector<uint8_t> tiny(m.begin(), m.begin() + 5);
  CHECK(pc.sync.Receive(1, tiny.data(), tiny.size(), 0) == Sync::In::kBad);
  std::vector<uint8_t> huge(1 + pal::kWireMax + 1, 0);
  huge[0] = kOpPalette;
  CHECK(pc.sync.Receive(1, huge.data(), huge.size(), 0) == Sync::In::kBad);
  // 256 rows: the largest message there is, and it is whole
  const Shared big = Pal(12, 41, 256);
  const auto bm = EncodePalette(big);
  CHECK(bm.size() == 1 + pal::kWireMax);
  pal::Received::Take t{};
  CHECK(pc.Take(1, bm, 0, &t) == Sync::In::kPalette && t == pal::Received::Take::Kept && pc.Have(big.content));
  // a changed color: the hash doesn't match, nothing is kept
  auto bent = m;
  bent.back() ^= 1;
  CHECK(pc.Take(1, bent, 0, &t) == Sync::In::kPalette && t == pal::Received::Take::Bad);
  // another version
  auto v2 = m;
  v2[1] = 2;
  CHECK(pc.Take(1, v2, 0, &t) == Sync::In::kPalette && t == pal::Received::Take::Bad);
}

// Three PCs: the host 1 and guests 2, 3. 2 wears a palette; 3 comes late, then starts its game anew.
static void TestRoster() {
  Pc g(2);
  const Shared s = Pal(12, 50);
  g.sync.Wear(s);
  CHECK(g.out.empty());  // (nobody in the roster yet)
  CHECK(g.sync.Roster({{1, 0}}).empty());
  CHECK(g.SentTo(1, kOpPalette) == 1);
  g.sync.Roster({{1, 0}});
  g.sync.Wear(s);  // the same palette stated again (each member record): nothing new
  CHECK(g.SentTo(1, kOpPalette) == 1);
  // a late joiner gets it, the host not again
  g.sync.Roster({{1, 0}, {3, 1}});
  CHECK(g.SentTo(3, kOpPalette) == 1 && g.SentTo(1, kOpPalette) == 1);
  // 3's game started anew (joins 2): it gets it again
  g.sync.Roster({{1, 0}, {3, 2}});
  CHECK(g.SentTo(3, kOpPalette) == 2 && g.SentTo(1, kOpPalette) == 1);
  // 3 asks for everything (side.h AskAll)
  g.sync.Untell(3);
  CHECK(g.SentTo(3, kOpPalette) == 3);
  // an edit: a new content, to everyone
  const Shared e = Pal(12, 51);
  g.sync.Wear(e);
  CHECK(g.SentTo(1, kOpPalette) == 2 && g.SentTo(3, kOpPalette) == 4);
  // a plain color: nothing goes (the look field says so)
  g.out.clear();
  g.sync.Wear(std::nullopt);
  g.sync.Roster({{1, 0}, {3, 3}});
  CHECK(g.out.empty() && !g.sync.Busy());
  // the same palette again: 1 still has it, 3 (started anew meanwhile) gets it
  g.sync.Wear(e);
  CHECK(g.SentTo(1, kOpPalette) == 0 && g.SentTo(3, kOpPalette) == 1);
  // 3 goes offline: forgotten; back (same address): told again
  const auto gone = g.sync.Roster({{1, 0}});
  CHECK(gone.size() == 1 && gone[0] == 3);
  g.sync.Roster({{1, 0}, {3, 3}});
  CHECK(g.SentTo(3, kOpPalette) == 2);
  // a send that fails is tried again at the next tick
  g.lane_up = false;
  g.sync.Wear(Pal(12, 52));
  CHECK(g.sync.Busy());
  g.lane_up = true;
  g.sync.Tick(0, nullptr);
  CHECK(!g.sync.Busy() && g.SentTo(1, kOpPalette) == 1 && g.SentTo(3, kOpPalette) == 3);
}

// The colors after the UUID, a lost message, and asks.
static void TestAsk() {
  Pc host(1), g(2);
  const Shared s = Pal(12, 60);
  host.sync.Roster({{2, 1}});
  g.sync.Roster({{1, 0}});
  g.lane_up = false;  // (lost)
  g.sync.Wear(s);
  g.lane_up = true;
  g.out.clear();  // (and its retry lost too: as if the link dropped it)
  g.sync.Clear();
  g.sync.Wear(s);
  g.out.clear();
  // the host hears 2's member record: a custom look it has no colors for
  host.sync.Stated(2, s.content, host.Have(s.content), 1000);
  CHECK(host.sync.Busy() && host.sync.Asking() == 1);
  host.sync.Tick(2999, [&](const Uuid& c) { return host.Have(c); });
  CHECK(host.SentTo(2, kOpAsk) == 0);  // not yet
  host.sync.Tick(3000, [&](const Uuid& c) { return host.Have(c); });
  CHECK(host.SentTo(2, kOpAsk) == 1);
  Deliver(host, g, 3000);  // 2 wears it: answers
  CHECK(g.SentTo(1, kOpPalette) == 1);
  Deliver(g, host, 3001);
  CHECK(host.Have(s.content));
  host.sync.Tick(5000, [&](const Uuid& c) { return host.Have(c); });
  CHECK(host.SentTo(2, kOpAsk) == 0 && !host.sync.Busy());  // (the one ask went out with Deliver: no other)

  // an ask for a palette it doesn't wear: no answer; at most kAskMax asks
  Pc h2(1);
  h2.sync.Roster({{2, 1}});
  const Uuid other = Pal(12, 61).content;
  h2.sync.Stated(2, other, false, 0);
  for (uint64_t t = 0; t <= 20000; t += 100) h2.sync.Tick(t, [](const Uuid&) { return false; });
  CHECK(h2.SentTo(2, kOpAsk) == size_t(kAskMax) && !h2.sync.Busy());
  // the same palette stated again and again (each 5/x): no new asks; another one is asked for anew
  for (uint64_t t = 20100; t <= 40000; t += 100) {
    h2.sync.Stated(2, other, false, t);
    h2.sync.Tick(t, [](const Uuid&) { return false; });
  }
  CHECK(h2.SentTo(2, kOpAsk) == size_t(kAskMax) && !h2.sync.Busy() && h2.sync.Asking() == 0);
  const Uuid third = Pal(12, 62).content;
  h2.sync.Stated(2, third, false, 40000);
  CHECK(h2.sync.Asking() == 1);
  h2.sync.Tick(40000 + kAskAfterMs, [](const Uuid&) { return false; });
  CHECK(h2.SentTo(2, kOpAsk) == size_t(kAskMax) + 1);
  g.out.clear();
  for (const auto& [to, m] : h2.out) g.Take(1, m, 30000);
  CHECK(g.out.empty());
  // answers come at most once a second per member
  const auto ask = EncodeAsk(s.content);
  g.Take(1, ask, 40000);
  g.Take(1, ask, 40500);
  g.Take(3, ask, 40500);
  CHECK(g.SentTo(1, kOpPalette) == 1 && g.SentTo(3, kOpPalette) == 1);
  g.Take(1, ask, 41000);
  CHECK(g.SentTo(1, kOpPalette) == 2);

  // the colors before the UUID: nothing is asked
  Pc h3(1);
  h3.Take(2, EncodePalette(s), 0);
  h3.sync.Stated(2, s.content, h3.Have(s.content), 0);
  CHECK(!h3.sync.Busy());
  // a member that changes to a color, or to another palette, isn't asked for the first any more
  h3.sync.Stated(2, other, false, 0);
  CHECK(h3.sync.Asking() == 1);
  h3.sync.Stated(2, Uuid{}, false, 0);
  CHECK(h3.sync.Asking() == 0);
  // a mod's look (not version 8) is never asked for
  h3.sync.Stated(2, U(77), false, 0);
  CHECK(h3.sync.Asking() == 0);
  // the member goes: its asks go
  h3.sync.Roster({{2, 1}});
  h3.sync.Stated(2, other, false, 0);
  h3.sync.Roster({});
  CHECK(h3.sync.Asking() == 0);
}

// 100 palettes from one member in a second: the store keeps the two newest, and the last one sent is among them.
static void TestFlood() {
  Pc h(1);
  std::vector<Shared> sent;
  for (int i = 0; i < 100; ++i) {
    sent.push_back(Pal(12, 100 + i));
    h.Take(2, EncodePalette(sent.back()), 5000 + uint64_t(i) * 10);
  }
  CHECK(!h.Have(sent.back().content) && h.received.Waiting());  // (over the rate: it waits)
  CHECK(h.received.Tick(6000) && !h.received.Waiting());
  CHECK(h.Have(sent.back().content) && h.Have(sent[3].content) && !h.Have(sent[50].content));
  CHECK(h.received.All().size() == pal::Received::kKeep);
  // another member's are its own
  h.Take(3, EncodePalette(Pal(13, 1)), 6000);
  CHECK(h.received.All().size() == 3);
  h.received.Forget(2);
  CHECK(h.received.All().size() == 1);
}

// Two equal palettes on two PCs: one content UUID, no "taken" (looks_net.cpp), and each keeps what the other sent.
static void TestTwoPcs() {
  Pc a(1), b(2);
  const Shared s = Pal(12, 70);
  a.sync.Roster({{2, 1}});
  b.sync.Roster({{1, 0}});
  a.sync.Wear(s);
  b.sync.Wear(Pal(12, 70));
  Deliver(a, b, 0);
  Deliver(b, a, 0);
  CHECK(a.Have(s.content) && b.Have(s.content));
  CHECK(hod::chars::palette::IsContentUuid(s.content));
}

int main() {
  TestCodec();
  TestRoster();
  TestAsk();
  TestFlood();
  TestTwoPcs();
  std::printf(g_fail ? "test_palsync: %d failed\n" : "test_palsync: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
