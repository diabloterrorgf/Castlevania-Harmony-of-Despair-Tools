// OpenHoD online: R1 step 4b part 1, enemy ownership (game/owners.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <vector>

#include "../game/owners.h"
#include "../game/room.h"

using namespace online::game::owners;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

constexpr uint32_t A = 0x0A000001, B = 0x0A000002, C = 0x0A000003;  // A is the host

static EnemyPos En(uint16_t id, float x, int area = 1, uint8_t gen = 0, bool alive = true) {
  EnemyPos e;
  e.net_id = id;
  e.gen = gen;
  e.x = x;
  e.y = 100.f;
  e.area = area;
  e.alive = alive;
  return e;
}
static PlayerPos Pl(uint32_t member, int slot, float x, int area = 1) {
  PlayerPos p;
  p.member = member;
  p.slot = slot;
  p.x = x;
  p.y = 100.f;
  p.area = area;
  return p;
}

// Runs evaluations from `from` to `to` (every kEvalEvery frames) for `self`; returns every OWN sent.
static std::vector<Own> Run(Owners& o, uint32_t self, uint32_t from, uint32_t to, const std::vector<EnemyPos>& en,
                            const std::vector<PlayerPos>& pl) {
  std::vector<Own> all;
  for (uint32_t f = from; f <= to; ++f) {
    if (!o.Due(f)) continue;
    auto got = o.Evaluate(self, f, en, pl);
    all.insert(all.end(), got.begin(), got.end());
  }
  return all;
}

static void TestWire() {
  Own in{513, 7, 65535, B, kHandoff, 12, 3};
  auto w = Encode(in, 9, 1234);
  Own out;
  uint32_t frame = 0;
  CHECK(KindOf(w.data(), w.size()) == kKindOwn);
  CHECK(Decode(w.data(), w.size(), &out, &frame));
  CHECK(frame == 1234 && out.net_id == 513 && out.gen == 7 && out.epoch == 65535 && out.owner == B &&
        out.reason == kHandoff && out.last_cmd == 12 && out.phase == 3);
  CHECK(w.size() == 21);
  auto old = w;
  old[0] = 1;  // version 1 (no phase): refused
  CHECK(!Decode(old.data(), old.size(), &out, nullptr));
  CHECK(!Decode(w.data(), w.size() - 1, &out, nullptr));  // short
  auto bad = w;
  bad[1] = 1;  // an FP's kind
  CHECK(!Decode(bad.data(), bad.size(), &out, nullptr));
  bad = w;
  bad[8 + 9] = 0;  // reason 0
  CHECK(!Decode(bad.data(), bad.size(), &out, nullptr));
  CHECK(KindOf(nullptr, 0) == 0);
}

static void TestSpawnOwnerIsHost() {
  Owners o;
  o.Reset(A);
  CHECK(o.OwnerOf(5) == A);
  Run(o, B, 0, 0, {En(5, 500)}, {Pl(A, 0, 0), Pl(B, 1, 500)});
  CHECK(o.OwnerOf(5) == A);  // B does not own it: B never decides
}

static void TestHandoffAfterHold() {
  Owners o;
  o.Reset(A);
  // A far away in another area, B next to the enemy in its area: B wins; the handoff waits kHoldFrames.
  const std::vector<EnemyPos> en{En(5, 500, 1)};
  const std::vector<PlayerPos> pl{Pl(A, 0, 3000, 2), Pl(B, 1, 520, 1)};
  auto sent = Run(o, A, 0, kHoldFrames - 1, en, pl);
  CHECK(sent.empty() && o.OwnerOf(5) == A);
  sent = Run(o, A, kHoldFrames, kHoldFrames + kEvalEvery, en, pl);
  CHECK(sent.size() == 1 && o.OwnerOf(5) == B);
  if (!sent.empty()) CHECK(sent[0].owner == B && sent[0].epoch == 1 && sent[0].reason == kHandoff);
  CHECK(o.Handoffs() == 1);
  // A no longer owns it: no more OWN from A.
  CHECK(Run(o, A, 200, 400, en, pl).empty());
}

static void TestHysteresisDistance() {
  Owners o;
  o.Reset(A);
  // Same area for both; B closer by 150 px only (under kCloserPx): no handoff, ever.
  const std::vector<EnemyPos> en{En(5, 500, 1)};
  CHECK(Run(o, A, 0, 600, en, {Pl(A, 0, 650, 1), Pl(B, 1, 500, 1)}).empty());
  // Closer by 300 px: handoff.
  CHECK(Run(o, A, 601, 800, en, {Pl(A, 0, 800, 1), Pl(B, 1, 500, 1)}).size() == 1);
  CHECK(o.OwnerOf(5) == B);
}

static void TestCandidateMustHold() {
  Owners o;
  o.Reset(A);
  // The winner flips between B and C before kHoldFrames: no handoff.
  const std::vector<EnemyPos> en{En(5, 500, 1)};
  std::vector<Own> sent;
  for (uint32_t f = 0; f < 600; f += kEvalEvery) {
    const bool b_wins = (f / 30) % 2 == 0;
    auto got = o.Evaluate(A, f, en, {Pl(A, 0, 3000, 2), Pl(B, 1, b_wins ? 500 : 600, 1), Pl(C, 2, b_wins ? 600 : 500, 1)});
    sent.insert(sent.end(), got.begin(), got.end());
  }
  CHECK(sent.empty() && o.OwnerOf(5) == A);
}

static void TestTiesAndAreaFirst() {
  Owners o;
  o.Reset(A);
  // B and C equally near and both in the area: C has the lower slot. A outside the area.
  const std::vector<EnemyPos> en{En(5, 500, 1)};
  auto sent = Run(o, A, 0, 200, en, {Pl(A, 0, 3000, 2), Pl(B, 3, 450, 1), Pl(C, 1, 550, 1)});
  CHECK(sent.size() == 1 && o.OwnerOf(5) == C);
  // In-area beats nearer-outside: D at 10 px outside the area loses to B in it.
  Owners p;
  p.Reset(A);
  const uint32_t D = 0x0A000004;
  sent = Run(p, A, 0, 200, en, {Pl(A, 0, 3000, 3), Pl(B, 1, 900, 1), Pl(D, 2, 510, 2)});
  CHECK(sent.size() == 1 && p.OwnerOf(5) == B);
}

static void TestDeadNotHandedOff() {
  Owners o;
  o.Reset(A);
  CHECK(Run(o, A, 0, 300, {En(5, 500, 1, 0, false)}, {Pl(A, 0, 3000, 2), Pl(B, 1, 500, 1)}).empty());
  CHECK(o.OwnerOf(5) == A);
}

static void TestNotMovableWaits() {
  Owners o;
  o.Reset(A);
  // A boss outside its safe point: no handoff however long B wins; the first movable evaluation hands it off.
  EnemyPos boss = En(5, 500);
  boss.movable = false;
  CHECK(Run(o, A, 0, 300, {boss}, {Pl(A, 0, 100), Pl(B, 1, 500)}).empty());
  CHECK(o.OwnerOf(5) == A);
  boss.movable = true;
  auto sent = Run(o, A, 301, 330, {boss}, {Pl(A, 0, 100), Pl(B, 1, 500)});
  CHECK(sent.size() == 1 && o.OwnerOf(5) == B);
}

static void TestNoAreasStage() {
  Owners o;
  o.Reset(A);
  // area 0 everywhere: distance rule only.
  auto sent = Run(o, A, 0, 200, {En(5, 500, 0)}, {Pl(A, 0, 900, 0), Pl(B, 1, 500, 0)});
  CHECK(sent.size() == 1 && o.OwnerOf(5) == B);
}

static void TestOwnerWithoutPlayer() {
  Owners o;
  o.Reset(A);
  // A's player is not listed (dead): B takes it after the hold, by distance alone.
  auto sent = Run(o, A, 0, 200, {En(5, 500, 1)}, {Pl(B, 1, 2000, 2)});
  CHECK(sent.size() == 1 && o.OwnerOf(5) == B);
}

// Part 2c: a Dracula form follows its group's active form (Give).
static void TestGive() {
  Owners o;
  o.Reset(A);
  Own g;
  CHECK(o.Give(A, 7, 0, B, &g) && o.OwnerOf(7) == B && g.net_id == 7 && g.epoch == 1 && g.owner == B &&
        g.reason == kHandoff && g.phase == 0);
  CHECK(!o.Give(A, 7, 0, C, &g) && o.OwnerOf(7) == B);  // not ours any more
  CHECK(!o.Give(A, 8, 0, A, &g));                         // to ourselves
  // The receiver applies it like any OWN.
  Owners p;
  p.Reset(A);
  CHECK(p.Apply(g) && p.OwnerOf(7) == B);
  // An older life is not given.
  CHECK(o.Apply(Own{9, 2, 0, A, kSpawn, 0}) && !o.Give(A, 9, 1, B, &g) && o.OwnerOf(9) == A);
}

static void TestApply() {
  Owners o;
  o.Reset(A);
  CHECK(o.Apply(Own{5, 0, 1, B, kHandoff, 0}) && o.OwnerOf(5) == B);
  CHECK(!o.Apply(Own{5, 0, 1, C, kHandoff, 0}) && o.OwnerOf(5) == B);  // same epoch: kept
  CHECK(!o.Apply(Own{5, 0, 0, C, kHandoff, 0}) && o.OwnerOf(5) == B);  // older epoch
  CHECK(o.Apply(Own{5, 0, 2, C, kHandoff, 0}) && o.OwnerOf(5) == C);
  // a newer life wins whatever its epoch; then the old life's OWN is late and dropped
  CHECK(o.Apply(Own{5, 1, 0, B, kSpawn, 0}) && o.OwnerOf(5) == B);
  CHECK(!o.Apply(Own{5, 0, 9, C, kHandoff, 0}) && o.OwnerOf(5) == B);
  // Our own scan still at the old life does not reset it to the host.
  Run(o, A, 0, 0, {En(5, 500, 1, 0)}, {Pl(A, 0, 0)});
  CHECK(o.OwnerOf(5) == B);
  // A new life seen locally first: owned by the host, epoch 0.
  Run(o, A, 15, 15, {En(5, 500, 1, 2)}, {Pl(A, 0, 0)});
  CHECK(o.OwnerOf(5) == A);
  // epoch wraps
  Owners w;
  w.Reset(A);
  CHECK(w.Apply(Own{6, 0, 65535, B, kHandoff, 0}));
  CHECK(w.Apply(Own{6, 0, 0, C, kHandoff, 0}) && w.OwnerOf(6) == C);
}

static void TestMemberLeft() {
  Owners o;
  o.Reset(A);
  o.Apply(Own{5, 0, 1, B, kHandoff, 0});
  o.Apply(Own{6, 0, 3, B, kHandoff, 0});
  o.Apply(Own{7, 0, 1, C, kHandoff, 0});
  auto back = o.MemberLeft(B);
  CHECK(back.size() == 2 && o.OwnerOf(5) == A && o.OwnerOf(6) == A && o.OwnerOf(7) == C);
  for (const auto& b : back) CHECK(b.reason == kFallback && b.owner == A);
  CHECK(o.Owned(A) == 2 && o.Owned(B) == 0);
  // The fallback keeps the epoch: B's handoff of 6 sent just before it left (epoch 4) still wins, as it does on a PC
  // that got it before the leave.
  CHECK(!o.Apply(Own{6, 0, 3, C, kHandoff, 0}) && o.OwnerOf(6) == A);
  CHECK(o.Apply(Own{6, 0, 4, C, kHandoff, 0}) && o.OwnerOf(6) == C);
  CHECK(o.MemberLeft(A).empty());  // (the host's enemies wait for the next host: TestNewHost)
  // A handoff TO a member that has already left (in flight when it left): the host gets the enemy, as on a PC that
  // applied the handoff first and then saw the leave.
  CHECK(o.Apply(Own{7, 0, 2, B, kHandoff, 0}) && o.OwnerOf(7) == A);
  Owners first;  // that other PC: handoff first, then the leave
  first.Reset(A);
  first.Apply(Own{7, 0, 1, C, kHandoff, 0});
  first.Apply(Own{7, 0, 2, B, kHandoff, 0});
  first.MemberLeft(B);
  CHECK(first.OwnerOf(7) == A);
}

// The host leaves and the stage goes on: every PC gives its enemies to the new host, in whatever order it hears of things.
static void TestNewHost() {
  constexpr uint32_t D = 0x0A000009;
  const auto same = [](const Owners& o, uint16_t id, uint32_t owner, uint16_t epoch) {
    uint32_t w = 0;
    uint16_t e = 0;
    return o.Info(id, 0, &w, &e) && w == owner && e == epoch;
  };
  const Own to_c{5, 0, 1, C, kHandoff, 0}, back{6, 0, 2, A, kHandoff, 0}, late{8, 0, 1, C, kHandoff, 0};
  // 5 is C's, 6 came back to the host, 7 was never handed on, 8 goes to C right before the host leaves, 9 is B's, who leaves after him
  for (int order = 0; order < 6; ++order) {
    Owners o;
    o.Reset(A);
    o.Apply(to_c), o.Apply(back), o.Apply(Own{9, 0, 1, B, kHandoff, 0});
    if (order == 0) o.Apply(late);
    if (order != 5) o.MemberLeft(A);
    if (order == 1) o.Apply(late);
    if (order == 2) o.MemberLeft(B);
    const auto taken = o.NewHost(D);
    if (order == 3 || order == 2 || order == 4) o.Apply(late);
    if (order != 2) o.MemberLeft(B);
    if (order == 5) o.Apply(late);
    if (order < 2) CHECK(taken.size() == 1 && taken[0].net_id == 6 && taken[0].owner == D && taken[0].reason == kFallback);
    CHECK(o.Host() == D && same(o, 5, C, 1) && same(o, 6, D, 2) && same(o, 7, D, 0) && same(o, 8, C, 1) && same(o, 9, D, 1));
    CHECK(o.Apply(Own{7, 0, 1, A, kHandoff, 0}) && o.OwnerOf(7) == D);  // (one for the host who left)
    CHECK(o.Owned(A) == 0 && o.Owned(B) == 0);
    // the next host leaves too
    CHECK(o.MemberLeft(D).empty() && o.NewHost(C).size() >= 3);
    for (uint16_t id = 5; id < 12; ++id) CHECK(o.OwnerOf(id) == C);
    CHECK(o.NewHost(C).empty());
  }
  // an enemy made after it, and one that lives again, are the new host's
  Owners o;
  o.Reset(A);
  Run(o, B, 0, 15, {En(5, 500, 1)}, {Pl(B, 1, 500, 1)});
  o.MemberLeft(A), o.NewHost(B);
  Run(o, B, 30, 45, {En(5, 500, 1), En(6, 500, 1)}, {Pl(B, 1, 500, 1)});
  CHECK(o.OwnerOf(5) == B && o.OwnerOf(6) == B && o.Owned(B) == 2);
  // two handoffs at one epoch, the old host's last and the next host's first, cross: every PC ends on one of them, in any order
  for (int order = 0; order < 4; ++order) {
    Owners t;
    t.Reset(A);
    const Own last{5, 0, 1, C, kHandoff, 0}, next{5, 0, 1, D, kHandoff, 0};
    if (order == 3) t.MemberLeft(A), t.NewHost(B);
    t.Apply(order & 1 ? next : last);
    if (order == 2) t.MemberLeft(A), t.NewHost(B);
    t.Apply(order & 1 ? last : next);
    if (order < 2) t.MemberLeft(A), t.NewHost(B);
    CHECK(t.OwnerOf(5) == (C < D ? C : D) && !t.Apply(last) && !t.Apply(next));
    t.MemberLeft(C), t.MemberLeft(D);
    CHECK(t.OwnerOf(5) == B && t.Apply(Own{5, 0, 2, C, kHandoff, 0}) && t.OwnerOf(5) == B);
  }
  // the one who made one of them himself takes the other one too
  {
    Owners n;
    n.Reset(A), n.MemberLeft(A), n.NewHost(B);
    Own mine;
    CHECK(n.Give(B, 5, 0, D, &mine) && mine.epoch == 1);
    CHECK(n.Apply(Own{5, 0, 1, C, kHandoff, 0}) == (C < D) && n.OwnerOf(5) == (C < D ? C : D));
  }
  // what one who left said last: those who got it say it to the others
  Owners got, missed;
  got.Reset(A), missed.Reset(A);
  Own said{5, 0, 1, C, kHandoff, 0};
  said.from = A;
  got.Apply(said);
  for (Owners* p : {&got, &missed}) p->MemberLeft(A), p->NewHost(B);
  CHECK(got.OwnerOf(5) == C && missed.OwnerOf(5) == B);
  const auto tell = got.From(A);
  CHECK(tell.size() == 1 && missed.From(A).empty() && got.From(B).empty() && got.From(0).empty());
  CHECK(missed.Apply(tell[0]) && missed.OwnerOf(5) == C && !got.Apply(tell[0]));
}

static void TestMissingResetsHold() {
  Owners o;
  o.Reset(A);
  const std::vector<PlayerPos> pl{Pl(A, 0, 3000, 2), Pl(B, 1, 500, 1)};
  Run(o, A, 0, 45, {En(5, 500, 1)}, pl);  // B wins from frame 0
  Run(o, A, 46, 60, {}, pl);              // the enemy is missing from one scan
  CHECK(Run(o, A, 61, 75, {En(5, 500, 1)}, pl).empty() && o.OwnerOf(5) == A);  // the hold starts again
  CHECK(Run(o, A, 76, 200, {En(5, 500, 1)}, pl).size() == 1 && o.OwnerOf(5) == B);
}

static void TestReset() {
  Owners o;
  o.Reset(A);
  o.Apply(Own{5, 0, 1, B, kHandoff, 0});
  o.Reset(A);
  CHECK(o.OwnerOf(5) == A && o.Owned(B) == 0 && o.Due(0));
}

// A hands enemy 5 to B while D joins the group (R1 is off here until D's capabilities are in): B and C must take it.
static void TestHandoffDuringJoin() {
  using online::game::Room;
  Owners a, b;
  a.Reset(A), b.Reset(A);
  Room room;
  room.See(100, {A, B, C});
  Own o;
  CHECK(a.Give(A, 5, 0, B, &o));
  if (room.Takes(kKindOwn, A, true, false)) b.Apply(o);
  CHECK(a.OwnerOf(5) == B && b.OwnerOf(5) == B);
  CHECK(!room.Takes(kKindOwn, A, false, false));  // (between stages: an old stage's)
  CHECK(!room.Takes(3, A, true, false) && room.Takes(3, A, true, true));  // (the rest comes again)
}

// D and E play a stage of their own in the same group: nothing of theirs counts here.
static void TestOtherRoom() {
  using online::game::Room;
  const uint32_t D = 0x0A000004, E = 0x0A000005;
  Owners b;
  b.Reset(A);
  Room room;
  room.See(100, {A, B, 0});
  for (uint8_t kind : {uint8_t(1), kKindOwn, uint8_t(3)}) CHECK(!room.Takes(kind, D, true, true) && !room.Takes(kind, 0, true, true));
  if (room.Takes(kKindOwn, D, true, true)) b.Apply(Own{5, 0, 1, E, kHandoff, 0});
  CHECK(b.OwnerOf(5) == A);
  // C left: what it handed on just before still counts, its other messages don't; later nothing does.
  room.See(101, {A, B, C});
  room.See(102, {A, B});
  CHECK(room.Takes(kKindOwn, C, true, true) && !room.Takes(1, C, true, true));
  room.See(101 + Room::kLeftFrames + 1, {A, B});
  CHECK(!room.Takes(kKindOwn, C, true, true) && room.Takes(1, B, true, true));
  room.Reset();
  CHECK(!room.Here(A) && !room.Lately(A));
}

// A hands enemy 5 to B while the direct link between them is dead: the OWN is lost, and B hears it again on the next link.
static void TestLostOnTheWay() {
  Owners a, b;
  a.Reset(A), b.Reset(A);
  Given given;
  const auto hear = [&](const std::vector<uint32_t>& who) {
    for (uint32_t m : who)
      for (const Own& o : given.Standing(a))
        if (m == B) b.Apply(o);
  };
  CHECK(given.Again({{B, 7}, {C, 8}}).empty());
  Own o;
  CHECK(a.Give(A, 5, 0, B, &o));
  given.Sent(o);  // (lost)
  hear(given.Again({{B, 7}, {C, 8}}));
  CHECK(b.OwnerOf(5) == A);
  const auto again = given.Again({{B, 9}, {C, 8}});
  CHECK(again == std::vector<uint32_t>{B});
  hear(again);
  CHECK(b.OwnerOf(5) == B && given.Again({{B, 9}, {C, 8}}).empty());
  // Heard twice it is no news.
  CHECK(!b.Apply(given.Standing(a)[0]));
  // A send that failed: once more, and again while it fails.
  given.Missed(C);
  CHECK(given.Again({{B, 9}, {C, 8}}) == std::vector<uint32_t>{C} && given.Again({{B, 9}, {C, 8}}).empty());
  // (no link to C now: when it has one)
  given.Missed(C);
  CHECK(given.Again({{B, 9}}).empty() && given.Again({{B, 9}, {C, 8}}) == std::vector<uint32_t>{C});
  // Only what still holds: not one that B handed on, nor one of an earlier life.
  CHECK(a.Give(A, 6, 0, B, &o));
  given.Sent(o);
  CHECK(a.Give(A, 7, 0, C, &o));
  given.Sent(o);
  CHECK(given.Standing(a).size() == 3);
  a.Apply(Own{5, 0, 2, C, kHandoff, 0});
  CHECK(given.Standing(a).size() == 2);
  a.MemberLeft(B);
  // (B left: C, who missed A's handoff to it, has the enemy at A until it hears it)
  Owners c;
  c.Reset(A), c.Apply(Own{6, 0, 0, A, kHandoff, 0}), c.MemberLeft(B);
  CHECK(given.Standing(a).size() == 2 && given.Standing(a)[0].net_id == 6 && c.Apply(given.Standing(a)[0]) && c.OwnerOf(6) == A);
  a.Apply(Own{7, 1, 1, B, kHandoff, 0});
  CHECK(given.Standing(a).size() == 1);
  given.Reset();
  CHECK(given.Again({{B, 11}}).empty());
}

// An OWN for a player who left before this PC's stage ran: the host has the enemy, at the OWN's epoch (its places count here then).
static void TestGoneBeforeTheStart() {
  Owners o;
  o.Reset(A);
  Own own{5, 0, 1, C, kHandoff, 0};
  online::game::Room room;
  room.See(1, {A, B});
  if (!room.Knows(own.owner)) own.owner = kGone;
  uint32_t owner = 0;
  uint16_t epoch = 0;
  CHECK(o.Apply(own) && o.Info(5, 0, &owner, &epoch) && owner == A && epoch == 1);
}

int main() {
  TestLostOnTheWay();
  TestGoneBeforeTheStart();
  TestHandoffDuringJoin();
  TestOtherRoom();
  TestWire();
  TestSpawnOwnerIsHost();
  TestHandoffAfterHold();
  TestHysteresisDistance();
  TestCandidateMustHold();
  TestTiesAndAreaFirst();
  TestDeadNotHandedOff();
  TestNotMovableWaits();
  TestNoAreasStage();
  TestOwnerWithoutPlayer();
  TestGive();
  TestApply();
  TestMemberLeft();
  TestNewHost();
  TestMissingResetsHold();
  TestReset();
  if (g_failures) {
    std::printf("test_owners: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_owners: all passed\n");
  return 0;
}
