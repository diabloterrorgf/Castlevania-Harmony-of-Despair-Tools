// OpenHoD online: the words of script enemies (src/online/game/enemywords.h): up to four simulated PCs with an ordered link
// between each two (delay, a slow one, a break), a stage clock of their own, and an owner table that reaches each PC when its
// message does.
#include <algorithm>
#include <cstdio>
#include <deque>
#include <map>
#include <memory>
#include <random>
#include <vector>

#include "../game/enemywords.h"

using namespace online::game::enemywords;
using hod::scriptenemy::Heard;
using hod::scriptenemy::kFirstWord;
using Bytes = std::vector<uint8_t>;

static int g_ok = 0, g_fail = 0;
#define CHECK(x)                                               \
  do {                                                         \
    if (x) {                                                   \
      ++g_ok;                                                  \
    } else {                                                   \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); \
      ++g_fail;                                                \
    }                                                          \
  } while (0)

struct Enemy {
  uint32_t have = kFirstWord;
  uint64_t instance = 0;
  Bytes state = {0};          // what it is in here
  bool told = false, follow = false;
  double age = 0;             // of the last word taken
  int changes = 0;
};
struct Flight {
  uint32_t at;
  uint32_t from;
  Bytes data;
};
struct Pc {
  uint32_t addr = 0;
  Words words;
  int32_t start = 0;          // the world's frame its stage began in
  bool there = false;         // in the stage
  uint32_t seed = 0;          // that stage's
  std::map<uint16_t, Enemy> enemies;
  std::map<uint16_t, Row> rows;
  std::deque<Flight> in;
  std::map<uint32_t, uint32_t> free_at;   // the link from each PC: when it has sent what it got
  explicit Pc(uint32_t a) : addr(a), words(a * 77) {}
};
struct World {
  std::vector<std::unique_ptr<Pc>> pcs;
  uint32_t now = 1000, delay = 3, seed = 7;
  std::map<std::pair<uint32_t, uint32_t>, uint32_t> rate;   // bytes a frame from one to another; none: no limit
  size_t bytes = 0;
  bool broken = false;        // nothing arrives any more, and the senders don't hear of it
  Pc& Add(int enemies) {
    pcs.push_back(std::make_unique<Pc>(0x0A000001u + static_cast<uint32_t>(pcs.size())));
    Enter(*pcs.back(), enemies);
    return *pcs.back();
  }
  void Enter(Pc& p, int enemies) {
    p.words.StageEnter();
    p.there = true, p.start = static_cast<int32_t>(now), p.seed = seed;
    p.enemies.clear(), p.rows.clear();
    for (int i = 0; i < enemies; ++i) {
      const auto id = static_cast<uint16_t>(i * 3 + 1);
      p.enemies[id].instance = 100 + static_cast<uint64_t>(i);
      p.rows[id] = {id, 0, 0, pcs.front()->addr, true};
    }
  }
  uint32_t Net(const Pc& p) const { return now - static_cast<uint32_t>(p.start); }
  void Own(uint16_t id, uint32_t owner, uint16_t epoch) {
    for (auto& p : pcs) p->rows[id].owner = owner, p->rows[id].epoch = epoch;
  }
  // A state begins on p's PC, as its script does it
  void Begin(Pc& p, uint16_t id, Bytes state, double age = 0) {
    Enemy& e = p.enemies[id];
    e.state = state, ++e.changes, e.told = true;
    e.have = p.words.Tell(id, e.instance, false, age, std::move(state), Net(p));
  }
  void Frame(int n = 1) {
    for (; n > 0; --n) {
      ++now;
      for (auto& p : pcs) {
        for (auto it = p->in.begin(); it != p->in.end() && it->at <= now;) {
          if (!broken) CHECK(p->words.Packet(it->from, it->data.data(), it->data.size(), now * 16));
          it = p->in.erase(it);
        }
        std::vector<Row> rows;
        std::vector<uint32_t> others;
        if (p->there)
          for (auto& [id, r] : p->rows) rows.push_back(r);
        for (auto& o : pcs)
          if (o != p) others.push_back(o->addr);
        p->words.Update(p->there ? p->seed : 0, p->addr, Net(*p), rows);
        for (auto& o : pcs)
          if (o != p) p->words.Clock(o->addr, true, p->start - o->start);
        p->words.Flush(others, now * 16, [&](uint32_t to, const Bytes& d) {
          for (auto& o : pcs)
            if (o->addr == to) {
              uint32_t at = now + delay;
              if (const auto r = rate.find({p->addr, to}); r != rate.end()) {
                uint32_t& f = o->free_at[p->addr];
                f = std::max(f, now * r->second) + static_cast<uint32_t>(d.size());
                at += f / r->second - now;
              }
              o->in.push_back({at, p->addr, d}), bytes += d.size();
              std::stable_sort(o->in.begin(), o->in.end(), [](const Flight& a, const Flight& b) { return a.at < b.at; });
            }
          return true;
        });
        if (!p->there) continue;
        for (auto& [id, e] : p->enemies) {
          const Heard h = p->words.Ask(id, e.instance, 5, e.have, Net(*p));
          e.follow = h.follow;
          if (h.news) {
            CHECK(h.follow && h.id != e.have);
            e.state = h.body, e.have = h.id, e.age = h.age, ++e.changes, e.told = true;
            p->words.Took(id, e.instance, h.id);
          } else if (!e.told) {
            e.told = true, e.have = p->words.Tell(id, e.instance, true, 0, e.state, Net(*p));
          }
        }
      }
    }
  }
  bool Same() const {
    for (auto& p : pcs)
      for (auto& [id, e] : p->enemies)
        if (e.state != pcs[0]->enemies.at(id).state) return false;
    return true;
  }
};

static void TestWire() {
  std::vector<Word> in(3), out;
  in[0] = {1, 2, 3, 4, -5, 6, {}}, in[1] = {0xFFFE, 255, 0xFFFF, 0xFFFFFFFF, 0x7FFFFFFF, 0xFFFFFFFF, Bytes(300, 9)}, in[2] = {7, 0, 0, 1, 0, 0, {1}};
  const Bytes e = Encode(0xDEADBEEF, in);
  uint32_t seed = 0;
  CHECK(Decode(e.data(), e.size(), &seed, &out) && seed == 0xDEADBEEF && out.size() == 3);
  for (size_t i = 0; i < out.size(); ++i)
    CHECK(out[i].net_id == in[i].net_id && out[i].gen == in[i].gen && out[i].epoch == in[i].epoch && out[i].id == in[i].id &&
          out[i].frame == in[i].frame && out[i].script == in[i].script && out[i].body == in[i].body);
  for (size_t n = 0; n < e.size(); ++n) CHECK(!Decode(e.data(), n, &seed, &out));
  Bytes longer = e;
  longer.push_back(0);
  CHECK(!Decode(longer.data(), longer.size(), &seed, &out));
  std::mt19937 rng(3);
  Words w(1);
  w.Update(1, 2, 3, {});
  for (int k = 0; k < 20000; ++k) {   // (damaged packets: refused or harmless)
    Bytes d = {kVersion, kKindWords, static_cast<uint8_t>(rng() % 5)};
    if (k % 2) d.push_back(3), d.insert(d.end(), {0, 0, 0, static_cast<uint8_t>(e.size())}), d.insert(d.end(), e.begin(), e.end());
    for (size_t n = rng() % 20; n > 0; --n) d.push_back(static_cast<uint8_t>(rng()));
    if (k % 3) d[rng() % d.size()] ^= static_cast<uint8_t>(1 << (rng() % 8));
    w.Packet(9, d.data(), d.size(), 1);
  }
  ++g_ok;
}

static void TestFollow() {
  for (const uint32_t delay : {1u, 6u, 30u}) {
    World w;
    w.delay = delay;
    Pc &a = w.Add(5), &b = w.Add(5), &c = w.Add(5);
    w.Frame(static_cast<int>(3 * delay) + 5);
    CHECK(!a.enemies[1].follow && b.enemies[1].follow && c.enemies[1].follow);
    CHECK(b.enemies[1].changes == 0 && c.enemies[13].changes == 0);   // (a first state is every PC's own: not started again)
    for (int k = 0; k < 20; ++k) {
      w.Begin(a, 4, {static_cast<uint8_t>(k + 1)});
      w.Frame(static_cast<int>(delay) + 1);
      CHECK(b.enemies[4].state == a.enemies[4].state && c.enemies[4].state == a.enemies[4].state);
      CHECK(std::abs(b.enemies[4].age * 60 - delay) <= 2);
    }
    CHECK(b.enemies[4].changes == 20 && b.enemies[1].changes == 0);
    const size_t before = w.bytes;
    w.Frame(300);
    CHECK(w.bytes - before < 200);   // (nothing changes: nothing is sent)
  }
}

static void TestJoin() {
  World w;
  Pc& a = w.Add(400);
  w.Frame(1200);
  for (int i = 0; i < 400; i += 2) w.Begin(a, static_cast<uint16_t>(i * 3 + 1), Bytes(200, static_cast<uint8_t>(i | 1)));
  w.Frame(600);
  Pc& b = w.Add(400);
  w.Frame(30);
  CHECK(w.Same());
  CHECK(std::abs(b.enemies[1].age - 10) < 0.5 && b.enemies[4].changes == 0);   // (began long before its stage did)
  // it leaves the stage, misses changes, and comes again
  b.there = false, b.words.StageEnter();
  w.Frame(30);
  for (int i = 0; i < 400; ++i) w.Begin(a, static_cast<uint16_t>(i * 3 + 1), {static_cast<uint8_t>(i), 7});
  w.Frame(30);
  w.Enter(b, 400);
  w.Frame(30);
  CHECK(w.Same());
  // its game is started again: nothing is on the way, nothing is known
  b.words = Words(99), b.in.clear();
  a.words.Forget(b.addr);
  w.Enter(b, 400);
  w.Frame(30);
  CHECK(w.Same());
  // the next stage: nothing of the old one counts
  const uint32_t old = b.enemies[1].have;
  w.seed = 8;
  w.Enter(b, 400);
  w.Frame(3);
  CHECK(!b.enemies[1].follow && b.enemies[1].have != old && b.enemies[1].changes == 0);
  w.Enter(a, 400);
  w.Frame(30);
  CHECK(b.enemies[1].follow && b.enemies[1].changes == 0 && w.Same());
  w.Begin(a, 1, {42});
  w.Frame(5);
  CHECK(b.enemies[1].state == Bytes{42});
}

static void TestHandOff() {
  World w;
  Pc &a = w.Add(3), &b = w.Add(3), &c = w.Add(3);
  w.Frame(20);
  w.Begin(a, 1, {1});
  w.Frame(10);
  const int bc = b.enemies[1].changes, cc = c.enemies[1].changes;
  w.Own(1, b.addr, 1);
  for (int k = 0; k < 10; ++k) {
    w.Frame();
    CHECK(c.enemies[1].follow);   // (no gap: it waits for the new owner's word)
  }
  CHECK(!b.enemies[1].follow && a.enemies[1].follow && c.enemies[1].follow);
  CHECK(b.enemies[1].changes == bc && c.enemies[1].changes == cc && a.enemies[1].changes == 1);   // (nobody starts it again)
  w.Begin(b, 1, {2});
  w.Frame(5);
  CHECK(a.enemies[1].state == Bytes{2} && c.enemies[1].state == Bytes{2});
  // the old owner's last word reaches one PC only: the new owner's counts
  w.Begin(b, 1, {3});
  w.Frame(5);
  w.Begin(b, 1, {4});
  c.enemies[1].state = {4}, c.enemies[1].have = b.enemies[1].have;   // (c got it, a did not)
  for (auto& f : a.in) f.at = w.now + 100;
  w.Own(1, a.addr, 2);
  w.Frame(5);
  CHECK(a.enemies[1].state == Bytes{3} && c.enemies[1].state == Bytes{3} && b.enemies[1].state == Bytes{3});
  w.Frame(120);
  CHECK(w.Same());
  // a new life: what was said of the old one is over
  w.Begin(a, 1, {5});
  w.Frame(5);
  for (auto& p : w.pcs) p->words.End(1, 100), p->rows[1].gen = 1, p->rows[1].epoch = 0, p->rows[1].owner = w.pcs[0]->addr, p->enemies[1] = Enemy{}, p->enemies[1].instance = 900;
  w.Frame(20);
  for (auto& p : w.pcs) CHECK(p->enemies[1].state == Bytes{0} && p->enemies[1].changes == 0);
  // the owner's copy sleeps: each decides for itself, a moment later
  for (auto& p : w.pcs) p->rows[4].fresh = false;
  w.Frame(static_cast<int>(kGrace) - 3);
  CHECK(b.enemies[4].follow);
  w.Frame(5);
  CHECK(!b.enemies[4].follow);
  for (auto& p : w.pcs) p->rows[4].fresh = true;
  w.Frame(2);
  CHECK(b.enemies[4].follow);
  // the owner leaves: the host takes it at the same epoch
  w.Own(7, c.addr, 1);
  w.Frame(10);
  w.Begin(c, 7, {8});
  w.Frame(10);
  w.pcs.pop_back();
  a.words.Forget(0x0A000003u), b.words.Forget(0x0A000003u);
  const int n = b.enemies[7].changes;
  w.Own(7, a.addr, 1);
  w.Frame(10);
  CHECK(b.enemies[7].follow && b.enemies[7].state == Bytes{8} && b.enemies[7].changes == n);
}

static void TestLinks() {
  // one PC behind a very slow link: it gets fewer changes, the newest ones, and nobody waits for it
  World w;
  Pc &a = w.Add(40), &b = w.Add(40), &c = w.Add(40);
  w.rate[{a.addr, c.addr}] = 60;   // (3.6 KB a second)
  w.Frame(40);
  int late = 0;
  for (int k = 0; k < 1200; ++k) {
    for (int i = 0; i < 40; ++i)
      if ((k + i) % 30 == 0) w.Begin(a, static_cast<uint16_t>(i * 3 + 1), Bytes(300, static_cast<uint8_t>(k / 30 + 1)));
    w.Frame();
    late = std::max(late, static_cast<int>(c.in.empty() ? 0 : c.in.back().at - w.now));
  }
  CHECK(b.enemies[1].changes == 40);
  int least = 1 << 30;
  for (auto& [id, e] : c.enemies) least = std::min(least, e.changes);
  CHECK(least >= 1 && c.enemies[1].changes < 40);   // (every enemy has its turn)
  CHECK(late < 900);                                // (no queue that grows)
  w.Frame(1500);
  CHECK(w.Same());
  // the link breaks with words on the way: they go again
  w.rate.clear();
  w.broken = true;
  for (int i = 0; i < 40; ++i) w.Begin(a, static_cast<uint16_t>(i * 3 + 1), {99});
  w.Frame(20);
  w.broken = false;
  w.Frame(5);
  CHECK(!w.Same());
  w.Frame(1000);
  CHECK(w.Same() && a.words.Stats().lost > 0);
  // another version of the script there: neither steers the other
  CHECK(b.words.Ask(1, 100, 5, 0, w.Net(b)).news && !b.words.Ask(1, 100, 6, 0, w.Net(b)).news);
  CHECK(b.words.Stats().bad == 0 && c.words.Stats().bad == 0);
}

int main() {
  TestWire();
  TestFollow();
  TestJoin();
  TestHandOff();
  TestLinks();
  std::printf("script enemies' words: %d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
