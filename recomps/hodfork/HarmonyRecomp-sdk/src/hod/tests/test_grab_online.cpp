// openhod: grabbed and thrown enemies online, the game side (src/online/game/grabsync_game.cpp) over the real rules
// (grabsync.cpp), grab table (grab.cpp) and owner table (owners.cpp). The game, the side channel and the member map are
// the test's. One process is one PC, so a play of three PCs runs once per PC, with what the others sent it.
//
// The rules between several PCs are src/online/tests/test_grabsync.cpp's; here: when a grab is refused, a member without
// grabs, what a stage keeps, whose PC makes the strikes of a throw, and the locks.
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "../../online/game/desync.h"
#include "../../online/game/grabsync.h"
#include "../../online/game/grabsync_game.h"
#include "../../online/game/members.h"
#include "../../online/game/netframe.h"
#include "../../online/game/owners.h"
#include "../../online/game/room.h"
#include "../../online/game/side.h"
#include "../grab/grab_game.h"

namespace gr = hod::grab;
namespace gs = online::game::grabsync;
namespace own = online::game::owners;
using gr::End;
using gr::Why;

static int g_fails = 0;
#define EXPECT(c)                                              \
  do {                                                         \
    if (!(c)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); \
      ++g_fails;                                               \
    }                                                          \
  } while (0)

constexpr uint32_t A = 0x0A000001, B = 0x0A000002, C = 0x0A000003;   // A is the host
constexpr uint16_t kX = 7, kT = 8;                                   // the thrown enemy and the one it hits

struct Sent {
  uint32_t to = 0;
  std::vector<uint8_t> wire;
};
// The PC this process is
static uint32_t g_me = A;
static bool g_all = true, g_ready = true;   // every member has the capability; the net frame and the owners run
static uint32_t g_seed = 0, g_now = 1000;
static std::set<uint32_t> g_here;
static uint32_t g_host = A;
static std::set<uint32_t> g_whole;     // the stage's things that are not broken (handle 0x900 + index)
static std::vector<Sent> g_sent;
static std::vector<own::Own> g_owns;
static std::mutex g_owners_mu;   // (as the desync check's)
static own::Owners g_owners;
static std::set<uint32_t> g_fixed;     // (handles) they belong to their spot
static std::set<uint16_t> g_enemies;   // in the stage (handle 0x100 + net id)
static std::map<uint16_t, std::pair<float, float>> g_put;
static std::atomic<const gr::Net*> g_net{nullptr};
static std::vector<std::string> g_log;

struct Broke {
  uint32_t index;
  float x, y;
};
static std::vector<Broke> g_broke;

static uint32_t HandleOf(uint16_t net_id) { return 0x100u + net_id; }
static uint32_t PlayerOf(uint32_t member) { return 0x10000u | (member & 0xFF); }

namespace online::side {
bool Send(Lane lane, uint32_t dst, const void* data, size_t size) {
  EXPECT(lane == Lane::kReliable);
  const auto* p = static_cast<const uint8_t*>(data);
  g_sent.push_back({dst, {p, p + size}});
  return true;
}
}  // namespace side
namespace online::game {
bool RoomHas(const std::string& name, uint16_t version) {
  return g_all && name == gs::kCapability && version == gs::kCapabilityVersion;
}
namespace grabsync::test {
void LogSink(const std::string& s) { g_log.push_back(s); }
}  // namespace grabsync::test
namespace members {
bool ByVaddr(uint32_t vaddr, Member* out) {
  out->vaddr = vaddr;
  return g_here.count(vaddr) != 0;
}
bool Local(Member* out) { return ByVaddr(g_me, out); }
bool Host(Member* out) { return ByVaddr(g_host, out); }
}  // namespace members
namespace netframe {
uint32_t Now() { return g_now; }
}  // namespace netframe
namespace desync {
bool Ready() {
  std::lock_guard lock(g_owners_mu);
  return g_ready;
}
uint32_t StageSeed() { return g_seed; }
bool OwnerInfo(uint16_t id, uint8_t gen, uint32_t* owner, uint16_t* epoch) {
  std::lock_guard lock(g_owners_mu);
  return g_owners.Info(id, gen, owner, epoch);
}
bool GiveEnemy(uint16_t id, uint8_t gen, uint32_t member) {
  std::lock_guard lock(g_owners_mu);
  own::Own o;
  if (!g_owners.Give(g_me, id, gen, member, &o)) return false;
  g_owns.push_back(o);
  return true;
}
bool EnemyByNetId(uint16_t id, EnemyRef* out) {
  if (!g_enemies.count(id)) return false;
  *out = EnemyRef{HandleOf(id), 0x40000000u + id, id, 0, true};
  return true;
}
bool EnemyByHandle(uint32_t handle, EnemyRef* out) { return EnemyByNetId(static_cast<uint16_t>(handle - 0x100), out); }
uint32_t PlayerHandleOf(uint32_t member) { return g_here.count(member) ? PlayerOf(member) : 0; }
}  // namespace desync
}  // namespace online::game

// grab_game.cpp's part, without a game
namespace hod::grab {
void SetNet(const Net* net) { NetNews(net != nullptr), g_net = net; }
Why CheckForOther(uint32_t enemy) { return CheckEnemy(enemy, true); }
Why CheckEnemy(uint32_t enemy, bool allow_fixed) {
  return Has(enemy) ? Why::kHeld : g_fixed.count(enemy) && !allow_fixed ? Why::kFixed : Why::kOk;
}
uint32_t HoldCopy(uint32_t player, uint32_t enemy, const HoldArgs& a) {
  Entry e;
  e.enemy = enemy, e.obj = 0x40000000u + enemy - 0x100, e.player = player, e.hold = a, e.remote = true;
  uint32_t serial = 0;
  return Hold(e, &serial) == Why::kOk ? serial : 0;
}
void EndGrab(uint32_t serial, End why) {
  Entry e;
  if (OfSerial(serial, &e) && e.thing) {
    if (Remove(serial, why) && Breaks(e, why)) g_whole.erase(e.enemy - 0x900), g_broke.push_back({e.enemy - 0x900, e.flight.x, e.flight.y});
    return;
  }
  if (OfSerial(serial, &e) && Remove(serial, why)) g_put[static_cast<uint16_t>(e.enemy - 0x100)] = {e.flight.x, e.flight.y};
}
bool ThingOfIndex(uint32_t index, Thing* out) {
  if (!g_whole.count(index)) return false;
  *out = Thing{};
  out->index = index, out->handle = 0x900 + index, out->obj = 0x50000000u + index;
  out->why = Has(out->handle) ? Why::kHeld : Why::kOk;
  return true;
}
uint32_t HoldThingCopy(uint32_t player, uint32_t index, const HoldArgs& a) {
  Thing t;
  if (!ThingOfIndex(index, &t) || t.why != Why::kOk) return 0;
  Entry e;
  e.enemy = t.handle, e.obj = t.obj, e.player = player, e.hold = a, e.remote = true, e.thing = true;
  uint32_t serial = 0;
  return Hold(e, &serial) == Why::kOk ? serial : 0;
}
void BreakThing(uint32_t index, float x, float y) { g_whole.erase(index), g_broke.push_back({index, x, y}); }
void PlaceEnemy(uint32_t enemy, float x, float y) { g_put[static_cast<uint16_t>(enemy - 0x100)] = {x, y}; }
}  // namespace hod::grab

// This PC's player grabs, as GrabEnemy does it online
static Why Grab(uint16_t id, uint32_t* serial = nullptr) {
  const gr::Net* net = g_net;
  if (!net) return Why::kOnline;
  if (const Why w = net->may(HandleOf(id)); w != Why::kOk) return w;
  gr::Entry e;
  e.enemy = HandleOf(id), e.obj = 0x40000000u + id, e.player = PlayerOf(g_me), e.pending = true;
  e.hold.y = -64, e.hold.grab_damage = 1, e.flight.x = 100, e.flight.y = 100;
  uint32_t s = 0;
  const Why w = gr::Hold(e, &s);
  if (w == Why::kOk) net->held(s, e.enemy);
  if (serial) *serial = s;
  return w;
}
static gr::ThrowArgs Args() {
  gr::ThrowArgs t;
  t.vx = 600, t.vy = -120, t.throw_damage = 2, t.land_damage = {3, 4, 5}, t.hit_damage = 6, t.target_damage = 7;
  return t;
}
static std::vector<gs::Msg> Kinds(gs::What what) {
  std::vector<gs::Msg> out;
  gs::Msg m;
  for (const Sent& s : g_sent)
    if (gs::Decode(s.wire.data(), s.wire.size(), &m) && m.what == what) out.push_back(m);
  return out;
}

static void Frames(int n, bool r1 = true) {
  while (n-- > 0) g_now++, gs::Update(r1);
}
static void NewStage(uint32_t seed) {
  gr::Clear(), gs::StageEnter();
  g_seed = seed, g_put.clear(), g_enemies = {kX, kT};
  std::lock_guard lock(g_owners_mu);
  g_owners.Reset(A);
}
static void Start(uint32_t me, uint32_t seed = 5) {
  g_me = me, g_all = g_ready = true, g_here = {A, B, C};
  NewStage(seed);
  Frames(1);
  g_sent.clear(), g_owns.clear();
}

// ---- when a grab is refused
static void Refused() {
  Start(A);
  EXPECT(g_net.load()->may(HandleOf(kX)) == Why::kOk);
  g_all = false;   // a player whose build has no grab
  EXPECT(Grab(kX) == Why::kOnline && !gr::Any());
  g_all = true, g_ready = false;
  EXPECT(Grab(kX) == Why::kOnline);
  g_ready = true, g_enemies.erase(kX);
  EXPECT(Grab(kX) == Why::kInactive);   // (spawned this frame: no net id seen yet)
  Start(A);
  EXPECT(Grab(kX) == Why::kOk && Grab(kX) == Why::kHeld);
  EXPECT(gs::Known(kX) && !gs::Known(kT));
  NewStage(0);   // the next stage's seed is not here yet
  Frames(3);
  EXPECT(Grab(kX) == Why::kOnline && !gs::Known(kX));
  g_seed = 6, Frames(1, false);   // (and R1 is not on yet)
  EXPECT(Grab(kX) == Why::kOnline);
  Frames(1);
  EXPECT(Grab(kX) == Why::kOk);
}

// ---- a player whose build has no grab comes while enemies are held and thrown here
static void OldBuildJoins() {
  for (const bool thrown : {false, true})
    for (const bool r1 : {true, false}) {   // (an older one still, without R1)
      Start(B);
      {
        std::lock_guard lock(g_owners_mu);
        g_owners.Apply(own::Own{kX, 0, 1, B, own::kHandoff, 0, 0});
      }
      EXPECT(Grab(kX) == Why::kOk);
      if (thrown) EXPECT(gr::Throw(PlayerOf(B), Args()) == Why::kOk);
      gs::Msg hold;   // and A holds the other one
      hold.what = gs::What::kHold, hold.seed = 5, hold.net_id = kT, hold.grab = 3;
      const auto w = gs::Encode(hold);
      gs::OnMessage(A, w.data(), w.size());
      Frames(2);
      EXPECT(gr::All().size() == 2 && gs::Known(kX) && gs::Known(kT));
      gr::TakeEvents();
      gs::OnMessage(A, w.data(), w.size());
      g_all = false, Frames(1, r1);
      EXPECT(!gr::Any());
      int ends = 0;
      for (const gr::Event& e : gr::TakeEvents()) ends += e.kind == gr::Event::Kind::kEnd && e.why == End::kReleased;
      EXPECT(ends == 2);
      Frames(2, r1);
      EXPECT(Kinds(gs::What::kEnd).size() == 1 && Kinds(gs::What::kEnd)[0].net_id == kX);
      EXPECT(!gs::Known(kX) && !gs::Known(kT) && Grab(kX) == Why::kOnline);
      g_all = true, Frames(1);   // it left again
      EXPECT(Grab(kT) == Why::kOk && Grab(kX) == Why::kHandsFull);
    }
  // (a build without grabs reads the messages as nothing it knows: OWN's and the fingerprint's kinds are not theirs)
  gs::Msg m;
  m.grab = 1;
  const auto w = gs::Encode(m);
  own::Own o;
  EXPECT(!own::Decode(w.data(), w.size(), &o, nullptr) && own::KindOf(w.data(), w.size()) != 0);
}

// ---- what a stage keeps: a member that loaded faster has grabbed already; what is left of the old one
static void Stages() {
  Start(C);
  gs::Msg m;
  m.what = gs::What::kHold, m.net_id = kX, m.grab = 9;
  const auto put = [&](uint32_t seed) {
    m.seed = seed;
    const auto w = gs::Encode(m);
    gs::OnMessage(A, w.data(), w.size());
  };
  NewStage(0);
  put(5), m.net_id = kT, m.grab = 10, put(8);
  Frames(5);
  EXPECT(!gr::Any());
  g_seed = 8, Frames(2);
  EXPECT(!gs::Known(kX) && gs::Known(kT) && gr::All().size() == 1 && gr::All()[0].remote);
  put(7);   // (late, of a stage that is over)
  Frames(1);
  EXPECT(gr::All().size() == 1);
  // A is in the next stage already and grabs there, this PC still plays the old one
  m.net_id = kX, m.grab = 11, put(9);
  m.what = gs::What::kThrow, m.flight.x = 300, m.flight.vx = 500, put(9);
  m.what = gs::What::kHold, Frames(3);
  EXPECT(gr::All().size() == 1 && !gs::Known(kX));
  NewStage(0), Frames(2);
  EXPECT(!gr::Any());
  g_seed = 9, Frames(1);
  EXPECT(gr::All().size() == 1 && gr::All()[0].enemy == HandleOf(kX) && gr::All()[0].state == gr::State::kThrown);
  NewStage(10), Frames(2);   // (and nothing of it comes again)
  EXPECT(!gr::Any() && !gs::Known(kX));
  // The host's number of this stage comes after its first frames: the old one's is not kept
  NewStage(10), Frames(1);
  EXPECT(Grab(kX) == Why::kOk);
  m.net_id = kT, m.grab = 12, put(12), Frames(1);
  EXPECT(!gs::Known(kT));
  g_seed = 12, Frames(2);
  EXPECT(!gs::Known(kX) && gs::Known(kT) && gr::All().size() == 1 && gr::All()[0].remote);
  // ... also when the message was here before this stage began
  put(13), NewStage(12), Frames(3);
  EXPECT(!gr::Any());
  g_seed = 13, Frames(2);
  EXPECT(gs::Known(kT) && gr::All().size() == 1 && gr::All()[0].remote);
  // Asked for an enemy that belongs to its spot: the asker's author allowed it, the owner gives it
  Start(A);
  g_fixed = {HandleOf(kX)};
  gs::Msg r;
  r.seed = 5, r.net_id = kX, r.grab = 1;
  const auto w = gs::Encode(r);
  gs::OnMessage(B, w.data(), w.size()), Frames(1);
  EXPECT(g_owns.size() == 1 && g_owns[0].owner == B && g_sent.empty());
  g_fixed.clear();
  const uint8_t junk[] = {1, gs::kKindGrab, 0, 0};
  gs::OnMessage(A, junk, sizeof junk), gs::OnMessage(A, nullptr, 0);
  Frames(1);
  EXPECT(!gr::Any() && g_owns.size() == 1 && g_sent.empty());
}

// ---- the holder drops out
static void HolderLeaves() {
  for (const bool thrown : {false, true}) {
    Start(C);
    gs::Msg m;
    m.what = gs::What::kHold, m.seed = 5, m.net_id = kX, m.grab = 9, m.epoch = 1;
    const auto send = [&] {
      const auto w = gs::Encode(m);
      gs::OnMessage(B, w.data(), w.size());
    };
    send();
    if (thrown) m.what = gs::What::kThrow, m.flight.x = 300, m.flight.vx = 500, send();
    Frames(3);
    EXPECT(gr::All().size() == 1 && (gr::All()[0].state == gr::State::kThrown) == thrown);
    gr::TakeEvents();
    g_here.erase(B), Frames(1);
    const auto events = gr::TakeEvents();
    EXPECT(!gr::Any() && !gs::Known(kX) && events.size() == 1 && events[0].why == End::kLeft && events[0].damage == 0);
    send(), Frames(1);   // (its last message comes after it left)
    EXPECT(!gr::Any() && !gs::Known(kX) && g_sent.empty());
    EXPECT(Grab(kX) == Why::kOk);
  }
}

// ---- B throws X, which A owned, at T, which C owns. Online the game takes an attack's damage on the attacker's PC alone
// (82246DF0 asks 8224E700 whether the source is a player of this PC or belongs to one, +0x930 == 1), which then tells the
// others the amount (type 3); they take it off their own copy. So the damage of a throw is right when exactly one PC,
// the holder's, makes each strike once, whoever owns X and T.
struct Strike {
  uint16_t target;
  float power;
  bool operator==(const Strike&) const = default;
};
// As the scripts' strikes (bh_grab.h): one per moment with damage, and the flight's in each frame, over T all the time
static void Strikes(std::vector<Strike>* out, bool over_t) {
  static uint32_t source = 0x30000;
  for (const gr::Event& e : gr::TakeEvents()) {
    if (e.remote) EXPECT(e.damage == 0);
    if (e.remote || e.damage <= 0) continue;
    const uint32_t s = source++;
    EXPECT(gr::NoteOwn(s, e) && gr::RefuseHit(s, HandleOf(kT)));   // (T is beside it)
    for (int i = 0; i < 3; i++)
      if (!gr::RefuseHit(s, e.enemy)) {
        gr::HitTaken(s, e.enemy);   // (the game took it)
        out->push_back({static_cast<uint16_t>(e.enemy - 0x100), e.damage});
      }
    EXPECT(gr::OwnDone(s));
    gr::ForgetStrike(s);
  }
  for (const gr::Entry& e : gr::All()) {
    if (e.state != gr::State::kThrown) continue;
    const uint32_t s = source++;
    if (!gr::NoteFlight(s, e)) continue;
    EXPECT(gr::RefuseHit(s, HandleOf(kX)));
    if (over_t && !gr::RefuseHit(s, HandleOf(kT))) {
      gr::HitTaken(s, HandleOf(kT));
      out->push_back({kT, e.thrown.target_damage});
    }
    gr::ForgetStrike(s);
  }
}

static void ThirdPlayersEnemy() {
  // C owns T on every PC
  const auto start = [](uint32_t me) {
    Start(me);
    std::lock_guard lock(g_owners_mu);
    g_owners.Apply(own::Own{kT, 0, 1, C, own::kHandoff, 0, 0});
  };
  std::map<uint32_t, std::vector<Strike>> strikes;
  // B, until it has asked
  start(B);
  uint32_t serial = 0;
  EXPECT(Grab(kX, &serial) == Why::kOk);
  EXPECT(gr::Throw(PlayerOf(B), Args()) == Why::kOk);   // (it waits too)
  Frames(5), Strikes(&strikes[B], true);
  EXPECT(strikes[B].empty() && g_sent.size() == 1 && g_sent[0].to == A);
  const std::vector<uint8_t> req = g_sent[0].wire;
  g_sent.clear();
  // ... the owner's answer comes
  {
    std::lock_guard lock(g_owners_mu);
    g_owners.Apply(own::Own{kX, 0, 1, B, own::kHandoff, 0, 0});
  }
  for (int i = 0; i < 30; i++) {
    Frames(1), Strikes(&strikes[B], i > 4);
    if (i == 15) {   // it lands
      gr::Entry e;
      EXPECT(gr::OfSerial(serial, &e));
      e.flight.Touch(gr::Surface::kFloor);
      gr::Land(serial, e.flight), gr::Land(serial, e.flight);
    }
    if (i == 20) gr::EndGrab(serial, End::kLanded);
  }
  const std::vector<Sent> told = g_sent;
  EXPECT(told.size() == 3);   // HOLD, THROW, END

  // A and C, with what B sent. C's own T is under the copy of X all the time
  for (const uint32_t me : {A, C}) {
    start(me);
    if (me == A) {
      gs::OnMessage(B, req.data(), req.size()), Frames(1);
      EXPECT(g_owns.size() == 1 && g_owns[0].owner == B && g_owns[0].net_id == kX);
    } else {
      std::lock_guard lock(g_owners_mu);
      g_owners.Apply(own::Own{kX, 0, 1, B, own::kHandoff, 0, 0});
    }
    for (const Sent& s : told) {
      EXPECT(s.to == online::side::kAll);
      gs::OnMessage(B, s.wire.data(), s.wire.size());
      for (int i = 0; i < 10; i++) Frames(1), Strikes(&strikes[me], true);
    }
    EXPECT(!gr::Any() && !gs::Known(kX) && strikes[me].empty() && g_sent.empty());
    uint32_t owner = 0;
    uint16_t epoch = 0;
    EXPECT(online::game::desync::OwnerInfo(kT, 0, &owner, &epoch) && owner == C);   // (T stays C's)
  }

  // The game's rule: the attacker's PC takes it, each other one adds what it is told
  std::map<uint32_t, std::map<uint16_t, float>> hp;
  for (const uint32_t pc : {A, B, C}) hp[pc] = {{kX, 100.f}, {kT, 100.f}};
  for (const auto& [attacker, list] : strikes)
    for (const Strike& s : list)
      for (auto& [pc, h] : hp) h[s.target] -= s.power;
  for (const uint32_t pc : {A, B, C}) EXPECT(hp[pc][kX] == 100 - (1 + 2 + 3 + 6) && hp[pc][kT] == 100 - 7);
  EXPECT(strikes[B].size() == 5);
}

// ---- a script's question on any thread, while the game thread holds the owner table's lock and asks here (the owners'
// evaluation, the places), and while it runs the rules, which ask the owner table
static void Locks() {
  Start(A);
  std::atomic<bool> over{false};
  std::atomic<int> asked{0};
  std::thread watch([&] {
    for (int i = 0; i < 600 && !over; i++) std::this_thread::sleep_for(std::chrono::milliseconds(100));
    if (over) return;
    std::printf("FAIL: the locks wait for each other\n");
    std::fflush(stdout);
    std::_Exit(1);
  });
  std::vector<std::thread> ask;
  for (int i = 0; i < 4; i++)
    ask.emplace_back([&] {
      while (!over) {
        const Why w = g_net.load()->may(HandleOf(kT));
        EXPECT(w == Why::kOk || w == Why::kHeld);
        asked++;
      }
    });
  while (asked < 100) std::this_thread::yield();
  for (int i = 0; i < 3000; i++) {
    {
      std::lock_guard lock(g_owners_mu);
      gs::Known(kX);
    }
    uint32_t s = 0;
    EXPECT(Grab(kT, &s) == Why::kOk);
    Frames(1);
    gr::EndGrab(s, End::kReleased);
    Frames(1);
  }
  over = true;
  for (auto& t : ask) t.join();
  watch.join();
}

// ---- the game's things (candles ...): their own messages, owners and entries beside the enemies'
static std::vector<gs::Msg> ThingKinds(gs::What what) {
  std::vector<gs::Msg> out;
  gs::Msg m;
  for (const Sent& s : g_sent)
    if (gs::Decode(s.wire.data(), s.wire.size(), &m, gs::kKindThing) && m.what == what) out.push_back(m);
  return out;
}
static uint32_t GrabThing(uint32_t index) {
  const gr::Net* net = g_net;
  EXPECT(net->thing_may(index) == Why::kOk);
  gr::Entry e;
  e.thing = true, e.enemy = 0x900 + index, e.obj = 0x50000000u + index, e.player = PlayerOf(g_me), e.pending = true;
  uint32_t s = 0;
  EXPECT(gr::Hold(e, &s) == Why::kOk);
  net->thing_held(s, index);
  return s;
}
static void Hears(uint32_t from, const gs::Msg& m) {
  const auto w = gs::Encode(m, gs::kKindThing);
  gs::OnMessage(from, w.data(), w.size());
}
static void Things() {
  const auto start = [](uint32_t me) { g_whole = {3, kX, 70000}, g_broke.clear(), g_host = A, Start(me); };
  // the host's own: at once; an enemy with the same number is another one
  start(A);
  EXPECT(g_net.load()->thing_may(70000) == Why::kFixed);   // (no such number on the wire)
  uint32_t s = GrabThing(kX);
  gr::Entry e;
  EXPECT(gr::OfSerial(s, &e) && !e.pending && ThingKinds(gs::What::kHold).size() == 1 && Kinds(gs::What::kHold).empty());
  EXPECT(g_net.load()->thing_may(kX) == Why::kHeld && !gs::Known(kX) && g_net.load()->may(HandleOf(kX)) == Why::kOk);
  gr::Throw(PlayerOf(A), Args()), Frames(1);
  EXPECT(ThingKinds(gs::What::kThrow).size() == 1 && !ThingKinds(gs::What::kThrow)[0].through);
  gr::EndGrab(s, End::kLanded), Frames(1);
  EXPECT(ThingKinds(gs::What::kEnd).size() == 1 && Kinds(gs::What::kEnd).empty() && g_broke.size() == 1 && g_owns.empty());
  // a guest's: it asks the host, waits, and has it with the GIVE; another guest's then goes to him
  start(B), s = GrabThing(3);
  EXPECT(ThingKinds(gs::What::kReq).size() == 1 && g_sent[0].to == A && gr::OfSerial(s, &e) && e.pending);
  gs::Msg give;
  give.what = gs::What::kGive, give.seed = 5, give.net_id = 3, give.grab = B, give.epoch = 1;
  Hears(A, give), Frames(2);
  EXPECT(gr::OfSerial(s, &e) && !e.pending && ThingKinds(gs::What::kHold).size() == 1 && ThingKinds(gs::What::kHold)[0].epoch == 1);
  // the host gives one away, and holds it in his hand then
  start(A), g_sent.clear();
  gs::Msg req;
  req.what = gs::What::kReq, req.seed = 5, req.net_id = 3, req.grab = 9;
  Hears(C, req), Frames(1);
  EXPECT(ThingKinds(gs::What::kGive).size() == 1 && ThingKinds(gs::What::kGive)[0].grab == C && g_owns.empty());
  gs::Msg hold = req;
  hold.what = gs::What::kHold, hold.epoch = 1, hold.hold.y = -64;
  Hears(C, hold), Frames(1);
  EXPECT(gr::OfPlayer(PlayerOf(C), &e) && e.remote && e.thing && e.enemy == 0x903);
  // ... who leaves with it: it breaks here
  g_here.erase(C), Frames(1);
  EXPECT(!gr::Any() && g_broke.size() == 1 && g_broke[0].index == 3);
  // one that is broken here: no
  start(A), g_whole.erase(3), g_sent.clear(), Hears(C, req), Frames(1);
  EXPECT(ThingKinds(gs::What::kDeny).size() == 1 && ThingKinds(gs::What::kGive).empty());
  // a grab this PC never had an entry for (its stage began later): its end breaks this PC's
  start(B), g_whole.erase(3), Hears(C, hold), Frames(1), g_whole.insert(3);
  gs::Msg end = req;
  end.what = gs::What::kEnd, end.epoch = 1, end.x = 44, end.why = End::kLanded;
  Hears(C, end), Frames(1);
  EXPECT(g_broke.size() == 1 && g_broke[0].x == 44);
  // a HOLD of the last stage, read while the old number still stood: the new stage's thing goes back whole
  start(B), Hears(C, hold), Frames(1);
  EXPECT(gr::OfPlayer(PlayerOf(C), &e) && e.remote);
  g_seed = 6, Frames(1);
  EXPECT(!gr::Any() && g_broke.empty() && g_whole.count(3));
  // the next stage knows nothing of it
  start(B), Hears(A, give), Frames(1), NewStage(6), g_whole = {3}, Frames(2), g_sent.clear(), GrabThing(3);
  EXPECT(ThingKinds(gs::What::kReq).size() == 1 && g_sent[0].to == A);
  gr::Clear();
}

int main() {
  EXPECT(!g_net.load());
  gs::Arm(false);
  EXPECT(!g_net.load());   // (not a title update 2 build: no grab online)
  gs::Arm(true);
  Refused();
  OldBuildJoins();
  Stages();
  HolderLeaves();
  ThirdPlayersEnemy();
  Things();
  Locks();
  gs::Disarm();
  EXPECT(!g_net.load() && Grab(kX) == Why::kOnline);
  if (g_fails) return std::printf("%d check(s) failed\n", g_fails), 1;
  std::printf("grab online game side tests passed\n");
  return 0;
}
