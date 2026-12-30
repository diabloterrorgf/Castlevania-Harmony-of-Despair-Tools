// openhod: Quit Stage's request and wire (src/hod/quitstage/quitstage.h, T-recomp-fork-quit-stage).
#include <algorithm>
#include <atomic>
#include <bit>
#include <cstdio>
#include <thread>
#include <vector>

#include "../ports/port_common.h"
#include "../quitstage/quitstage.h"

namespace qs = hod::quitstage;
static int g_fail = 0, g_told = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

// The game's compare as 825950B0 makes it at the time's end (loc_82595404 on): own score, the best of all -> 2 won, 3 draw, 4 lost
static int Compare(uint8_t* b, uint8_t self) {
  int32_t mine = -1, best = -1;
  int n = 0;
  for (uint32_t i = 0; i < 6 && hod::port::L8(b, 0x82933588u + 19408 + 8 * i); ++i, ++n) {
    const int32_t score = static_cast<int32_t>(hod::port::L32(b, 0x82933588u + 19412 + 8 * i));
    if (hod::port::L8(b, 0x82933588u + 19408 + 8 * i) == self) mine = score;
    best = std::max(best, score);
  }
  if (n && best != mine) return 4;
  return n && !mine ? 3 : 2;
}

// Rounds that a level's script ends, on the host and on every guest: the same winner everywhere, whatever the scores were
static void Rounds() {
  constexpr uint32_t kData = 0x82933588u;
  // (each PC has a memory of its own that begins at the game data)
  constexpr size_t kSize = 0x5000;
  const uint8_t ids[] = {1, 2, 5, 70};
  struct Case { qs::PointList points; int want[4]; };
  const Case cases[] = {
      {{{5, 1}}, {4, 4, 2, 4}},                      // one winner by name
      {{{1, 3}, {2, 2}}, {2, 4, 4, 4}},              // 3 coins to 2
      {{{1, 2}, {2, 2}, {5, 1}}, {2, 2, 4, 4}},      // two have the most: both won, as with equal scores
      {{{1, 0}, {2, 0}}, {3, 3, 3, 3}},              // nobody has any
      {{{70, 99999}}, {4, 4, 4, 2}},
      {{{9, 1}}, {3, 3, 3, 3}},                      // the winner has left
      {{}, {4, 2, 4, 4}},                            // no points: the game's scores
  };
  static std::vector<uint8_t> wire;
  for (const Case& c : cases) {
    wire.clear();
    qs::SetFailHook([] { wire = qs::EncodeEnd(7, qs::PointsAsked()); });
    for (int pc = 0; pc < 4; ++pc) {   // (0: the host)
      std::vector<uint8_t> data(kSize), manager(0x200);
      uint8_t* b = data.data() - kData;
      for (int i = 0; i < 4; ++i) {
        b[kData + 19408 + 8 * i] = ids[i];
        hod::port::S32(b, kData + 19412 + 8 * i, i == 1 ? 5000 : 100 * i);   // (the scores: player 2 leads)
      }
      for (uint32_t part : {19288, 19324, 19360, 19396, 19400}) hod::port::S32(b, kData + part, 11);
      hod::port::S32(manager.data(), 100, std::bit_cast<uint32_t>(180.0f));
      qs::PointList points = c.points;
      if (pc) {
        uint32_t run = 0;
        CHECK(qs::DecodeEnd(wire.data(), wire.size(), &run, &points) && run == 7 && points == c.points);
      }
      CHECK(qs::AnyMember(b, points) == (!points.empty() && points[0].member != 9));
      CHECK(qs::Nobody(b) == (qs::PointList{{1, 0}, {2, 0}, {5, 0}, {70, 0}}));   // ({}: as the round where nobody has any)
      qs::SetPoints(points, ids[pc]);
      qs::Request(pc == 0);
      // (TimeUp has one base for both: the clock's part is tested above, this is what it writes besides)
      if (!points.empty()) qs::WritePoints(b, qs::PointsAsked(), ids[pc]);
      if (pc == 0) CHECK(qs::AllDead(0) == 1 && !wire.empty());   // (AllDead stands in for TimeUp: the request taken, END sent)
      else CHECK(qs::AllDead(0) == 1);
      CHECK(qs::PointsAsked().empty());
      CHECK(Compare(b, ids[pc]) == c.want[pc]);
      uint32_t own = 0, given = 0;
      for (uint32_t part : {19288, 19324, 19360, 19396, 19400}) own += hod::port::L32(b, kData + part);
      for (const qs::Points& p : points) given = p.member == ids[pc] ? p.points : given;
      CHECK(own == (points.empty() ? 55 : given));   // (what the results page shows and tells the others)
    }
  }
  // a request that never came to its end takes its points along
  qs::SetPoints({{1, 5}}, 1), qs::Request(true), qs::Reset();
  CHECK(qs::PointsAsked().empty() && !qs::Requested());
  std::vector<uint8_t> none(kSize);
  CHECK(qs::AnyMember(none.data() - kData, {{32, 1}}));   // (no row yet: nobody can say)
  // the wire: what Encode never makes
  uint32_t run = 0;
  qs::PointList pts;
  const auto good = qs::EncodeEnd(1, {{1, 5}, {2, 6}});
  CHECK(good.size() == qs::kEndBytes + 2 * qs::kPointBytes && qs::DecodeEnd(good.data(), good.size(), &run, &pts) && pts.size() == 2);
  for (const auto& bad : {qs::EncodeEnd(1, {{0, 5}}), qs::EncodeEnd(1, {{1, 5}, {1, 6}}), qs::EncodeEnd(1, {{1, 100000}})})
    CHECK(!qs::DecodeEnd(bad.data(), bad.size(), &run, &pts));
  CHECK(!qs::DecodeEnd(good.data(), good.size() - 1, &run, &pts) && !qs::DecodeEnd(good.data(), 6, &run, &pts));
}

// The game's 82224158: the member's row, or the first free one
static void Row(uint8_t* b, uint8_t member, uint32_t score) {
  constexpr uint32_t kTable = 0x82933588u + 19408;
  int free = -1;
  for (int i = 0; i < 6; ++i) {
    const uint8_t have = hod::port::L8(b, kTable + 8 * i);
    if (have == member) return hod::port::S32(b, kTable + 8 * i + 4, score);
    if (!have && free < 0) free = i;
  }
  if (free < 0) return;
  hod::port::S8(b, kTable + 8 * free, member);
  hod::port::S32(b, kTable + 8 * free + 4, score);
}

// Player records that were under way when the points were written: each has its sender's old score (B-fork-survival-points-overwritten)
static void LateRecords() {
  constexpr uint32_t kData = 0x82933588u;
  const auto score = [](uint8_t* b, uint8_t member) {
    for (uint32_t i = 0; i < 6; ++i)
      if (hod::port::L8(b, kData + 19408 + 8 * i) == member) return hod::port::L32(b, kData + 19412 + 8 * i);
    return ~0u;
  };
  const uint8_t ids[] = {1, 2, 5};
  const qs::PointList points{{1, 2}, {2, 3}};   // (the third has none)
  for (int pc = 0; pc < 3; ++pc) {
    std::vector<uint8_t> data(0x5000);
    uint8_t* b = data.data() - kData;
    const auto record = [&](uint8_t member, uint32_t s) { qs::StoreScore(member, s, [&](uint32_t v) { Row(b, member, v); }); };
    qs::NewRound();
    record(1, 0), record(5, 900);
    CHECK(score(b, 1) == 0 && score(b, 5) == 900);   // (no points stand: the game's scores)
    qs::WritePoints(b, points, ids[pc]);
    CHECK(score(b, 1) == 2 && score(b, 5) == 0);
    record(1, 0), record(5, 900);
    record(2, 0);                                    // (his first record of all: a new row)
    qs::Reset();                                     // (the stage ends; the results are shown)
    record(2, 0);
    CHECK(score(b, 1) == 2 && score(b, 2) == 3 && score(b, 5) == 0);
    CHECK(Compare(b, ids[pc]) == (pc == 1 ? 2 : 4));
    qs::NewRound();
    record(2, 7);
    CHECK(score(b, 2) == 7);
  }
  // records on another thread all the while: never an old score after the points
  std::vector<uint8_t> data(0x5000);
  uint8_t* b = data.data() - kData;
  for (int i = 0; i < 300; ++i) {
    qs::NewRound();
    std::atomic<bool> on{false}, stop{false};
    std::thread pump([&] {
      while (!stop) {
        qs::StoreScore(2, 0, [&](uint32_t v) { Row(b, 2, v); });
        on = true;
      }
    });
    while (!on) std::this_thread::yield();
    qs::WritePoints(b, points, 1);
    {
      std::lock_guard lock(qs::ScoreLock());
      CHECK(score(b, 2) == 3);
    }
    stop = true;
    pump.join();
    CHECK(score(b, 2) == 3);
  }
  qs::NewRound();
}

int main() {
  qs::SetFailHook([] { ++g_told; });
  // nothing asked: the game's own answer, whole
  CHECK(qs::AllDead(0) == 0 && qs::AllDead(1) == 1 && qs::AllDead(0x100) == 0x100 && g_told == 0);
  // asked here: failed once, the others told once
  qs::Request(true);
  CHECK(qs::Requested() && qs::AllDead(0) == 1 && g_told == 1);
  CHECK(!qs::Requested() && qs::AllDead(0) == 0 && g_told == 1);
  // the host's word: failed here too, nobody told
  qs::Request(false);
  CHECK(qs::AllDead(0) == 1 && g_told == 1);
  // asked twice before the update: once
  qs::Request(true), qs::Request(true);
  CHECK(qs::AllDead(0) == 1 && qs::AllDead(0) == 0 && g_told == 2);
  // every player dead in the same frame: still one end, and the guests are told
  qs::Request(true);
  CHECK(qs::AllDead(1) == 1 && g_told == 3);
  // the stage ended otherwise before the request was read: the next stage does not fail
  qs::Request(true);
  qs::Reset();
  CHECK(qs::AllDead(0) == 0 && g_told == 3);

  // Survival: the manager's clock (elapsed +80, penalty +92, the shown one +96, the limit +100) goes to its end once
  std::vector<uint8_t> mem(0x200);
  const uint32_t mgr = 0x40;
  auto put = [&](uint32_t at, float v) { hod::port::S32(mem.data(), mgr + at, std::bit_cast<uint32_t>(v)); };
  auto get = [&](uint32_t at) { return std::bit_cast<float>(hod::port::L32(mem.data(), mgr + at)); };
  put(80, 12.5f), put(100, 180.0f);
  qs::TimeUp(mem.data(), mgr);
  CHECK(get(80) == 12.5f && g_told == 3);
  qs::Request(true);
  qs::TimeUp(mem.data(), mgr);
  CHECK(get(80) == 180.0f && get(92) == 0.0f && get(100) == 180.0f && g_told == 4 && !qs::Requested());
  // a guest, with a penalty: the time that is left goes, nobody is told
  put(80, 12.5f), put(92, 30.0f), put(96, 10.0f);
  qs::Request(false);
  qs::TimeUp(mem.data(), mgr);
  CHECK(get(80) + get(92) == 180.0f && get(96) == 30.0f && g_told == 4);
  // the clock never goes back
  put(80, 179.0f);
  qs::Request(false);
  qs::TimeUp(mem.data(), mgr);
  CHECK(get(80) == 179.0f);

  uint32_t run = 0;
  qs::PointList pts;
  const auto wire = qs::EncodeEnd(0x89ABCDEFu);
  CHECK(wire.size() == qs::kEndBytes && qs::DecodeEnd(wire.data(), wire.size(), &run, &pts) && run == 0x89ABCDEFu);
  CHECK(!qs::DecodeEnd(wire.data(), wire.size() - 1, &run, &pts) && !qs::DecodeEnd(nullptr, 6, &run, &pts));
  auto other = wire;
  other[0] = 1;   // (of a build before the points)
  CHECK(!qs::DecodeEnd(other.data(), other.size(), &run, &pts));

  CHECK(qs::Judge(5, 5, true, false) == qs::Take::kApply);
  CHECK(qs::Judge(5, 5, false, false) == qs::Take::kNotFromHost);   // a guest's word
  CHECK(qs::Judge(4, 5, true, false) == qs::Take::kOtherRun);       // a late one, of the stage before
  CHECK(qs::Judge(5, 5, true, true) == qs::Take::kWeDecide);        // the host takes none

  // a host and a guest in Survival, each with its own clock: the host's press, its END over the wire, the guest's update
  std::vector<uint8_t> pc[2] = {std::vector<uint8_t>(0x200), std::vector<uint8_t>(0x200)};
  auto field = [&](int i, uint32_t at) { return std::bit_cast<float>(hod::port::L32(pc[i].data(), mgr + at)); };
  for (int i = 0; i < 2; ++i) {
    hod::port::S32(pc[i].data(), mgr + 80, std::bit_cast<uint32_t>(i ? 41.0f : 40.0f));
    hod::port::S32(pc[i].data(), mgr + 100, std::bit_cast<uint32_t>(180.0f));
  }
  static std::vector<uint8_t> sent;
  sent.clear();
  qs::SetFailHook([] { sent = qs::EncodeEnd(0x1234u); });
  auto time_up = [&](int i) { return field(i, 80) + field(i, 92) >= field(i, 100); };   // (825950B0's test)
  qs::Request(true);
  qs::TimeUp(pc[0].data(), mgr);
  CHECK(time_up(0) && !time_up(1) && !sent.empty());
  qs::TimeUp(pc[1].data(), mgr);   // (nothing has arrived yet: the guest's clock runs)
  CHECK(!time_up(1));
  CHECK(qs::DecodeEnd(sent.data(), sent.size(), &run, &pts) && qs::Judge(run, 0x1234u, true, false) == qs::Take::kApply);
  sent.clear();
  qs::Request(false);
  qs::TimeUp(pc[1].data(), mgr);
  CHECK(time_up(1) && sent.empty());   // (and the guest tells nobody)
  // the guest's task: its own win, loss or draw, time up while there is none, never "failed"
  for (int own : {2, 3, 4}) CHECK(qs::TaskResult(true, own) == own);
  CHECK(qs::TaskResult(true, 0) == -1);
  CHECK(qs::TaskResult(false, 0) == -2 && qs::TaskResult(false, 1) == -2);

  Rounds();
  LateRecords();
  std::printf("test_quitstage: %s\n", g_fail ? "FAILED" : "OK");
  return g_fail ? 1 : 0;
}
