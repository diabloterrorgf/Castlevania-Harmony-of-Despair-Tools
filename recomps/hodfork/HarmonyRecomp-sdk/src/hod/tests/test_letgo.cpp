// openhod: an enemy lets go another one (spawn/letgo.h): the core on up to four PCs with a network between them that delays and
// loses. The spawn itself is the test's: it makes what it is given and tells everybody, as spawn_game.cpp's SPN does.
#include <cstdio>
#include <deque>
#include <map>
#include <memory>
#include <vector>

#include "../spawn/ended.h"
#include "../spawn/letgo.h"

using namespace hod::letgo;

static int g_fail = 0, g_checks = 0;
static const char* g_case = "";
#define CHECK(c) (++g_checks, (c) ? void() : void((std::printf("FAIL %s:%d (%s): %s\n", __FILE__, __LINE__, g_case, #c), ++g_fail)))

constexpr uint16_t kOwl = 40;   // the parent's net id
constexpr uint32_t kOwlHandle = 1000000;   // (and its object is the next number, as a child's)
struct Spn {
  Make made;
  uint32_t handle;
};
struct Net;
struct Pc {
  uint32_t me;
  Net* net;
  std::map<uint32_t, bool> alive;   // by handle
  std::unique_ptr<Core> core;
  int spawned = 0;
  bool parent_gone = false;
  uint32_t parent_life = 0;   // (one that lives again has another handle)
  int ended = 0;
};
struct Msg {
  uint32_t to, from;
  int left;   // frames on its way
  std::vector<uint8_t> data;
  Spn spn;
};
struct Net {
  std::map<uint32_t, Pc> pcs;
  std::deque<Msg> way;
  uint32_t host = 1, owner = 1, run = 77, next_handle = 100;
  int delay = 3;
  bool lose = false, refuse = false;
  std::map<uint32_t, uint32_t> sees_owner, sees_host;   // a PC that hasn't heard of the change yet
  int lets = 0, nos = 0;

  explicit Net(int n, int at_once = 1, bool ends = false) {
    auto rows = std::make_shared<Rows>(Rows{{"owl", at_once, ends}, {"imp", 2}});
    for (uint32_t i = 1; i <= static_cast<uint32_t>(n); ++i) {
      Pc& p = pcs[i];
      p.me = i, p.net = this;
      p.core = std::make_unique<Core>([&p](uint32_t handle, uint32_t object) { if (handle >= kOwlHandle) return object == handle + 1 && handle == kOwlHandle + p.parent_life && !p.parent_gone;
        return object == handle + 1 && p.alive.count(handle) && p.alive[handle]; });
      p.core->StageStart();
      p.core->Parent(kOwl, rows, kOwlHandle, kOwlHandle + 1);
    }
  }
  // the host hasn't seen the parent yet: its script begins there later
  void Unseen(uint32_t pc) { pcs.at(pc).core->StageStart(); }
  void Seen(uint32_t pc) { pcs.at(pc).core->Parent(kOwl, std::make_shared<Rows>(Rows{{"owl", 1}, {"imp", 2}}), kOwlHandle, kOwlHandle + 1); }
  uint32_t OwnerOn(uint32_t pc) { return sees_owner.count(pc) ? sees_owner[pc] : owner; }
  uint32_t HostOn(uint32_t pc) { return sees_host.count(pc) ? sees_host[pc] : host; }
  bool Ask(uint32_t pc, uint16_t entry = 0) { return pcs.at(pc).core->Ask(kOwl, entry, {10, 20, 0}, OwnerOn(pc) == pc); }
  // every PC runs the parent's script: they all call
  void AskAll(uint16_t entry = 0) {
    for (auto& [id, p] : pcs) Ask(id, entry);
  }
  void Apply(Pc& p, const Spn& s) {
    p.alive[s.handle] = true, ++p.spawned;
    p.core->Made(s.made.parent, s.made.entry, s.made.asker, s.made.number, s.handle, s.handle + 1, static_cast<uint16_t>(s.handle));
  }
  void Frame() {
    for (auto& m : way) --m.left;
    while (!way.empty() && way.front().left <= 0) {
      const Msg m = way.front();
      way.pop_front();
      if (!pcs.count(m.to)) continue;
      Pc& p = pcs.at(m.to);
      uint32_t r = 0, n = 0;
      if (Let l; DecodeLet(m.data.data(), m.data.size(), &l)) p.core->Got(m.from, l);
      else if (DecodeNo(m.data.data(), m.data.size(), &r, &n)) p.core->GotNo(r, n);
      else Apply(p, m.spn);
    }
    for (auto& [id, p] : pcs) {
      std::vector<Make> make;
      std::vector<Send> send;
      std::vector<End> end;
      p.core->Update({id, HostOn(id), run}, [&](uint16_t) { return OwnerOn(id); }, &make, &send, &end);
      for (const End& e : end) {
        CHECK(e.parent == kOwl && e.object == e.handle + 1 && p.alive[e.handle] && p.parent_gone);
        p.alive[e.handle] = false, ++p.ended;
      }
      for (const Make& c : make) {
        CHECK(HostOn(id) == id);
        if (refuse) {
          p.core->Refused(c);
          continue;
        }
        const Spn s{c, next_handle += 10};
        CHECK(c.enemy == (c.entry ? "imp" : "owl") && c.at.x == 10 && c.at.y == 20 && c.at.facing == 0);
        Apply(p, s);
        for (auto& [other, q] : pcs)
          if (other != id) way.push_back({other, id, delay, {}, s});
      }
      for (const Send& s : send) {
        (s.data[0] == kLetByte ? lets : nos)++;
        if (!lose) way.push_back({s.to, id, delay, s.data, {}});
      }
    }
  }
  void Frames(int n) {
    while (n--) Frame();
  }
  void Kill() {
    for (auto& [id, p] : pcs)
      for (auto& [h, a] : p.alive) a = false;
  }
  void KillParent() {
    for (auto& [id, p] : pcs) p.parent_gone = true;
  }
  bool Ended(int n) {
    for (auto& [id, p] : pcs)
      if (p.ended != n) return std::printf("  PC %u: %d ended\n", id, p.ended), false;
    return true;
  }
  bool Each(int spawned, int count, uint16_t entry = 0) {
    for (auto& [id, p] : pcs)
      if (p.spawned != spawned || p.core->Count(kOwl, entry) != count) {
        std::printf("  PC %u: %d made, counts %d\n", id, p.spawned, p.core->Count(kOwl, entry));
        return false;
      }
    return true;
  }
};

int main() {
  {
    g_case = "alone";
    Net n(1, 2);
    CHECK(n.Ask(1) && n.pcs.at(1).core->Count(kOwl, 0) == 1);   // (one asked for counts at once)
    CHECK(n.Ask(1) && !n.Ask(1));
    n.Frame();
    CHECK(n.Each(2, 2) && !n.Ask(1) && n.Ask(1, 1));            // (another row counts for itself)
    n.Frame();
    n.pcs.at(1).alive.begin()->second = false;
    CHECK(n.pcs.at(1).core->Count(kOwl, 0) == 1 && n.Ask(1));
    CHECK(!n.pcs.at(1).core->Ask(kOwl, 2, {}, true) && !n.pcs.at(1).core->Ask(41, 0, {}, true));   // (no such row, no such parent)
    CHECK(n.pcs.at(1).core->Count(41, 7) == 0 && n.lets == 0);
  }
  {
    g_case = "a child lets nobody go";
    Net n(1);
    n.Ask(1), n.Frame();
    const uint16_t child = static_cast<uint16_t>(n.pcs.at(1).alive.begin()->first);
    n.pcs.at(1).core->Parent(child, std::make_shared<Rows>(Rows{{"owl", 5}}), child, child + 1u);
    CHECK(!n.pcs.at(1).core->Ask(child, 0, {}, true));
  }
  for (const uint32_t owner : {1u, 2u, 3u}) {
    g_case = owner == 1 ? "the host decides" : "a guest decides";
    Net n(4);
    n.owner = owner;
    n.AskAll();
    n.Frames(2);
    CHECK(owner == 1 || !n.Ask(owner));   // (on its way: "none lives, so let one go" makes no second one)
    n.Frames(20);
    CHECK(n.Each(1, 1));
    for (int i = 0; i < 200; ++i) n.AskAll(), n.Frame();
    CHECK(n.Each(1, 1));
    n.Kill();
    CHECK(n.Each(1, 0));
    n.AskAll(), n.Frames(20);
    CHECK(n.Each(2, 1) && n.lets == (owner == 1 ? 0 : 2));
  }
  {
    g_case = "a slow link: said again, made once";
    Net n(2);
    n.owner = 2, n.delay = 70;
    n.AskAll(), n.Frames(400);
    CHECK(n.Each(1, 1) && n.lets > 2);
    n.Frames(200);
    CHECK(n.Each(1, 1));
  }
  {
    g_case = "lost for a while";
    Net n(2);
    n.owner = 2, n.lose = true;
    n.AskAll(), n.Frames(100);
    n.lose = false, n.Frames(60);
    CHECK(n.Each(1, 1));
    g_case = "lost for good";
    Net m(2);
    m.owner = 2, m.lose = true;
    m.AskAll(), m.Frames(kGiveUp - 5);
    CHECK(m.pcs.at(2).core->Count(kOwl, 0) == 1);
    m.Frames(10);
    CHECK(m.pcs.at(2).core->Count(kOwl, 0) == 0 && m.Ask(2));
  }
  {
    g_case = "the host can't make it";
    Net n(2);
    n.owner = 2, n.refuse = true;
    n.AskAll(), n.Frames(60);
    CHECK(n.Each(0, 0) && n.nos >= 1);
    n.refuse = false;
    n.AskAll(), n.Frames(20);
    CHECK(n.Each(1, 1));
  }
  {
    g_case = "the LET overtakes the hand-over";
    Net n(3);
    n.owner = 2, n.sees_owner[1] = 3;   // (the host still thinks it is 3's)
    n.sees_owner[3] = 2;
    n.Ask(2), n.Frames(40);
    CHECK(n.Each(0, 0) || n.pcs.at(2).core->Count(kOwl, 0) == 1);
    n.sees_owner.clear(), n.Frames(60);
    CHECK(n.Each(1, 1));
  }
  {
    g_case = "the host's copy of the parent begins later";
    Net n(2);
    n.owner = 2;
    n.Unseen(1);
    CHECK(n.Ask(2));
    n.Frames(50);
    CHECK(n.nos == 0 && n.pcs.at(2).spawned == 0);
    n.Seen(1), n.Frames(60);
    CHECK(n.Each(1, 1) && n.nos == 0);
  }
  {
    g_case = "handed on with an ask on its way";
    Net n(3);
    n.owner = 2, n.delay = 10;
    n.AskAll(), n.Frames(2);
    n.owner = 3;           // (the host hears the LET of one who isn't the owner any more: it makes nothing)
    n.Frames(5);
    CHECK(n.pcs.at(2).core->Count(kOwl, 0) == 0);
    n.AskAll(), n.Frames(60);
    CHECK(n.Each(1, 1));
  }
  {
    g_case = "two owners for a moment";
    Net n(3);
    n.owner = 2, n.sees_owner[3] = 3;
    n.AskAll(), n.Frames(kGiveUp + 40);
    CHECK(n.pcs.at(1).spawned == 1 && n.pcs.at(3).spawned == 1);
  }
  for (const bool made : {false, true}) {
    g_case = made ? "the host leaves, the child is there" : "the host leaves with an ask on its way";
    Net n(3);
    n.owner = 3;
    n.AskAll(), n.Frames(made ? 20 : 1);
    n.pcs.erase(1);
    n.sees_host[2] = n.sees_host[3] = 0;   // (nobody known as the host yet)
    n.Frames(30);
    n.sees_host.clear(), n.host = 2;
    n.Frames(60);
    CHECK(n.Each(1, 1));
    n.Kill();
    n.AskAll(), n.Frames(60);
    CHECK(n.Each(2, 1));
    n.pcs.erase(2), n.host = n.owner = 3;   // (the last one)
    n.Kill();
    n.AskAll(), n.Frames(3);
    CHECK(n.Each(3, 1));
  }
  {
    g_case = "the owner becomes the host with its ask out";
    Net n(3);
    n.owner = 2, n.lose = true;
    n.AskAll(), n.Frames(5);
    n.pcs.erase(1), n.host = 2, n.lose = false;
    n.Frames(20);
    CHECK(n.Each(1, 1));
  }
  for (const bool ends : {false, true}) {
    g_case = ends ? "ends with its parent" : "lives on without its parent";
    Net n(4, 2, ends);
    n.owner = 2;
    n.AskAll(), n.AskAll(), n.AskAll(1), n.Frames(30);
    CHECK(n.Each(3, 2) && n.Each(3, 1, 1) && n.Ended(0));
    n.KillParent(), n.Frame();
    CHECK(n.Ended(ends ? 2 : 0) && n.Each(3, ends ? 0 : 2) && n.Each(3, 1, 1));   // (its other row lives on)
    n.Frames(30);
    CHECK(n.Ended(ends ? 2 : 0) && n.Ask(2, 1) && (!ends || !n.Ask(2)));
  }
  {
    g_case = "the parent dies at another time on each PC, and the host leaves";
    Net n(3, 1, true);
    n.owner = 3;
    n.AskAll(), n.Frames(20);
    n.pcs.at(3).parent_gone = true, n.Frame();
    CHECK(n.pcs.at(3).ended == 1 && n.pcs.at(2).ended == 0);
    n.pcs.erase(1);
    n.sees_host[2] = n.sees_host[3] = 0;
    n.pcs.at(2).parent_gone = true, n.Frame();
    CHECK(n.Ended(1));
  }
  {
    g_case = "let go in the frame in which the parent dies";
    Net n(1, 1, true);
    n.Ask(1), n.KillParent(), n.Frames(3);
    CHECK(n.Each(0, 0) && n.Ended(0));       // (not made any more)
    Net m(3, 1, true);
    m.owner = 2;
    m.AskAll(), m.Frame();                   // (the LET is on its way)
    m.KillParent(), m.Frames(40);
    CHECK(m.Each(0, 0) && m.nos == 1);
    Net k(3, 1, true);
    k.AskAll(), k.Frame();                   // (made; the others don't have its SPN yet)
    CHECK(k.pcs.at(1).spawned == 1 && k.pcs.at(2).spawned == 0);
    k.KillParent(), k.Frames(10);
    CHECK(k.Each(1, 0) && k.Ended(1));
  }
  {
    g_case = "a parent that lives again";
    Net n(2, 1, true);
    n.AskAll(), n.Frames(10), n.KillParent(), n.Frames(3);
    CHECK(n.Ended(1));
    for (auto& [id, p] : n.pcs) {
      p.parent_gone = false, ++p.parent_life;
      p.core->Parent(kOwl, std::make_shared<Rows>(Rows{{"owl", 1, true}}), kOwlHandle + p.parent_life, kOwlHandle + p.parent_life + 1);
    }
    n.AskAll(), n.Frames(20);
    CHECK(n.Each(2, 1) && n.Ended(1));
  }
  {
    g_case = "a parent never seen here isn't gone";
    Net n(2, 1, true);
    n.Unseen(2);
    n.Ask(1), n.Frames(20);
    CHECK(n.Each(1, 1) && n.Ended(0));
  }
  {
    g_case = "the next stage";
    Net n(2);
    n.owner = 2, n.delay = 30;
    n.AskAll(), n.Frames(3);
    for (auto& [id, p] : n.pcs) p.core->StageStart();
    n.run = 78;
    n.Frames(100);   // (the LET of the run before makes nothing)
    CHECK(n.Each(0, 0));
  }
  {
    g_case = "how a child ends";
    using hod::spawn::HowEnds, hod::spawn::HowItEnds;
    CHECK(HowEnds(1, 24) == HowItEnds::kEnded && HowEnds(1, 0) == HowItEnds::kBeaten && HowEnds(1, -3) == HowItEnds::kBeaten);
    CHECK(HowEnds(0, 24) == HowItEnds::kRemoved && HowEnds(0, 0) == HowItEnds::kRemoved);   // (its pictures still load: its death is never called)
  }
  {
    g_case = "the messages";
    const Let l{0xC0FFEE01, 513, 2, 0x01020304, {-5, 70000, 0}};
    Let d;
    auto w = EncodeLet(l);
    CHECK(DecodeLet(w.data(), w.size(), &d) && d.run == l.run && d.parent == 513 && d.entry == 2 && d.number == l.number && d.at.x == -5 && d.at.y == 70000 && d.at.facing == 0);
    CHECK(!DecodeLet(w.data(), w.size() - 1, &d) && !DecodeLet(nullptr, 0, &d));
    w.back() = 2;
    CHECK(!DecodeLet(w.data(), w.size(), &d));
    uint32_t run = 0, number = 0;
    auto no = EncodeNo(7, 9);
    CHECK(DecodeNo(no.data(), no.size(), &run, &number) && run == 7 && number == 9 && !DecodeNo(w.data(), w.size(), &run, &number) && !DecodeLet(no.data(), no.size(), &d));
  }
  std::printf("test_letgo: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail != 0;
}
