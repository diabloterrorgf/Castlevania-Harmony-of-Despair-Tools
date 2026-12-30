// OpenHoD online: one enemy count for every PC (game/countsync.h): the wire, and PCs that settle a number over a fake
// network with delay, loss of a whole PC, joins, leaves and wrong stage files. Run by run_tests.cmd.
#include <algorithm>
#include <cstdio>
#include <deque>
#include <map>
#include <optional>
#include <vector>

#include "../game/countsync.h"

using namespace online::game::countsync;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static void TestWire() {
  for (What w : {What::kLoading, What::kOffer, What::kHold, What::kCount, What::kGone}) {
    const Msg m{w, 0x89ABCDEF, {9700, 12, 0xDEADBEEF}};
    const auto b = Encode(m);
    Msg o;
    CHECK(Decode(b.data(), b.size(), &o) && o.what == w && o.seed == m.seed);
    const bool stage = w == What::kOffer || w == What::kCount;
    CHECK(o.stage.count == (stage ? 9700u : 0u) && o.stage.floor == (stage ? 12u : 0u));
    CHECK(o.stage.digest == (stage ? 0xDEADBEEFu : 0u));
    for (size_t n = 0; n < b.size(); ++n) CHECK(!Decode(b.data(), n, &o));
    auto longer = b;
    longer.push_back(0);
    CHECK(!Decode(longer.data(), longer.size(), &o));
  }
  Msg o;
  auto b = Encode({What::kHold, 1, {}});
  b[0] = kVersion + 1;
  CHECK(!Decode(b.data(), b.size(), &o));
  b[0] = kVersion, b[1] = 0;
  CHECK(!Decode(b.data(), b.size(), &o));
  b[1] = 6;
  CHECK(!Decode(b.data(), b.size(), &o));
}

namespace {

constexpr uint32_t kSeed = 77;

struct Pc {
  Sync sync;
  Stage own{1000, 10, 42};
  uint64_t starts = 0, loads = 1000;  // ms: its stage begins, its files are there
  uint64_t hangs = UINT64_MAX;        // from here on no more of them come (one every 10 s before)
  bool in_game = true, runs = true;   // its stage task runs
  bool members_known = true;
  std::optional<Result> end;
  uint64_t ended = 0;
};

// Address 1 is the host
struct World {
  std::map<uint32_t, Pc> pcs;
  struct Mail {
    uint64_t at;
    uint32_t from, to;
    std::vector<uint8_t> data;
  };
  std::deque<Mail> mail;
  uint64_t now = 0, delay = 50;
  uint32_t seed = kSeed;
  bool host_only_left = false;  // the game's host is not the mesh's: the link stays when it goes

  void Post(uint32_t from, const Out& o) { mail.push_back({now + delay, from, o.to, Encode(o.msg)}); }
  void Tick() {
    while (!mail.empty() && mail.front().at <= now) {
      const Mail m = mail.front();
      mail.pop_front();
      const auto it = pcs.find(m.to);
      if (it == pcs.end() || !it->second.in_game || !pcs[m.from].in_game) continue;
      Msg msg;
      CHECK(Decode(m.data.data(), m.data.size(), &msg));
      Out back;
      if (it->second.sync.Take(m.from, msg, now, &back)) Post(m.to, back);
    }
    for (auto& [a, p] : pcs) {
      if (!p.runs || now < p.starts || p.end) continue;
      View v;
      v.in_session = p.in_game && (pcs[1].in_game || host_only_left);
      v.host = a == 1, v.host_addr = a == 1 ? 0 : 1;
      v.known = p.members_known;
      if (v.known)
        for (const auto& [b, q] : pcs)
          if (b != a && q.in_game) v.others.push_back(b);
      std::vector<Out> out;
      const uint64_t files = std::min(now, p.hangs) / 10'000;
      const Result r = p.sync.Step(seed, v, now >= p.loads ? &p.own : nullptr, files, now, &out);
      for (const Out& o : out) Post(a, o);
      if (r.verdict == Verdict::kWait) continue;
      p.end = r, p.ended = now;
      if (r.verdict == Verdict::kLeave) p.in_game = false;
    }
  }
  void Run(uint64_t until) {
    for (; now <= until; now += 16) Tick();
  }
};

bool Went(const Pc& p, uint32_t count) { return p.end && p.end->verdict == Verdict::kGo && p.end->count == count; }
bool Left(const Pc& p, Why w) { return p.end && p.end->verdict == Verdict::kLeave && p.end->why == w; }

}  // namespace

static void TestAgree() {
  World w;  // the lowest, whoever has it; loaded at different times
  w.pcs[1].own.count = 9000, w.pcs[2].own.count = 7000, w.pcs[3].own.count = 8000;
  w.pcs[2].loads = 40'000, w.pcs[3].starts = 5000, w.pcs[3].loads = 6000;
  w.Run(39'000);
  CHECK(!w.pcs[1].end && !w.pcs[2].end && !w.pcs[3].end);  // nobody goes before the last one's files are there
  w.Run(41'000);
  for (uint32_t a : {1u, 2u, 3u}) CHECK(Went(w.pcs[a], 7000));

  World h;  // the host has the least, and is the last
  h.pcs[1].own.count = 500, h.pcs[1].loads = 9000, h.pcs[2].own.count = 7000;
  h.Run(10'000);
  CHECK(Went(h.pcs[1], 500) && Went(h.pcs[2], 500));

  World alone;
  alone.pcs[1].own.count = 1234;
  alone.Run(2000);
  CHECK(Went(alone.pcs[1], 1234) && alone.pcs[1].end->why == Why::kAlone && alone.pcs[1].ended < 1100);
}

static void TestSilent() {
  World w;  // a PC that says nothing at all: the others go on after kSilence
  w.pcs[1], w.pcs[2], w.pcs[3].runs = false;
  w.pcs[3].own.count = 900;
  w.Run(kSilence - 1000);
  CHECK(!w.pcs[1].end && !w.pcs[2].end);
  w.Run(kSilence + 2000);
  CHECK(Went(w.pcs[1], 1000) && Went(w.pcs[2], 1000));
  // it wakes up: the others play without it
  w.pcs[3].runs = true;
  w.Run(kSilence + 5000);
  CHECK(Left(w.pcs[3], Why::kGone));

  World late;  // one that slept shorter than that is still waited for
  late.pcs[1], late.pcs[2].starts = kSilence - 3000;
  late.pcs[2].own.count = 900;
  late.Run(kSilence + 1000);
  CHECK(Went(late.pcs[1], 900) && Went(late.pcs[2], 900));

  World slow;  // a guest, then the host, whose files take half an hour: everyone waits, as they get on
  slow.pcs[1], slow.pcs[2], slow.pcs[3].loads = 1'800'000, slow.pcs[3].own.count = 900;
  slow.Run(1'799'000);
  CHECK(!slow.pcs[1].end && !slow.pcs[2].end && !slow.pcs[3].end);
  slow.Run(1'801'000);
  for (uint32_t a : {1u, 2u, 3u}) CHECK(Went(slow.pcs[a], 900));
  World host;
  host.pcs[1].loads = 1'800'000, host.pcs[2];
  host.Run(1'801'000);
  CHECK(Went(host.pcs[1], 1000) && Went(host.pcs[2], 1000) && host.pcs[2].ended >= 1'800'000);

  World hang;  // a guest whose files stop coming: it leaves by itself, and the others start
  hang.pcs[1], hang.pcs[2], hang.pcs[3].loads = UINT64_MAX, hang.pcs[3].hangs = 40'000;
  hang.Run(40'000 + kStall - 1000);
  CHECK(!hang.pcs[1].end && !hang.pcs[2].end && !hang.pcs[3].end);
  hang.Run(40'000 + kStall + 3000);
  CHECK(Went(hang.pcs[1], 1000) && Went(hang.pcs[2], 1000) && Left(hang.pcs[3], Why::kStalled));

  World mute;  // the host's stage never runs
  mute.pcs[1].runs = false, mute.pcs[2];
  mute.Run(kSilence + 3000);
  CHECK(Left(mute.pcs[2], Why::kNoAnswer) && mute.pcs[2].ended >= kSilence);

  World stuck;  // the host's files never come: it leaves, and the game is over for all
  stuck.pcs[1].loads = UINT64_MAX, stuck.pcs[1].hangs = 0, stuck.pcs[2];
  stuck.Run(kStall - 1000);
  CHECK(!stuck.pcs[1].end && !stuck.pcs[2].end);
  stuck.Run(kStall + 3000);
  CHECK(Left(stuck.pcs[1], Why::kStalled) && Went(stuck.pcs[2], 1000) && stuck.pcs[2].end->why == Why::kAlone);

  World blind;  // the member list can't be read: nobody to agree with is known, so it leaves in the end
  blind.pcs[1].members_known = false;
  blind.Run(kSilence + 1000);
  CHECK(Left(blind.pcs[1], Why::kNoAnswer) && blind.pcs[1].ended >= kSilence);

  {  // one long frame is no stall; files that come after all start the time again; a late stage has the PC's own number
    View g;
    g.in_session = g.known = true, g.host_addr = 1, g.others = {1};
    const Stage own{700, 10, 42};
    std::vector<Out> out;
    Sync s;
    CHECK(s.Step(kSeed, g, nullptr, 1, 0, &out).verdict == Verdict::kWait);
    CHECK(s.Step(kSeed, g, nullptr, 1, 5 * kStall, &out).verdict == Verdict::kWait);
    uint64_t now = 5 * kStall;
    for (uint64_t files : {1, 2})
      for (uint64_t t = 0; t < kStall - 2000; t += 16) CHECK(s.Step(kSeed, g, nullptr, files, now += 16, &out).verdict == Verdict::kWait);
    Result r;
    for (uint64_t t = 0; t < 3000 && r.verdict == Verdict::kWait; t += 16) r = s.Step(kSeed, g, nullptr, 2, now += 16, &out);
    CHECK(r.verdict == Verdict::kLeave && r.why == Why::kStalled);
    r = s.Step(kSeed, g, &own, 3, now += 16, &out);
    CHECK(r.verdict == Verdict::kLeave && r.count == 700);
  }
}

// A host of an older build whose own load hangs says HOLD for ever: the guest still gets on.
static void TestHeldForEver() {
  Sync s;
  View g;
  g.in_session = g.known = true;
  g.host = false, g.host_addr = 1, g.others = {1};
  const Stage own{1000, 10, 42};
  std::vector<Out> out;
  Out answer;
  Result r;
  uint64_t now = 10'000;
  s.Step(kSeed, g, nullptr, 1, now - 5000, &out);
  for (; now < 10'000 + kHoldCap; now += 1000) {
    s.Take(1, {What::kHold, kSeed, {}}, now, &answer);
    r = s.Step(kSeed, g, &own, 2, now, &out);
    CHECK(r.verdict == Verdict::kWait);
  }
  s.Take(1, {What::kHold, kSeed, {}}, now, &answer);
  r = s.Step(kSeed, g, &own, 2, now, &out);
  CHECK(r.verdict == Verdict::kLeave && r.why == Why::kNoAnswer && r.count == own.count);
}

static void TestJoinLeave() {
  World w;  // a guest leaves during the wait: the host stops waiting at once, its offer no longer counts
  w.pcs[1].loads = 8000, w.pcs[2].own.count = 100, w.pcs[3];
  w.Run(5000);
  w.pcs[2].in_game = false, w.pcs[2].runs = false;
  w.Run(9000);
  CHECK(Went(w.pcs[1], 1000) && Went(w.pcs[3], 1000));

  World j;  // somebody joins the room during the wait, without a stage: nobody waits for them
  j.pcs[1], j.pcs[2].loads = 8000;
  j.Run(3000);
  j.pcs[3].runs = false;
  j.Run(9000);
  CHECK(Went(j.pcs[1], 1000) && Went(j.pcs[2], 1000));

  World s;  // ... but for one that speaks of this stage (the host's list was read too early for it)
  s.pcs[1], s.pcs[2].loads = 8000;
  s.Run(3000);
  s.pcs[3].starts = 3500;
  s.pcs[3].own.count = 300;
  s.pcs[3].loads = 20'000;
  s.Run(19'000);
  CHECK(!s.pcs[1].end);
  s.Run(21'000);
  for (uint32_t a : {1u, 2u, 3u}) CHECK(Went(s.pcs[a], 300));

  World h;  // the host leaves: each goes on alone with its own number, at once
  h.pcs[1].loads = UINT64_MAX, h.pcs[2].own.count = 700, h.pcs[3];
  h.Run(5000);
  h.pcs[1].in_game = false, h.pcs[1].runs = false;
  h.Run(5100);
  CHECK(Went(h.pcs[2], 700) && h.pcs[2].end->why == Why::kAlone && Went(h.pcs[3], 1000));
}

static void TestHostGoes() {
  World w;  // the game's host leaves and the mesh stays: the guests would have different numbers, so they leave
  w.host_only_left = true;
  w.pcs[1].loads = UINT64_MAX, w.pcs[2], w.pcs[3].loads = 60'000;
  w.Run(5000);
  w.pcs[1].in_game = false, w.pcs[1].runs = false;
  w.Run(5100);
  CHECK(Left(w.pcs[2], Why::kHostLeft) && Left(w.pcs[3], Why::kHostLeft));
}

static void TestReady() {
  World w;
  w.pcs[1], w.pcs[2], w.pcs[3];
  w.Run(3000);
  View h;
  h.in_session = h.known = h.host = true, h.others = {2, 3};
  View g;
  g.in_session = g.known = true, g.host_addr = 1, g.others = {1, 3};
  std::vector<Out> out;
  Why leave = Why::kNone;
  Sync &host = w.pcs[1].sync, &guest = w.pcs[2].sync;
  CHECK(host.Ready(h, {2, 3}, 10'000, &out, &leave).empty() && leave == Why::kNone);
  CHECK(guest.Ready(g, {}, 10'000, &out, &leave).empty() && leave == Why::kNone);
  CHECK(host.Ready(h, {3}, 10'000 + kReadyCap - 1, &out, &leave).empty() && out.empty());
  auto gone = host.Ready(h, {3}, 10'000 + kReadyCap, &out, &leave);
  CHECK(gone.size() == 1 && gone[0] == 3 && out.size() == 1 && out[0].to == 3 && out[0].msg.what == What::kGone);
  CHECK(host.Ready(h, {3}, 10'000 + kReadyCap + 50, &out, &leave).size() == 1 && out.size() == 1 && leave == Why::kNone);
  Out back;  // it speaks again: told again
  CHECK(host.Take(3, {What::kOffer, kSeed, {1000, 10, 42}}, 1, &back) && back.msg.what == What::kGone);
  guest.Ready(g, {}, 10'000 + kReadyCap + kSilence - 1, &out, &leave);
  CHECK(leave == Why::kNone);
  guest.Ready(g, {}, 10'000 + kReadyCap + kSilence, &out, &leave);
  CHECK(leave == Why::kNoAnswer);
  guest.Take(1, {What::kGone, kSeed, {}}, 1, &back);
  guest.Ready(g, {}, 10'001, &out, &leave);
  CHECK(leave == Why::kGone);
  Sync none;  // no number was settled here (an official chapter): the game's own wait
  none.Ready(h, {2}, 0, &out, &leave);
  CHECK(none.Ready(h, {2}, 10 * kReadyCap, &out, &leave).empty() && leave == Why::kNone && out.size() == 1);
}

// A message is stamped on the pump's thread: it can be younger than the time the stage's frame began with
static void TestYoungerMessage() {
  const Stage own{1000, 10, 42};
  std::vector<Out> out;
  Out back;
  View h;
  h.in_session = h.known = h.host = true, h.others = {2};
  Sync host;
  host.Step(kSeed, h, nullptr, 0, 1000, &out);
  host.Take(2, {What::kLoading, kSeed, {}}, 2005, &back);
  CHECK(host.Step(kSeed, h, &own, 0, 2000, &out).verdict == Verdict::kWait && host.Waiting() == 1);
  View g;
  g.in_session = g.known = true, g.host_addr = 1, g.others = {1};
  Sync guest;
  guest.Step(kSeed, g, nullptr, 0, 1000, &out);
  guest.Take(1, {What::kHold, kSeed, {}}, 2005, &back);
  CHECK(guest.Step(kSeed, g, &own, 0, 2000, &out).verdict == Verdict::kWait);
}

// The host stops waiting for a guest after its number was settled
static void TestToldGone() {
  World w;
  w.pcs[1], w.pcs[2];
  w.Run(3000);
  Sync &host = w.pcs[1].sync, &guest = w.pcs[2].sync;
  CHECK(Went(w.pcs[2], 1000) && !guest.ToldGone() && !host.ToldGone());
  Out back;
  guest.Take(1, {What::kGone, kSeed + 1, {}}, w.now, &back);  // (another stage's)
  CHECK(!guest.ToldGone());
  guest.Take(1, {What::kGone, kSeed, {}}, w.now, &back);
  host.Take(2, {What::kGone, kSeed, {}}, w.now, &back);
  CHECK(guest.ToldGone() && !host.ToldGone());
  guest.StageOver();
  CHECK(!guest.ToldGone());

  Sync s;  // after a stage's end the same seed is settled anew
  const Stage a{5, 1, 1}, b{6, 1, 1};
  std::vector<Out> out;
  CHECK(s.Step(1, {}, &a, 0, 0, &out).count == 5);
  s.StageOver();
  CHECK(s.Step(1, {}, &b, 0, 10, &out).count == 6);
}

static void TestRefusals() {
  World w;  // another stage file: that PC leaves, its number is not used
  w.pcs[1], w.pcs[2].own = {50, 10, 43}, w.pcs[3].own.count = 900;
  w.Run(3000);
  CHECK(Went(w.pcs[1], 900) && Went(w.pcs[3], 900) && Left(w.pcs[2], Why::kDiffers));

  World f;  // no room for the bosses: that PC leaves by itself, the others don't follow it down
  f.pcs[1].loads = 4000, f.pcs[2].own = {9, 10, 42}, f.pcs[3].own.count = 10;
  f.Run(5000);
  CHECK(Left(f.pcs[2], Why::kTooSmall) && Went(f.pcs[1], 10) && Went(f.pcs[3], 10));

  World h;  // the host has no room for them: it leaves, the game is over for all
  h.pcs[1].own.count = 9, h.pcs[2];
  h.Run(3000);
  CHECK(Left(h.pcs[1], Why::kTooSmall) && Went(h.pcs[2], 1000) && h.pcs[2].end->why == Why::kAlone);

  World one;  // alone in its room: nobody to leave, it goes on as offline
  one.pcs[1].own.count = 9;
  one.Run(3000);
  CHECK(Went(one.pcs[1], 9) && one.pcs[1].end->why == Why::kAlone);
}

static void TestSwitches() {
  const auto is = [](const TestRule& r, bool host, bool mute, uint32_t number) {
    return r.on && r.host == host && r.mute == mute && r.number == number;
  };
  CHECK(is(ParseTest("guest=1", ""), false, false, 1) && is(ParseTest("host=mute", "3"), true, true, 0));
  CHECK(is(ParseTest("guest@2=7", "2"), false, false, 7) && !ParseTest("guest@2=7", "3").on && !ParseTest("guest@2=7", "").on);
  CHECK(is(ParseTest("host@1=30", ""), true, false, 30) && !ParseTest("host@1=30", "12").on);
  for (const char* bad : {"", "guest", "guest=", "guest=x", "guest=5s", "other=1", "guest@=1", "@2=1", "=1"}) CHECK(!ParseTest(bad, "2").on);
}

static void TestStallAfterLeave() {   // the host left while this PC's files loaded, and then they stop coming
  Sync s;
  View v;
  v.in_session = v.known = true, v.host_addr = 1, v.others = {1, 2};
  std::vector<Out> out;
  uint64_t now = 0;
  CHECK(s.Step(5, v, nullptr, 1, now, &out).verdict == Verdict::kWait);
  v.others = {2};
  CHECK(s.Step(5, v, nullptr, 2, now += 16, &out).why == Why::kHostLeft);
  for (; now < kStall - 1000; now += 16) CHECK(s.Step(5, v, nullptr, 2, now, &out).why == Why::kHostLeft);
  for (const uint64_t end = now + 2000; now < end; now += 16) s.Step(5, v, nullptr, 2, now, &out);
  const Result r = s.Step(5, v, nullptr, 2, now, &out);
  CHECK(r.verdict == Verdict::kLeave && r.why == Why::kStalled);
  const Stage own{50, 1, 1};   // they came after all
  const Result late = s.Step(5, v, &own, 3, now += 16, &out);
  CHECK(late.verdict == Verdict::kLeave && late.count == 50);
}

static void TestNextStage() {
  World w;  // the next stage has a new seed: the last one's messages and number are not used
  w.pcs[1].own.count = 400, w.pcs[2];
  w.Run(3000);
  CHECK(Went(w.pcs[1], 400) && Went(w.pcs[2], 400));
  w.seed = kSeed + 1;
  for (auto& [a, p] : w.pcs) p.end.reset(), p.loads = w.now + 500, p.own.count = 800 + a;
  w.pcs[1].loads = w.now + 3000;  // (the guest is there first: its offer waits for the host's stage)
  w.Run(5900);
  CHECK(!w.pcs[2].end);
  w.Run(8000);
  CHECK(Went(w.pcs[1], 801) && Went(w.pcs[2], 801));

  Sync s;  // the same answer again after the end, until another stage; Clear forgets it
  const Stage own{5, 1, 1};
  std::vector<Out> out;
  CHECK(s.Step(1, {}, nullptr, 0, 0, &out).verdict == Verdict::kWait);
  CHECK(s.Step(1, {}, &own, 0, 10, &out).count == 5);
  const Stage other{6, 1, 1};
  CHECK(s.Step(1, {}, &other, 0, 20, &out).count == 5);
  s.Clear();
  CHECK(s.Step(1, {}, &other, 0, 30, &out).count == 6 && out.empty());
}

int main() {
  TestWire();
  TestAgree();
  TestSilent();
  TestHeldForEver();
  TestJoinLeave();
  TestHostGoes();
  TestReady();
  TestYoungerMessage();
  TestToldGone();
  TestRefusals();
  TestStallAfterLeave();
  TestSwitches();
  TestNextStage();
  if (g_failures) {
    std::printf("test_countsync: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_countsync: all passed\n");
  return 0;
}
