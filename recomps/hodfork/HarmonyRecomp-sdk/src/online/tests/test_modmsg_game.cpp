// OpenHoD online: what a script mod sends to the other PCs, the game side (src/online/game/modmsg_game.cpp) with two other
// members: who gets a message, a slow member, values by number, a player who isn't in the stage yet, a mod that isn't here,
// a member who leaves. stub_sdk stands in for the SDK. Run by src/online/tests/run_tests.cmd.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <deque>
#include <map>
#include <string>
#include <thread>
#include <vector>

#include "../game/modmsg_game.cpp"

using namespace online;
using namespace online::game::modmsg;
using Bytes = std::vector<uint8_t>;

static int g_fail = 0;
#define CHECK(x)                                               \
  do {                                                         \
    if (!(x)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); \
      ++g_fail;                                                \
    }                                                          \
  } while (0)

// ---- the side channel and the members, as this file needs them ----
constexpr uint32_t kSelf = 0x0A000001, kB = 0x0A000002, kC = 0x0A000003;
static std::vector<mesh::Member> g_members;
static side::KindHandler g_handler;
static std::map<uint32_t, std::deque<Bytes>> g_wire;  // to each member
static bool g_mod_here = true;
static std::map<uint16_t, bool> g_not_here;  // ... one of its mods
static bool g_shared = false;            // every member is reached over the host
static std::deque<std::pair<uint32_t, Bytes>> g_link;  // ... then this link, in order
static std::map<uint32_t, double> g_direct;            // ... but these, with their own links' bytes a second
namespace online::side {
void SetKindHandler(uint8_t kind, KindHandler fn) {
  CHECK(kind == 12);
  g_handler = std::move(fn);
}
bool SendKind(uint8_t kind, uint32_t dst, const void* data, size_t size, Lane lane) {
  CHECK(kind == 12 && lane == Lane::kReliable);
  const auto* p = static_cast<const uint8_t*>(data);
  if (g_shared && !g_direct.count(dst)) g_link.emplace_back(dst, Bytes(p, p + size));
  else g_wire[dst].emplace_back(p, p + size);
  return true;
}
}  // namespace online::side
namespace online::vnet {
std::vector<mesh::Member> Members() { return g_members; }
uint32_t SelfAddress() { return kSelf; }
uint32_t RouteOf(uint32_t vaddr) { return g_shared && !g_direct.count(vaddr) ? 1 : vaddr; }
}  // namespace online::vnet
static std::map<uint32_t, bool> g_elsewhere;  // in the group, not in the game's session
static int g_refreshes = 0;
namespace online::game::members {
bool ByVaddr(uint32_t vaddr, Member*) { return !g_elsewhere.count(vaddr); }
bool Refresh() { return ++g_refreshes, true; }
}  // namespace online::game::members
namespace online::game::modsync {
static int g_all_are = -1;  // every number of theirs is this mod of ours (a changed client that numbers its mods anew each time)
bool FromMember(uint32_t, uint16_t tag, uint16_t* local, bool) { return *local = g_all_are < 0 ? tag ^ 1 : static_cast<uint16_t>(g_all_are), g_mod_here && !g_not_here.count(tag); }
}  // namespace online::game::modsync

static Bytes Tagged(uint16_t tag, const Bytes& p) {
  Bytes out{static_cast<uint8_t>(tag >> 8), static_cast<uint8_t>(tag)};
  out.insert(out.end(), p.begin(), p.end());
  return out;
}
static uint16_t TagOf(const Bytes& p) { return static_cast<uint16_t>(p[0] << 8 | p[1]); }
static void Give(uint32_t from, uint16_t tag, const Bytes& p) {
  const Bytes b = Tagged(tag, p);
  g_handler(from, b.data(), b.size());
}
constexpr uint16_t kTheirs = 0x9000;  // the mod of theirs that `out` sends for

// Another member's PC: its own ends of the link
struct Peer {
  uint32_t vaddr;
  Outbox out;
  std::map<uint16_t, Inbox> in;
  bool stopped = false;  // (kHold)
  int gone = 0;          // (kGone)
  int asked = 0;         // (kAsk)
  std::vector<Message> got;
  void Send() {
    Bytes p;
    while (!stopped && out.Next(&p)) Give(vaddr, kTheirs, p), out.Sent(0);
  }
  // One packet that came; its messages go to `got`.
  void One(const Bytes& b) {
    CHECK(b.size() >= 3);
    const uint16_t tag = TagOf(b);
    uint32_t n = 0;
    Bytes whole;
    Message m;
    if (b[2] == kAck) {
      CHECK(ReadAck(b.data() + 3, b.size() - 3, &n));
      if (tag == kTheirs) out.Acked(n, 0);
    } else if (b[2] == kHold) {
      if (tag == kTheirs) stopped = b[3] != 0;
    } else if (b[2] == kAsk) {
      ++asked;
    } else if (b[2] == kGone) {
      ++gone, in[tag].Drop();
    } else if (in[tag].Part(b.data() + 3, b.size() - 3, &whole) == Inbox::Got::kWhole) {
      CHECK(Decode(whole.data(), whole.size(), &m) && m.tag == tag);
      got.push_back(m);
    }
  }
  void Take(bool ack = true) {
    auto& w = g_wire[vaddr];
    for (; !w.empty(); w.pop_front()) One(w.front());
    Bytes p;
    if (!ack) return;
    for (auto& [tag, i] : in)
      if (i.Ack(true, &p)) Give(vaddr, tag, p);
  }
};

static mesh::Member Who(uint32_t vaddr, bool online = true) {
  mesh::Member m;
  m.vaddr = vaddr, m.online = online;
  return m;
}
constexpr uint32_t kStage = 0x51A6E001;
static void Start() { Arm(true), StageBegan(kStage); }
static Message Msg(const char* name, size_t n, uint32_t stage = kStage) {
  Message m;
  m.stage = stage;
  m.tag = 0x9000, m.name = name, m.value.assign(n, 7);
  return m;
}

// `n` other players on one link of 256 KB a second (the library's default) and 60 ms there and back: one large message, then a
// small one (or `later` bytes) a frame. Whoever is well misses nothing that the script was told is sent. dead: so many never answer.
static uint64_t g_t = 100000;
static double g_rate = 256.0 * 1024;
static void SharedLink(int n, size_t large, int dead, size_t later = 40) {
  g_clock = [] { return g_t; };
  g_shared = true, g_link.clear(), g_wire.clear();
  Start();
  g_members = {Who(kSelf)};
  std::vector<Peer> peers;
  for (int i = 0; i < n; ++i) g_members.push_back(Who(kB + i)), peers.push_back(Peer{kB + static_cast<uint32_t>(i)});
  std::deque<std::pair<uint64_t, std::pair<uint32_t, Bytes>>> air;  // to the peers, then their answers
  std::deque<std::pair<uint64_t, std::pair<uint32_t, Bytes>>> back;
  double left = 0;
  int said = 0, refused = 0;
  uint64_t longest = 0, last = g_t;
  size_t most = 0;
  const uint64_t end = g_t + 20000;
  for (; g_t < end; g_t += 4) {
    left = std::min(left + g_rate * 0.004, 4096.0 + g_rate * 0.004);
    while (!g_link.empty() && left > 0) {
      const size_t k = std::min<size_t>(g_link.front().second.size(), 1200);  // (a packet's worth at a time)
      left -= static_cast<double>(k);
      static size_t s_sent;
      if ((s_sent += k) < g_link.front().second.size()) continue;
      s_sent = 0;
      air.push_back({g_t + 30, std::move(g_link.front())}), g_link.pop_front();
    }
    for (; !air.empty() && air.front().first <= g_t; air.pop_front()) {
      auto& [to, bytes] = air.front().second;
      Peer& p = peers[to - kB];
      Bytes ack;
      if (to < kB + static_cast<uint32_t>(dead)) continue;
      p.One(bytes);
      for (auto& [tag, in] : p.in)
        if (in.Ack(true, &ack)) back.push_back({g_t + 30, {to, Tagged(tag, ack)}});
    }
    for (; !back.empty() && back.front().first <= g_t; back.pop_front()) g_handler(back.front().second.first, back.front().second.second.data(), back.front().second.second.size());
    if (g_t % 16) continue;
    const Bytes v(said ? later : large, 1);
    if (g_t < end - 6000) {
      if (SendText(0x8123, "m", 1, v.data(), v.size()) >= 0) ++said, longest = std::max(longest, g_t - last), last = g_t;
      else ++refused;
    } else {
      Tick(true);
    }
    size_t sum = 0;
    for (auto& [a, m] : S().by) sum += m.OnTheWay();
    if (!dead) most = std::max(most, sum);
  }
  for (int i = dead; i < n; ++i) CHECK(static_cast<int>(peers[i].got.size()) == said);
  CHECK(said > (later == 40 ? 100 : 20) && refused > 0 && most <= kWindow);
  std::printf("  %d on one link, %zu bytes%s: %d said, %d refused, longest wait %llu ms\n", n, large, dead ? dead > 1 ? ", two dead" : ", one dead" : "", said, refused, static_cast<unsigned long long>(longest));
  Disarm();
  g_shared = false, g_clock = nullptr, g_wire.clear();
}
// Players who are all reached over the host, on a link of g_rate bytes a second to it, 60 ms there and back. kinds, one letter each: W well; S its own
// link from the host takes 30 KB a second; D acknowledges as it should for a second, then single bytes; L acknowledges what it
// doesn't have yet. d and h are well, but have links of their own, of 256 and 128 KB a second. A script sends `size` bytes as often as it may, for 40 s. The well ones get all that the script is told went.
static void Relayed(const char* kinds, size_t size, int least) {
  g_clock = [] { return g_t; };
  g_shared = true, g_link.clear(), g_wire.clear();
  Start();
  g_members = {Who(kSelf)};
  const int n = static_cast<int>(std::string(kinds).size());
  g_direct.clear();
  for (int i = 0; i < n; ++i)
    if (kinds[i] == 'd' || kinds[i] == 'h') g_direct[kB + i] = (kinds[i] == 'd' ? 256 : 128) * 1024.0;
  std::vector<Peer> peers;
  for (int i = 0; i < n; ++i) g_members.push_back(Who(kB + i)), peers.push_back(Peer{kB + static_cast<uint32_t>(i)});
  using Timed = std::pair<uint64_t, std::pair<uint32_t, Bytes>>;
  std::deque<Timed> air, back;
  std::vector<std::deque<Bytes>> down(n);  // at the host, for a slow one
  std::vector<double> room(n);
  double left = 0;
  size_t gone = 0;
  int said = 0;
  uint64_t longest = 0, last = g_t;
  const uint64_t start = g_t, end = g_t + 40000, over = end + 60000;
  const Bytes v(size, 1);
  auto ack = [&](int i) {
    Bytes a;
    for (auto& [tag, in] : peers[i].in)
      if (in.Ack(true, &a)) back.push_back({g_t + 30, {kB + i, Tagged(tag, a)}});
  };
  auto arrive = [&](int i, const Bytes& b) {
    peers[i].One(b);
    if (kinds[i] == 'W' || kinds[i] == 'S' || g_direct.count(kB + i) || (kinds[i] == 'D' && g_t < start + 1000)) ack(i);
  };
  for (; g_t < over; g_t += 4) {
    left = std::min(left + g_rate * 0.004, 4096.0);
    while (!g_link.empty() && left > 0) {
      const size_t k = std::min<size_t>(g_link.front().second.size() - gone, 1200);
      left -= static_cast<double>(k);
      if ((gone += k) < g_link.front().second.size()) continue;
      gone = 0, air.push_back({g_t + 30, std::move(g_link.front())}), g_link.pop_front();
    }
    for (auto& [to, rate] : g_direct) {
      double& has = room[to - kB];
      has = std::min(has + rate * 0.004, 17000.0);
      for (auto& w = g_wire[to]; !w.empty() && has >= static_cast<double>(w.front().size()); w.pop_front())
        has -= static_cast<double>(w.front().size()), air.push_back({g_t + 30, {to, std::move(w.front())}});
    }
    for (; !air.empty() && air.front().first <= g_t; air.pop_front()) {
      auto& [to, bytes] = air.front().second;
      if (kinds[to - kB] == 'S') down[to - kB].push_back(std::move(bytes));
      else arrive(to - kB, bytes);
    }
    for (int i = 0; i < n; ++i) {
      if (g_direct.count(kB + i)) continue;
      room[i] = std::min(room[i] + 30.0 * 1024 * 0.004, 8300.0);
      for (; !down[i].empty() && room[i] >= static_cast<double>(std::min<size_t>(down[i].front().size(), 8200)); down[i].pop_front())
        room[i] -= static_cast<double>(down[i].front().size()), arrive(i, down[i].front());
      if (kinds[i] == 'D' && g_t >= start + 1000 && g_t % 900 < 4) Give(kB + i, 0x8123, {kAck, 0, 0, 0, 1});
      if (kinds[i] == 'L' && g_t % 8 == 0) Give(kB + i, 0x8123, {kAck, 0, 1, 0, 0});
    }
    for (; !back.empty() && back.front().first <= g_t; back.pop_front()) g_handler(back.front().second.first, back.front().second.second.data(), back.front().second.second.size());
    if (g_t % 16) continue;
    if (g_t >= end) Tick(true);
    else if (SendText(0x8123, "m", 1, v.data(), v.size()) >= 0) ++said, longest = std::max(longest, g_t - last), last = g_t;
  }
  std::printf("  over the host, %s, %zu bytes: %d said, longest wait %llu ms, each got:", kinds, size, said, static_cast<unsigned long long>(longest));
  for (int i = 0; i < n; ++i) {
    std::printf(" %d", static_cast<int>(peers[i].got.size()));
    CHECK((kinds[i] != 'W' && !g_direct.count(kB + i)) || static_cast<int>(peers[i].got.size()) == said);
  }
  std::printf("\n");
  CHECK(said >= least);
  Disarm();
  g_direct.clear();
  g_shared = false, g_clock = nullptr, g_wire.clear(), g_link.clear();
}

// A well player whose acknowledgments take 2.5 s (every PC sends, and they wait behind large messages of others): it misses nothing,
// small messages beside large ones neither.
static void LateAnswers(size_t large) {
  g_clock = [] { return g_t; };
  g_wire.clear();
  Start();
  g_members = {Who(kSelf), Who(kB), Who(kC)};
  Peer b{kB}, c{kC};
  std::deque<std::pair<uint64_t, Bytes>> back;
  const uint64_t start = g_t, end = g_t + 60000;
  int said = 0, k = 0;
  for (; g_t < end; g_t += 16, ++k) {
    const Bytes v(k % 60 ? 200 : large, 1);
    if (g_t < end - 20000) said += SendText(0x8123, "m", 1, v.data(), v.size()) >= 0;
    else Tick(true);
    b.Take(), c.Take(false);
    Bytes a;
    {
      for (auto& [tag, in] : c.in)
        if (in.Ack(true, &a)) back.push_back({g_t + 2500, Tagged(tag, a)});
    }
    for (; !back.empty() && back.front().first <= g_t; back.pop_front()) g_handler(kC, back.front().second.data(), back.front().second.size());
  }
  std::printf("  answers after 2.5 s, %zu bytes a second and 200 a frame: %d of %d said, each got: %zu %zu\n", large, said, static_cast<int>((end - 20000 - start) / 16), b.got.size(), c.got.size());
  CHECK(said > 50 && b.got.size() == size_t(said) && c.got.size() == size_t(said));
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

// A script that sends now and then: what a player acknowledged between two sends counts for the time between them.
static void NowAndThen() {
  g_clock = [] { return g_t; };
  g_wire.clear();
  Start();
  g_members = {Who(kSelf), Who(kB), Who(kC)};
  Peer b{kB}, c{kC};
  int said = 0;
  const uint64_t start = g_t;
  auto send = [&](size_t n) { const Bytes v(n, 1); said += SendText(0x8123, "m", 1, v.data(), v.size()) >= 0; };
  send(470000);
  for (; g_t < start + 30000; g_t += 100) {  // (b takes all at once, c a part every 0.4 s)
    b.Take();
    if (auto& w = g_wire[kC]; (g_t - start) % 400 == 0 && !w.empty()) {
      auto rest = std::move(w);
      w.clear(), w.push_back(std::move(rest.front())), rest.pop_front();
      c.Take();
      w.insert(w.begin(), rest.begin(), rest.end());
    }
    if (g_t == start + 1000 || g_t == start + 7500 || g_t == start + 26000) send(40);
  }
  for (int k = 0; k < 20; ++k) b.Take(), c.Take();
  CHECK(said >= 2 && b.got.size() == size_t(said) && c.got.size() == size_t(said));
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

// A changed client that asks for no more of one mod nearly all the time and then acknowledges what came of another: it stops the first for the
// others once, not again and again.
static void HoldAndOpen() {
  g_clock = [] { return g_t; };
  g_wire.clear();
  Start();
  g_members = {Who(kSelf), Who(kB), Who(kC)};
  Peer b{kB}, c{kC};
  const Bytes one(40, 1), other(300, 2);
  int said = 0, frames = 0;
  for (const uint64_t end = g_t + 60000; g_t < end; g_t += 16, ++frames) {
    said += SendText(0x8001, "m", 1, one.data(), one.size()) >= 0;
    SendText(0x8002, "m", 1, other.data(), other.size());
    Give(kB, 0x8001, {kHold, static_cast<uint8_t>(frames % 150 != 0)});
    b.Take(false);
    Bytes a;
    for (auto& [tag, in] : b.in)
      if (frames % 150 == 0 && in.Ack(true, &a)) Give(kB, tag, a);
    c.Take();
  }
  std::printf("  one who asks to wait again and again: %d of %d messages\n", said, frames);
  CHECK(said > frames * 3 / 4 && c.got.size() > size_t(said));
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

// A changed client that answers only every 2.9 s: it gets 20 KB a second, so the others wait for it.
static void SlowOnPurpose() {
  g_clock = [] { return g_t; };
  g_wire.clear();
  Start();
  g_members = {Who(kSelf), Who(kB), Who(kC)};
  Peer b{kB}, c{kC};
  int said = 0;
  const Bytes v(20000, 1);
  const uint64_t end = g_t + 60000;
  for (uint64_t answer = g_t; g_t < end; g_t += 16) {
    said += SendText(0x8123, "m", 1, v.data(), v.size()) >= 0;
    b.Take(false);
    if (g_t >= answer) {
      Give(kB, 0x8123, {kAck, 0, 0, 0x46, 0});  // (one part more)
      answer = g_t + 900;
    }
    c.Take();
  }
  CHECK(said > 50 && c.got.size() == size_t(said));  // (60 s of 20 KB)
  std::printf("  one who answers late on purpose: %d of 3750 messages\n", said);
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

// A changed client that says nothing for nearly kSlowMs and then acknowledges everything, again and again: it slows the others
// down no more than a slow player may, to about kSlowRate.
static void SilentAgain() {
  g_clock = [] { return g_t; };
  g_wire.clear();
  Start();
  g_members = {Who(kSelf), Who(kB), Who(kC)};
  Peer b{kB}, c{kC};
  int said = 0;
  const Bytes v(20000, 1);
  const uint64_t start = g_t, end = g_t + 60000;
  for (uint64_t answer = g_t + kSlowMs - 100; g_t < end; g_t += 16) {
    said += SendText(0x8123, "m", 1, v.data(), v.size()) >= 0;
    b.Take(g_t >= answer);
    if (g_t >= answer) answer = g_t + kSlowMs - 100;
    c.Take();
  }
  std::printf("  one who is silent for 5.9 s again and again: %d of 3750 messages\n", said);
  CHECK(c.got.size() == size_t(said) && said * v.size() >= kSlowRate * (end - start) * 3 / 4);
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

// Four players on their own links (this PC, a well one, a slow one, one who leaves in the middle), or on one link over the host. Mod A
// sends 1 MB again and again, mod B 40 bytes a frame, mod C 8 KB as often as it may.
static void ThreeMods(bool shared) {
  g_clock = [] { return g_t; };
  g_shared = shared, g_link.clear(), g_wire.clear();
  Start();
  constexpr uint32_t kD = kC + 1;
  g_members = {Who(kSelf), Who(kB), Who(kC), Who(kD)};
  std::map<uint32_t, Peer> peers;
  for (uint32_t v : {kB, kC, kD}) peers.insert({v, Peer{v}});
  std::map<uint32_t, double> left;
  std::map<uint32_t, size_t> gone;  // of the first packet that waits
  std::deque<std::pair<uint64_t, Bytes>> back[3];
  const Bytes a(1000000, 1), b(40, 2), c(8000, 3);
  int said[3] = {}, refused[3] = {}, missed[3] = {};
  uint64_t last = g_t, longest = 0;
  const uint64_t start = g_t, end = g_t + 100000;  // (a slow one takes half a minute for 1 MB beside the other mods)
  for (; g_t < end; g_t += 4) {
    if (g_t == start + 5000) {  // one leaves with parts of all three on the way
      g_members.pop_back(), Forget(kD), peers.erase(kD), g_wire.erase(kD);
      std::erase_if(g_link, [](const auto& x) { return x.first == kD; }), gone.clear();
    }
    auto carry = [&](uint32_t link, double rate, auto& queue, auto take) {
      left[link] = std::min(left[link] + rate * 0.004, 4096.0);
      while (!queue.empty() && left[link] > 0) {
        const double k = std::min<double>(static_cast<double>(take(queue.front()).second.size() - gone[link]), 1200);
        left[link] -= k, gone[link] += static_cast<size_t>(k);
        const auto [to, bytes] = take(queue.front());
        if (gone[link] < bytes.size()) continue;
        gone[link] = 0;
        peers.at(to).One(bytes);
        queue.pop_front();
        Bytes ack;
        for (auto& [tag, in] : peers.at(to).in)
          if (in.Ack(true, &ack)) back[to - kB].push_back({g_t + 60, Tagged(tag, ack)});
      }
    };
    if (shared) {
      carry(1, 256 * 1024, g_link, [](const auto& x) { return x; });
    } else {
      for (auto& [v, p] : peers) carry(v, v == kC ? 60 * 1024 : 256 * 1024, g_wire[v], [v = v](const Bytes& x) { return std::pair{v, x}; });
    }
    for (int i = 0; i < 3; ++i)
      for (; !back[i].empty() && back[i].front().first <= g_t; back[i].pop_front())
        if (peers.count(kB + i)) g_handler(kB + i, back[i].front().second.data(), back[i].front().second.size());
    if (g_t % 16) continue;
    if (g_t >= end - 50000) {
      Tick(true);
      continue;
    }
    auto send = [&](int k, uint16_t tag, const Bytes& v) {
      const int n = SendText(tag, "m", 1, v.data(), v.size());
      if (n < 0) return ++refused[k], false;
      return ++said[k], missed[k] += n, true;
    };
    send(0, 0x800A, a), send(2, 0x800C, c);
    if (send(1, 0x800B, b)) longest = std::max(longest, g_t - last), last = g_t;
    uint32_t most = 0;
    for (auto& [v, m] : S().by) most = std::max(most, m.OnTheWay());
    CHECK(most <= kWindow);
  }
  int got[3] = {}, lost[3] = {};
  for (auto& [v, p] : peers)
    for (const Message& m : p.got) ++got[m.tag - 0x800A];
  for (int k = 0; k < 3; ++k) lost[k] = 2 * said[k] - got[k];
  std::printf("  three mods, %s: said %d %d %d, refused %d %d %d, missed %d %d %d; the small one's longest wait %llu ms\n", shared ? "one link" : "own links, one slow",
              said[0], said[1], said[2], refused[0], refused[1], refused[2], missed[0], missed[1], missed[2], static_cast<unsigned long long>(longest));
  for (int k = 0; k < 3; ++k) CHECK(lost[k] == missed[k]);  // (what the script heard is what happened)
  CHECK(said[0] >= 2 && missed[1] == 0 && longest <= 250);
  if (shared) CHECK(missed[0] == 0 && missed[2] == 0);
  Disarm();
  g_shared = false, g_clock = nullptr, g_wire.clear(), g_link.clear();
}

// What another PC may ask for and send: it hurts the messages of its own mod only.
static void Hostile() {
  g_clock = [] { return g_t; };
  g_wire.clear();
  Start();
  g_members = {Who(kSelf), Who(kB), Who(kC)};
  Peer b{kB}, c{kC};
  const Bytes v(100, 1);
  auto send = [&](uint16_t tag) { return SendText(tag, "m", 1, v.data(), v.size()); };
  // --- b wants no more of mod A, ever: c goes on getting it after a while, the script hears that one misses it, mod B is free
  int missed = 0, refused = 0;
  for (int f = 0; f < 600; ++f, g_t += 16) {
    if (f % 20 == 0) Give(kB, 0x800A, {kHold, 1});
    if (send(0x800A) == kNotSent && f >= 1) Give(kB, 0x800A, {kHold, 1});
    const int n = send(0x800A);
    refused += n < 0, missed += n > 0;
    CHECK(send(0x800B) == 0);
    b.Take(), c.Take();
  }
  CHECK(refused > 300 && refused < 420 && missed > 200 && Back(0x800A) == 0);
  Give(kB, 0x800A, {kHold, 0}), b.Take(), Tick(true);
  CHECK(Back(0x800A) == 1 && Back(0x800B) == 0 && send(0x800A) == 0);
  Give(kB, 0x800A, {kHold, 1});  // ... said once and never taken back: this PC's next stage ends it
  send(0x800A), b.Take(), c.Take();
  g_t += 60000, Tick(true);
  CHECK(!S().by[kB].out[0x800A].box.Room());
  StageBegan(kStage + 1);
  CHECK(S().by[kB].out[0x800A].box.Room());
  StageBegan(kStage);
  // --- acknowledgments and holds for mods we never sent anything of make nothing here
  const size_t lanes = S().by[kB].out.size();
  for (uint32_t t = 0x8000; t < 0x9000; ++t) Give(kB, static_cast<uint16_t>(t), {kAck, 0, 0, 1, 0}), Give(kB, static_cast<uint16_t>(t), {kHold, 1}), Give(kB, static_cast<uint16_t>(t), {kGone});
  CHECK(S().by[kB].out.size() == lanes && S().by[kB].in.empty());
  Give(kB, 0x800B, {kHold, 0}), Give(kB, 0x800A, {kHold, 0});
  // --- messages of mods that aren't here: acknowledged, nothing kept
  Bytes first{kPart, 1, 1, 0, 0, 0, 1};  // (of 16 MB, the first of its parts)
  first.resize(6 + kPartBytes, 1);
  g_mod_here = false, g_wire[kB].clear();
  for (uint32_t t = 0xA000; t < 0xA800; ++t) Give(kB, static_cast<uint16_t>(t), first);
  g_mod_here = true;
  CHECK(S().by[kB].in.empty() && g_wire[kB].size() == 0x800);
  // --- a member that numbers one mod anew again and again: it has one lane, and only what came under the last number
  online::game::modsync::g_all_are = 0x8001;
  {
    Outbox o;
    Bytes p;
    Message m = Msg("m", 100);
    for (uint32_t t = 0x8000; t < 0x9000; ++t) {
      m.tag = static_cast<uint16_t>(t);
      o.Push(Encode(m)), o.Next(&p), Give(kB, m.tag, p), o.Sent(0), o.Acked(kPartBytes, 0);
    }
    const Member& x = S().by[kB];
    CHECK(x.in.size() == 1 && x.in.begin()->first == 0x8FFF && x.in.begin()->second.came.size() == 1 && x.came_bytes == x.in.begin()->second.came_bytes);
    // (it leaves and comes back while the engine looks at its message: what is put back isn't the new game's)
    int asked = 0;
    CHECK(!Next([&](uint32_t, const Message&) {
      if (!asked++) Forget(kB), Give(kB, m.tag, p);
      return Taken::kLater;
    }));
    CHECK(asked == 2);
    CHECK(S().by[kB].came_bytes == S().by[kB].in[m.tag].came_bytes && S().by[kB].in[m.tag].came.size() == 1);
  }
  online::game::modsync::g_all_are = -1, Forget(kB), g_wire[kB].clear();
  // --- many messages half way: more than a sender may have open are refused, the mods whose are open go on
  const uint64_t bad = S().bad;
  for (uint16_t t = 0xA000; t < 0xA006; ++t) Give(kB, t, first);
  size_t open = 0;
  for (auto& [t, l] : S().by[kB].in) open += l.box.Open();
  CHECK(open == kMostOpen && S().bad == bad + 2 && kMostOpen == 4 * 0x1000000);
  Give(kB, 0xA000, {kGone});
  CHECK(!S().by[kB].in[0xA000].box.Open() && S().by[kB].in[0xA001].box.Open());
  // --- a flood of one mod: only that one is asked to wait, and the messages of another come in turn with its
  Forget(kB), g_wire[kB].clear();
  Outbox o[2];
  auto say = [&](int k, size_t n) {
    Message m = Msg("m", n);
    m.tag = static_cast<uint16_t>(0x9000 + 2 * k);
    Bytes p;
    if (!o[k].Push(Encode(m))) return;
    while (o[k].Next(&p)) Give(kB, m.tag, p), o[k].Sent(0), o[k].Acked(kPartBytes, 0);
  };
  Tick(true);
  for (int i = 0; i < 100; ++i) say(0, 60000);
  say(1, 10), say(1, 20);
  int held[2] = {};
  for (const Bytes& p : g_wire[kB])
    if (p[2] == kHold) held[TagOf(p) != 0x9000] += p[3];
  CHECK(held[0] && !held[1]);
  std::vector<uint16_t> order;
  while (order.size() < 4 && Next([&](uint32_t, const Message& m) { return order.push_back(m.tag), Taken::kDone; })) {
  }
  CHECK((order == std::vector<uint16_t>{0x9001, 0x9003, 0x9001, 0x9003} || order == std::vector<uint16_t>{0x9003, 0x9001, 0x9003, 0x9001}));
  while (Next([](uint32_t, const Message&) { return Taken::kDone; })) {
  }
  CHECK(S().by[kB].came_bytes == 0);
  g_wire[kB].clear(), Tick(true);
  CHECK(std::any_of(g_wire[kB].begin(), g_wire[kB].end(), [](const Bytes& p) { return p[2] == kHold && !p[3] && TagOf(p) == 0x9000; }));
  // --- in no stage: one who sends on though it was asked not to fills no more than the limit and what may be half way
  StageLeft();
  Outbox many;
  for (uint16_t t = 0; t < 200; ++t) {
    Message m = Msg("m", 1000000, kStage + 2);
    m.tag = static_cast<uint16_t>(0xB000 + t);
    Bytes p;
    many.Push(Encode(m));
    while (many.Next(&p)) Give(kB, m.tag, p), many.Sent(0), many.Acked(kPartBytes, 0);
  }
  CHECK(S().by[kB].came_bytes <= kAllWaitingBytes + kMaxMessage + kMostOpen + 1100000 && S().by[kB].came_bytes > kAllWaitingBytes);
  StageBegan(kStage);
  CHECK(S().by[kB].came_bytes == 0);
  // --- values: one mod's many don't push out another's; a number names the newest value that had it
  Forget(kB);
  auto value = [&](uint16_t tag, uint32_t number, uint8_t x) {
    Message m = Msg("", 1);
    m.what = What::kValue, m.stage = 0, m.tag = tag, m.number = number, m.value = {x};
    Bytes p;
    many.Push(Encode(m)), many.Next(&p), Give(kB, tag, p), many.Sent(0), many.Acked(kPartBytes, 0);
  };
  auto is = [&](uint32_t number, uint8_t x) {
    const auto k = std::static_pointer_cast<const Bytes>(Value(kB, number));
    return k && *k == Bytes{x};
  };
  value(0x9002, 5, 50);
  for (uint32_t k = 0; k < 2 * kKeptValues; ++k) value(0x9000, 100 + k, 1);
  CHECK(is(5, 50) && !Value(kB, 100) && is(99 + 2 * kKeptValues, 1));
  value(0x9000, 5, 51);
  CHECK(is(5, 51) && S().by[kB].in[0x9002].values.empty());
  value(0x9002, 5, 52);
  CHECK(is(5, 52));
  // --- the link breaks with a message half way: its end is said, so that nothing of it stays there
  Forget(kC), g_wire[kC].clear(), c = Peer{kC};
  g_members = {Who(kSelf), Who(kC)};
  const Bytes large(300000, 1);
  CHECK(SendText(0x800A, "m", 1, large.data(), large.size()) == 0);
  c.Take(false);
  CHECK(c.in[0x800A].Open() > large.size());
  g_t += kLostMs, Tick(true), c.Take(false);
  CHECK(c.gone == 1 && !c.in[0x800A].Open());
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

// The messages this PC's scripts take in one frame.
static std::vector<std::string> Frame(bool playing, bool there = true) {
  std::vector<std::string> took;
  g_t += 16, Tick(playing);
  while (Next([&](uint32_t, const Message& m) { return there ? took.push_back(m.name), Taken::kDone : Taken::kLater; })) {
  }
  return took;
}
static std::vector<std::string> Names(int from, int to) {
  std::vector<std::string> n;
  for (int k = from; k < to; ++k) n.push_back("m" + std::to_string(k));
  return n;
}
static void Say(Peer& p, const std::string& name, size_t n = 100, uint32_t stage = kStage) {
  CHECK(p.out.Push(Encode(Msg(name.c_str(), n, stage))));
  p.Send();
  for (int k = 0; k < 40 && !p.out.Room(); ++k) p.Take(), p.Send();
  p.Take();
  CHECK(p.out.Room() && !p.out.OnTheWay());
}

// This PC's stage begins long after the sender's (B-fork-net-values-late-stage-loses): it has all of it, in order, once.
static void LateStage() {
  using V = std::vector<std::string>;
  g_clock = [] { return g_t; };
  g_wire.clear();
  Arm(true);
  g_members = {Who(kSelf), Who(kB)};
  Peer b{kB};
  // --- in a menu, then loading without a frame for minutes, then loading with frames, the sender's player not there yet
  for (int k = 0; k < 100; ++k) g_t += 1000, Say(b, "m" + std::to_string(k), k == 50 ? 200000 : 100);
  CHECK(!Next([](uint32_t, const Message&) { return Taken::kDone; }));
  StageBegan(kStage);
  for (int k = 100; k < 200; ++k) g_t += 1000, Say(b, "m" + std::to_string(k), k == 150 ? 200000 : 100);
  for (int k = 200; k < 300; ++k) {
    Say(b, "m" + std::to_string(k), k == 250 ? 200000 : 100);
    for (int f = 0; f < 60; ++f) CHECK(Frame(false, false).empty());
  }
  // --- it plays; a second goes by until the player is there, and one frame of 20 s counts as a short one
  for (int f = 0; f < 60; ++f) CHECK(Frame(true, false).empty());
  g_t += 20000;
  CHECK(Frame(true, false).empty());
  CHECK(Frame(true) == Names(0, 300) && Frame(true).empty());
  // --- one who has no player in a stage that plays: given up after kWaitMs of play, and what comes later when its player is there is taken
  Say(b, "gone");
  for (uint64_t t = 0; t < kWaitMs + 200; t += 16) Frame(true, false);
  CHECK(Frame(true).empty());
  Say(b, "back");
  CHECK(Frame(true) == V{"back"});
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

// Nothing comes into another stage than the one it was sent in, whoever is first.
static void StageChanges() {
  using V = std::vector<std::string>;
  g_clock = [] { return g_t; };
  g_wire.clear();
  Start();
  g_members = {Who(kSelf), Who(kB)};
  Peer b{kB};
  constexpr uint32_t k2 = kStage + 1, k3 = kStage + 2, k4 = kStage + 3;
  CHECK(Frame(true).empty());
  Say(b, "old");              // (not taken before the stage is over)
  Say(b, "early", 100, k2);   // the sender's next stage has begun, this PC is still in the one before
  Say(b, "early2", 100, k2);
  StageLeft();
  CHECK(!Next([](uint32_t, const Message&) { return Taken::kDone; }));
  {
    const size_t kept = S().by[kB].came_bytes;
    Say(b, "late");  // for the stage this PC has left: nothing of it is kept
    CHECK(kept && S().by[kB].came_bytes == kept);
  }
  StageBegan(k2);
  CHECK(Frame(false) == (V{"early", "early2"}));
  Say(b, "later");
  CHECK(Frame(true).empty());
  // --- a stage this PC never was in: what came for it goes when the next begins
  Say(b, "never", 100, k3);
  CHECK(Frame(true).empty());
  Say(b, "here", 100, k2);
  CHECK(Frame(true) == V{"here"});
  StageLeft(), Say(b, "never", 100, k3), StageBegan(k4);
  CHECK(Frame(true).empty() && S().by[kB].came_bytes == 0);
  // --- a start that ends before the stage has begun here
  StageLeft(), Say(b, "ended", 100, k3), StageLeft();
  CHECK(S().by[kB].came_bytes == 0);
  // --- the same seed once more is a stage like any other
  StageBegan(k2), Say(b, "again", 100, k2);
  CHECK(Frame(true) == V{"again"});
  // --- the stage ends while a script looks at a message: it isn't put back
  Say(b, "mid", 100, k2);
  Tick(true);
  CHECK(!Next([](uint32_t, const Message&) { return StageLeft(), Taken::kLater; }));
  CHECK(S().by[kB].came_bytes == 0);
  // --- a message sent in no stage goes to nobody, and the script hears it
  g_wire.clear();
  CHECK(SendText(0x8123, "m", 1, reinterpret_cast<const uint8_t*>("x"), 1) == 1 && g_wire[kB].empty());
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

// A load of minutes with more
// than fits: the sender is asked to wait, nothing that went is lost, and it goes on once there is room.
static void LongLoad() {
  g_clock = [] { return g_t; };
  g_wire.clear();
  Arm(true);
  g_members = {Who(kSelf), Who(kB), Who(kC)};
  Peer b{kB};
  int sent = 0, refused = 0;
  auto send = [&] {
    if (b.out.Push(Encode(Msg(("m" + std::to_string(sent)).c_str(), 60000)))) ++sent;
    else ++refused;
    b.Send(), b.Take(), b.Send(), b.Take();
  };
  for (int k = 0; k < 600; ++k) g_t += 1000, send();  // (ten minutes without a frame here)
  CHECK(refused > 400 && b.stopped && S().by[kB].came_bytes <= kWaitingBytes + 200000);
  StageBegan(kStage);
  for (int k = 0; k < 600; ++k) {
    send();
    CHECK(Frame(false, false).empty());
  }
  CHECK(S().by[kB].came_bytes <= kWaitingBytes + 200000);
  std::vector<std::string> took;
  for (int k = 0; k < 300; ++k) {
    for (auto& n : Frame(true)) took.push_back(n);
    send();
  }
  for (int k = 0; k < 5; ++k) {
    b.Take(), b.Send();
    for (auto& n : Frame(true)) took.push_back(n);
  }
  CHECK(took == Names(0, sent) && sent > 300 && !b.stopped);
  // --- the sender's side: one who loads and asks to wait is passed over after kSlowMs, the script hears how many miss it; when it
  // has room again it gets them again
  Peer c{kC};
  b = Peer{kB}, g_wire.clear();
  const Bytes v(100, 1);
  int all = 0, one = 0, none = 0;
  Give(kC, 0x8123, {kAck, 0, 0, 0, 1});
  CHECK(SendText(0x8123, "m", 1, v.data(), v.size()) == 0);
  Give(kC, 0x8123, {kHold, 1});
  for (int f = 0; f < 60 * 60; ++f, g_t += 16) {
    const int n = SendText(0x8123, "m", 1, v.data(), v.size());
    (n < 0 ? none : n ? one : all)++;
    b.Take(), c.Take();
  }
  CHECK(all <= 2 && none > 300 && none < 420 && one == 3600 - all - none && int(b.got.size()) == 1 + all + one && int(c.got.size()) <= 1 + all);
  CHECK(c.asked >= 25 && c.asked <= 30 && c.got.back().stage == kStage);
  Give(kC, 0x8123, {kHold, 0}), c.Take();  // (the answer to the last question)
  CHECK(int(c.got.size()) == 1 + all && SendText(0x8123, "m", 1, v.data(), v.size()) == 0);
  // --- "go on" was lost with a link: the one who waits asks, and hears how it is
  auto answer = [&] {
    g_wire[kB].clear(), Give(kB, kTheirs, {kAsk});
    CHECK(g_wire[kB].size() == 1 && TagOf(g_wire[kB][0]) == kTheirs && g_wire[kB][0][2] == kHold);
    return g_wire[kB][0][3] != 0;
  };
  CHECK(!answer());
  b = Peer{kB};
  for (int k = 0; k < 100; ++k) b.out.Push(Encode(Msg("m", 60000))), b.Send(), b.Take(), b.Send(), b.Take();
  CHECK(b.stopped && answer());
  while (!Frame(true).empty()) {
  }
  CHECK(!answer());
  Forget(kB);
  CHECK(!answer() && !S().by.count(kB));
  Disarm();
  g_clock = nullptr, g_wire.clear();
}

int main() {
  const Bytes small{1, 2, 3}, big(300000, 9);
  auto say = [](const char* name, const Bytes& v) { return SendText(0x8123, name, std::string(name).size(), v.data(), v.size()) >= 0; };
  std::vector<std::pair<uint32_t, Message>> took;
  Taken answer = Taken::kDone;
  auto next = [&] {
    return Next([&](uint32_t from, const Message& m) {
      if (answer == Taken::kDone) took.push_back({from, m});
      return answer;
    });
  };
  auto drain = [&] {  // (a frame in a stage)
    Tick(true);
    while (next()) {
    }
  };
  static int s_read;
  SetValueReader([](const Bytes& v) -> Kept { return ++s_read, std::make_shared<const Bytes>(v); });
  auto value = [](uint32_t from, uint32_t number, Bytes* out) {
    const auto v = std::static_pointer_cast<const Bytes>(Value(from, number));
    if (v) *out = *v;
    return v != nullptr;
  };
  CHECK(say("off", small) && g_wire.empty());  // not online: nobody to tell
  Start();
  g_members = {Who(kSelf)};
  CHECK(say("alone", small) && g_wire.empty());

  // --- two other members, one that has left
  g_members = {Who(kSelf), Who(kB), Who(kC), Who(0x0A000004, false)};
  Peer b{kB}, c{kC};
  CHECK(say("hp", small) && g_wire.size() == 2);
  b.Take(), c.Take();
  CHECK(b.got.size() == 1 && c.got.size() == 1 && b.got[0].name == "hp" && b.got[0].tag == 0x8123 && b.got[0].value == small);

  // --- one member's link is slow: a large message, then nothing until it has room again, for anyone
  CHECK(say("big", big));
  c.Take();
  CHECK(!say("next", small) && c.got.size() == 1);  // (b has not said anything yet)
  for (int k = 0; k < 6; ++k) b.Take(), c.Take();
  CHECK(b.got.size() == 2 && c.got.size() == 2 && c.got[1].value == big && say("next", small));
  b.Take(), c.Take();
  CHECK(b.got.size() == 3 && c.got.size() == 3 && c.got[2].name == "next");

  // --- what comes: in order, the mod's number as ours; an acknowledgment once a frame
  for (const char* n : {"one", "two", "three"}) {
    CHECK(b.out.Push(Encode(Msg(n, 100))));
    b.Send();
  }
  drain();
  CHECK(took.size() == 3 && took[0].first == kB && took[0].second.name == "one" && took[2].second.name == "three" && took[0].second.tag == 0x9001);
  CHECK(b.out.OnTheWay() == 347 && (b.Take(), b.out.OnTheWay() == 0));

  // --- a value by its number, for the member who sent it only; a later one with the number takes its place
  Message v = Msg("", 5);
  v.what = What::kValue, v.stage = 0, v.number = 77;
  Bytes out;
  CHECK(!value(kB, 77, &out));
  CHECK(b.out.Push(Encode(v)));
  b.Send();
  CHECK(value(kB, 77, &out) && out == Bytes(5, 7) && !value(kC, 77, &out) && !value(kB, 78, &out));
  {
    const int reads = s_read;
    const Kept one = Value(kB, 77), two = Value(kB, 77);
    CHECK(one == two && s_read == reads);  // (read once, however many records name it)
  }
  v.value = small;
  CHECK(b.out.Push(Encode(v)));
  b.Send();
  CHECK(value(kB, 77, &out) && out == small);
  for (uint32_t k = 0; k < kKeptValues; ++k) v.number = 1000 + k, b.out.Push(Encode(v)), b.Send(), drain(), b.Take();
  CHECK(!value(kB, 77, &out) && value(kB, 1000, &out) && value(kB, 999 + kKeptValues, &out));

  // --- the sender's player isn't in the stage yet: it waits, in order, and another member's messages don't
  took.clear();
  answer = Taken::kLater;
  b.out.Push(Encode(Msg("b1", 1))), b.Send(), b.out.Push(Encode(Msg("b2", 1))), b.Send();
  drain(), drain();
  c.out.Push(Encode(Msg("c1", 1))), c.Send();
  Tick(true);
  while (Next([&](uint32_t from, const Message& m) { return from == kB ? Taken::kLater : (took.push_back({from, m}), Taken::kDone); })) {
  }
  CHECK(took.size() == 1 && took[0].second.name == "c1");
  answer = Taken::kDone;
  drain();
  CHECK(took.size() == 3 && took[1].second.name == "b1" && took[2].second.name == "b2");
  answer = Taken::kLater;
  b.out.Push(Encode(Msg("never", 1))), b.Send(), drain();
  g_t = (NowMs() + 15) / 16 * 16, g_clock = [] { return g_t; };  // (the simulations below count in 16 ms)
  for (uint64_t k = 0; k < kWaitMs + 200; k += 16) g_t += 16, drain();
  g_clock = nullptr;
  answer = Taken::kDone, drain();
  CHECK(took.size() == 3);  // (given up)

  // --- the mod isn't here; a damaged packet
  g_mod_here = false;
  b.out.Push(Encode(Msg("other", 1))), b.Send();
  g_mod_here = true;
  drain();
  CHECK(took.size() == 3);
  for (const Bytes& x : {Bytes{}, Bytes{0}, Bytes{0x90}, Bytes{0x90, 0}, Bytes{0x90, 0, 0}, Bytes{0x90, 0, 9, 1, 2}, Bytes{0x90, 0, 1, 3, 0, 0, 0, 2, 9, 9}, Bytes{0x90, 0, 2, 1}, Bytes{0x81, 0x23, 3}, Bytes{0x81, 0x23, 3, 1, 1}})
    g_handler(kB, x.data(), x.size());
  {
    const uint64_t bad = S().bad;
    Message other = Msg("other", 1);  // (a message of another mod than its packet says)
    other.tag = 0x9002;
    Outbox o;
    o.Push(Encode(other)), o.Next(&out), Give(kB, kTheirs, out);
    CHECK(S().bad == bad + 1);
  }
  b.out.Push(Encode(Msg("fine", 1))), b.Send(), drain();
  CHECK(took.size() == 4 && took[3].second.name == "fine");

  // --- a stage whose scripts can't keep up: the sender waits, nothing is lost
  size_t sent = 0;
  drain(), took.clear();
  for (int k = 0; k < 400; ++k) {
    Tick(true), b.Take();
    if (b.out.Push(Encode(Msg("flood", 60000)))) b.Send(), sent += 60000;
  }
  CHECK(sent >= kWaitingBytes && sent < kWaitingBytes + 400000);
  for (int k = 0; k < 6; ++k) drain(), b.Take(), b.Send();
  Tick(true), b.Take();
  CHECK(took.size() * 60000 == sent);
  // --- this PC is loading a stage: no Tick comes, and what comes is acknowledged all the same, however little
  b.Take(), b.out.Push(Encode(Msg("little", 10))), b.Send();
  CHECK(b.out.OnTheWay() && (b.Take(), !b.out.OnTheWay()));
  drain(), took.clear();

  // --- a third player who takes nothing: the other one gets everything, after kSlowMs and a bit once
  b.Take(), c.Take(), b.got.clear();
  int no = 0, yes = 0;
  const auto t0 = std::chrono::steady_clock::now();
  std::chrono::milliseconds longest{0};
  auto last = t0;
  while (yes < 600) {  // (c never answers)
    if (say("all", Bytes(1000, 1))) {
      const auto now = std::chrono::steady_clock::now();
      longest = std::max(longest, std::chrono::duration_cast<std::chrono::milliseconds>(now - last));
      last = now, ++yes;
    } else if (++no, std::chrono::steady_clock::now() - t0 > std::chrono::seconds(10)) {
      break;
    } else {
      std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    b.Take();
  }
  CHECK(yes == 600 && b.got.size() == 600 && no > 0 && longest.count() >= int(kSlowMs) - 100 && longest.count() < int(kSlowMs) + 1500);
  // it comes back: everyone gets them again
  for (int k = 0; k < 20; ++k) c.Take(), b.Take();
  c.got.clear();
  CHECK(say("again", small));
  c.Take(), b.Take();
  CHECK(c.got.size() == 1 && c.got[0].name == "again");
  // with nobody else there, a member that is behind is waited for: the script hears it
  g_members = {Who(kSelf), Who(kC)};
  for (int k = 0; k < 200; ++k) say("alone", Bytes(1000, 1));
  std::this_thread::sleep_for(std::chrono::milliseconds(kStuckMs + 100));
  CHECK(!say("alone", small));
  for (int k = 0; k < 20; ++k) c.Take();
  // --- a member of the group who is not in the game's session gets nothing and holds up nobody
  g_members = {Who(kSelf), Who(kB), Who(kC)};
  g_elsewhere[kC] = true, g_wire[kC].clear(), g_refreshes = 0;
  for (int k = 0; k < 50; ++k) {
    CHECK(say("here", small));
    b.Take();
  }
  CHECK(g_wire[kC].empty() && g_refreshes == 1);  // (looked for once a second)
  g_elsewhere.clear();

  // --- a member leaves with a message half way: the next one of its new game is whole
  b.out = {}, b.in.clear();
  Bytes p;
  b.out.Push(Encode(Msg("half", 50000))), b.out.Next(&p), Give(kB, kTheirs, p);
  CHECK(say("lost", big));
  Forget(kB);
  CHECK(!value(kB, 1000, &out));
  g_wire[kB].clear();
  for (int k = 0; k < 6; ++k) c.Take();
  took.clear(), b.out = {}, b.in.clear(), b.got.clear();
  b.out.Push(Encode(Msg("back", 1))), b.Send(), drain();
  CHECK(took.size() == 1 && took[0].second.name == "back" && say("hello", small));
  b.Take();
  CHECK(b.got.size() == 1 && b.got[0].name == "hello");
  Disarm();
  CHECK(!g_handler && say("off", small));
  SharedLink(3, 150000, 0), SharedLink(7, 200000, 0), SharedLink(3, 1000000, 0), SharedLink(3, 150000, 1);
  // the same large one again and again: everyone is told of gets it; and one who never answers can't stop a fast link
  SharedLink(7, 20000, 0, 20000), SharedLink(3, 40000, 0, 40000), SharedLink(7, 9000, 0, 9000), SharedLink(3, 40000, 1, 40000), SharedLink(3, 40000, 2, 40000), SharedLink(3, 64000, 1, 2000);
  g_rate = 1 << 20;
  SharedLink(3, 1000000, 1), SharedLink(3, 100000, 1, 40000), SharedLink(7, 200000, 1);
  g_rate = 10 << 20;
  SharedLink(3, 1000000, 1), SharedLink(7, 200000, 1, 20000), SharedLink(3, 200000, 2);
  g_rate = 256 * 1024;
  // (S gets about kSlowRate, so the others wait for it: 40 s of 30 KB a second)
  Relayed("WWS", 40000, 28), Relayed("WWS", 1000000, 1), Relayed("WSS", 40000, 20), Relayed("WWD", 40000, 60), Relayed("WDD", 40000, 60);
  Relayed("WWL", 40000, 60), Relayed("WWWWWWS", 20000, 40), Relayed("WWWWWWW", 9000, 100), Relayed("WWWWWDD", 9000, 100), Relayed("WWW", 1000000, 3);
  Relayed("dWW", 40000, 60), Relayed("ddh", 40000, 60), Relayed("dhWWWW", 40000, 30), Relayed("dWWS", 40000, 20), Relayed("ddh", 1000000, 3), Relayed("dWD", 40000, 60);
  g_rate = 100 * 1024;  // (a busy link: each has less than kSlowRate)
  Relayed("WWWWWWW", 300000, 2), Relayed("WWWWWWW", 100000, 5);
  SlowOnPurpose(), SilentAgain(), NowAndThen(), HoldAndOpen();
  LateAnswers(20000), LateAnswers(100000), LateAnswers(200000);
  ThreeMods(false), ThreeMods(true);
  Hostile();
  LateStage(), StageChanges(), LongLoad();
  std::printf("%s: mod messages, the game side (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
