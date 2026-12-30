// OpenHoD: held and thrown enemies, the core offline (src/hod/grab/grab.h): the rules, the table, the mover on a small
// tile map with the game's probe answers (full cells and one-way floors), the strikes' answers.
#include <cmath>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

#include "../grab/grab.h"

namespace g = hod::grab;

static int g_fail = 0;
#define CHECK(c, what)                                    \
  do {                                                    \
    if (!(c)) {                                           \
      std::printf("FAIL %s (line %d)\n", what, __LINE__); \
      ++g_fail;                                           \
    }                                                     \
  } while (0)

// '#' a full block, '-' a one-way floor, '/' a 45 degree floor slope going up to the right; outside: solid
struct Map : g::Probe {
  std::vector<std::string> rows;
  char At(int x, int y) const {
    const int cx = x >> 4, cy = y >> 4;
    if (x < 0 || y < 0 || cy >= static_cast<int>(rows.size()) || cx >= static_cast<int>(rows[0].size())) return '#';
    return rows[cy][cx];
  }
  int Floor(int x, int y) override {
    int acc = 0;
    while (acc >= -16) {
      const char c = At(x, y);
      if (c == '.') return acc;
      if (c == '/') {
        const int top = 15 - (x & 15), d = top - (y & 15) - 1;
        return d < 0 ? acc + d : acc;
      }
      const int step = -1 - (y & 15);
      acc += step, y += step;
    }
    return acc;
  }
  int Ceiling(int x, int y) override {
    int acc = 0;
    while (acc <= 16 && At(x, y) == '#') {
      const int step = 16 - (y & 15);
      acc += step, y += step;
    }
    return acc;
  }
  int WallLeft(int x, int y) override { return At(x, y) == '#' ? 16 - (x & 15) : 0; }
  int WallRight(int x, int y) override { return At(x, y) == '#' ? -1 - (x & 15) : 0; }
};

// a walker 20 wide, 40 tall, its position in the middle (the game's own points: 82243B90)
static g::Body Walker() {
  g::Body b;
  b.nfeet = 3, b.feet = {{{0, 19}, {-10, 19}, {10, 19}}};
  b.nwall = 3, b.wall[0] = {10, 16}, b.wall[1] = {10, 0}, b.wall[2] = {10, -16};
  b.nhead = 1, b.head[0] = {0, -19};
  return b;
}

static g::Entry Enemy(uint32_t enemy, uint32_t player) {
  g::Entry e;
  e.enemy = enemy, e.obj = enemy + 0x40000000, e.player = player;
  e.flight.x = 100, e.flight.y = 100;
  return e;
}

static g::Fly Run(g::Flight& f, Map& m, float dt = 1.0f / 60, bool* always_free = nullptr) {
  const g::Body b = Walker();
  const float w = 16.0f * m.rows[0].size(), h = 16.0f * m.rows.size();
  for (int i = 0; i < 1000; i++) {
    const g::Fly r = g::Move(f, b, w, h, dt, m);
    if (always_free && !g::BodyFree(b, f.x, f.y, m)) *always_free = false;
    if (r != g::Fly::kFlying) return r;
  }
  return g::Fly::kFlying;
}

static void Rules() {
  CHECK(g::RuleCount() > 45, "the class list is read");
  g::EnemyFacts f;
  f.vtable = 0x821E55F0, f.started = f.body = true;
  CHECK(g::Check(f) == g::Why::kOk, "a zombie");
  f.boss = true;
  CHECK(g::Check(f) == g::Why::kBoss, "the boss byte");
  f.boss = false, f.dying = true;
  CHECK(g::Check(f) == g::Why::kDying, "dying");
  f.dying = false, f.stoned = true;
  CHECK(g::Check(f) == g::Why::kStoned, "stoned");
  f.stoned = false, f.body = false;
  CHECK(g::Check(f) == g::Why::kHidden, "no body");
  f.body = true, f.started = false;
  CHECK(g::Check(f) == g::Why::kInactive, "not started");
  f.started = true, f.busy = true;
  CHECK(g::Check(f) == g::Why::kBusy, "holding a player");
  f.busy = false, f.vtable = 0x821E1960;
  CHECK(g::Check(f) == g::Why::kOk, "a DLC enemy");
  f.vtable = 0x821E1CD8, f.boss = true;
  CHECK(g::Check(f) == g::Why::kOk, "Astarte: a boss class opened, with the byte");
  f.allow = g::Allow::kNo;
  CHECK(g::Check(f) == g::Why::kNotAllowed, "Astarte: the author's no");
  f.allow = g::Allow::kDefault, f.vtable = 0x821E2C68;
  CHECK(g::Check(f) == g::Why::kOk, "Death: a boss class opened, with the byte");
  f.allow = g::Allow::kNo;
  CHECK(g::Check(f) == g::Why::kNotAllowed, "Death: the author's no");
  f.allow = g::Allow::kDefault, f.boss = false;
  CHECK(g::Check(f) == g::Why::kOk, "Death: without the byte");
  f.vtable = 0x821E1F38, f.boss = true;
  CHECK(g::Check(f) == g::Why::kOk, "Brauner: a boss class opened, with the byte");
  f.intro = true;
  CHECK(g::Check(f) == g::Why::kInactive, "Brauner: in his intro, not active");
  f.intro = false, f.allow = g::Allow::kNo;
  CHECK(g::Check(f) == g::Why::kNotAllowed, "Brauner: the author's no");
  f.allow = g::Allow::kDefault, f.boss = false;
  // Gergoth, the Puppet Master, Menace, Dracula's three forms: open; his controller never is
  for (uint32_t vt : {0x821E2658u, 0x821E29E0u, 0x821E2748u, 0x821E21A0u, 0x821E22E0u, 0x821E2478u}) {
    f.vtable = vt, f.boss = true;
    CHECK(g::Check(f) == g::Why::kOk, "the last bosses: open");
    f.busy = true;
    CHECK(g::Check(f) == g::Why::kBusy, "the last bosses: busy");
    f.busy = false;
    const g::ClassRule* c = g::RuleOf(vt);
    CHECK(c && c->boss_open && c->stand && c->half && c->state_at && !c->shell && (!c->hits_then_at || c->hits_at) &&
              !(c->states_intro & c->states_busy),
          "their rows");
  }
  f.vtable = 0x821E1AE8;
  for (g::Allow a : {g::Allow::kDefault, g::Allow::kYes}) {
    f.allow = a;
    CHECK(g::Check(f) == g::Why::kParts && g::Check(f, true) == g::Why::kParts, "Dracula's controller: parts, whatever the switch says");
  }
  f.allow = g::Allow::kDefault, f.boss = false;
  CHECK(g::RuleOf(0x821E1AE8)->shell, "Dracula's controller: a shell");
  const g::ClassRule* a = g::RuleOf(0x821E1CD8);
  CHECK(a && a->boss_open && a->extras_held && !a->net_to && std::string(a->name) == "asyu", "Astarte's row");
  const g::ClassRule* d = g::RuleOf(0x821E2C68);
  CHECK(d && d->why == g::Why::kOk && d->boss_open && d->extras_held && d->net_to == 0xFC4C && d->net_from == 0xFC44 &&
            std::string(d->name) == "death",
        "Death's row");
  CHECK(!d->intro_at && !a->net_to && !a->intro_at, "Death's and Astarte's: no intro, no net point of hers");
  const g::ClassRule* br = g::RuleOf(0x821E1F38);
  CHECK(br && br->why == g::Why::kOk && br->boss_open && br->extras_held && br->net_to == 0xF560 &&
            br->net_from == 0xF3B8 && br->intro_at == 0xF3A4 && std::string(br->name) == "brau",
        "Brauner's row");
  const g::ClassRule* z = g::RuleOf(0x821E55F0);
  CHECK(z && !z->boss_open && !z->extras_held && !z->net_to && !z->intro_at, "a zombie's row");
  f.vtable = 0x821E3ED8;
  CHECK(g::Check(f) == g::Why::kFixed && g::Check(f, true) == g::Why::kOk, "a fixed one, and the author's yes");
  f.vtable = 0x82100000;
  CHECK(g::Check(f) == g::Why::kParts && g::Check(f, true) == g::Why::kParts, "a class not checked");
  const g::ClassRule* o = g::RuleOf(0x821E4AE0);
  CHECK(o && o->points_at == 62376 && o->points_stride == 28 && o->points_skip == 1, "oferia's places");
}

// A floor somewhere below; the solid under the stage's last row is none
static void Below() {
  Map m;
  m.rows = {"........", "........", "..##....", "........", "....----", "........"};
  const g::Body b = Walker();
  CHECK(b.Feet() == 19, "its feet");
  CHECK(g::AboveFloor(b, 40, 8, 96, m), "above a block");
  CHECK(g::AboveFloor(b, 72, 8, 96, m), "above a one-way floor");
  CHECK(!g::AboveFloor(b, 8, 8, 96, m), "above nothing");
  CHECK(g::AboveFloor(b, 8, 8, 0, m), "an unknown stage: not asked");
  CHECK(!g::AboveFloor(b, 40, 60, 96, m), "under the block");
}

// The DLC bosses' rows, by three functions of their module's class; three classes without a record
static void DlcRows() {
  const struct {
    uint32_t a, b, c;
    const char* name;
    g::Why why;
  } rows[] = {{0x1ED0, 0x1FA0, 0x1678, "DLL_Ryukotsu", g::Why::kOk},   {0x00D0, 0x22C0, 0x18C0, "DLL_Region", g::Why::kOk},
              {0x1F78, 0x2530, 0x1898, "DLL_PsBeel", g::Why::kFixed},  {0x1E40, 0x2268, 0x1830, "DLL_FcDracula", g::Why::kOk},
              {0x1540, 0x1558, 0x1540, "DLL_FcDraPet", g::Why::kParts}, {0x1700, 0x1700, 0x1EA8, "DLL_FCmedusa", g::Why::kOk}};
  for (const auto& r : rows) {
    // (as the official module lies, and a copy of it in a slot of its own)
    for (uint32_t base : {0x8BF10000u, 0x86010000u}) {
      const g::ClassRule* c = g::DlcRuleOf(base | r.a, base | r.b, base | r.c);
      CHECK(c && std::string(c->name) == r.name && c->why == r.why && c->boss_open && c->dlc && c->vtable == 0x821E1960, r.name);
    }
    CHECK(!g::DlcRuleOf(r.a + 4, r.b, r.c) && !g::DlcRuleOf(r.a, r.b + 4, r.c) && !g::DlcRuleOf(r.a, r.b, r.c + 4), "all three count");
  }
  CHECK(!g::DlcRuleOf(0x884119B0, 0x88417178, 0x88417178), "the zombie: the stand-in's row");
  g::EnemyFacts f;
  f.vtable = 0x821E1960, f.boss = true, f.started = f.body = true;
  CHECK(g::Check(f) == g::Why::kBoss, "a DLC enemy with the boss byte and no row");
  f.rule = g::DlcRuleOf(0x1ED0, 0x1FA0, 0x1678);
  CHECK(g::Check(f) == g::Why::kOk, "a DLC boss with one");
  f.rule = g::DlcRuleOf(0x1F78, 0x2530, 0x1898);
  CHECK(g::Check(f) == g::Why::kFixed && g::Check(f, true) == g::Why::kOk, "Beelzebub: only when the author allows it");
  f.allow = g::Allow::kYes;
  CHECK(g::Check(f) == g::Why::kOk, "the author's yes");
  const g::ClassRule *mum = g::RuleOf(0x821E4910), *med = g::RuleOf(0x821E3288), *bomb = g::RuleOf(0x821E31D8);
  CHECK(mum && mum->why == g::Why::kOk && mum->busy_at == 62396, "the mummy");
  CHECK(med && med->why == g::Why::kOk && med->boss_open && bomb && bomb->why == g::Why::kOk, "the Medusa flyer, Menace's bomb");
  CHECK(!g::RuleOf(0x821E4450) && !g::RuleOf(0x821E43A0), "the Bone Pillar and its segments: parts");
}

// A cave in cells of 16 px: its floor's first row 160 from column 2 to 21, a pit at column 22, a ceiling over row 48,
// a wall left of column 2
struct Cave : g::Probe {
  int wall_r = 1 << 20;
  bool Solid(int x, int y) const {
    if (y < 48 || x < 32 || x >= wall_r) return true;
    return y >= 160 && x < 22 * 16;
  }
  int Floor(int x, int y) override {
    int up = 0;
    while (up < 400 && Solid(x, y - up) && y - up >= 0) up++;
    return -up;
  }
  int Ceiling(int x, int y) override {
    int down = 0;
    while (down < 400 && Solid(x, y + down)) down++;
    return down;
  }
  int WallLeft(int x, int y) override { return Solid(x, y) ? 1 : 0; }
  int WallRight(int x, int y) override { return Solid(x, y) ? -1 : 0; }
};
static void Rooms() {
  Cave c;
  int row = 0;
  CHECK(g::StandRow(100, 60, 800, c, &row) && row == 159, "the row over the floor, from the air");
  CHECK(g::StandRow(100, 159, 800, c, &row) && row == 159 && g::StandRow(100, 160, 800, c, &row) && row == 159, "standing on it");
  CHECK(!g::StandRow(360, 60, 800, c, &row), "over the pit: none");
  g::Room r;
  CHECK(g::RoomAt(100, 100, 1600, 800, c, &r) && r.floor == 159 && r.top == 48 && r.left == 32 && r.right == 22 * 16 - 1,
        "the room: wall to pit");
  c.wall_r = 200;
  CHECK(g::RoomAt(100, 100, 1600, 800, c, &r) && r.left == 32 && r.right == 191, "to the wall on the right, in whole cells");
  c.wall_r = 96;
  CHECK(g::RoomAt(60, 100, 1600, 800, c, &r) && r.Cells() == 4 && r.left == 32 && r.right == 95, "a narrow one");
  c.wall_r = 48;
  CHECK(g::RoomAt(40, 100, 1600, 800, c, &r) && r.Cells() == 1 && r.left == 32, "at least the cell he is in");
  c.wall_r = 1 << 20;
  CHECK(!g::RoomAt(360, 60, 1600, 800, c, &r), "no floor");
  CHECK(g::RoomAt(100, 100, 256, 800, c, &r) && r.right == 255, "the stage's edge");
}
static void Homes() {
  g::Clear();
  g::Point p;
  g::PutDown(1, 10), g::SetHome(2, 10, {1, 1});
  CHECK(!g::HomeOf(1, 10, &p) && !g::HomeOf(2, 10, &p), "none yet");
  g::SetHome(1, 10, {5, 6}), g::PutDown(1, 10);
  CHECK(g::HomeOf(1, 10, &p) && p.x == 5 && p.y == 6 && g::TakePutDown(1, 10), "kept over the next one");
  g::DropPutDown(1, 11);
  CHECK(g::WasPutDown(1, 10), "another object");
  g::DropPutDown(1, 10);
  CHECK(!g::WasPutDown(1, 10) && !g::AnyPutDown() && !g::HomeOf(1, 10, &p), "forgotten");
}

static void PutDowns() {
  g::Clear();
  CHECK(!g::TakePutDown(1, 10), "never put down");
  g::PutDown(1, 10), g::PutDown(1, 10);
  CHECK(g::TakePutDown(1, 10) && !g::TakePutDown(1, 10) && g::WasPutDown(1, 10), "taken once, still put down");
  g::PutDown(1, 10);
  CHECK(g::TakePutDown(1, 10) && !g::TakePutDown(1, 11), "again after the next grab; not another one's");
  g::KeepPutDown([](uint32_t enemy, uint32_t) { return enemy != 1; });
  CHECK(!g::AnyPutDown(), "gone");
}

static void Table() {
  g::Clear();
  CHECK(!g::Any(), "empty");
  CHECK(g::Hold(Enemy(1, 10)) == g::Why::kOk && g::Any(), "held");
  CHECK(g::Hold(Enemy(1, 11)) == g::Why::kHeld, "another player wants it");
  CHECK(g::Hold(Enemy(2, 10)) == g::Why::kHandsFull, "one per player");
  g::Entry e;
  CHECK(g::Copy(1, 0x40000001, &e) && !g::Copy(1, 5, nullptr), "handle and object");
  e.free = false, e.flight.x = 300, e.free_x = 280, e.free_y = 90;
  CHECK(g::Commit(e), "stepped");
  g::ThrowArgs t;
  t.vx = 5000;
  CHECK(g::Throw(10, t) == g::Why::kBadArgs, "too fast");
  t.vx = 600, t.vy = NAN;
  CHECK(g::Throw(10, t) == g::Why::kBadArgs, "not a number");
  t.vy = -120;
  CHECK(g::Throw(11, t) == g::Why::kNotHeld && g::Throw(10, t) == g::Why::kOk, "thrown");
  CHECK(g::OfPlayer(10, &e) && e.state == g::State::kThrown && e.flight.x == 280 && e.flight.y == 90,
        "from the last free spot");
  CHECK(g::Hold(Enemy(2, 10)) == g::Why::kOk, "the hand is free again");
  CHECK(g::OfPlayer(10, &e) && e.enemy == 2 && g::Offset(10, 0, -60) == g::Why::kOk, "the held one first");
  g::Copy(1, 0x40000001, &e);
  CHECK(g::Remove(e.serial, g::End::kWall) && !g::Remove(e.serial, g::End::kWall) && !g::Commit(e), "ends once");
  const std::vector<g::Event> ev = g::TakeEvents();
  CHECK(ev.size() == 4 && ev[1].kind == g::Event::Kind::kThrown && ev[3].kind == g::Event::Kind::kEnd &&
            ev[3].why == g::End::kWall && ev[3].enemy == 1 && ev[3].serial == ev[0].serial, "events");
  g::Copy(2, 0x40000002, &e);
  CHECK(!g::PlayerHit(&e, false) && g::PlayerHit(&e, true) && !g::PlayerHit(&e, true), "the lock's rise");
  e.hold.keep_on_hurt = true, e.hit_lock = false;
  CHECK(!g::PlayerHit(&e, true), "keep_on_hurt");
  g::HoldArgs a;
  a.x = 12, a.y = -40;
  CHECK(g::CarryPoint(a, 100, 200, true).x == 88 && g::CarryPoint(a, 100, 200, false).x == 112, "mirrored");
  g::Clear();
  CHECK(!g::Any() && g::TakeEvents().empty(), "the stage ended");
}

// A hit the game takes when the throw lets it (grab_ports.cpp's way: RefuseHit, the game, HitTaken)
static bool Hit(uint32_t source, uint32_t target) {
  if (g::RefuseHit(source, target)) return false;
  g::HitTaken(source, target);
  return true;
}

static void Strikes() {
  g::Clear();
  CHECK(!g::RefuseHit(77, 5), "no strike of a throw: nothing refused");
  g::Hold(Enemy(1, 10)), g::Throw(10, {}), g::Hold(Enemy(2, 10));
  g::Entry e;
  g::Copy(1, 0x40000001, &e);
  e.thrown.target_damage = 5;
  g::Event own;
  own.serial = e.serial, own.enemy = 1, own.player = 10;
  g::NoteFlight(77, e), g::NoteFlight(78, e), g::NoteOwn(79, own);
  g::TakeEvents();
  CHECK(g::RefuseHit(77, 1) && g::RefuseHit(77, 2), "not itself, not a held one");
  CHECK(!g::RefuseHit(77, 5) && !g::RefuseHit(78, 5) && g::TakeEvents().empty(), "offered, not taken: no contact yet");
  CHECK(Hit(77, 5) && !Hit(77, 5) && !Hit(78, 5) && Hit(78, 6), "taken: once per throw");
  CHECK(g::TakeEvents().size() == 2, "two contacts");
  CHECK(!g::RefuseHit(80, 5), "a strike of somebody else");
  g::Remove(e.serial, g::End::kLanded);
  CHECK(g::RefuseHit(79, 5) && !g::RefuseHit(79, 1) && !g::OwnDone(79), "a moment's: its own enemy, after the end too");
  CHECK(Hit(79, 1) && g::OwnDone(79) && !Hit(79, 1) && !g::OwnDone(77), "taken: done, once");
  CHECK(g::RefuseHit(77, 5), "the list lives as long as the strikes");
  g::ForgetStrike(77), g::ForgetStrike(78), g::ForgetStrike(79);
  CHECK(!g::RefuseHit(77, 5) && !g::OwnDone(79), "forgotten");
  g::Clear();
}

static int Count(const std::vector<g::Event>& ev, g::Event::Kind k) {
  int n = 0;
  for (const g::Event& e : ev) n += e.kind == k;
  return n;
}
static const g::Event* First(const std::vector<g::Event>& ev, g::Event::Kind k) {
  for (const g::Event& e : ev)
    if (e.kind == k) return &e;
  return nullptr;
}

// The whole way of a throw as the game side steps it; returns its events
static std::vector<g::Event> Fly(Map& m, const g::ThrowArgs& a, float x, float y, float grab_damage = 0) {
  g::Clear();
  g::Entry e = Enemy(1, 10);
  e.flight.x = x, e.flight.y = y, e.hold.grab_damage = grab_damage;
  CHECK(g::Hold(e) == g::Why::kOk && g::Throw(10, a) == g::Why::kOk, "thrown");
  const float w = 16.0f * m.rows[0].size(), h = 16.0f * m.rows.size();
  for (int i = 0; i < 1000 && g::Copy(1, 0x40000001, &e); i++) {
    const g::Fly r = g::Move(e.flight, Walker(), w, h, 1.0f / 60, m);
    g::Commit(e);
    g::Land(e.serial, e.flight);
    if (r != g::Fly::kFlying) g::Remove(e.serial, r == g::Fly::kLanded ? g::End::kLanded : g::End::kWall);
  }
  return g::TakeEvents();
}

static void Moments() {
  using K = g::Event::Kind;
  Map m;   // a room with a ceiling
  m.rows = {"####################", "#..................#", "#..................#", "#..................#",
            "#..................#", "#..................#", "#..................#", "#..................#",
            "####################"};
  g::ThrowArgs a;
  a.vx = 60, a.vy = -900;
  // nothing set: every moment is told once, without an amount; the landing is the first contact
  std::vector<g::Event> ev = Fly(m, a, 100, 100);
  const g::Event* l = First(ev, K::kLand);
  CHECK(Count(ev, K::kGrabbed) == 1 && Count(ev, K::kThrown) == 1 && Count(ev, K::kLand) == 1 && l &&
            l->surface == g::Surface::kCeiling && l->damage == 0 && ev[0].damage == 0, "no amounts");
  // each has its own; a surface without one is no landing
  a.throw_damage = 7, a.land_damage = {60, 90, 0};
  ev = Fly(m, a, 100, 100, 5);
  l = First(ev, K::kLand);
  CHECK(First(ev, K::kGrabbed)->damage == 5 && First(ev, K::kThrown)->damage == 7, "the grab's and the throw's");
  CHECK(Count(ev, K::kLand) == 1 && l && l->surface == g::Surface::kFloor && l->damage == 60, "past the ceiling: the floor");
  a.land_damage = {60, 90, 30};
  ev = Fly(m, a, 100, 100);
  l = First(ev, K::kLand);
  CHECK(Count(ev, K::kLand) == 1 && l && l->surface == g::Surface::kCeiling && l->damage == 30, "the ceiling, then no more");
  // a bounce, then the other wall or the floor: once
  a.vx = 900, a.vy = 0, a.gravity = 0, a.bounce = 0.8f;
  ev = Fly(m, a, 100, 60);
  l = First(ev, K::kLand);
  CHECK(Count(ev, K::kLand) == 1 && l && l->surface == g::Surface::kWall && l->damage == 90, "two walls, one landing");
  a.land_damage = {60, 0, 0}, a.gravity = 1;
  ev = Fly(m, a, 100, 60);
  l = First(ev, K::kLand);
  CHECK(Count(ev, K::kLand) == 1 && l && l->surface == g::Surface::kFloor, "off the wall, then the floor");
  // a fall out of the stage and the time are none
  Map p;
  p.rows = {"......", "......", "......", "......", "......", "......"};
  CHECK(Count(Fly(p, {}, 48, 40), K::kLand) == 0, "out of the stage");
  a = {};
  a.vx = 10, a.gravity = 0, a.time = 0.2f, a.land_damage = {1, 1, 1};
  CHECK(Count(Fly(m, a, 100, 60), K::kLand) == 0, "the time");
  // amounts that are none
  a.land_damage = {0, -1, 0};
  g::HoldArgs ha;
  ha.grab_damage = NAN;
  CHECK(!g::Valid(a) && !g::Valid(ha), "bad amounts");

  // enemies it hits: both hurt, once per enemy
  g::Clear();
  g::Hold(Enemy(1, 10));
  a = {};
  a.hit_damage = 20, a.target_damage = 40;
  g::Entry e;
  g::Copy(1, 0x40000001, &e);
  CHECK(!g::NoteFlight(77, e), "a held one has no flight");
  g::Throw(10, a), g::Copy(1, 0x40000001, &e);
  g::NoteFlight(77, e), g::TakeEvents();
  CHECK(Hit(77, 5) && Hit(77, 6) && !Hit(77, 5), "two in one frame");
  ev = g::TakeEvents();
  CHECK(ev.size() == 2 && ev[0].kind == K::kThrowHit && ev[0].target == 5 && ev[1].target == 6 && ev[0].damage == 20 &&
            ev[1].damage == 20 && ev[0].enemy == 1, "itself once for each");
  CHECK(!g::TakeStop(e.serial), "through them");
  g::NoteOwn(80, ev[0]), g::NoteOwn(81, ev[1]);
  CHECK(Hit(80, 1) && Hit(81, 1) && !Hit(80, 1) && !Hit(81, 6), "and both reach it in flight");
  // no amount for the others: the contact counts, the hit does not; an enemy as a wall
  // an enemy is a wall to it only once it took the hit
  g::Clear();
  g::Hold(Enemy(1, 10));
  a.through = false;
  g::Throw(10, a), g::Copy(1, 0x40000001, &e), g::NoteFlight(77, e);
  CHECK(!g::RefuseHit(77, 5) && !g::TakeStop(e.serial) && Hit(77, 5) && g::TakeStop(e.serial), "stopped by a hit that was taken");
  g::Clear();
  g::Hold(Enemy(1, 10));
  a.target_damage = 0, a.through = false, a.bounce = 0.5f, a.vx = 400;
  g::Throw(10, a), g::Copy(1, 0x40000001, &e);
  g::NoteFlight(77, e), g::TakeEvents();
  CHECK(g::RefuseHit(77, 5) && g::RefuseHit(77, 5) && g::TakeEvents().size() == 1, "told once, the target unhurt");
  CHECK(g::Commit(e) && g::TakeStop(e.serial) && !g::TakeStop(e.serial), "a step under way does not lose the stop");
  CHECK(!g::StopOnHit(e.flight) && e.flight.vx == -200 && g::StopOnHit(e.flight), "one bounce, then the end");
  g::Clear();
}

static void Mover() {
  Map m;
  m.rows = {"................................", "................................", "................................",
            "................................", "................................", "................................",
            "...........................#####", "...........................#####", "...........................#####",
            "################################"};
  const g::Body b = Walker();
  for (const float dt : {1.0f / 30, 1.0f / 60, 1.0f / 144}) {
    g::Flight f;
    f.x = 60, f.y = 123, f.vx = 200, f.vy = -120;
    bool free = true;
    CHECK(Run(f, m, dt, &free) == g::Fly::kLanded && free && std::fabs(f.y - 123) <= 2, "an arc lands on the floor");
    g::Flight w;
    w.x = 60, w.y = 122, w.vx = 1200, w.gravity = 0;
    CHECK(Run(w, m, dt, &free) == g::Fly::kWall && free && w.x > 415 && w.x <= 422, "flat and fast into a wall: flush");
    g::Flight c;
    c.x = 60, c.y = 60, c.vx = 1, c.vy = -900, c.gravity = 1;
    CHECK(Run(c, m, dt, &free) == g::Fly::kLanded && free, "up to the stage's top and down again");
    g::Flight l;
    l.x = 60, l.y = 60, l.vx = -900, l.gravity = 0;
    CHECK(Run(l, m, dt, &free) == g::Fly::kWall && free && l.x < 14, "the stage's left edge");
  }
  g::Flight bo;
  bo.x = 300, bo.y = 60, bo.vx = 900, bo.gravity = 0, bo.bounce = 0.5f, bo.time_left = 3;
  CHECK(Run(bo, m) == g::Fly::kWall && bo.bounced && bo.vx == -450 && bo.x < 14, "one bounce, then the other wall");
  g::Flight ti;
  ti.x = 60, ti.y = 60, ti.vx = 10, ti.gravity = 0, ti.time_left = 0.5f;
  CHECK(Run(ti, m) == g::Fly::kTime, "the time");
  CHECK(!g::BodyFree(b, 440, 123, m) && g::BodyFree(b, 60, 123, m) && g::BodyFree(b, 60, 125, m), "free spots");
  // a one-way floor: from below through it, from above onto it
  Map o;
  o.rows = {"..........", "..........", "..........", "..........", "..........", "----------",
            "..........", "..........", "..........", "..........", "##########"};
  g::Flight up;
  up.x = 60, up.y = 139, up.vy = -420;
  CHECK(Run(up, o) == g::Fly::kLanded && std::fabs(up.y - 59) <= 2, "up through a one-way floor, then onto it");
  // up a slope
  Map s;
  s.rows = {"................", "................", "................", "................", "................",
            "........../#####", "........./######", "......../#######", "################"};
  g::Flight sl;
  sl.x = 40, sl.y = 106, sl.vx = 300, sl.gravity = 0;
  bool free = true;
  const g::Fly r = Run(sl, s, 1.0f / 60, &free);
  CHECK(free && (r == g::Fly::kWall) && sl.y < 64, "flat into a slope: up along it to the stage's right edge");
  // no floor: the stage's bottom
  Map p;
  p.rows = {"......", "......", "......", "......", "......", "......"};
  g::Flight pi;
  pi.x = 48, pi.y = 40;
  CHECK(Run(pi, p) == g::Fly::kPit, "below the stage");
  g::Flight nan;
  nan.x = 48, nan.y = 40, nan.gravity = 0;
  CHECK(g::Move(nan, b, 96, 96, NAN, p) == g::Fly::kFlying && nan.x == 48, "a frame time that is no number");
}

static void Threads() {
  g::Clear();
  for (uint32_t i = 1; i <= 4; i++) g::Hold(Enemy(i, 100 + i));
  std::vector<std::thread> ts;
  for (uint32_t i = 1; i <= 4; i++)
    ts.emplace_back([i] {
      for (int k = 0; k < 20000; k++) {
        g::Entry e;
        if (!g::Copy(i, 0x40000000 + i, &e)) return;
        e.flight.x += 1;
        g::Commit(e);
        g::Has(5);
      }
    });
  for (std::thread& t : ts) t.join();
  for (const g::Entry& e : g::All()) CHECK(e.flight.x == 20100, "each worker steps its own entry");
  g::Clear();
}

// Online: a grab that waits says and does nothing before Confirm; a copy never hurts; the news for the other PCs
static void Online() {
  using K = g::Event::Kind;
  using N = g::NetEvent::Kind;
  g::Clear(), g::TakeEvents();
  g::ThrowArgs t;
  t.vx = 100, t.throw_damage = 2, t.hit_damage = 3, t.target_damage = 4, t.land_damage = {5, 5, 5};
  uint32_t s = 0;
  g::Entry e = Enemy(1, 10), got;
  e.hold.grab_damage = 9;
  CHECK(g::Hold(e) == g::Why::kOk && g::TakeNetEvents().empty(), "offline: no news");
  g::Clear(), g::NetNews(true);

  e.pending = true;
  CHECK(g::Hold(e, &s) == g::Why::kOk && s && g::TakeEvents().empty(), "waiting: no event");
  CHECK(g::Throw(10, t) == g::Why::kOk && g::TakeEvents().empty() && g::TakeNetEvents().empty(), "its throw waits");
  CHECK(g::OfPlayer(10, &got) && got.state == g::State::kHeld && got.pending && got.queued, "still held");
  CHECK(!g::NoteFlight(50, got), "no strike of a throw that waits");
  CHECK(g::Confirm(s) && !g::Confirm(s), "it counts, once");
  auto ev = g::TakeEvents();
  CHECK(ev.size() == 2 && ev[0].kind == K::kGrabbed && ev[0].damage == 9 && ev[1].kind == K::kThrown && ev[1].damage == 2 &&
            !ev[0].remote, "the grab, then the throw, each with its damage");
  auto news = g::TakeNetEvents();
  CHECK(news.size() == 1 && news[0].kind == N::kFlight && news[0].entry.flight.vx == 100, "news: the flight");
  g::Flight f;
  f.Touch(g::Surface::kWall);
  g::Land(s, f), g::Land(s, f), g::Remove(s, g::End::kWall);
  news = g::TakeNetEvents();
  CHECK(news.size() == 2 && news[0].kind == N::kLand && news[0].surface == g::Surface::kWall && news[1].kind == N::kEnd &&
            news[1].why == g::End::kWall, "news: the landing once, the end");
  g::TakeEvents();
  CHECK(g::Hold(e, &s) == g::Why::kOk && g::Remove(s, g::End::kTaken), "denied");
  ev = g::TakeEvents();
  CHECK(ev.size() == 1 && ev[0].kind == K::kEnd && ev[0].damage == 0 && !g::Confirm(s), "only its end is told");
  g::TakeNetEvents();

  g::Entry c = Enemy(2, 20);
  c.remote = true;
  uint32_t c1 = 0, c2 = 0;
  CHECK(g::Hold(c, &c1) == g::Why::kOk, "a copy");
  c.enemy = 3, c.obj += 0x1000;
  CHECK(g::Hold(c, &c2) == g::Why::kOk, "a second one of the same player (the first's end is on its way)");
  g::HoldArgs h;
  h.x = 7, h.grab_damage = 5;
  CHECK(g::MoveCopy(c1, h) && g::OfSerial(c1, &got) && got.hold.x == 7 && got.hold.grab_damage == 0, "moved");
  f = {}, f.vx = 50;
  CHECK(g::ThrowCopy(c1, f, true) && g::ThrowCopy(c1, f, true) && g::OfSerial(c1, &got), "thrown, and turned");
  CHECK(!g::NoteFlight(51, got), "a copy makes no strike");
  f.Touch(g::Surface::kFloor), g::Land(c1, f);
  CHECK(g::LandCopy(c1, g::Surface::kCeiling) && g::LandCopy(c1, g::Surface::kCeiling), "its landing is the holder's");
  CHECK(g::PutCopy(c1, 5, 6) && g::Remove(c1, g::End::kLanded), "put down");
  ev = g::TakeEvents();
  CHECK(ev.size() == 5 && ev[2].kind == K::kThrown && ev[3].kind == K::kLand && ev[3].surface == g::Surface::kCeiling &&
            ev[4].kind == K::kEnd, "each event once");
  for (const g::Event& x : ev) CHECK(x.remote && x.damage == 0 && !g::NoteOwn(52, x), "a copy's event never hurts");
  CHECK(g::TakeNetEvents().empty(), "no news of a copy");
  CHECK(g::Hold(Enemy(4, 10), &s) == g::Why::kOk && !g::MoveCopy(s, h) && !g::ThrowCopy(s, f, true) && !g::PutCopy(s, 0, 0) &&
            !g::LandCopy(s, g::Surface::kWall), "this PC's own is no copy");
  g::Clear(), g::NetNews(false);
}

int main() {
  Rules();
  Below();
  PutDowns();
  DlcRows();
  Rooms();
  Homes();
  Table();
  Strikes();
  Moments();
  Online();
  Mover();
  Threads();
  if (g_fail) return std::printf("test_grab: %d FAILED\n", g_fail), 1;
  std::printf("test_grab: OK\n");
  return 0;
}
