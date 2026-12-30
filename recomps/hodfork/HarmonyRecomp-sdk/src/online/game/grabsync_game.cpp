// OpenHoD online: grabbed and thrown enemies on the game (grabsync_game.h).
#include "grabsync_game.h"

#include <atomic>
#include <deque>
#include <limits>
#include <mutex>
#include <utility>

#include "../../hod/grab/grab_game.h"
#include "desync.h"
#include "grabsync.h"
#include "members.h"
#include "netframe.h"
#include "room.h"
#include "side.h"

// HOD_PORT_TEST builds the file for src/hod/tests/test_grab_online.cpp: the log is the test's.
#if defined(HOD_PORT_TEST)
#include <format>
#include <string>
namespace online::game::grabsync::test {
void LogSink(const std::string& line);
}
#define ONLINE_LOG(...) ::online::game::grabsync::test::LogSink(std::format(__VA_ARGS__))
#else
#include "game.h"
#endif

namespace online::game::grabsync {
namespace {

namespace gr = ::hod::grab;

constexpr size_t kQueueMax = 1024;   // messages kept for this PC's next stage
constexpr int kLogMax = 40;          // lines a stage

struct OnGame : Game {
  uint32_t Self() override {
    members::Member m;
    return members::Local(&m) ? m.vaddr : 0;
  }
  bool Present(uint32_t member) override {
    members::Member m;
    return member != 0 && members::ByVaddr(member, &m);
  }
  bool Life(uint16_t net_id, uint8_t* gen, bool* alive) override {
    desync::EnemyRef e;
    if (!desync::EnemyByNetId(net_id, &e)) return false;
    *gen = e.gen, *alive = e.alive;
    return true;
  }
  bool Owner(uint16_t net_id, uint8_t gen, uint32_t* owner, uint16_t* epoch) override {
    return desync::OwnerInfo(net_id, gen, owner, epoch);
  }
  bool Give(uint16_t net_id, uint8_t gen, uint32_t member) override { return desync::GiveEnemy(net_id, gen, member); }
  bool CanGive(uint16_t net_id) override {
    desync::EnemyRef e;
    return desync::EnemyByNetId(net_id, &e) && gr::CheckForOther(e.handle) == gr::Why::kOk;
  }
  void Send(uint32_t member, const std::vector<uint8_t>& wire) override {
    side::Send(side::Lane::kReliable, member, wire.data(), wire.size());
  }
  bool Holding(uint32_t serial, gr::HoldArgs* now, float* time_left) override {
    gr::Entry e;
    if (!gr::OfSerial(serial, &e) || e.state != gr::State::kHeld) return false;
    *now = e.hold, *time_left = e.time_left;
    return true;
  }
  void Confirm(uint32_t serial) override { gr::Confirm(serial); }
  void Cancel(uint32_t serial, gr::End why) override { gr::EndGrab(serial, why); }
  uint32_t HoldCopy(uint16_t net_id, uint32_t member, const gr::HoldArgs& a) override {
    desync::EnemyRef e;
    const uint32_t player = desync::PlayerHandleOf(member);
    return player && desync::EnemyByNetId(net_id, &e) ? gr::HoldCopy(player, e.handle, a) : 0;
  }
  bool CopyThere(uint32_t serial) override { return gr::OfSerial(serial, nullptr); }
  void MoveCopy(uint32_t serial, const gr::HoldArgs& a) override { gr::MoveCopy(serial, a); }
  void ThrowCopy(uint32_t serial, const gr::Flight& f, bool through) override { gr::ThrowCopy(serial, f, through); }
  void EndCopy(uint32_t serial, gr::End why, uint8_t surface, bool place, float x, float y) override {
    if (surface != kNoSurface) gr::LandCopy(serial, static_cast<gr::Surface>(surface));
    if (place) gr::PutCopy(serial, x, y);
    gr::EndGrab(serial, why);
  }
  void PlaceFree(uint16_t net_id, float x, float y) override {
    desync::EnemyRef e;
    if (desync::EnemyByNetId(net_id, &e)) gr::PlaceEnemy(e.handle, x, y);
  }
};

bool Here(uint32_t member) {
  members::Member m;
  return member != 0 && members::ByVaddr(member, &m);
}
// The game's breakable things: net_id is their place in the stage's list of gimmicks
struct OnThings : OnGame {
  ThingOwners owners;
  uint32_t seed = 0;
  bool Life(uint16_t id, uint8_t* gen, bool* alive) override {
    gr::Thing t;
    *gen = 0, *alive = true;
    return gr::ThingOfIndex(id, &t);
  }
  bool Owner(uint16_t id, uint8_t, uint32_t* owner, uint16_t* epoch) override {
    members::Member host;
    owners.Info(id, members::Host(&host) ? host.vaddr : 0, &Here, owner, epoch);
    return true;
  }
  bool Give(uint16_t id, uint8_t, uint32_t member) override {
    Msg m;
    m.what = What::kGive, m.seed = seed, m.net_id = id, m.grab = member, m.epoch = owners.Give(id, member);
    Send(side::kAll, Encode(m));
    return true;
  }
  bool CanGive(uint16_t id) override {
    gr::Thing t;
    return gr::ThingOfIndex(id, &t) && t.why == gr::Why::kOk;
  }
  void Send(uint32_t member, const std::vector<uint8_t>& wire) override {
    std::vector<uint8_t> w = wire;
    w[1] = kKindThing;   // (Encode's second byte)
    side::Send(side::Lane::kReliable, member, w.data(), w.size());
  }
  uint32_t HoldCopy(uint16_t id, uint32_t member, const gr::HoldArgs& a) override {
    const uint32_t player = desync::PlayerHandleOf(member);
    return player ? gr::HoldThingCopy(player, id, a) : 0;
  }
  void PlaceFree(uint16_t id, float x, float y) override { gr::BreakThing(id, x, y); }
  void EndMissed(uint16_t id, float x, float y) override { gr::BreakThing(id, x, y); }
  void GiveAgain(uint16_t id, uint32_t member) override {
    uint32_t owner = 0;
    Msg m;
    Owner(id, 0, &owner, &m.epoch);
    m.what = What::kGive, m.seed = seed, m.net_id = id, m.grab = member;
    if (owner == member) Send(member, Encode(m));
  }
  void NeverMade(uint16_t id) override {
    constexpr float kHere = std::numeric_limits<float>::quiet_NaN();
    gr::BreakThing(id, kHere, kHere);
  }
};

struct Queued {
  uint32_t from = 0;
  Msg msg;
  bool thing = false;
};
struct State {
  OnGame game;
  OnThings on_things;
  // Around sync. Everything but May runs on the game thread, which may take the desync check's locks inside it and it
  // inside them. May runs on any thread (hod.enemy_info), so it holds nothing else while it waits for this one.
  std::recursive_mutex mu;
  Sync sync{&game};
  Sync things{&on_things};   // (its seed is sync's, always)
  std::deque<Queued> queue;
  std::deque<Queued> later;   // of another stage than this one: maybe the next one's, begun there
  uint32_t bad = 0, full = 0;
  int logged = 0;
  std::atomic<bool> armed{false};

  void Reset(uint32_t seed) {
    sync.Reset(seed), things.Reset(seed);
    on_things.owners.Reset(), on_things.seed = seed;
  }
  void StopAll() { sync.StopAll(), things.StopAll(); }
  void Take(const Queued& q) {
    if (q.thing && q.msg.what == What::kGive) return on_things.owners.Apply(q.msg.net_id, q.msg.grab, q.msg.epoch);
    (q.thing ? things : sync).Take(q.from, q.msg);
  }
};
State& S() {
  static State* s = new State();   // never destroyed: the game thread may still call in at exit
  return *s;
}

bool AllCan() { return RoomHas(kCapability, kCapabilityVersion); }

// ---- what hod::grab asks online
gr::Why May(uint32_t enemy) {
  if (!S().armed || !AllCan() || !desync::Ready()) return gr::Why::kOnline;
  desync::EnemyRef e;
  const bool known = desync::EnemyByHandle(enemy, &e);
  std::lock_guard lock(S().mu);   // (last: see State::mu)
  if (!S().sync.Seed()) return gr::Why::kOnline;
  if (!known) return gr::Why::kInactive;   // (spawned this frame)
  return S().sync.MayGrab(e.net_id) ? gr::Why::kOk : gr::Why::kHeld;
}
void Held(uint32_t serial, uint32_t enemy) {
  desync::EnemyRef e;
  std::lock_guard lock(S().mu);
  if (!desync::EnemyByHandle(enemy, &e)) return gr::EndGrab(serial, gr::End::kTaken);
  S().sync.Grabbed(serial, e.net_id, e.gen, netframe::Now());
}

gr::Why ThingMay(uint32_t index) {
  if (!S().armed || !AllCan() || !desync::Ready()) return gr::Why::kOnline;
  if (index > 0xFFFF) return gr::Why::kFixed;   // (past every entity handle there can be)
  std::lock_guard lock(S().mu);
  if (!S().things.Seed()) return gr::Why::kOnline;
  return S().things.MayGrab(static_cast<uint16_t>(index)) ? gr::Why::kOk : gr::Why::kHeld;
}
void ThingHeld(uint32_t serial, uint32_t index) {
  std::lock_guard lock(S().mu);
  S().things.Grabbed(serial, static_cast<uint16_t>(index), 0, netframe::Now());
}

}  // namespace

bool Known(uint16_t net_id) {
  std::lock_guard lock(S().mu);
  return S().sync.Known(net_id);
}

void StageEnter() {
  State& s = S();
  std::lock_guard lock(s.mu);
  const Counts& n = s.sync.Stats();
  if (n.asked || n.given || n.holds || n.copies || s.bad || s.full)
    ONLINE_LOG("grab: stage ended with {} grab(s) of this PC ({} asked for, {} taken by another), {} enemies given "
               "away, {} grab(s) of others; {} message(s) not used, {} bad, {} over the queue",
               n.holds, n.asked, n.denied, n.given, n.copies, n.dropped, s.bad, s.full);
  if (const Counts& t = s.things.Stats(); t.asked || t.given || t.holds || t.copies)
    ONLINE_LOG("grab: things: {} grab(s) of this PC ({} asked for, {} taken by another), {} given away, {} grab(s) of others; "
               "{} message(s) not used", t.holds, t.asked, t.denied, t.given, t.copies, t.dropped);
  s.Reset(0);
  s.bad = s.full = 0, s.logged = 0;
  gr::TakeNetEvents();
  // (the queue stays: a member that loaded faster may have sent its first grab of the new stage; the seed sorts them)
}

void OnMessage(uint32_t from, const uint8_t* data, size_t size) {
  State& s = S();
  Msg m;
  const bool thing = size > 1 && data[1] == kKindThing;
  if (!Decode(data, size, &m, thing ? kKindThing : kKindGrab)) return void(s.bad++);
  if (s.queue.size() >= kQueueMax) s.queue.pop_front(), s.full++;
  s.queue.push_back({from, m, thing});
}

void Update(bool r1) {
  State& s = S();
  std::lock_guard lock(s.mu);
  if (!s.armed) return s.queue.clear(), s.later.clear();
  const uint32_t seed = desync::StageSeed();
  if (s.sync.Seed() && seed && seed != s.sync.Seed()) {   // (the stage began here before the host's number came)
    s.sync.StopAll(), s.things.StopAll(gr::End::kTaken);   // (a HOLD of the last stage took a whole thing of this one)
    s.Reset(0);
  }
  if (!s.sync.Seed()) {
    if (!seed || !r1 || !desync::Ready()) return;
    s.Reset(seed);
    s.queue.insert(s.queue.begin(), s.later.begin(), s.later.end());
    s.later.clear();   // (what is of another stage goes back there below: the number may still be the last stage's)
  }
  // What happened to this PC's grabs since the last frame, in order
  for (const gr::NetEvent& e : gr::TakeNetEvents()) {
    const uint32_t serial = e.entry.serial;
    Sync& sync = e.entry.thing ? s.things : s.sync;
    switch (e.kind) {
      case gr::NetEvent::Kind::kFlight: sync.Thrown(serial, e.entry.flight, e.entry.thrown.through); break;
      case gr::NetEvent::Kind::kLand: sync.Landed(serial, e.surface); break;
      case gr::NetEvent::Kind::kEnd:
        if (s.logged++ < kLogMax)
          ONLINE_LOG("grab: this PC's grab {} ended at ({:.1f}, {:.1f}): {}{}", serial, e.x, e.y, gr::EndText(e.why),
                     e.entry.pending ? " (it never counted)" : "");
        sync.Ended(serial, e.why, e.x, e.y);
        break;
    }
  }
  if (!r1 || !AllCan()) {
    s.queue.clear(), s.later.clear();
    return s.StopAll();
  }
  std::deque<Queued> queue;
  queue.swap(s.queue);
  for (const Queued& q : queue) {
    if (q.msg.seed == s.sync.Seed()) {
      s.Take(q);
      continue;
    }
    if (s.later.size() >= kQueueMax) s.later.pop_front(), s.full++;
    s.later.push_back(q);
  }
  s.sync.Tick(netframe::Now()), s.things.Tick(netframe::Now());
}

void Arm(bool title_update) {
  if (!title_update || S().armed) return;
  S().armed = true;
  static const gr::Net net{&May, &Held, &ThingMay, &ThingHeld};
  gr::SetNet(&net);
}

void Disarm() {
  if (!S().armed) return;
  S().armed = false;
  gr::SetNet(nullptr);
}

}  // namespace online::game::grabsync
