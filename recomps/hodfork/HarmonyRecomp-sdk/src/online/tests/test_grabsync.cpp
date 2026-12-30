// OpenHoD online: grabbed and thrown enemies (game/grabsync.h). Run by src/online/tests/run_tests.cmd.
// Several PCs in one process: each has its own rules, owner table (the real one), enemies and grab table; a wire between
// each two that keeps the order and has its own delay.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <deque>
#include <functional>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>

#include "../game/grabsync.h"
#include "../game/owners.h"
#include "../game/side.h"

using namespace online::game;
using namespace online::game::grabsync;
namespace gr = hod::grab;
using gr::End;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

constexpr uint32_t A = 0x0A000001, B = 0x0A000002, C = 0x0A000003;   // A is the host
constexpr uint32_t kSeed = 0x1234;
constexpr uint16_t kE = 7, kF = 8;

struct Enemy {
  uint8_t gen = 0;
  bool alive = true, can = true, active = true;
  float x = 100, y = 100;
};
struct Entry {
  uint16_t net_id = 0;
  uint32_t holder = 0;
  bool copy = false, waits = false, thrown = false, queued = false;
  gr::HoldArgs hold;
  gr::Flight flight;
  bool through = true;
};

struct World;
struct Pc : Game {
  Pc(World* w, uint32_t me) : w(w), me(me), sync(this) {}
  World* w;
  uint32_t me;
  Sync sync;
  owners::Owners own;
  std::map<uint16_t, Enemy> enemies{{kE, {}}, {kF, {}}};
  std::map<uint32_t, Entry> table;
  uint32_t next = 1;
  std::set<uint32_t> here{A, B, C};
  std::vector<std::string> said;       // what the scripts hear: "grabbed 7", "end 7 taken" ...
  std::map<std::string, int> hurts;    // the damage moments applied here ("grab", "throw", "land", "hit")
  std::vector<std::function<void()>> news;   // the grab table's news for Sync, told at the next frame

  // ---- Game
  uint32_t Self() override { return me; }
  bool Present(uint32_t m) override { return here.count(m) != 0; }
  bool Life(uint16_t id, uint8_t* gen, bool* alive) override {
    const auto it = enemies.find(id);
    if (it == enemies.end()) return false;
    *gen = it->second.gen, *alive = it->second.alive;
    return true;
  }
  bool Owner(uint16_t id, uint8_t gen, uint32_t* o, uint16_t* e) override { return own.Info(id, gen, o, e); }
  bool Give(uint16_t id, uint8_t gen, uint32_t member) override;
  bool CanGive(uint16_t id) override { return enemies[id].can && !Has(id); }
  void Send(uint32_t member, const std::vector<uint8_t>& wire) override;
  bool Holding(uint32_t s, gr::HoldArgs* a, float* left) override {
    const auto it = table.find(s);
    if (it == table.end() || it->second.thrown) return false;
    *a = it->second.hold, *left = it->second.hold.time;
    return true;
  }
  void Confirm(uint32_t s) override {
    Entry& e = table.at(s);
    CHECK(e.waits && !e.copy);
    e.waits = false;
    said.push_back("grabbed " + std::to_string(e.net_id)), hurts["grab"]++;
    if (e.queued) e.queued = false, Throw(s, e.flight);
  }
  void Cancel(uint32_t s, End why) override {
    if (table.count(s)) Over(s, why);
  }
  uint32_t HoldCopy(uint16_t id, uint32_t member, const gr::HoldArgs& a) override {
    if (!enemies[id].active || Has(id)) return 0;
    Entry e;
    e.net_id = id, e.holder = member, e.copy = true, e.hold = a;
    table[next] = e;
    said.push_back("grabbed " + std::to_string(id));
    return next++;
  }
  bool CopyThere(uint32_t s) override { return table.count(s) != 0; }
  void MoveCopy(uint32_t s, const gr::HoldArgs& a) override { table.at(s).hold = a; }
  void ThrowCopy(uint32_t s, const gr::Flight& f, bool through) override {
    Entry& e = table.at(s);
    if (!e.thrown) said.push_back("thrown " + std::to_string(e.net_id));
    e.thrown = true, e.flight = f, e.through = through;
  }
  void EndCopy(uint32_t s, End why, uint8_t surface, bool place, float x, float y) override {
    const Entry e = table.at(s);
    CHECK(e.copy);
    if (surface != kNoSurface) said.push_back("land " + std::to_string(e.net_id));
    if (place && why != End::kEnemyDied) enemies[e.net_id].x = x, enemies[e.net_id].y = y;
    table.erase(s);
    said.push_back("end " + std::to_string(e.net_id) + " " + gr::EndText(why));
  }
  void PlaceFree(uint16_t id, float x, float y) override { enemies[id].x = x, enemies[id].y = y; }

  // ---- this PC's grab table and player, as hod::grab does it
  bool Has(uint16_t id) const {
    return std::any_of(table.begin(), table.end(), [&](const auto& e) { return e.second.net_id == id; });
  }
  uint32_t Grab(uint16_t id, uint32_t now) {
    if (!sync.MayGrab(id) || Has(id) || !enemies[id].can || !enemies[id].alive) return 0;
    Entry e;
    e.net_id = id, e.holder = me, e.waits = true, e.hold.y = -64;
    const uint32_t s = next++;
    table[s] = e;
    sync.Grabbed(s, id, enemies[id].gen, now);
    return s;
  }
  void Throw(uint32_t s, gr::Flight f) {
    Entry& e = table.at(s);
    e.flight = f;
    if (e.waits) {
      e.queued = true;
      return;
    }
    e.thrown = true;
    said.push_back("thrown " + std::to_string(e.net_id)), hurts["throw"]++;
    news.push_back([=, this] { sync.Thrown(s, f, true); });
  }
  void Land(uint32_t s, gr::Surface at) {
    hurts["land"]++;
    said.push_back("land " + std::to_string(table.at(s).net_id));
    news.push_back([=, this] { sync.Landed(s, at); });
  }
  void Over(uint32_t s, End why) {
    const Entry e = table.at(s);
    table.erase(s);
    said.push_back("end " + std::to_string(e.net_id) + " " + gr::EndText(why));
    if (e.copy) return;
    const Enemy& en = enemies[e.net_id];
    news.push_back([=, this] { sync.Ended(s, why, en.x, en.y); });
  }
  void Frame(uint32_t now) {
    std::vector<std::function<void()>> n;
    n.swap(news);
    for (auto& f : n) f();
    sync.Tick(now);
  }
  bool Said(const std::string& what) const { return std::count(said.begin(), said.end(), what) == 1; }
  int Hurts() const {
    int n = 0;
    for (const auto& [k, v] : hurts) n += v;
    return n;
  }
  const Entry* Of(uint16_t id) const {
    for (const auto& [s, e] : table)
      if (e.net_id == id) return &e;
    return nullptr;
  }
};

struct World {
  struct Packet {
    uint32_t at = 0;
    bool is_own = false;
    owners::Own own;
    std::vector<uint8_t> wire;
  };
  std::map<uint32_t, std::unique_ptr<Pc>> pcs;
  std::map<std::pair<uint32_t, uint32_t>, std::deque<Packet>> wires;
  std::map<std::pair<uint32_t, uint32_t>, uint32_t> delay;   // frames (default 4)
  std::map<What, int> sent;
  uint32_t now = 1000;
  bool owner_moves = false;   // the owner table may name another one than the holder
  bool two = false;           // ... who may grab it too before the HOLD reaches it

  World() {
    for (uint32_t v : {A, B, C}) {
      pcs[v] = std::make_unique<Pc>(this, v);
      pcs[v]->own.Reset(A);
      pcs[v]->sync.Reset(kSeed);
    }
  }
  Pc& operator[](uint32_t v) { return *pcs.at(v); }
  void Put(uint32_t from, uint32_t to, Packet p) {
    const auto d = delay.find({from, to});
    auto& q = wires[{from, to}];
    p.at = now + (d == delay.end() ? 4 : d->second);
    if (!q.empty()) p.at = std::max(p.at, q.back().at);   // (the lane keeps the order)
    q.push_back(std::move(p));
  }
  void Run(int frames) {
    while (frames-- > 0) {
      now++;
      for (auto& [ends, q] : wires)
        while (!q.empty() && q.front().at <= now) {
          const Packet p = q.front();
          q.pop_front();
          const auto to = pcs.find(ends.second);
          if (to == pcs.end()) continue;
          if (p.is_own) {
            to->second->own.Apply(p.own);
            continue;
          }
          Msg m;
          CHECK(Decode(p.wire.data(), p.wire.size(), &m));
          to->second->sync.Take(ends.first, m);
        }
      for (auto& [v, pc] : pcs) pc->Frame(now);
      Invariants();
    }
  }
  // An enemy's damage moments have one PC: never two that hold it for real
  void Invariants() {
    for (uint16_t id : {kE, kF}) {
      int real = 0;
      for (auto& [v, pc] : pcs)
        if (const Entry* e = pc->Of(id); e && !e->copy && !e->waits) {
          real++;
          uint32_t owner = 0;
          uint16_t epoch = 0;
          CHECK(owner_moves || (pc->own.Info(id, pc->enemies[id].gen, &owner, &epoch) && owner == v));
        }
      CHECK(real <= (two ? 2 : 1));
    }
  }
  void Gone(uint32_t v) {   // everybody sees v leave; its packets still on the way arrive first
    pcs.erase(v);
    for (auto& [o, pc] : pcs) pc->here.erase(v), pc->own.MemberLeft(v);
  }
  bool Agree(uint16_t id, float x, float y) {
    for (auto& [v, pc] : pcs)
      if (pc->Of(id) || pc->sync.Known(id) || pc->enemies[id].x != x || pc->enemies[id].y != y) return false;
    return true;
  }
};

bool Pc::Give(uint16_t id, uint8_t gen, uint32_t member) {
  owners::Own o;
  if (!own.Give(me, id, gen, member, &o)) return false;
  for (auto& [v, pc] : w->pcs)
    if (v != me) w->Put(me, v, {0, true, o, {}});
  return true;
}
void Pc::Send(uint32_t member, const std::vector<uint8_t>& wire) {
  Msg m;
  CHECK(Decode(wire.data(), wire.size(), &m));
  w->sent[m.what]++;
  for (auto& [v, pc] : w->pcs)
    if (v != me && (member == online::side::kAll || member == v)) w->Put(me, v, {0, false, {}, wire});
}

static gr::Flight Fl(float x, float vx) {
  gr::Flight f;
  f.x = x, f.y = 50, f.vx = vx, f.vy = -120, f.time_left = 2;
  return f;
}

// ---- the game's breakable things (ThingOwners): the same rules, but the host owns each until it gives it away, and a grab
// that counted breaks the thing on every PC, each its own copy, once
constexpr uint16_t kUrn = 41;
struct ThingWorld;
struct ThingPc : Game {
  ThingPc(ThingWorld* w, uint32_t me) : w(w), me(me), sync(this) {}
  ThingWorld* w;
  uint32_t me;
  Sync sync;
  ThingOwners own;
  bool whole = true, ready = true;   // the thing here; ready: this PC's stage plays
  int broke = 0, back = 0;           // how often it broke here; went back to where it stood
  float x = 0;                       // where it broke
  std::map<uint32_t, Entry> table;
  uint32_t next = 1;
  std::vector<std::function<void()>> news;

  uint32_t Self() override { return me; }
  bool Present(uint32_t m) override;
  bool Life(uint16_t, uint8_t* gen, bool* alive) override { return *gen = 0, *alive = true, whole && ready; }
  bool Owner(uint16_t id, uint8_t, uint32_t* o, uint16_t* e) override;
  bool Give(uint16_t id, uint8_t, uint32_t member) override {
    Msg m;
    m.what = What::kGive, m.seed = kSeed, m.net_id = id, m.grab = member, m.epoch = own.Give(id, member);
    Send(online::side::kAll, Encode(m, kKindThing));
    return true;
  }
  bool CanGive(uint16_t) override { return whole && ready && table.empty(); }
  void Send(uint32_t member, const std::vector<uint8_t>& wire) override;
  bool Holding(uint32_t s, gr::HoldArgs* a, float* left) override {
    const auto it = table.find(s);
    if (it == table.end() || it->second.thrown) return false;
    return *a = it->second.hold, *left = 5, true;
  }
  void Confirm(uint32_t s) override { table.at(s).waits = false; }
  void Cancel(uint32_t s, End why) override {
    if (table.count(s)) Over(s, why);
  }
  uint32_t HoldCopy(uint16_t id, uint32_t member, const gr::HoldArgs& a) override {
    if (!whole || !ready || !table.empty()) return 0;
    Entry e;
    e.net_id = id, e.holder = member, e.copy = true, e.hold = a;
    return table[next] = e, next++;
  }
  bool CopyThere(uint32_t s) override { return table.count(s) != 0; }
  void MoveCopy(uint32_t s, const gr::HoldArgs& a) override { table.at(s).hold = a; }
  void ThrowCopy(uint32_t s, const gr::Flight& f, bool) override { table.at(s).thrown = true, table.at(s).flight = f; }
  void EndCopy(uint32_t s, End why, uint8_t, bool place, float px, float) override {
    table.erase(s);
    if (why == End::kTaken) return void(back++);
    Break(place ? px : 0);
  }
  void PlaceFree(uint16_t, float px, float) override { Break(px); }
  void NeverMade(uint16_t) override { Break(0); }
  void EndMissed(uint16_t, float px, float) override {
    if (table.empty()) Break(px);   // (one in a hand here goes on: hod::grab::BreakThing)
  }
  void GiveAgain(uint16_t id, uint32_t member) override {
    Msg m;
    uint32_t owner = 0;
    Owner(id, 0, &owner, &m.epoch);
    m.what = What::kGive, m.seed = kSeed, m.net_id = id, m.grab = member;
    if (owner == member) Send(member, Encode(m, kKindThing));
  }
  int lose = 0;   // so many of the next messages to this PC are lost
  void Break(float at) {
    if (whole) whole = false, broke++, x = at;
  }
  uint32_t Grab() {
    if (!whole || !ready || !table.empty() || !sync.MayGrab(kUrn)) return 0;
    Entry e;
    e.net_id = kUrn, e.holder = me, e.waits = true;
    const uint32_t s = next++;
    table[s] = e, sync.Grabbed(s, kUrn, 0, Now());
    return s;
  }
  uint32_t Now() const;
  void Over(uint32_t s, End why, float at = 500) {
    const bool counted = !table.at(s).waits;
    table.erase(s);
    if (counted && why != End::kTaken) Break(at);
    else back++;
    news.push_back([=, this] { sync.Ended(s, why, at, 0); });
  }
};
struct ThingWorld {
  std::map<uint32_t, std::unique_ptr<ThingPc>> pcs;
  std::map<std::pair<uint32_t, uint32_t>, std::deque<std::pair<uint32_t, std::vector<uint8_t>>>> wires;
  std::map<std::pair<uint32_t, uint32_t>, uint32_t> delay;
  uint32_t now = 1000, host = A;
  ThingWorld() {
    for (uint32_t v : {A, B, C}) pcs[v] = std::make_unique<ThingPc>(this, v), pcs[v]->sync.Reset(kSeed);
  }
  ThingPc& operator[](uint32_t v) { return *pcs.at(v); }
  void Run(int frames) {
    while (frames-- > 0) {
      now++;
      for (auto& [ends, q] : wires)
        while (!q.empty() && q.front().first <= now) {
          const auto wire = q.front().second;
          q.pop_front();
          Msg m;
          CHECK(Decode(wire.data(), wire.size(), &m, kKindThing) && !Decode(wire.data(), wire.size(), &m, kKindGrab));
          Decode(wire.data(), wire.size(), &m, kKindThing);
          if (!pcs.count(ends.second)) continue;
          ThingPc& to = *pcs.at(ends.second);
          if (to.lose > 0) {
            to.lose--;
            continue;
          }
          if (m.what == What::kGive) to.own.Apply(m.net_id, m.grab, m.epoch);
          else to.sync.Take(ends.first, m);
        }
      int real = 0;
      for (auto& [v, pc] : pcs) {
        std::vector<std::function<void()>> n;
        n.swap(pc->news);
        for (auto& f : n) f();
        pc->sync.Tick(now);
        for (const auto& [s, e] : pc->table) real += !e.copy && !e.waits;
      }
      CHECK(real <= 1);   // (one hand)
    }
  }
  bool Broke(int times, float at) {
    for (auto& [v, pc] : pcs)
      if (pc->broke != times || (times && pc->x != at) || !pc->table.empty() || pc->sync.Known(kUrn)) return false;
    return true;
  }
};
static ThingWorld* g_things = nullptr;
uint32_t ThingPc::Now() const { return w->now; }
bool ThingPc::Present(uint32_t m) { return w->pcs.count(m) != 0; }
bool ThingPc::Owner(uint16_t id, uint8_t, uint32_t* o, uint16_t* e) {
  own.Info(id, w->host, [](uint32_t m) { return g_things->pcs.count(m) != 0; }, o, e);
  return true;
}
void ThingPc::Send(uint32_t member, const std::vector<uint8_t>& wire) {
  std::vector<uint8_t> out = wire;
  out[1] = kKindThing;
  for (auto& [v, pc] : w->pcs) {
    if (v == me || (member != online::side::kAll && member != v)) continue;
    const auto d = w->delay.find({me, v});
    auto& q = w->wires[{me, v}];
    uint32_t at = w->now + (d == w->delay.end() ? 4 : d->second);
    if (!q.empty()) at = std::max(at, q.back().first);
    q.push_back({at, out});
  }
}
static void TestThings() {
  const auto world = [] { return std::make_unique<ThingWorld>(); };
  // each PC's player in turn: in every hand the same, thrown, broken once everywhere at the same place
  for (uint32_t v : {A, B, C}) {
    auto w = world();
    g_things = w.get();
    const uint32_t s = (*w)[v].Grab();
    w->Run(20);
    CHECK(s && !(*w)[v].table.at(s).waits);
    for (uint32_t o : {A, B, C})
      CHECK((*w)[o].table.size() == 1 && (*w)[o].table.begin()->second.holder == v && (*w)[o].Grab() == 0);
    (*w)[v].table.at(s).thrown = true, (*w)[v].sync.Thrown(s, Fl(10, 300), false);
    w->Run(10);
    for (uint32_t o : {A, B, C}) CHECK((*w)[o].table.begin()->second.thrown);
    (*w)[v].Over(s, End::kLanded, 640), w->Run(30);
    CHECK(w->Broke(1, 640));
    CHECK((*w)[A].Grab() == 0);
  }
  // two want it at once, in every order of the wires: one hand, the other's copy of it goes back, and is made again
  for (uint32_t ab : {1u, 9u, 30u})
    for (uint32_t bc : {1u, 9u, 30u}) {
      auto w = world();
      g_things = w.get();
      w->delay = {{{A, B}, ab}, {{B, A}, bc}, {{C, A}, 5}, {{A, C}, ab}, {{B, C}, bc}, {{C, B}, 3}};
      const uint32_t b = (*w)[B].Grab(), c = (*w)[C].Grab();
      w->Run(150);
      const bool b_has = (*w)[B].table.count(b) != 0, c_has = (*w)[C].table.count(c) != 0;
      CHECK(b_has != c_has);
      for (uint32_t o : {A, B, C}) CHECK((*w)[o].table.size() == 1 && (*w)[o].table.begin()->second.holder == (b_has ? B : C));
      ThingPc& h = (*w)[b_has ? B : C];
      h.Over(b_has ? b : c, End::kReleased, 77), w->Run(100);
      CHECK(w->Broke(1, 77));
    }
  // the holder leaves with it: it breaks on every PC that stays, once
  for (uint32_t v : {B, C}) {
    auto w = world();
    g_things = w.get();
    (*w)[v].Grab(), w->Run(20);
    w->pcs.erase(v), w->Run(5);
    for (auto& [o, pc] : w->pcs) CHECK(pc->broke == 1 && pc->table.empty() && !pc->sync.Known(kUrn));
  }
  {   // ... also on one that had no copy in the hand
    auto w = world();
    g_things = w.get();
    (*w)[C].table[99].copy = true;   // (its place is taken: no copy can be made)
    (*w)[B].Grab(), w->Run(20), (*w)[C].table.erase(99);
    w->pcs.erase(B), w->Run(5);
    CHECK((*w)[C].broke == 1 && (*w)[A].broke == 1);
  }
  // the host leaves: held by another it goes on; a grab that waited for him asks the new one
  {
    auto w = world();
    g_things = w.get();
    const uint32_t s = (*w)[B].Grab();
    w->Run(20);
    w->pcs.erase(A), w->host = B, w->Run(10);
    CHECK((*w)[B].table.count(s) && (*w)[C].table.size() == 1);
    (*w)[B].Over(s, End::kLanded, 9), w->Run(20);
    CHECK(w->Broke(1, 9));
    auto x = world();
    g_things = x.get();
    const uint32_t c = (*x)[C].Grab();
    x->Run(1), x->pcs.erase(A), x->host = B, x->Run(40);
    CHECK((*x)[C].table.count(c) && !(*x)[C].table.at(c).waits && (*x)[B].table.size() == 1);
  }
  // nobody answers: back where it stood, whole, for the next grab
  {
    auto w = world();
    g_things = w.get();
    w->delay[{A, B}] = 500;
    CHECK((*w)[B].Grab() != 0);
    w->Run(100);
    CHECK((*w)[B].back == 1 && (*w)[B].whole && (*w)[B].table.empty());
  }
  // broken at the host already: denied, and it breaks nowhere else
  {
    auto w = world();
    g_things = w.get();
    (*w)[A].whole = false;
    (*w)[B].Grab(), w->Run(30);
    CHECK((*w)[B].back == 1 && (*w)[B].whole && (*w)[C].whole && (*w)[C].table.empty());
  }
  // a PC whose stage starts later: it comes into the hand there; one that misses the whole grab breaks its own at the end
  {
    auto w = world();
    g_things = w.get();
    (*w)[C].ready = false;
    const uint32_t s = (*w)[B].Grab();
    w->Run(30), (*w)[C].ready = true, w->Run(5);
    CHECK((*w)[C].table.size() == 1);
    (*w)[B].Over(s, End::kLanded, 5), w->Run(20);
    CHECK(w->Broke(1, 5));
  }
  // the word that the asker has it is lost: he hears it at his next asking; a lost HOLD: the end breaks it all the same
  {
    auto w = world();
    g_things = w.get();
    (*w)[B].lose = 1;
    const uint32_t s = (*w)[B].Grab();
    w->Run(40);
    CHECK((*w)[B].table.count(s) && !(*w)[B].table.at(s).waits && (*w)[C].table.size() == 1);
    auto x = world();
    g_things = x.get();
    const uint32_t t = (*x)[A].Grab();
    (*x)[C].lose = 1, x->Run(20);
    CHECK((*x)[C].table.empty());
    (*x)[A].Over(t, End::kLanded, 8), x->Run(20);
    CHECK(x->Broke(1, 8));
  }
  // a member joins that can't: every grab ends, broken everywhere once
  {
    auto w = world();
    g_things = w.get();
    (*w)[B].Grab(), w->Run(20), (*w)[B].sync.StopAll(), w->Run(20);
    CHECK((*w)[A].broke == 1 && (*w)[B].broke == 1 && (*w)[C].broke == 1);
  }
  // an older GIVE behind a newer one changes nothing
  ThingOwners o;
  uint32_t owner = 0;
  uint16_t epoch = 9;
  const auto all = [](uint32_t) { return true; };
  const auto none = [](uint32_t) { return false; };
  o.Info(kUrn, A, all, &owner, &epoch);
  CHECK(owner == A && epoch == 0);
  o.Apply(kUrn, C, 2), o.Apply(kUrn, B, 1), o.Info(kUrn, A, all, &owner, &epoch);
  CHECK(owner == C && epoch == 2);
  o.Apply(kUrn, B, 2), o.Info(kUrn, A, all, &owner, &epoch);
  CHECK(owner == B && epoch == 2);   // (a new host's)
  o.Info(kUrn, A, none, &owner, &epoch);
  CHECK(owner == A && epoch == 2 && o.Give(kUrn, B) == 3);
  o.Reset(), o.Info(kUrn, A, all, &owner, &epoch);
  CHECK(owner == A && epoch == 0);
}

static void TestWire() {
  Msg h;
  h.what = What::kHold, h.seed = 0xDEADBEEF, h.net_id = 513, h.gen = 200, h.grab = 70000, h.epoch = 65535;
  h.hold.mode = gr::Mode::kRide, h.hold.x = -3.5f, h.hold.y = -64, h.hold.time = 4, h.hold.freeze = false;
  h.hold.keep_on_hurt = true, h.hold.grab_damage = 9;
  Msg o;
  auto w = Encode(h);
  CHECK(owners::KindOf(w.data(), w.size()) == kKindGrab);
  CHECK(Decode(w.data(), w.size(), &o) && o.what == What::kHold && o.seed == h.seed && o.net_id == 513 && o.gen == 200 &&
        o.grab == 70000 && o.epoch == 65535 && o.hold.mode == gr::Mode::kRide && o.hold.x == -3.5f && o.hold.y == -64 &&
        o.hold.time == 4 && !o.hold.freeze && o.hold.keep_on_hurt);
  CHECK(o.hold.grab_damage == 0);   // (the others never know an amount)
  for (size_t n = 0; n < w.size(); n++) CHECK(!Decode(w.data(), n, &o));
  w.push_back(0);
  CHECK(!Decode(w.data(), w.size(), &o));

  Msg t;
  t.what = What::kThrow, t.grab = 1, t.flight = Fl(70000.25f, -1200), t.flight.gravity = 0.5f, t.flight.bounce = 0.25f;
  t.flight.bounced = true, t.through = false;   // (a wide map: past 6553 px)
  w = Encode(t);
  CHECK(Decode(w.data(), w.size(), &o) && o.flight.x == 70000.25f && o.flight.y == 50 && o.flight.vx == -1200 &&
        o.flight.vy == -120 && o.flight.gravity == 0.5f && o.flight.time_left == 2 && o.flight.bounce == 0.25f &&
        o.flight.bounced && !o.through);
  const float nan = std::numeric_limits<float>::quiet_NaN();
  t.flight.vx = 1201, w = Encode(t);
  CHECK(!Decode(w.data(), w.size(), &o));
  t.flight.vx = 0, t.flight.x = nan, w = Encode(t);
  CHECK(!Decode(w.data(), w.size(), &o));

  Msg e;
  e.what = What::kEnd, e.grab = 1, e.why = End::kLeft, e.surface = 2, e.x = 1, e.y = 2;
  w = Encode(e);
  CHECK(Decode(w.data(), w.size(), &o) && o.why == End::kLeft && o.surface == 2 && o.x == 1 && o.y == 2);
  e.surface = 3, w = Encode(e);
  CHECK(!Decode(w.data(), w.size(), &o));
  e.surface = kNoSurface, e.why = static_cast<End>(12), w = Encode(e);
  CHECK(!Decode(w.data(), w.size(), &o));
  e.why = End::kTime, e.grab = 0, w = Encode(e);
  CHECK(!Decode(w.data(), w.size(), &o));
  Msg r;
  r.grab = 5, w = Encode(r);
  CHECK(Decode(w.data(), w.size(), &o) && o.what == What::kReq);
  w[6] = 9;   // (a kind of a later version)
  CHECK(!Decode(w.data(), w.size(), &o));
  CHECK(!Decode(nullptr, 0, &o));
}

// The owner grabs: at once, nobody is asked; hold, offset, throw, landing, end on every PC; each moment once
static void TestOwnerGrabs() {
  World w;
  const uint32_t s = w[A].Grab(kE, w.now);
  CHECK(s && w[A].Said("grabbed 7") && w[A].hurts["grab"] == 1);
  w.Run(10);
  CHECK(w.sent[What::kReq] == 0 && w.sent[What::kHold] == 1);
  for (uint32_t v : {B, C}) {
    CHECK(w[v].Said("grabbed 7") && w[v].Of(kE) && w[v].Of(kE)->copy && w[v].Of(kE)->holder == A);
    CHECK(w[v].Of(kE)->hold.y == -64 && !w[v].sync.MayGrab(kE) && !w[v].Grab(kE, w.now));
  }
  for (int i = 0; i < 30; i++) w[A].table[s].hold.x = static_cast<float>(i), w.Run(1);
  w.Run(10);
  CHECK(w.sent[What::kHold] <= 1 + 30 / 6 + 2);   // (at most 10 a second)
  CHECK(w[B].Of(kE)->hold.x == 29 && w[C].Of(kE)->hold.x == 29);
  w[A].Throw(s, Fl(300, 600));
  w.Run(10);
  for (uint32_t v : {B, C}) CHECK(w[v].Said("thrown 7") && w[v].Of(kE)->flight.vx == 600 && w[v].Of(kE)->flight.x == 300);
  w[A].Land(s, gr::Surface::kFloor);
  w[A].enemies[kE].x = 420, w[A].enemies[kE].y = 90;
  w[A].Over(s, End::kLanded);
  w.Run(10);
  CHECK(w.Agree(kE, 420, 90));
  for (uint32_t v : {A, B, C}) CHECK(w[v].Said("land 7") && w[v].Said("end 7 landed") && w[v].said.size() == 4);
  CHECK(w[A].hurts["grab"] == 1 && w[A].hurts["throw"] == 1 && w[A].hurts["land"] == 1);
  CHECK(w[B].Hurts() == 0 && w[C].Hurts() == 0);
}

// The grabber does not own it: it holds at once, its moments wait for the owner, the owner changes
static void TestAskFirst() {
  World w;
  const uint32_t s = w[B].Grab(kE, w.now);
  CHECK(s && w[B].Of(kE) && w[B].said.empty() && w[B].Hurts() == 0);
  w[B].Throw(s, Fl(200, -300));   // (thrown before the answer: it waits)
  w.Run(6);
  CHECK(w[B].Hurts() == 0 && w[B].said.empty());
  w.Run(20);
  CHECK(w[B].Said("grabbed 7") && w[B].Said("thrown 7") && w[B].hurts["grab"] == 1 && w[B].hurts["throw"] == 1);
  CHECK(w.sent[What::kReq] == 1 && w[A].sync.Stats().given == 1);
  for (uint32_t v : {A, B, C}) CHECK(w[v].own.OwnerOf(kE) == B);
  for (uint32_t v : {A, C}) CHECK(w[v].said == (std::vector<std::string>{"grabbed 7", "thrown 7"}) && w[v].Hurts() == 0);
  w[B].Over(s, End::kTime);
  w.Run(10);
  CHECK(w.Agree(kE, 100, 100));
  // (B owns it still: its next grab needs nobody)
  CHECK(w[B].Grab(kE, w.now) && w[B].hurts["grab"] == 2);
}

// Two at once, in every order of the delays: one gets it, the other ends as "taken", unhurt
static void TestTwoAtOnce() {
  for (uint32_t d1 : {1u, 4u, 9u, 20u})
    for (uint32_t d2 : {1u, 4u, 9u, 20u})
      for (uint32_t d3 : {1u, 25u}) {
        World w;
        w.delay = {{{B, A}, d1}, {{C, A}, d2}, {{A, B}, d2}, {{A, C}, d1}, {{B, C}, d3}, {{C, B}, d3}};
        CHECK(w[B].Grab(kE, w.now) && w[C].Grab(kE, w.now));
        w.Run(120);
        const bool b = w[B].Of(kE) && !w[B].Of(kE)->copy;
        Pc &won = b ? w[B] : w[C], &lost = b ? w[C] : w[B];
        CHECK(won.Of(kE) && !won.Of(kE)->copy && !won.Of(kE)->waits && won.hurts["grab"] == 1);
        CHECK(lost.Said("end 7 taken") && lost.Hurts() == 0);
        CHECK(lost.Of(kE) && lost.Of(kE)->copy && lost.Of(kE)->holder == won.me);
        CHECK(w[A].Of(kE) && w[A].Of(kE)->holder == won.me && w[A].Hurts() == 0);
      }
  // The owner itself and another
  World w;
  CHECK(w[A].Grab(kE, w.now) && w[B].Grab(kE, w.now));
  w.Run(40);
  CHECK(w[A].hurts["grab"] == 1 && w[B].Said("end 7 taken") && w[B].Hurts() == 0 && w[B].Of(kE)->holder == A);
  // Two different enemies do not meet
  World v;
  CHECK(v[B].Grab(kE, v.now) && v[C].Grab(kF, v.now));
  v.Run(40);
  CHECK(v[B].hurts["grab"] == 1 && v[C].hurts["grab"] == 1 && v[A].Of(kE)->holder == B && v[A].Of(kF)->holder == C);
}

static void TestNoAnswer() {
  World w;   // an owner that can't give it
  w[A].enemies[kE].can = false;
  CHECK(w[B].Grab(kE, w.now));
  w.Run(20);
  CHECK(w[B].Said("end 7 taken") && w[B].Hurts() == 0 && w.sent[What::kDeny] == 1 && !w[A].Of(kE) && !w[C].Of(kE));
  World s;   // an owner that says nothing
  s.delay[{B, A}] = 10000;
  CHECK(s[B].Grab(kE, s.now));
  s.Run(59);
  CHECK(s[B].Of(kE));
  s.Run(5);
  CHECK(!s[B].Of(kE) && s[B].Said("end 7 taken") && s[B].Hurts() == 0);
  World o;   // the owner changed while the question was on its way: the new one is asked
  CHECK(o[B].Grab(kE, o.now));
  CHECK(o[A].Give(kE, 0, C));
  o.Run(50);
  CHECK(o[B].hurts["grab"] == 1 && o[C].sync.Stats().given == 1 && o[A].Of(kE)->holder == B && o[C].Of(kE)->holder == B);
  World r;   // let go before the answer: nobody hears of it, the answer does no harm
  const uint32_t e = r[B].Grab(kE, r.now);
  r.Run(2);
  r[B].Over(e, End::kReleased);
  r.Run(40);
  CHECK(r[B].Hurts() == 0 && r.sent[What::kHold] == 0 && r.sent[What::kEnd] == 0 && r[A].said.empty());
  CHECK(r[B].own.OwnerOf(kE) == B && r[B].Grab(kE, r.now) && r[B].hurts["grab"] == 1);
}

static void TestHolderLeaves() {
  for (const bool thrown : {false, true}) {
    World w;
    const uint32_t s = w[B].Grab(kE, w.now);
    w.Run(20);
    if (thrown) w[B].Throw(s, Fl(200, 500));
    w.Run(20);
    CHECK(w[A].Of(kE) && w[A].Of(kE)->thrown == thrown);
    w.Gone(B);
    w.Run(1);
    for (uint32_t v : {A, C}) CHECK(!w[v].Of(kE) && !w[v].sync.Known(kE) && w[v].Said("end 7 left") && w[v].Hurts() == 0);
    CHECK(w[A].own.OwnerOf(kE) == A && w[C].own.OwnerOf(kE) == A);
    // (the host owns it at the leaver's epoch; another can grab it at once)
    CHECK(w[C].Grab(kE, w.now));
    w.Run(20);
    CHECK(w[C].hurts["grab"] == 1 && w[A].Of(kE) && w[A].Of(kE)->holder == C);
  }
  World w;   // it leaves right after its question: given to nobody that is there, the host has it back
  CHECK(w[B].Grab(kE, w.now));
  w.Run(3);
  w.Gone(B);
  w.Run(30);
  CHECK(w[A].own.OwnerOf(kE) == A && !w[A].Of(kE) && w[A].Grab(kE, w.now));
  w.Run(10);
  CHECK(w[C].Of(kE) && w[C].Of(kE)->holder == A);
  World o;   // the owner leaves while it is asked: the host answers for it
  CHECK(o[A].Give(kE, 0, C));
  o.Run(10);
  o.delay[{B, C}] = 1000;
  CHECK(o[B].Grab(kE, o.now));
  o.Run(5);
  o.Gone(C);
  o.Run(20);
  CHECK(o[B].hurts["grab"] == 1 && o[A].Of(kE)->holder == B);
}

static void TestEnemyDies() {
  World w;   // on the holder's PC first
  const uint32_t s = w[B].Grab(kE, w.now);
  w.Run(20);
  w[B].enemies[kE].alive = false, w[B].Over(s, End::kEnemyDied);
  w.Run(10);
  for (uint32_t v : {A, B, C}) CHECK(!w[v].Of(kE) && !w[v].sync.Known(kE) && w[v].Said("end 7 enemy_died"));
  CHECK(w[A].enemies[kE].x == 100);   // (a death moves nothing)

  World o;   // on another PC first: its copy ends there by itself and is not made again
  const uint32_t t = o[B].Grab(kE, o.now);
  o.Run(20);
  const uint32_t copy = o[A].table.begin()->first;
  o[A].enemies[kE].alive = false, o[A].Over(copy, End::kEnemyDied);
  o.Run(10);
  CHECK(!o[A].Of(kE) && o[A].Said("grabbed 7") && o[B].Of(kE));
  o[B].enemies[kE].alive = false, o[B].Over(t, End::kEnemyDied);
  o.Run(10);
  CHECK(o[A].Said("end 7 enemy_died") && !o[A].sync.Known(kE));
  // ... its next life is free, and a message about the old one changes nothing
  for (uint32_t v : {A, B, C}) o[v].enemies[kE] = {}, o[v].enemies[kE].gen = 1;
  Msg m;
  m.what = What::kHold, m.seed = kSeed, m.net_id = kE, m.gen = 0, m.grab = 99, m.epoch = 1;
  o[A].sync.Take(B, m);
  CHECK(!o[A].Of(kE) && !o[A].sync.Known(kE));
  CHECK(o[C].Grab(kE, o.now));
  o.Run(20);
  CHECK(o[C].hurts["grab"] == 1 && o[A].Of(kE) && o[A].Of(kE)->holder == C);

  World d;   // dead at the owner while it is asked
  d[A].enemies[kE].alive = false;
  CHECK(d[B].Grab(kE, d.now));
  d.Run(20);
  CHECK(d[B].Said("end 7 taken") && d[B].Hurts() == 0);

  World r;   // the respawn is seen here before the old life's END: the copy goes, END touches nothing
  const uint32_t q = r[B].Grab(kE, r.now);
  r.Run(20);
  r[A].table.clear(), r[A].enemies[kE].gen = 1, r[A].enemies[kE].x = 5;
  r.Run(1);
  CHECK(!r[A].sync.Known(kE));
  r[B].Over(q, End::kReleased);
  r.Run(10);
  CHECK(r[A].enemies[kE].x == 5);
}

// The copy can't be made here yet (not active, its life not seen yet), or never: END still puts the enemy down
static void TestNoCopyYet() {
  World w;
  w[C].enemies[kE].active = false;
  const uint32_t s = w[A].Grab(kE, w.now);
  w.Run(20);
  CHECK(!w[C].Of(kE) && w[C].sync.Known(kE));
  w[C].enemies[kE].active = true;
  w.Run(1);
  CHECK(w[C].Of(kE) && w[C].Of(kE)->holder == A);
  w[A].Over(s, End::kReleased);
  w.Run(10);
  const uint32_t t = w[A].Grab(kF, w.now);
  w[C].enemies[kF].active = false;
  w[A].Throw(t, Fl(300, 600));
  w.Run(10);
  w[C].enemies[kF].active = true;   // (in mid-flight: it is put down at the end)
  w.Run(10);
  CHECK(!w[C].Of(kF));
  w[A].enemies[kF].x = 640, w[A].Over(t, End::kWall);
  w.Run(10);
  CHECK(w.Agree(kF, 640, 100));

  World l;   // the copy ended by itself here, the enemy alive (its fallback time): not made again, END still counts
  const uint32_t u = l[A].Grab(kE, l.now);
  l.Run(10);
  l[C].Over(l[C].table.begin()->first, End::kTime);
  l.Run(10);
  CHECK(!l[C].Of(kE) && l[C].sync.Known(kE));
  l[A].enemies[kE].x = 640, l[A].Over(u, End::kReleased);
  l.Run(10);
  CHECK(l.Agree(kE, 640, 100));

  World g;   // the holder saw the respawn first
  for (uint32_t v : {A, B}) g[v].enemies[kE].gen = 1;
  g[C].enemies[kE].alive = false;
  CHECK(g[A].Grab(kE, g.now));
  g.Run(10);
  CHECK(!g[C].Of(kE) && g[C].sync.Known(kE));
  g[C].enemies[kE].gen = 1, g[C].enemies[kE].alive = true;
  g.Run(1);
  CHECK(g[C].Of(kE));
}

// One holder's END is slower than the next one's HOLD
static void TestHoldersOvertake() {
  World w;
  const uint32_t s = w[A].Grab(kE, w.now);
  w.Run(10);
  w.delay[{A, C}] = 40;
  w[A].enemies[kE].x = 700, w[A].Over(s, End::kReleased);
  w.Run(6);
  CHECK(w[B].Grab(kE, w.now));
  w.Run(20);
  CHECK(w[C].Of(kE) && w[C].Of(kE)->holder == B && w[C].Said("end 7 taken"));
  w.Run(60);   // (A's END arrives: not this grab's)
  CHECK(w[C].Of(kE) && w[C].Of(kE)->holder == B && w[C].enemies[kE].x == 100);
  // An older epoch's HOLD never takes it from the newer holder
  Msg m;
  m.what = What::kHold, m.seed = kSeed, m.net_id = kE, m.grab = 50, m.epoch = 0;
  w[C].sync.Take(A, m);
  CHECK(w[C].Of(kE)->holder == B);
  w[B].sync.Take(A, m);
  CHECK(w[B].Of(kE) && !w[B].Of(kE)->copy);
}

// Every PC's table names another owner while B holds or throws it (the OWN arrives in any order with B's news)
static void Moved(World& w, uint32_t sender, uint32_t owner, uint16_t epoch) {
  const owners::Own o{kE, 0, epoch, owner, owners::kHandoff, 0, 0};
  w[sender].own.Apply(o);
  for (auto& [v, pc] : w.pcs)
    if (v != sender) w.Put(sender, v, {0, true, o, {}});
}

// Ownership changes mid-hold, mid-throw or after the landing: B decides until its end, each moment once, on B only
static void TestOwnerChanges() {
  for (const int when : {0, 1, 2, 3})
    for (uint32_t d1 : {1u, 4u, 20u})
      for (uint32_t d2 : {1u, 12u}) {
        World w;
        w.owner_moves = true;
        w.delay = {{{A, B}, d1}, {{A, C}, d2}, {{B, C}, d2}, {{B, A}, d1}};
        const uint32_t s = w[B].Grab(kE, w.now);
        w.Run(60);
        CHECK(w[B].hurts["grab"] == 1 && w[C].Of(kE) && w[A].Of(kE));
        const auto change = [&](int at) {
          if (at == when) Moved(w, A, C, 2);
          w.Run(at == when ? 30 : 5);
        };
        change(0);
        CHECK(w[B].Of(kE) && !w[B].Of(kE)->copy && (when != 0 || w[B].own.OwnerOf(kE) == C));
        CHECK(!w[C].sync.MayGrab(kE) && !w[C].Grab(kE, w.now));   // (the new owner knows whose hand it is in)
        Msg r;   // ... and gives it to nobody, whoever asks
        r.seed = kSeed, r.net_id = kE, r.grab = 900;
        const int denied = w.sent[What::kDeny];
        w[C].sync.Take(A, r);
        CHECK(w.sent[What::kDeny] == denied + (when == 0 ? 1 : 0) && w[A].own.OwnerOf(kE) != A);
        w[B].table[s].hold.x = 12;   // (a carry that moves is still told)
        w.Run(30);
        CHECK(w[A].Of(kE)->hold.x == 12 && w[C].Of(kE)->hold.x == 12);
        w[B].Throw(s, Fl(200, 500));
        change(1);
        w[B].Land(s, gr::Surface::kWall);
        change(2);
        w[B].enemies[kE].x = 640;
        w[B].Over(s, End::kWall);
        change(3);
        w.Run(60);
        CHECK(w.Agree(kE, 640, 100));
        for (uint32_t v : {A, B, C})
          CHECK(w[v].said == (std::vector<std::string>{"grabbed 7", "thrown 7", "land 7", "end 7 wall"}) &&
                w[v].own.OwnerOf(kE) == C);
        CHECK(w[B].hurts["grab"] == 1 && w[B].hurts["throw"] == 1 && w[B].hurts["land"] == 1);
        CHECK(w[A].Hurts() == 0 && w[C].Hurts() == 0);
        w.owner_moves = false;   // the next grab asks the new owner
        CHECK(w[B].Grab(kE, w.now));
        w.Run(80);
        CHECK(w[B].hurts["grab"] == 2 && w[C].sync.Stats().given == 1 && w[A].own.OwnerOf(kE) == B);
      }

  World p;   // while the grab still waits: it asks on, and counts once
  p.delay = {{{B, A}, 10}};
  CHECK(p[B].Grab(kE, p.now));
  p.Run(2);
  Moved(p, A, C, 1);
  p.Run(50);
  CHECK(p[B].hurts["grab"] == 1 && p[B].own.OwnerOf(kE) == B && p[A].Of(kE)->holder == B && p[C].Of(kE)->holder == B);
}

// The new owner grabs it before it has heard of B's grab: the newer epoch wins, B's grab ends as "taken" and no moment
// of it comes afterwards; nobody keeps a copy of it, however late B's messages are
static void TestOwnerTakes() {
  for (const bool thrown : {false, true})
    for (uint32_t late : {12u, 40u, 90u}) {
      World w;
      w.owner_moves = w.two = true;
      CHECK(w[A].Give(kE, 0, B));
      w.Run(10);
      w.delay = {{{B, C}, late}, {{B, A}, late}};
      const uint32_t s = w[B].Grab(kE, w.now);
      if (thrown) w[B].Throw(s, Fl(200, 500));
      Moved(w, A, C, 2);
      w.Run(6);
      CHECK(w[B].hurts["grab"] == 1 && !w[C].sync.Known(kE));
      const uint32_t t = w[C].Grab(kE, w.now);
      CHECK(t && w[C].hurts["grab"] == 1);
      w.Run(6);
      CHECK(w[B].Said("end 7 taken") && w[B].Of(kE) && w[B].Of(kE)->copy && w[B].Of(kE)->holder == C);
      w.two = false;
      w[C].Throw(t, Fl(300, 100));
      w.Run(3);
      w[C].enemies[kE].x = 480, w[C].Over(t, End::kTime);
      w[B].enemies[kE].x = 5;   // (where B had it: nobody's place)
      w.Run(200);
      CHECK(w.Agree(kE, 480, 100));
      CHECK(w[B].hurts["grab"] == 1 && w[B].hurts["throw"] == (thrown ? 1 : 0) && w[B].hurts["land"] == 0);
      CHECK(w[C].hurts["grab"] == 1 && w[C].hurts["throw"] == 1 && w[A].Hurts() == 0);
      for (uint32_t v : {A, B, C}) CHECK(w[v].sync.MayGrab(kE));
    }
}

// The next life is grabbed where its birth was seen first, while B still holds the old one
static void TestNextLife() {
  World w;
  const uint32_t s = w[B].Grab(kE, w.now);
  w.Run(20);
  w[A].table.clear(), w[A].enemies[kE].gen = 1;
  w.Run(1);
  w.two = true;
  const uint32_t t = w[A].Grab(kE, w.now);
  CHECK(t && w[A].hurts["grab"] == 1);
  w.Run(10);
  CHECK(w[B].Of(kE) && !w[B].Of(kE)->copy);   // (not "taken": its enemy dies there any moment)
  w[B].enemies[kE].alive = false, w[B].Over(s, End::kEnemyDied);
  w.Run(5);
  w.two = false;
  for (uint32_t v : {B, C}) w[v].table.clear(), w[v].enemies[kE] = {}, w[v].enemies[kE].gen = 1;
  w.Run(5);
  for (uint32_t v : {B, C}) CHECK(w[v].Of(kE) && w[v].Of(kE)->copy && w[v].Of(kE)->holder == A);
  w[A].enemies[kE].x = 222, w[A].Over(t, End::kReleased);
  w.Run(10);
  CHECK(w.Agree(kE, 222, 100) && w[B].hurts["grab"] == 1 && w[A].hurts["grab"] == 1);
}

// A restart: what is left of the old stage changes nothing in the new one
static void TestRestart() {
  World w;
  const uint32_t s = w[B].Grab(kE, w.now);
  w.Run(20);
  w[B].Throw(s, Fl(200, 500));
  w.Run(1);
  w[C].Grab(kF, w.now);
  w.Run(1);   // (THROW and REQ are on their way)
  for (uint32_t v : {A, B, C}) {
    Pc& p = w[v];
    p.table.clear(), p.news.clear(), p.said.clear(), p.hurts.clear();
    p.own.Reset(A), p.sync.Reset(kSeed + 1);
  }
  for (auto& [ends, q] : w.wires)   // (an old OWN has the old life and is owners.h's matter)
    std::erase_if(q, [](const World::Packet& p) { return p.is_own; });
  CHECK(w[A].Grab(kE, w.now));
  w.Run(40);
  CHECK(w[A].hurts["grab"] == 1 && w[B].Of(kE) && w[B].Of(kE)->holder == A && !w[B].Of(kE)->thrown);
  CHECK(w[A].own.OwnerOf(kF) == A && w[C].said == std::vector<std::string>{"grabbed 7"});
  CHECK(w[A].sync.Stats().dropped + w[C].sync.Stats().dropped >= 2);
  // An OWN of the old stage can't be told from a new one (owners.h: no stage in it). If one comes so late that the new
  // stage runs, two PCs may both think they own it: each grab still has each moment once, and one holder stays.
  for (uint32_t v : {A, B, C}) {
    Pc& p = w[v];
    p.table.clear(), p.news.clear(), p.said.clear(), p.hurts.clear();
    p.own.Reset(A), p.sync.Reset(kSeed + 2);
  }
  for (auto& [ends, q] : w.wires) q.clear();
  w.owner_moves = w.two = true;
  w[B].own.Apply(owners::Own{kE, 0, 1, B, owners::kHandoff, 0, 0});
  CHECK(w[A].Grab(kE, w.now) && w[B].Grab(kE, w.now));
  w.Run(40);
  w.two = false;
  CHECK(w[A].hurts["grab"] == 1 && w[A].Said("end 7 taken") && w[B].hurts["grab"] == 1);
  for (uint32_t v : {A, C}) CHECK(w[v].Of(kE) && w[v].Of(kE)->copy && w[v].Of(kE)->holder == B);
  // Between two stages nothing is taken and nothing can be grabbed
  w[C].sync.Reset(0);
  Msg m;
  m.what = What::kHold, m.seed = 0, m.net_id = kF, m.grab = 60;
  w[C].table.clear();
  w[C].sync.Take(A, m);
  CHECK(!w[C].Of(kF) && !w[C].sync.MayGrab(kF));
}

// A member without grabs comes: everything ends, the others hear it
static void TestStopAll() {
  World w;
  const uint32_t s = w[B].Grab(kE, w.now);
  w.Run(20);
  w[B].enemies[kE].x = 333;
  CHECK(w[C].Grab(kF, w.now));   // (waiting)
  w[B].sync.StopAll(), w[C].sync.StopAll();
  CHECK(!w[B].table.count(s) && !w[C].Of(kF) && !w[C].Of(kE) && w[C].Hurts() == 0);
  w.Run(20);
  CHECK(!w[A].Of(kE) && !w[A].sync.Known(kE) && w[A].enemies[kE].x == 333);
  w[B].sync.StopAll();   // (again: nothing)
  CHECK(w[B].said.size() == 2);
}

// A wrong or foreign message
static void TestForeign() {
  World w;
  CHECK(w[B].Grab(kE, w.now));
  w.Run(20);
  Msg e;
  e.what = What::kEnd, e.seed = kSeed, e.net_id = kE, e.grab = w[A].sync.Stats().copies, e.x = 1, e.y = 1;
  w[A].sync.Take(C, e);            // (not the holder)
  CHECK(w[A].Of(kE));
  e.grab = 77, w[A].sync.Take(B, e);   // (not this grab)
  CHECK(w[A].Of(kE));
  w[A].here.erase(C);
  Msg r;
  r.seed = kSeed, r.net_id = kF, r.grab = 1;
  w[A].sync.Take(C, r);            // (not in the session)
  CHECK(w[A].own.OwnerOf(kF) == A);
  Msg d;
  d.what = What::kDeny, d.seed = kSeed, d.net_id = kE, d.grab = 1;
  w[B].sync.Take(A, d);            // (it counts already)
  CHECK(w[B].Of(kE));
  // asking for what is held, by its holder's PC
  r.net_id = kE, r.grab = 3, w[B].sync.Take(C, r);
  CHECK(w[B].own.OwnerOf(kE) == B && w.sent[What::kDeny] == 1);
}

int main() {
  TestWire();
  TestThings();
  TestOwnerGrabs();
  TestAskFirst();
  TestTwoAtOnce();
  TestNoAnswer();
  TestHolderLeaves();
  TestEnemyDies();
  TestNoCopyYet();
  TestHoldersOvertake();
  TestOwnerChanges();
  TestOwnerTakes();
  TestNextLife();
  TestRestart();
  TestStopAll();
  TestForeign();
  if (g_failures) {
    std::printf("%d check(s) failed\n", g_failures);
    return 1;
  }
  std::printf("grabsync tests passed\n");
  return 0;
}
