// OpenHoD: what a level's script changes in its stage (stageorder.h), offline: the table of the blocks and its snapshot, the
// wire in parts, and each class of object on several PCs that are in different phases of their moves: they end the same.
#include <array>
#include <cstdio>
#include <cstdlib>
#include <format>
#include <functional>
#include <memory>
#include <random>
#include <string>
#include <utility>
#include <vector>

#include "../stageorder/stageorder.h"

using namespace hod::stageorder;

static int g_fail = 0, g_checks = 0;
#define CHECK(c, ...)                              \
  do {                                             \
    ++g_checks;                                    \
    if (!(c)) {                                    \
      std::printf("FAIL line %d: ", __LINE__);     \
      std::printf(__VA_ARGS__);                    \
      std::printf("\n");                           \
      ++g_fail;                                    \
    }                                              \
  } while (0)

static Order Area(Kind k, int x0, int y0, int x1, int y1, int tx = 0, int ty = 0) {
  Order o;
  o.kind = k, o.x0 = x0, o.y0 = y0, o.x1 = x1, o.y1 = y1, o.to_x = tx, o.to_y = ty;
  return o;
}
static Order Obj(const char* g, int x, int y, bool on, uint64_t n) {
  Order o;
  o.kind = Kind::kObject, o.key = {g, x, y}, o.on = on, o.number = n;
  return o;
}
static bool SameCells(const Table& a, const Table& b) {
  for (uint32_t i = 0; i < uint32_t(a.width() * a.height()); ++i)
    if (a.shown(i) != b.shown(i)) return false;
  return true;
}

// ---- the blocks
static void Blocks() {
  Table t;
  Changes c;
  CHECK(!t.Apply(Area(Kind::kClear, 0, 0, 1, 1), &c), "no size known: no blocks");
  t.Reset(20, 10);
  CHECK(t.Apply(Area(Kind::kRestore, 0, 0, 20, 10), &c) && c.cells.empty() && !t.blocks_changed(), "nothing to restore: nothing kept");
  CHECK(t.Apply(Area(Kind::kCopy, 2, 1, 5, 3, 10, 6), &c) && c.cells.size() == 6, "a copy of 3 x 2");
  CHECK(t.shown(6 * 20 + 10) == 1 * 20 + 2 + 1 && t.shown(7 * 20 + 12) == 2 * 20 + 4 + 1, "it shows its source");
  c.Clear();
  CHECK(t.Apply(Area(Kind::kCopy, 10, 6, 13, 8, 16, 0), &c) && t.shown(16) == 6 * 20 + 10 + 1, "a source is the level as made, not what it shows");
  c.Clear();
  t.Apply(Area(Kind::kCopy, 2, 1, 5, 3, 10, 6), &c);
  CHECK(c.cells.empty(), "the same again: no change");
  t.Apply(Area(Kind::kCopy, 2, 1, 5, 3, 2, 1), &c);
  CHECK(c.cells.empty() && t.shown(1 * 20 + 2) == kAsMade, "a copy onto itself: as made");
  t.Apply(Area(Kind::kClear, 9, 5, 14, 9), &c);
  CHECK(c.cells.size() == 20 && t.shown(6 * 20 + 10) == kAir, "air over a copy");
  c.Clear();
  t.Apply(Area(Kind::kRestore, 9, 5, 14, 9), &c);
  CHECK(c.cells.size() == 20 && t.shown(6 * 20 + 10) == kAsMade, "restored");
  for (const Order& o : {Area(Kind::kClear, -1, 0, 2, 2), Area(Kind::kClear, 0, 0, 21, 2), Area(Kind::kClear, 3, 3, 3, 4), Area(Kind::kCopy, 0, 0, 5, 5, 16, 0),
                         Area(Kind::kCopy, 0, 0, 5, 5, 0, 6), Area(Kind::kCopy, 0, 0, 1, 1, -1, 0), Area(Kind::kRestore, 0, 9, 1, 11),
                         Area(Kind::kCopy, 0, 0, 2, 2, 0x7FFFFFFF, 0)})
    CHECK(!t.Apply(o, nullptr), "outside the level: refused");

  // snapshots: from any table the same one again, over any other
  std::mt19937 rng(7);
  auto rnd = [&](int a, int b) { return a + int(rng() % uint32_t(b - a + 1)); };
  for (int round = 0; round < 200; ++round) {
    const int w = rnd(1, 24), h = rnd(1, 18);
    Table a, b;
    a.Reset(w, h), b.Reset(w, h);
    for (int k = 0; k < rnd(0, 12); ++k) {
      const int x0 = rnd(0, w - 1), y0 = rnd(0, h - 1), x1 = rnd(x0 + 1, w), y1 = rnd(y0 + 1, h);
      const Order o = Area(Kind(rnd(int(Kind::kCopy), int(Kind::kRestore))), x0, y0, x1, y1, rnd(0, w - (x1 - x0)), rnd(0, h - (y1 - y0)));
      (k % 3 ? a : b).Apply(o, nullptr);
    }
    Table was = b;
    Changes d;
    b.Replace(a.Snapshot(), &d);
    CHECK(SameCells(a, b), "round %d: the snapshot makes the same blocks", round);
    size_t differ = 0;
    for (uint32_t i = 0; i < uint32_t(w * h); ++i) differ += was.shown(i) != a.shown(i);
    CHECK(d.cells.size() == differ, "round %d: exactly the cells that differ are named", round);
  }
  Table big;
  big.Reset(2048, 2048);
  big.Apply(Area(Kind::kClear, 0, 0, 2048, 2048), nullptr);
  CHECK(big.Snapshot().size() == 1, "a whole level of air is one order");
}

// ---- the wire
static void Wire() {
  Message m;
  m.chapter = 40, m.run = 0xDEADBEEF;
  m.orders = {Obj("shutterV", 1200, -40, true, Number(0x7F000002, 3)), Area(Kind::kCopy, 1, 2, 3, 4, 5, 6), Area(Kind::kClear, 1, 2, 3, 4),
              Area(Kind::kRestore, 0, 0, 9, 9)};
  Order lift = Obj("moveFloor2", 70000, 5, false, 9);
  lift.stop = {true, true, 2, 1, 0x43000000, 0x44000000};
  m.orders.push_back(lift);
  Order s;
  s.kind = Kind::kSensor, s.key = {"switch", 1, 2}, s.on = true;
  m.orders.push_back(s);
  s.kind = Kind::kReport, s.key.gimmick = "footSwitch";
  m.orders.push_back(s);
  s.key.gimmick = "eraseWall";
  m.orders.push_back(s);
  auto parts = Encode(m);
  Message got;
  CHECK(parts.size() == 1 && Decode(parts[0].data(), parts[0].size(), &got) && got == m, "there and back");
  for (size_t n = 0; n < parts[0].size(); ++n) {
    Message cut;
    const bool ok = Decode(parts[0].data(), n, &cut);
    CHECK(!ok || cut.orders.size() < m.orders.size(), "cut at %zu: refused, or whole orders only", n);
  }
  auto refused = [](const Order& o) {
    Message x;
    x.orders = {o};
    Message y;
    const auto p = Encode(x);
    return !Decode(p[0].data(), p[0].size(), &y);
  };
  CHECK(refused(Obj("footSwitch", 0, 0, true, 1)), "nobody works a plate");
  CHECK(refused(Obj("elevator", 0, 0, true, 1)), "an unknown class");
  CHECK(refused(Obj("eraseWall", 0, 0, false, 1)), "an erase wall can't come back");
  CHECK(refused(Obj("light", 0, 0, true, 0)), "an order has a number");
  s.kind = Kind::kReport, s.key.gimmick = "switch";
  CHECK(refused(s), "a guest reports plates and gone walls only");
  std::mt19937 rng(3);
  for (int i = 0; i < 20000; ++i) {   // (anything at all: no crash)
    auto b = parts[0];
    for (int k = 0; k < 3; ++k) b[rng() % b.size()] = uint8_t(rng());
    Message x;
    Decode(b.data(), b.size(), &x);
  }
  m.whole = true;
  m.orders.assign(5000, Area(Kind::kCopy, 1, 2, 3, 4, 5, 6));
  parts = Encode(m);
  size_t n = 0;
  bool order = parts.size() > 1;
  for (size_t i = 0; i < parts.size(); ++i) {
    order = order && parts[i].size() <= kPartBytes && Decode(parts[i].data(), parts[i].size(), &got) && got.whole && got.more == (i + 1 < parts.size());
    n += got.orders.size();
  }
  CHECK(order && n == 5000, "a whole table in parts, the last one says so");
  m.orders.clear();
  parts = Encode(m);
  CHECK(parts.size() == 1 && Decode(parts[0].data(), parts[0].size(), &got) && got.whole && !got.more && got.orders.empty(), "an empty table is one message");
}

// ---- objects on PCs in different phases. Each fake follows its class in the game (OPENHOD_SCRIPT_STAGE_CHANGES.md section 1)
struct Fake {
  virtual ~Fake() = default;
  virtual void Frame() = 0;
  virtual See Look() const = 0;
  virtual void Do(Act a, const Want& w) = 0;
  virtual std::string End() const = 0;
};
struct Shutter : Fake {   // (823A5CE0, 823A55B0: a different value starts one move, which flips the state as it begins)
  bool on = false, pending = false;
  int move = 0;
  void Frame() override {
    if (move) --move;
    else if (pending) pending = false, on = !on, move = 30;
  }
  See Look() const override { return {!move && !pending, on, false, -1, pending}; }
  void Do(Act a, const Want&) override {
    if ((a == Act::kOn) != on) pending = true;
  }
  std::string End() const override { return on ? "open" : "shut"; }
};
struct Light : Fake {   // (82395D28, 82395968: the state follows at the end of the move)
  bool on = false, to = false;
  int move = 0;
  void Frame() override {
    if (move) {
      if (!--move) on = to;
    } else if (on != to) move = 40;
  }
  See Look() const override { return {on == to && !move, on, false, -1, on != to}; }
  void Do(Act a, const Want&) override {
    if ((a == Act::kOn) != on) to = a == Act::kOn;
  }
  std::string End() const override { return on ? "lit" : "dark"; }
};
struct Lever : Fake {   // (823A7E18, 823A8250)
  bool on = false, to = false;
  int move = 0;
  void Frame() override {
    if (move) {
      if (--move == 6) on = !on;   // (it tells what it works then, and is held a moment longer)
    } else if (on != to) move = 18;
  }
  See Look() const override { return {!move, on, false, -1, on != to}; }
  void Do(Act a, const Want&) override { to = a == Act::kOn; }
  std::string End() const override { return on ? "on" : "off"; }
};
struct Ceiling : Fake {
  int falls = 0, move = 0;
  bool pending = false;
  void Frame() override {
    if (move) --move;
    else if (pending) pending = false, ++falls, move = 50;
  }
  See Look() const override { return {!move && !pending, false}; }
  void Do(Act a, const Want&) override {
    if (a == Act::kOn) pending = true;
  }
  std::string End() const override { return "fell " + std::to_string(falls); }
};
struct Lift : Fake {   // (8239C2D0 / 8239CA60: along the points, back at the end; the glue's stop at the arrival)
  std::vector<int> pts{0, 100, 250, 400};
  bool runs = true, back = false, armed = false;
  int last = 0, next = 1;
  double at = 0;
  Stop stop;
  void Next() {
    if (back) {
      if (--next, next = last - 1; next < 0) next = last + 1, back = false;
    } else if (next = last + 1; next >= int(pts.size())) next = last - 1, back = true;
  }
  void Frame() override {
    if (!runs) return;
    double left = 7;
    bool there = false;
    while (left > 0) {
      const double way = pts[size_t(next)] - at;
      if (std::abs(way) > left) {
        at += way > 0 ? left : -left;
        break;
      }
      left -= std::abs(way), at = pts[size_t(next)], last = next;
      if (armed && last == stop.point) there = true;
      Next();
    }
    if (there) at = pts[size_t(stop.point)], last = stop.point, back = stop.back, Next(), runs = armed = false;
  }
  See Look() const override { return {true, runs, false, next}; }
  void Do(Act a, const Want& w) override {
    if (a == Act::kOn) runs = true, armed = false;
    else if (a == Act::kOff) runs = false;
    else if (a == Act::kStopAt) armed = true, stop = w.stop;
    else if (a == Act::kPlace) {
      if (w.stop.stands) at = double(w.stop.x), last = w.stop.last, next = w.stop.point, back = w.stop.back;
      else at = pts[size_t(w.stop.point)], last = w.stop.point, back = w.stop.back, Next();
      runs = armed = false;
    }
  }
  std::string End() const override {
    return (runs ? "runs " : "at ") + (runs ? std::string() : std::to_string(at) + " last " + std::to_string(last) + " next " + std::to_string(next) + (back ? " back" : ""));
  }
};

static void Objects() {
  std::mt19937 rng(11);
  struct Case {
    const char* name;
    Class c;
    std::function<Fake*()> make;
  };
  const Case cases[] = {{"shutter", Class::kShutter, [] { return new Shutter; }}, {"light", Class::kLight, [] { return new Light; }},
                        {"lever", Class::kLever, [] { return new Lever; }},       {"ceiling", Class::kCeiling, [] { return new Ceiling; }},
                        {"lift", Class::kLift, [] { return new Lift; }}};
  for (const Case& k : cases)
    for (int round = 0; round < 400; ++round) {
      std::vector<Want> orders;
      std::vector<int> when;
      std::string first;
      std::unique_ptr<Fake> pcs[3];
      Progress p[3];
      size_t got[3] = {};
      int lag[3] = {0, int(rng() % 90), int(rng() % 90)};
      for (auto& f : pcs) f.reset(k.make());
      if (k.c == Class::kLift)   // (they run since the stage began, one later than the other)
        for (int i = 0; i < 3; ++i)
          for (int n = 0; n < 200 - lag[i]; ++n) pcs[i]->Frame();
      const int n_orders = 1 + int(rng() % 5);
      int at = 0;
      for (int n = 0; n < n_orders; ++n) when.push_back(at += 1 + int(rng() % 60));
      for (int t = 0; t < 4000; ++t)
        for (int i = 0; i < 3; ++i) {
          if (i == 0 && orders.size() < when.size() && when[orders.size()] == t) {   // (the host makes the order from its own object)
            Want w;
            w.number = Number(1, uint32_t(orders.size() + 1));
            w.on = k.c == Class::kCeiling || rng() % 2;
            if (k.c == Class::kLift && !w.on) {
              const auto& l = static_cast<Lift&>(*pcs[0]);
              w.stop = {!l.runs, l.back, l.last, l.next, uint32_t(l.at), 0};
              if (l.armed) w.stop.point = l.stop.point, w.stop.back = l.stop.back;
            }
            orders.push_back(w);
          }
          while (got[i] < orders.size() && when[got[i]] + lag[i] <= t) ++got[i];
          if (got[i]) {
            const Want& w = orders[got[i] - 1];
            if (const Act a = Step(k.c, w, pcs[i]->Look(), &p[i]); a != Act::kNone) pcs[i]->Do(a, w);
          }
          pcs[i]->Frame();
        }
      if (k.c == Class::kCeiling) {   // (orders during a fall are one; each PC has fallen, and all are up again)
        for (auto& f : pcs) CHECK(static_cast<Ceiling&>(*f).falls >= 1 && static_cast<Ceiling&>(*f).falls <= n_orders && !static_cast<Ceiling&>(*f).move, "ceiling round %d: %s", round, f->End().c_str());
        continue;
      }
      for (int i = 1; i < 3; ++i)
        CHECK(pcs[i]->End() == pcs[0]->End(), "%s round %d: %s here, %s on PC %d (lag %d)", k.name, round, pcs[0]->End().c_str(), pcs[i]->End().c_str(), i, lag[i]);
      CHECK(pcs[0]->Look().state == orders.back().on, "%s round %d: ends as it was last asked", k.name, round);
    }

  Progress p;
  Want w{true, 5, {}};
  CHECK(Step(Class::kLever, w, {true, false, true}, &p) == Act::kNone && p.done == 5, "a used-up lever: nothing to do");
  p = {};
  CHECK(Step(Class::kEraseWall, w, {true, false}, &p) == Act::kTrigger && Step(Class::kEraseWall, w, {true, true}, &p) == Act::kNone && p.done == 5, "an erase wall: until it is gone");
  p = {};
  CHECK(Step(Class::kBossDoor, w, {true, false}, &p) == Act::kOn && Step(Class::kBossDoor, w, {true, false}, &p) == Act::kNone, "a boss door: told once");
  p = {};
  CHECK(Step(Class::kLever, w, {true, true}, &p) == Act::kNone && Step(Class::kLever, w, {true, false}, &p) == Act::kNone, "an order is done: a player's pull stands");
  CHECK(Flipped(Class::kLever, nullptr, {true, false}, {}) && !Flipped(Class::kLever, nullptr, {true, true}, {}), "flip: from the state");
  CHECK(!Flipped(Class::kShutter, &w, {true, false}, {}) && Flipped(Class::kEraseWall, &w, {true, true}, {}), "flip: from the open order; what only goes on");
}

// ---- a lever and what it works, both told by the script. A PC: levers 0 and 4 work door 1 and lamp 2; lever 3 works lever 0
struct Pc {
  Lever levers[3];
  Shutter door;
  Light lamp;
  Progress p[5];
  Want w[5];
  bool has[5] = {};
  int told[5] = {};
  std::vector<std::pair<int, bool>> mail;   // the game's 522s: read in the next frame
  Fake& At(size_t i) { return i == 0 ? static_cast<Fake&>(levers[0]) : i == 1 ? static_cast<Fake&>(door) : i == 2 ? static_cast<Fake&>(lamp) : levers[i == 3 ? 1 : 2]; }
  std::vector<Part> Parts() {
    std::vector<Part> all(5);
    for (size_t i = 0; i < 5; ++i) {
      all[i].cls = i == 1 ? Class::kShutter : i == 2 ? Class::kLight : Class::kLever;
      all[i].see = At(i).Look(), all[i].want = has[i] ? &w[i] : nullptr, all[i].progress = p[i];
    }
    for (size_t i = 0; i < 5; ++i)
      if (told[i]) all[i].see.idle = false;
    all[0].works = all[4].works = {1, 2}, all[3].works = {0};
    return all;
  }
  void Take(size_t i, bool on, uint64_t number) {
    Want now{.on = on, .number = number};
    if (has[i]) Follow(Parts(), i, &now);
    w[i] = now, has[i] = true;
  }
  void Tell(bool on) { mail.emplace_back(1, on), mail.emplace_back(2, on); }
  void Frame(bool linked) {
    std::vector<Part> all = Parts();
    for (int& n : told) n -= n > 0;
    for (const size_t i : {size_t(1), size_t(4), size_t(0), size_t(3), size_t(2)}) {
      if (!has[i] || (linked && !May(all, i))) continue;
      const Act a = Step(all[i].cls, w[i], all[i].see, &p[i]);
      all[i].progress = p[i];
      if (a == Act::kNone) continue;
      if (a == Act::kAgain)
        for (const size_t k : Again(all, i)) told[k] = 2, all[k].see.idle = false, k == 3 ? void(mail.emplace_back(0, levers[1].on)) : Tell(static_cast<Lever&>(At(k)).on);
      else At(i).Do(a, w[i]);
      if (all[i].cls == Class::kLever) all[i].see.idle = false;
    }
    for (const auto& [to, on] : std::exchange(mail, {})) At(size_t(to)).Do(on ? Act::kOn : Act::kOff, {});
    const bool l0 = levers[0].on, l1 = levers[1].on, l2 = levers[2].on;
    door.Frame(), lamp.Frame(), levers[0].Frame(), levers[1].Frame(), levers[2].Frame();
    if (levers[0].on != l0) Tell(levers[0].on);
    if (levers[2].on != l2) Tell(levers[2].on);
    if (levers[1].on != l1) mail.emplace_back(0, levers[1].on);
  }
  std::string End() const { return levers[0].End() + ", " + door.End() + ", " + lamp.End() + ", " + levers[1].End() + ", " + levers[2].End(); }
};

static void Linked() {
  // on, off, on within the door's move
  for (const int gap : {1, 5, 15, 22, 30, 60, 200}) {
    Pc pc;
    uint64_t n = 0;
    for (int t = 0; t < 1500; ++t) {
      if (t % gap == 0 && n < 3) ++n, pc.Take(0, n != 2, n);
      pc.Frame(true);
    }
    CHECK(pc.End() == "on, open, lit, off, off", "a lever told on, off, on, %d frames apart: %s", gap, pc.End().c_str());
  }
  // anything, on PCs that get it at other times or all at once: every PC ends the same, and as the last order of each says
  std::mt19937 rng(5);
  const auto Any = [&](bool chain) { return chain ? size_t(rng() % 5) : std::array<size_t, 4>{0, 1, 2, 4}[rng() % 4]; };
  for (int round = 0; round < 1200; ++round) {
    const bool chain = round % 2 != 0;   // (the lever that works a lever is told things, too)
    struct Told {
      size_t i;
      bool on;
      int when;
    };
    std::vector<Told> orders;
    int at = 0;
    for (int k = 0, n = 1 + int(rng() % 7); k < n; ++k)
      orders.push_back({Any(chain), rng() % 2 != 0, at += int(rng() % 3 ? rng() % 40 : 0)});
    Pc pcs[4];
    const int lag[4] = {0, int(rng() % 60), int(rng() % 300), 400};   // (the last is still loading: it gets all at once)
    size_t got[4] = {};
    for (int t = 0; t < 2500; ++t)
      for (int i = 0; i < 4; ++i) {
        while (got[i] < orders.size() && (i == 3 ? t >= 400 : orders[got[i]].when + lag[i] <= t)) {
          const Told& o = orders[got[i]++];
          pcs[i].Take(o.i, o.on, Number(1, uint32_t(got[i])));
        }
        pcs[i].Frame(true);
      }
    // what it comes to with each order done before the next is given
    Pc slow;
    for (size_t k = 0; k < orders.size(); ++k) {
      slow.Take(orders[k].i, orders[k].on, Number(1, uint32_t(k + 1)));
      for (int t = 0; t < 300; ++t) slow.Frame(true);
    }
    std::string told;
    for (const Told& o : orders) told += std::format(" {}={}@{}", o.i, o.on ? "on" : "off", o.when);
    // (a chain of levers told contrary things: the PCs agree, but for one that was loading and got all at once.
    // OPENHOD_SCRIPT_STAGE_CHANGES.md)
    const std::string end = chain ? pcs[0].End() : slow.End();
    for (int i = 0; i < (chain ? 3 : 4); ++i) CHECK(pcs[i].End() == end, "round %d, PC %d: %s, not %s:%s", round, i, pcs[i].End().c_str(), end.c_str(), told.c_str());
  }
}

// ---- the host leaves in the middle: what the new one says an object is (Ends) is what it comes to by itself
static void NewHost() {
  std::mt19937 rng(9);
  for (int round = 0; round < 1200; ++round) {
    Pc pc;
    uint64_t n = 0;
    const int until = int(rng() % 150);
    for (int t = 0; t < until; ++t) {
      if (rng() % 25 == 0) ++n, pc.Take(round % 2 ? size_t(rng() % 5) : std::array<size_t, 4>{0, 1, 2, 4}[rng() % 4], rng() % 2 != 0, Number(9, uint32_t(n)));
      pc.Frame(true);
    }
    const std::vector<Part> all = pc.Parts();
    bool ends[5];
    for (size_t i = 0; i < 5; ++i) ends[i] = Ends(all, i);
    // (what its game has posted and nobody has read yet is not seen)
    const bool posted = !pc.mail.empty() || pc.told[0] || pc.told[3] || pc.told[4];
    Pc told = pc, fresh;   // the new host takes its own table; another PC, where nothing has happened yet, too
    uint32_t m = 0;
    for (const size_t i : {size_t(3), size_t(0), size_t(4), size_t(1), size_t(2)}) {   // (the levers first)
      ++m;
      told.Take(i, ends[i], Number(2, m)), fresh.Take(i, ends[i], Number(2, m));
    }
    for (int t = 0; t < 1500; ++t) pc.Frame(true), told.Frame(true), fresh.Frame(true);
    CHECK(told.End() == fresh.End(), "round %d: the new host %s, another PC %s", round, told.End().c_str(), fresh.End().c_str());
    if (!posted && round % 2 == 0) CHECK(told.End() == pc.End(), "round %d: %s, by itself %s", round, told.End().c_str(), pc.End().c_str());
  }
}

int main() {
  Blocks();
  Wire();
  Objects();
  Linked();
  NewHost();
  std::printf("test_stageorder: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
