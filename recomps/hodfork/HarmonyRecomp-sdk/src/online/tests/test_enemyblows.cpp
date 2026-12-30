// OpenHoD online: blows on the parts of script enemies (src/online/game/enemyblows.h): the wire, lives, rounds, a link that breaks, a member
// that leaves. (Whole fights of four PCs with their scripts: src/hod/tests/test_enemybrain.cpp.)
#include <cmath>
#include <cstdio>
#include <deque>
#include <map>
#include <memory>
#include <vector>

#include "../game/enemyblows.h"

using namespace online::game::enemyblows;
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

struct Pc {
  uint32_t addr = 0;
  Blows blows;
  uint32_t seed = 7;
  uint8_t gen = 0;
  uint64_t instance = 1;
  std::vector<Dealt> mine = std::vector<Dealt>(20);
  std::vector<float> theirs;
  std::deque<std::pair<uint32_t, std::pair<uint32_t, Bytes>>> in;
};
struct World {
  std::vector<std::unique_ptr<Pc>> pcs;
  uint32_t now = 0, delay = 3, ms = 16;
  bool broken = false;
  int packets = 0;
  std::map<uint32_t, bool> away;
  explicit World(int n) {
    for (int i = 0; i < n; ++i) pcs.push_back(std::make_unique<Pc>()), pcs.back()->addr = 10 + static_cast<uint32_t>(i);
  }
  Pc& operator[](size_t i) { return *pcs[i]; }
  void Frame(int n = 1) {
    for (; n > 0; --n) {
      ++now;
      for (auto& p : pcs) {
        if (away[p->addr]) continue;
        while (!p->in.empty() && p->in.front().first <= now) {
          const auto [from, d] = p->in.front().second;
          p->in.pop_front();
          if (!broken) CHECK(p->blows.Packet(from, d.data(), d.size(), now * ms));
        }
        p->theirs = p->blows.Count(7, p->instance, p->mine);
        p->blows.Update(p->seed, {{uint16_t{7}, p->gen}});
        std::vector<uint32_t> others;
        for (auto& o : pcs)
          if (o != p && !away[o->addr]) others.push_back(o->addr);
        p->blows.Flush(others, now * ms, [&](uint32_t to, const Bytes& d) {
          for (auto& o : pcs)
            if (o->addr == to) o->in.push_back({now + delay, {p->addr, d}}), ++packets;
          return true;
        });
      }
    }
  }
};

int main() {
  {   // the wire
    std::vector<Enemy> es = {{7, 2, {{0, {1, 2.5f}}, {19, {4, 30}}}}, {65000, 0, {}}}, got;
    const Bytes b = Encode(99, es);
    uint32_t seed = 0;
    CHECK(Decode(b.data(), b.size(), &seed, &got) && seed == 99 && got.size() == 2 && got[0].net_id == 7 && got[0].gen == 2 && got[0].blows.size() == 2 && got[0].blows[1].part == 19 &&
          got[0].blows[1].dealt.round == 4 && got[0].blows[1].dealt.hp == 30 && got[1].net_id == 65000 && got[1].blows.empty());
    for (size_t n = 0; n < b.size(); ++n) CHECK(!Decode(b.data(), n, &seed, &got));
    Bytes more = b;
    more.push_back(0);
    CHECK(!Decode(more.data(), more.size(), &seed, &got));
    es[0].blows[0].dealt.hp = NAN;
    const Bytes bad = Encode(99, es);
    CHECK(!Decode(bad.data(), bad.size(), &seed, &got));
    es[0].blows[0] = {kMostPart + 1, {0, 1}};
    const Bytes far_part = Encode(99, es);
    CHECK(!Decode(far_part.data(), far_part.size(), &seed, &got));
    Bytes huge = b;
    huge[9] = huge[10] = huge[11] = huge[12] = 0xFF;   // (how many blows)
    CHECK(!Decode(huge.data(), huge.size(), &seed, &got));
    Blows x;
    const uint8_t junk[] = {1, 8, 9, 0};
    CHECK(!x.Packet(5, junk, 4, 0) && !x.Packet(5, junk, 2, 0) && x.Stats().bad == 2);
  }
  {   // sums of three PCs, told once
    World w(3);
    w.Frame(20);
    const int idle = w.packets;
    w.Frame(100);
    CHECK(w.packets == idle);   // (nothing struck: nothing said)
    w[0].mine[3].hp = 1, w[1].mine[3].hp = 2, w[2].mine[19].hp = 5;
    w.Frame(10);
    CHECK(w[0].theirs[3] == 2 && w[0].theirs[19] == 5 && w[1].theirs[3] == 1 && w[2].theirs[3] == 3 && w[2].theirs[19] == 0);
    w[0].mine[3].hp = 4;
    w.Frame(10);
    CHECK(w[1].theirs[3] == 4 && w[2].theirs[3] == 6);
    const int told = w.packets;
    w.Frame(100);
    CHECK(w.packets == told);
    // one leaves: what it dealt stays
    w.away[w[2].addr] = true, w[0].blows.Forget(w[2].addr), w[1].blows.Forget(w[2].addr);
    w.Frame(20);
    CHECK(w[0].theirs[19] == 5 && w[1].theirs[19] == 5);
    // the next round of one part: here at once, there a moment later. Until then the old sum counts there
    w[0].mine[3] = {1, 0};
    w.Frame(10);
    CHECK(w[0].theirs[3] == 0 && w[1].theirs[3] == 4);
    w[0].mine[5].hp = 1;   // (a message goes: it doesn't take back part 3's)
    w.Frame(10);
    CHECK(w[1].theirs[3] == 4 && w[1].theirs[5] == 1);
    w[0].mine[3].hp = 7;   // struck in the new round, before the other PC is in it
    w.Frame(10);
    CHECK(w[1].theirs[3] == 0);
    w[1].mine[3] = {1, 0};
    w.Frame();
    CHECK(w[1].theirs[3] == 7);
    // the owner's word takes a PC back a round: what it told of the later one goes
    w[0].mine[3] = {0, 0};
    w.Frame(10);
    CHECK(w[1].theirs[3] == 0);
    w[0].mine[3] = {1, 0};
    w.Frame(10);
    CHECK(w[1].theirs[3] == 0);
  }
  {   // another life: nothing of before counts, in any order of the news
    World w(2);
    w.Frame(5);
    w[0].mine[0].hp = 3;
    w.Frame(10);
    CHECK(w[1].theirs[0] == 3);
    w[1].gen = 1, w[1].instance = 2;
    w.Frame(5);
    CHECK(w[1].theirs[0] == 0);
    w[0].gen = 1, w[0].instance = 2, w[0].mine[0].hp = 0, w[0].mine[1].hp = 2;
    w.Frame(10);
    CHECK(w[1].theirs[0] == 0 && w[1].theirs[1] == 2);
  }
  {   // a PC that comes into the stage later hears all of it; another stage's isn't taken
    World w(2);
    w[1].seed = 6;
    w.Frame(5);
    w[0].mine[2].hp = 3;
    w.Frame(30);
    CHECK(w[1].theirs[2] == 0);
    w[1].blows.StageEnter(), w[1].seed = 7;
    w.Frame(20);
    CHECK(w[1].theirs[2] == 3);
    w[1].seed = 0;   // (not known for a moment: nothing is forgotten)
    w.Frame(3);
    w[1].seed = 7;
    w.Frame(3);
    CHECK(w[1].theirs[2] == 3);
  }
  {   // what was on a broken link is told again
    World w(2);
    w.Frame(10);
    w.broken = true, w[0].mine[1].hp = 9;
    w.Frame(10);
    w.broken = false;
    CHECK(w[1].theirs[1] == 0);
    w.Frame(1200);
    CHECK(w[1].theirs[1] == 9 && w[0].blows.Stats().lost >= 1);
  }
  std::printf("test_enemyblows: %d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
