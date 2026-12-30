// OpenHoD online: a guest's wait for the stage's seed has an end (game/seedwait.h): the rules, and the stage loader's
// states as the game runs them (sub_82479998), on guest memory. Run by run_tests.cmd.
#include <cstdio>
#include <cstring>
#include <vector>

#include "../game/seedwait.h"

using namespace online::game::seedwait;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

namespace {

constexpr uint32_t kFrom = 0x82910000, kSize = 0x40000;
constexpr uint32_t kGs = 0x82933588, kLobby = kFrom + 0x2A000, kBlock = kFrom + 0x2B000;

// A PC at its stage's start: the game's own part, as in the generated code
struct Pc {
  std::vector<uint8_t> mem = std::vector<uint8_t>(kSize);
  uint8_t* base = mem.data() - kFrom;
  Wait wait;
  uint64_t now = 5000;
  bool host = false, game_session = true, in_session = true, others = true, group_host = true;
  bool hold = false;
  int seeds_made = 0, loads = 0;
  bool content = true;   // state 0 waits for the stage's files
  Why why = Why::kNone;

  uint32_t Get(uint32_t a) const { return uint32_t{base[a]} << 24 | base[a + 1] << 16 | base[a + 2] << 8 | base[a + 3]; }
  void Set(uint32_t a, uint32_t v) {
    for (int i = 0; i < 4; ++i) base[a + i] = uint8_t(v >> (24 - 8 * i));
  }
  Pc() { Set(kGs + 19228, kLobby), Set(kBlock + 32, 1); }
  uint32_t State() const { return Get(kBlock + 32); }
  void SeedComes() { base[kLobby + 235] = 1; }

  void Loader() {
    if (State() == 0 && content) return Set(kBlock + 32, 1);
    if (State() != 1) return;
    if (base[kGs + 4038] || base[kLobby + 235]) return Set(kBlock + 32, 2), void(++loads);
    if (game_session && host && !hold) ++seeds_made, SeedComes();
  }
  void Frame(uint64_t ms = 16, bool fixed = true) {
    now += ms;
    if (fixed) {
      View v;
      v.before = Before(base, kBlock), v.waits = Waits(base, kBlock);
      v.host = game_session && host, v.game_session = game_session, v.in_session = in_session;
      if (v.waits && v.host && wait.Guest()) v.others = others, v.group_host = group_host;
      const Why w = wait.Step(v, now);
      hold = w == Why::kHold;
      if (w != Why::kNone && !hold) {
        why = w;
        CHECK(Release(base, kBlock));
      }
    }
    Loader();
  }
  void Run(uint64_t ms, bool fixed = true) {
    for (const uint64_t end = now + ms; now < end;) Frame(16, fixed);
  }
  bool Ended() const {
    return State() == 12 && base[kBlock + 156] == 1 && Get(kBlock + 148) == 0 && Get(kLobby + 248) == 0xFFFFFFFF &&
           Get(kLobby + 252) == 0xFFFFFFFF;
  }
};

void TestTheGameAlone() {   // what it was: no end, with the link up or lost
  Pc p;
  p.Run(600'000, false);
  CHECK(p.State() == 1);
  p.game_session = p.in_session = false;
  p.Run(600'000, false);
  CHECK(p.State() == 1);
}

void TestLate() {
  Pc p;
  p.Run(kLimit - 1000);
  CHECK(p.State() == 1 && p.why == Why::kNone);
  p.Run(2000);
  CHECK(p.Ended() && p.why == Why::kLate && p.loads == 0);
  p.SeedComes();   // too late: the stage stays ended
  p.Run(5000);
  CHECK(p.State() == 12 && p.loads == 0);
}

void TestSeedInTime() {
  Pc p;
  p.Run(kLimit - 5000);
  p.SeedComes();
  p.Run(kLimit * 2);
  CHECK(p.State() == 2 && p.loads == 1 && p.why == Why::kNone && p.Get(kLobby + 248) == 0);
}

void TestLost() {
  for (const bool game : {true, false}) {
    Pc p;
    p.Run(3000);
    if (game) p.game_session = false; else p.in_session = false;
    p.Frame();
    CHECK(p.Ended() && p.why == Why::kLost);
  }
  Pc gone;   // lost before its stage began
  gone.game_session = gone.in_session = false;
  gone.Frame();
  CHECK(gone.Ended() && gone.why == Why::kLost);
}

void TestHost() {
  Pc p;   // the stage's host, alone or with its link closed: as the game has it
  p.host = true, p.in_session = false;
  p.Frame();
  p.Frame();
  CHECK(p.State() == 2 && p.seeds_made == 1 && p.why == Why::kNone);

  Pc next;   // the game's host left and this guest is the host now; the others are still linked
  next.Run(kLimit - 100);
  next.host = true;
  next.Run(kSettle - 100);
  CHECK(next.State() == 1 && next.seeds_made == 0 && next.why == Why::kNone);
  next.Run(200);
  CHECK(next.State() == 2 && next.seeds_made == 1 && next.why == Why::kNone);

  Pc alone;   // the link went and the game made this guest the host of nobody: no stage alone
  alone.Run(3000);
  alone.host = true, alone.in_session = false;
  alone.Frame();
  CHECK(alone.Ended() && alone.seeds_made == 0 && alone.why == Why::kLost);
}

// The host's game dies (B-fork-seed-wait-lost-host-alone): the game makes a guest the host within 9 s, the link counts as
// lost at 20 to 22 s.
void TestHostDies() {
  {   // two players: the guest leaves at once, no stage alone
    Pc p;
    p.Run(15000);
    CHECK(p.State() == 1 && p.why == Why::kNone);
    p.host = true, p.others = p.group_host = false;
    p.Frame();
    CHECK(p.Ended() && p.why == Why::kLost && p.seeds_made == 0 && p.loads == 0);
  }
  {   // the guest hosts the group: its link is never lost, and it is alone all the same
    Pc p;
    p.Run(15000);
    p.host = true, p.others = false, p.group_host = true;
    p.Frame();
    CHECK(p.Ended() && p.why == Why::kLost && p.seeds_made == 0);
  }
  {   // three players, and the dead host was the group's: the others can't be reached either
    Pc p;
    p.Run(5000);
    p.host = true, p.others = true, p.group_host = false;
    p.Run(17000);
    CHECK(p.State() == 1 && p.why == Why::kNone && p.seeds_made == 0);
    p.in_session = false;
    p.Frame();
    CHECK(p.Ended() && p.why == Why::kLost && p.seeds_made == 0);
  }
  {   // this PC hosts the group and its line died: the game drops the others one after the other
    Pc p;
    p.Run(15000);
    p.host = true, p.others = p.group_host = true;
    p.Run(4000);
    p.others = false;
    p.Frame();
    CHECK(p.Ended() && p.why == Why::kLost && p.seeds_made == 0);
  }
  {   // the group's host only left the room: its link stays up, and the stage starts for those who are here
    Pc p;
    p.Run(5000);
    p.host = true, p.others = true, p.group_host = false;
    p.Run(kProve - 100);
    CHECK(p.State() == 1 && p.seeds_made == 0);
    p.Run(200);
    CHECK(p.State() == 2 && p.seeds_made == 1 && p.why == Why::kNone);
  }
  {   // the others leave too while it waits
    Pc p;
    p.Run(5000);
    p.host = true, p.group_host = false;
    p.Run(3000);
    p.others = false;
    p.Frame();
    CHECK(p.Ended() && p.why == Why::kLost && p.seeds_made == 0);
  }
  {   // the seed was only late: it is taken
    Pc p;
    p.Run(5000);
    p.host = true, p.group_host = false;
    p.Run(3000);
    p.SeedComes();
    p.Frame();
    CHECK(p.State() == 2 && p.seeds_made == 0 && p.why == Why::kNone);
  }
  {   // held near the time limit: a new host's wait doesn't end as late
    Pc p;
    p.Run(kLimit - 2000);
    p.host = true, p.group_host = false;
    p.Run(kProve + 100);
    CHECK(p.State() == 2 && p.seeds_made == 1);
  }
  {   // the host is gone while this stage's files are still being opened (state 0)
    Pc p;
    p.Set(kBlock + 32, 0), p.content = false;
    p.Run(500);
    p.host = true, p.others = p.group_host = false;
    p.Run(500);
    CHECK(p.State() == 0 && p.why == Why::kNone);
    p.content = true;
    p.Run(100);
    CHECK(p.Ended() && p.why == Why::kLost && p.seeds_made == 0);
  }
  {   // the stage's own host, alone in the room, through state 0
    Pc p;
    p.Set(kBlock + 32, 0);
    p.host = true, p.others = false;
    p.Run(100);
    CHECK(p.State() == 2 && p.seeds_made == 1 && p.why == Why::kNone);
  }
  {   // a slow host stays the host: nothing ends before the time limit
    Pc p;
    p.Set(kBlock + 32, 0), p.content = false;
    p.Run(30000);   // (this PC's own files take long: not counted)
    p.content = true;
    p.Run(kLimit - 1000);
    CHECK(p.State() == 1 && p.why == Why::kNone);
    p.SeedComes();
    p.Frame();
    CHECK(p.State() == 2 && p.loads == 1);
  }
}

void TestClock() {
  Pc p;   // one long frame is not a wait
  p.Frame();
  p.Frame(10 * kLimit);
  CHECK(p.State() == 1);
  p.Run(kLimit - 3000);
  CHECK(p.State() == 1);
  p.Run(3000);
  CHECK(p.Ended());

  Pc q;   // each stage's wait counts anew
  q.Run(kLimit - 1000);
  q.SeedComes();
  q.Run(100);
  q.base[kLobby + 235] = 0, q.Set(kBlock + 32, 1);
  q.Run(kLimit - 1000);
  CHECK(q.State() == 1);
  q.Run(2000);
  CHECK(q.Ended());
}

void TestWaits() {
  Pc p;
  CHECK(Waits(p.base, kBlock) && !Waits(p.base, 0) && !Waits(nullptr, kBlock));
  for (uint32_t s = 0; s <= 22; ++s) {
    p.Set(kBlock + 32, s);
    CHECK(Waits(p.base, kBlock) == (s == 1));
  }
  p.Set(kBlock + 32, 5);
  const auto before = p.mem;
  CHECK(!Release(p.base, kBlock) && p.mem == before);
  p.Set(kBlock + 32, 1);
  p.base[kGs + 4038] = 1;   // a single-player game
  CHECK(!Waits(p.base, kBlock) && !Release(p.base, kBlock));
  p.base[kGs + 4038] = 0;
  p.Set(kGs + 19228, 0);
  CHECK(!Waits(p.base, kBlock));
}

// This PC leaves a stage it loads or plays. The loader's own part, as in the generated code (82479998): state 5 goes to 6, or to 12 with one noted.
void TestEndStage() {
  for (uint32_t from = 2; from <= 11; ++from) {
    for (const bool ends : {false, true}) {
      Pc p;
      p.SeedComes();
      p.Set(kBlock + 32, from);
      bool done = !ends;
      const int load = from <= 5 ? 40 : 0;
      for (int f = 0; f < 200; ++f) {
        if (!done) done = EndStage(p.base, kBlock);
        const uint32_t s = p.State();
        if (s < 5) p.Set(kBlock + 32, s + 1);
        else if (s == 5 && f >= load) p.Set(kBlock + 32, p.base[kBlock + 156] ? 12 : 6);
        // (6: this PC is in no session any more, so nobody's word comes: it waits for good, B-fork-online-refuse-ends-group)
        if (ends && f < load) CHECK(p.State() < 6);   // (the load is not cut short)
      }
      CHECK(p.State() == (ends ? 12u : from <= 6 ? 6u : from));
      if (ends) CHECK(done && p.base[kBlock + 156] == 1 && p.Get(kLobby + 248) == 0xFFFFFFFF && p.Get(kLobby + 252) == 0xFFFFFFFF);
    }
  }
  for (uint32_t late = 12; late <= 22; ++late) {   // ending already: nothing is written
    Pc p;
    p.Set(kBlock + 32, late);
    const auto before = p.mem;
    CHECK(EndStage(p.base, kBlock) && p.mem == before);
  }
  Pc single;
  single.Set(kBlock + 32, 11), single.base[kGs + 4038] = 1;
  const auto before = single.mem;
  CHECK(EndStage(single.base, kBlock) && single.mem == before);
  Pc bare;   // no lobby object: the stage ends all the same
  bare.Set(kBlock + 32, 6), bare.Set(kGs + 19228, 0);
  CHECK(EndStage(bare.base, kBlock) && bare.State() == 12);
  CHECK(EndStage(nullptr, kBlock) && EndStage(bare.base, 0));
}

// The host's go while this PC loads, and a load that stands still
constexpr uint32_t kManager = kFrom + 0x2C000, kMusicObj = kFrom + 0x2D000;
void TestLeftOutAndStalled() {
  Pc p;
  for (uint32_t s = 0; s <= 22; ++s) {
    p.Set(kBlock + 32, s);
    CHECK(GoTooEarly(p.base, kBlock) == (s < 6));
  }
  p.Set(kBlock + 32, 3);
  CHECK(!GoTooEarly(p.base, 0) && !GoTooEarly(nullptr, kBlock));
  p.base[kGs + 4038] = 1;
  CHECK(!GoTooEarly(p.base, kBlock));

  Pc q;   // stalled in state 3: it ends there once the files came, never with players
  q.SeedComes();
  q.Set(0x8291D9C8, kManager), q.Set(0x8291D9D0, kMusicObj);
  q.Set(kManager + 8, 0x1001);
  for (uint32_t s : {2u, 3u}) {
    q.Set(kBlock + 32, s);
    CHECK(!EndStage(q.base, kBlock, true) && q.State() == s && q.base[kBlock + 156] == 0);
  }
  q.Set(kManager + 8, 0x1000);
  CHECK(!EndStage(q.base, kBlock, true) && q.State() == 3);   // (the music's file is still to come)
  q.base[kMusicObj + 72] = 1;
  CHECK(!EndStage(q.base, kBlock, false) && q.State() == 3);   // (an ordinary leave goes on to state 5)
  CHECK(EndStage(q.base, kBlock, true) && q.Ended());

  for (uint32_t from : {2u, 3u}) {   // left out by the others' go: its load runs on, and no player is made
    Pc r;
    r.SeedComes();
    r.Set(0x8291D9C8, kManager), r.Set(0x8291D9D0, kMusicObj);
    r.Set(kManager + 8, 1), r.base[kMusicObj + 72] = 1;
    r.Set(kBlock + 32, from);
    CHECK(GoTooEarly(r.base, kBlock));   // (dropped: it would put state 7 here)
    int players = 0;
    bool done = false;
    for (int f = 0; f < 100; ++f) {
      if (f == 50) r.Set(kManager + 8, 0);
      if (!done) done = EndStage(r.base, kBlock, true);
      if (r.State() == 2 && f == 20) r.Set(kBlock + 32, 3);
      else if (r.State() == 3 && f >= 50) ++players, r.Set(kBlock + 32, 5);
    }
    CHECK(done && players == 0 && r.State() == 12);
  }
}

// The host is gone before this PC's stage has its first frame
void TestLostEarly() {
  Wait w;
  View v;
  v.waits = v.host = v.game_session = v.in_session = v.was_guest = true;
  CHECK(w.Step(v, 100) == Why::kLost);   // alone
  Wait with;
  v.others = v.group_host = true;
  uint64_t t = 100;
  CHECK(with.Step(v, t) == Why::kHold && with.Guest());
  for (; t < 100 + kSettle; t += 16) CHECK(with.Step(v, t) == Why::kHold);
  CHECK(with.Step(v, t + 16) == Why::kNone);   // the others are there: the stage starts with them
  Wait own;
  v.was_guest = v.others = false;
  CHECK(own.Step(v, 100) == Why::kNone && !own.Guest());
}

void TestRefusal() {
  Refusal r;
  CHECK(!r.Counts(7, 100));
  r.Begin(7, 1000);
  CHECK(r.Counts(7, 1016) && r.Counts(0, 1016));   // its room still there, or left
  r.See(0);
  CHECK(r.Counts(0, 2000) && !r.Counts(7, 2000) && !r.Counts(9, 2000));   // a new room, at the same address too
  CHECK(!r.Counts(0, 1000 + kRefusedFor));   // the stage never began
  r.Begin(7, 1000);
  r.Begun();
  r.See(0);
  CHECK(r.Counts(0, 1000 + 10 * kRefusedFor));   // a long load
  r.Clear();
  CHECK(!r.Counts(0, 1001) && !r.Counts(7, 1001));
  // the game made the refusing PC the host before its first frame: no seed of its own
  Wait w;
  View v;
  v.waits = v.host = v.game_session = v.in_session = v.refused = true;
  CHECK(w.Step(v, 100) == Why::kLost);
}

void TestMakesPlayers() {
  Pc p;
  for (uint32_t s = 0; s <= 22; ++s) {
    p.Set(kBlock + 32, s);
    p.base[kLobby + 235] = 0;
    CHECK(MakesPlayers(p.base, kBlock) == (s >= 2 && s <= 4));
    p.SeedComes();
    CHECK(MakesPlayers(p.base, kBlock) == (s <= 4));
  }
  p.Set(kBlock + 32, 3);
  p.base[kGs + 4038] = 1;
  CHECK(!MakesPlayers(p.base, kBlock) && !MakesPlayers(p.base, 0) && !MakesPlayers(nullptr, kBlock));
}

void TestLeave() {
  Leave l;
  CHECK(!l.Step(7, false, 100) && !l.Going());   // nothing asked for
  l.Begin(7, 1000);
  CHECK(!l.Step(7, true, 1000) && l.Going());    // busy: later
  CHECK(l.Step(7, false, 1016));
  CHECK(l.Step(7, false, 1032));                 // it did not take: again
  CHECK(!l.Step(0, false, 1048) && !l.Going());  // gone
  CHECK(!l.Step(9, false, 1064));                // the player's next room is left alone
  l.Begin(7, 2000);
  CHECK(!l.Step(9, false, 2016) && !l.Going());
  l.Begin(7, 3000);
  CHECK(!l.Step(7, true, 3000 + kLeaveFor) && !l.Going());   // not for ever
  l.Begin(0, 4000);
  CHECK(!l.Going());
}

}  // namespace

int main() {
  TestTheGameAlone();
  TestLate();
  TestSeedInTime();
  TestLost();
  TestHost();
  TestHostDies();
  TestClock();
  TestWaits();
  TestLeave();
  TestEndStage();
  TestLeftOutAndStalled();
  TestLostEarly();
  TestRefusal();
  TestMakesPlayers();
  if (g_failures) {
    std::printf("test_seedwait: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_seedwait: ok\n");
  return 0;
}
