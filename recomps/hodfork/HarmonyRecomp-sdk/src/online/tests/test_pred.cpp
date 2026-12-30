// OpenHoD online: R1 step 6, the prediction block (hod/net/records_pred.h), the measurements (game/measure.h) and
// the predictor (game/pred.h). Run by run_tests.cmd.
#include <cmath>
#include <deque>
#include <cstdio>
#include <string>
#include <vector>

#include "../../hod/net/records_pred.h"
#include "../game/measure.h"
#include "../game/pred.h"

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static bool Near(double a, double b, double eps = 1e-3) { return std::fabs(a - b) < eps; }

static void TestBlockWire() {
  namespace hp = hod::net::pred;
  hp::Block b;
  b.tick = 0x01020304u;
  b.vx = -123.5f;
  b.vy = 7.25f;
  uint8_t raw[hp::kBlockSize];
  hp::Store(b, raw);
  CHECK(raw[0] == 1 && raw[1] == 2 && raw[2] == 3 && raw[3] == 4);  // big-endian
  const hp::Block c = hp::Load(raw);
  CHECK(c.tick == b.tick && c.vx == b.vx && c.vy == b.vy);
  CHECK((hp::kTrailFlag & 60) == 0);  // the trail count (at most 60) never sets the flag
  // no slots: no block, and OnRecord is a no-op
  hp::Block out;
  CHECK(!hp::MakeBlock(0x1000, &out));
  hp::OnRecord(1, 0x1000, 0, nullptr, 0.f, 0.f);
}

static void TestMeasure() {
  using namespace online::game::measure;
  LinkStats s;
  CHECK(s.Empty());
  // 10 records, one every 100 ms, delays 10, 12, 10, 14, ... ms; one unstamped
  int64_t t = 1000000;
  for (int i = 0; i < 10; ++i) {
    const int64_t d = (i % 2 == 0) ? 10000 : 12000 + 1000 * (i / 2);
    s.OnRecord(i == 9 ? 1 : 0, t, i != 5, t - d);
    t += 100000;
  }
  s.OnApply(t, t - 20000);
  const LinkStats::Summary m = s.Take(t);
  CHECK(m.records == 10 && m.pama == 9 && m.stamped == 9);
  CHECK(Near(m.seconds, 1.0));
  CHECK(Near(m.rate, 10.0) && Near(m.pama_rate, 9.0));
  CHECK(Near(m.gap_max_ms, 100.0));
  CHECK(m.delay.n == 9 && Near(m.delay.p50_ms, 10.0) && m.delay.max_ms >= 16.0 - 1e-9);
  CHECK(m.jitter_ms > 0);
  CHECK(m.apply.n == 1 && Near(m.apply.mean_ms, 20.0));
  const std::string line = Line("member 2", m);
  CHECK(line.find("R1 measure: member 2:") == 0);
  CHECK(line.find("records 10") != std::string::npos);
  // the window restarted: empty, but the gap spans the boundary
  CHECK(s.Empty());
  s.OnRecord(0, t + 250000, false, 0);
  const LinkStats::Summary m2 = s.Take(t + 300000);
  CHECK(m2.records == 1 && Near(m2.gap_max_ms, 350.0) && m2.delay.n == 0);

  AudioWatch a;
  CHECK(a.OnPlayStart(5, 100).empty());  // no enter seen
  a.OnStageEnter(5, 1000000);
  const std::string load = a.OnPlayStart(9, 4500000);
  CHECK(load.find("stage load 3.50 s, 4 underrun(s)") != std::string::npos);
  CHECK(a.OnWindow(9, 5000000, false).empty());
  CHECK(a.OnWindow(12, 6000000, false).find("play 1.0 s, 3 underrun(s)") != std::string::npos);
  CHECK(a.OnWindow(12, 7000000, true).find("0 underrun(s)") != std::string::npos);
}

static void TestPredictor() {
  using namespace online::game::pred;
  // Match: newest with the x, older dropped; Axe Armor's y offset tolerated
  std::deque<Stamp> q;
  for (int i = 0; i < 10; ++i) {
    Stamp s;
    s.x = 100.f + i;
    s.y = 50.f;
    s.sent_us = i;
    Push(&q, s);
  }
  CHECK(q.size() == kStampKeep);  // the two oldest went
  Stamp got;
  CHECK(!Match(&q, q.size(), 100.f, 50.f, &got));  // pushed out
  CHECK(Match(&q, q.size(), 105.f, 50.f + 30.f, &got) && got.sent_us == 5 && q.size() == 4);
  CHECK(!Match(&q, q.size(), 105.f, 50.f, &got));     // gone with it
  CHECK(!Match(&q, q.size(), 107.f, 200.f, &got));    // y too far
  CHECK(Match(&q, q.size(), 109.f, 50.f, &got) && q.empty());
  // only the stamps known at the drain's start: a later one with the same x stays for its own replay
  Stamp a, b;
  a.x = b.x = 7.f;
  a.sent_us = 1;
  b.sent_us = 2;
  Push(&q, a);
  Push(&q, b);
  CHECK(Match(&q, 1, 7.f, 0.f, &got) && got.sent_us == 1 && q.size() == 1);
  CHECK(!Match(&q, 0, 7.f, 0.f, &got) && q.size() == 1);

  // Target: lead = v x age, capped in age and length; unstamped or too fast: no lead
  Stamp s;
  s.stamped = true;
  s.vx = 300.f;
  s.vy = 0.f;
  s.sent_us = 1000000;
  float tx, ty;
  Target(s, 10.f, 20.f, 1050000, &tx, &ty);
  CHECK(Near(tx, 25.f) && Near(ty, 20.f));  // 50 ms x 300 px/s
  Target(s, 10.f, 20.f, 1000000 + 1000000, &tx, &ty);
  CHECK(Near(tx, 10.f + 60.f));  // age capped at 200 ms
  s.vx = 1000.f;
  Target(s, 10.f, 20.f, 1000000 + 150000, &tx, &ty);
  CHECK(Near(tx, 10.f + kMaxLead));  // lead capped
  s.vx = 5000.f;
  Target(s, 10.f, 20.f, 1050000, &tx, &ty);
  CHECK(Near(tx, 10.f));  // not trusted
  s.vx = 300.f;
  Target(s, 10.f, 20.f, 900000, &tx, &ty);
  CHECK(Near(tx, 10.f));  // stamped in our future: no lead
  s.stamped = false;
  Target(s, 10.f, 20.f, 1050000, &tx, &ty);
  CHECK(Near(tx, 10.f));

  // OnApplied, small error: the copy keeps its own place plus 1/6 of e, the rest over 5 frames, sum = e
  Copy c;
  // before 100; the drain snapped it back to 90 (the record); target 112
  Step st = OnApplied(&c, 100.f, 0.f, 90.f, 0.f, 112.f, 0.f);
  CHECK(st.eased && Near(st.err, 12.f));
  CHECK(Near(90.f + st.dx, 102.f));  // 100 + 12/6
  float sum = 2.f;
  int frames = 0;
  for (int i = 0; i < 10; ++i) {
    const Step f = OnFrame(&c);
    if (f.dx != 0.f) ++frames;
    sum += f.dx;
    CHECK(std::fabs(f.dx) <= 12.f / kEaseFrames + 1e-4f);  // no step above e / kEaseFrames
  }
  CHECK(frames == kEaseFrames - 1 && Near(sum, 12.f) && c.left == 0);
  // a new record mid-ease replaces what was left
  OnApplied(&c, 0.f, 0.f, 0.f, 0.f, 6.f, 0.f);
  OnFrame(&c);
  st = OnApplied(&c, 50.f, 50.f, 50.f, 50.f, 50.f, 50.f);
  // (an error of zero is Settled: the copy is at T, nothing is left to ease)
  CHECK(st.eased && Near(st.dx, 0.f) && c.left == 0 && Near(c.rx, 0.f));
  // and a mid-ease record with a real error starts a new ease from it
  OnApplied(&c, 0.f, 0.f, 0.f, 0.f, 6.f, 0.f);
  OnFrame(&c);
  st = OnApplied(&c, 50.f, 0.f, 50.f, 0.f, 56.f, 0.f);
  CHECK(st.eased && Near(st.dx, 1.f) && c.left == kEaseFrames - 1 && Near(c.rx, 5.f));
  // large error: the record wins plus its lead, nothing left to ease
  st = OnApplied(&c, 0.f, 0.f, 500.f, 300.f, 510.f, 300.f);
  CHECK(!st.eased && Near(st.dx, 10.f) && Near(st.dy, 0.f) && c.left == 0);
  CHECK(OnFrame(&c).dx == 0.f);
  // exactly at the limit still eases
  st = OnApplied(&c, 0.f, 0.f, 0.f, 0.f, kEaseMax, 0.f);
  CHECK(st.eased);
}

// The copy's side of one frame, as pred_game.cpp OnNudge does it: p is where the copy was before the drain, n where
// the drain left it (the record when one was applied, else p). Returns where the copy ends; counts applied records.
static float FrameX(online::game::pred::Copy* c, float p, float n, bool queued, float tx, int* applied) {
  using namespace online::game::pred;
  Step st;
  if (queued && n != p) {
    if (!Settled(n, 0.f, p, 0.f)) ++*applied;
    st = OnApplied(c, p, 0.f, n, 0.f, tx, 0.f);
  } else {
    st = OnFrame(c);
  }
  return n + st.dx;
}

static void TestSettle() {
  using namespace online::game::pred;
  // Settled: 1-3 float ulps apart is the same place, at small and wide-map positions; 0.01 px apart is not (x and y)
  for (float x : {0.f, 3.f, 517.3f, 1000.3f, 6000.7f, 30000.1f, -812.6f}) {
    float y = x;
    for (int k = 1; k <= 3; ++k) {
      y = std::nextafter(y, 1e9f);
      CHECK(Settled(x, 5.f, y, 5.f) && Settled(5.f, x, 5.f, y));
    }
  }
  CHECK(!Settled(1000.3f, 0.f, 1000.31f, 0.f) && !Settled(0.f, 1000.3f, 0.f, 1000.31f));
  CHECK(!Settled(0.f, 0.f, 0.002f, 0.f));

  // OnApplied with an error of a few ulps: the copy goes to T exactly, nothing left to ease
  {
    Copy c;
    const float r = 1000.3f;
    float b = r;
    for (int k = 0; k < 3; ++k) b = std::nextafter(b, 1e9f);
    const Step st = OnApplied(&c, b, 0.f, r, 0.f, r, 0.f);
    CHECK(st.eased && r + st.dx == r && c.left == 0 && OnFrame(&c).dx == 0.f);
  }

  // A stopped sender, the copy 1-3 ulps off its record (R1_NETSYNC_DESIGN.md §10.5a): identical records every 6
  // frames count as nothing and the copy sits on the record
  for (int k = 1; k <= 3; ++k) {
    Copy c;
    const float r = 6000.7f;
    float p = r;
    for (int i = 0; i < k; ++i) p = std::nextafter(p, -1e9f);
    int applied = 0;
    for (int f = 0; f < 600; ++f) {
      const bool rec = f % 6 == 0;
      p = FrameX(&c, p, rec ? r : p, rec, r, &applied);
    }
    CHECK(applied == 0 && p == r);
  }

  // Walking, then stopping: each record shows where the sender was 5 frames (~80 ms) earlier, with its velocity then;
  // the copy moves on its own with the last record's velocity. Once the sender stops, at most the first two records
  // count, then none, and the copy ends on the record exactly
  {
    Copy c;
    const float v = 137.f;  // px/s
    std::vector<float> trail;
    float sender = 1000.3f, p = sender, vel = 0.f;
    int applied = 0, applied_after = 0;
    for (int f = 0; f < 600; ++f) {
      const bool moving = f < 240;
      sender += (moving ? v : 0.f) / 60.f;
      trail.push_back(sender);
      const float before = p + vel / 60.f;  // the copy's own motion
      const bool rec = f % 6 == 0 && f >= 5;
      float n = before, t = before;
      if (rec) {
        const bool sent_moving = f - 5 < 240;
        n = trail[f - 5];
        vel = sent_moving ? v : 0.f;
        t = n + vel * (5.f / 60.f);  // the lead: velocity x age
      }
      p = FrameX(&c, before, n, rec, t, f >= 258 ? &applied_after : &applied);
    }
    CHECK(applied > 30 && applied_after == 0 && p == sender);
  }
}

int main() {
  TestBlockWire();
  TestMeasure();
  TestPredictor();
  TestSettle();
  if (g_failures) {
    std::printf("test_pred: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_pred: all passed\n");
  return 0;
}
