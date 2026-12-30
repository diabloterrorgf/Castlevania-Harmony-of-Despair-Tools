// OpenHoD online: R1 step 4b part 2, EST and easing (game/est.h), plus owners::Info. Run by run_tests.cmd.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <deque>
#include <utility>
#include <vector>

#include "../../hod/levelrules/paths_core.h"
#include "../game/est.h"
#include "../game/owners.h"

using namespace online::game::est;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static bool Near(float a, float b) { return std::fabs(a - b) < 1e-3f; }

static void TestWire() {
  std::vector<Est> v;
  for (int i = 0; i < 40; ++i) {
    Est e;
    e.net_id = static_cast<uint16_t>(i + 1);
    e.gen = static_cast<uint8_t>(i);
    e.epoch = static_cast<uint16_t>(1000 + i);
    e.x = 100.5f + i;
    e.y = -20.25f;
    e.vx = 60.f;
    e.vy = -120.f;
    e.facing = i & 1;
    e.hp = 17.5f;
    v.push_back(e);
  }
  uint16_t seq = 7;
  const auto msgs = Encode(v, &seq, 1234);
  CHECK(msgs.size() == 2);  // 36 + 4
  CHECK(seq == 9);
  std::vector<Est> a, b;
  uint32_t fa = 0, fb = 0;
  CHECK(Decode(msgs[0].data(), msgs[0].size(), &a, &fa));
  CHECK(Decode(msgs[1].data(), msgs[1].size(), &b, &fb));
  CHECK(fa == 1234 && fb == 1234);
  CHECK(a.size() == kPerMessage && b.size() == 4);
  CHECK(a[3].net_id == 4 && a[3].gen == 3 && a[3].epoch == 1003 && Near(a[3].x, 103.5f) && Near(a[3].y, -20.25f));
  CHECK(Near(a[3].vx, 60.f) && Near(a[3].vy, -120.f) && a[3].facing == 1 && Near(a[3].hp, 17.5f));
  CHECK(b[3].net_id == 40);
  // Wrong kind, short, trailing byte, bad float: rejected.
  auto bad = msgs[1];
  bad[1] = 2;
  CHECK(!Decode(bad.data(), bad.size(), &a, nullptr));
  bad = msgs[1];
  bad.push_back(0);
  CHECK(!Decode(bad.data(), bad.size(), &a, nullptr));
  CHECK(!Decode(msgs[1].data(), 9, &a, nullptr));
  bad = msgs[1];
  bad[10 + 5 + 3] = 0x7F;  // x of record 0: exponent all ones -> NaN/inf
  bad[10 + 5 + 2] = 0xC0;
  CHECK(Decode(bad.data(), bad.size(), &a, nullptr) && a.size() == 3 && a[0].net_id == 38);  // only that record goes
  Est huge;
  huge.hp = 99999999.f;
  CHECK(Sendable(huge));
  huge.vx = 2e7f;
  CHECK(!Sendable(huge));
  CHECK(Encode({}, &seq, 1).empty());
}

static void TestSchedule() {
  Schedule s;
  std::vector<Candidate> c = {{1, 100.f, true}, {2, 5000.f, false}};
  auto d = s.Due(100, c);
  CHECK(d.size() == 2);  // first time: both
  CHECK(s.Due(101, c).empty());
  d = s.Due(106, c);
  CHECK(d.size() == 1 && d[0] == 0);  // near: every 6
  d = s.Due(130, c);
  CHECK(d.size() == 2);  // far: every 30 (100 -> 130)
  // Budget: 25 near enemies; only the nearest kNearMax keep 10 Hz.
  Schedule b;
  std::vector<Candidate> many;
  for (int i = 0; i < 25; ++i) many.push_back({static_cast<uint16_t>(i + 1), static_cast<float>(1000 - i), true});
  CHECK(b.Due(0, many).size() == 25);
  d = b.Due(6, many);
  CHECK(d.size() == kNearMax);
  for (size_t i : d) CHECK(many[i].net_id > 25 - kNearMax);  // (the nearest: the higher ids here)
  // A clock that went back sends those at once; Reset (a new stage) sends all.
  CHECK(b.Due(3, many).size() == kNearMax);
  b.Reset();
  CHECK(b.Due(3, many).size() == 25);
  // 500 far ones keep 2 Hz; with more, the records a second stay the same and every enemy gets its turn.
  auto run = [](size_t n, uint32_t frames, size_t near, size_t* unsent, size_t* near_least) {
    Schedule x;
    std::vector<Candidate> all;
    for (size_t i = 0; i < n; ++i) all.push_back({static_cast<uint16_t>(i), i < near ? 10.f : 9e3f, i < near});
    std::vector<size_t> times(n);
    size_t sent = 0;
    for (uint32_t f = 0; f < frames; ++f)
      for (size_t i : x.Due(f, all)) ++times[i], ++sent;
    *unsent = static_cast<size_t>(std::count(times.begin(), times.end(), size_t{0}));
    *near_least = near ? *std::min_element(times.begin(), times.begin() + static_cast<std::ptrdiff_t>(near)) : 0;
    return sent;
  };
  size_t unsent = 0, least = 0;
  CHECK(run(500, 600, 0, &unsent, &least) == 500 * 20 && unsent == 0);
  const size_t sent = run(8000, 600, 0, &unsent, &least);
  CHECK(sent <= 500 + 600 * kFarPerSecond / 60 && sent >= 600 * kFarPerSecond / 60 && unsent == 0);
  run(8000, 600, 100, &unsent, &least);  // (those near a player keep 2 Hz at least, past the nearest 19 too)
  CHECK(least >= 19);
}

static EaseIn In(float x, float y, float ex, float ey, uint32_t est_frame, uint32_t now, bool same = true) {
  EaseIn in;
  in.x = x;
  in.y = y;
  in.est.x = ex;
  in.est.y = ey;
  in.est_frame = est_frame;
  in.now = now;
  in.same_area = same;
  return in;
}

static void TestEase() {
  // Dead zone.
  auto o = Ease(In(100, 100, 120, 100, 10, 10));
  CHECK(!o.move && Near(o.err, 20.f));
  // 24-256, same area: min(0.1 e, 3).
  o = Ease(In(100, 100, 130, 100, 10, 10));
  CHECK(o.move && Near(o.dx, 3.f) && Near(o.dy, 0.f));
  o = Ease(In(100, 100, 100, 125, 10, 10));
  CHECK(o.move && Near(o.dy, 2.5f));
  // Different area, walker: capped at kStepWalker (4).
  o = Ease(In(100, 100, 200, 100, 10, 10, false));
  CHECK(o.move && Near(o.dx, kStepWalker));
  // Over 256: walker 4, diagonal keeps the direction (airborne, no vx: both axes).
  o = Ease(In(0, 0, 300, 400, 10, 10));
  CHECK(o.move && Near(o.err, 500.f) && Near(o.dx, 2.4f) && Near(o.dy, 3.2f));
  // Walker on the ground: never up; sideways only along its own vx.
  auto w = In(0, 100, 300, -300, 10, 10);
  w.on_ground = true;
  o = Ease(w);
  CHECK(o.move && o.dx > 0.f && Near(o.dy, 0.f));
  w.vx_local = -60.f;  // walking left, target to the right: no x, no up -> nothing
  o = Ease(w);
  CHECK(!o.move);
  w.vx_local = 60.f;
  o = Ease(w);
  CHECK(o.move && o.dx > 0.f);
  w = In(0, 0, 0, 300, 10, 10);  // target below a walker on the ground: down is allowed (the floor clamps it)
  w.on_ground = true;
  o = Ease(w);
  CHECK(o.move && Near(o.dy, kStepWalker));
  // Flier: never over 3.
  auto in = In(0, 0, 300, 400, 10, 10);
  in.flier = true;
  o = Ease(in);
  CHECK(o.move && Near(std::hypot(o.dx, o.dy), 3.f));
  // One way (medusa): only with the owner's copy crossing the same way, never backwards; up and down as a flier.
  in = In(0, 0, 100, 100, 10, 10);
  in.flier = in.one_way = true;
  in.vx_local = 60.f, in.est.vx = 80.f;
  o = Ease(in);
  CHECK(o.move && o.dx > 0.f && o.dy > 0.f);
  in.vx_local = -60.f;
  CHECK(!Ease(in).move);
  in.est.vx = -80.f;  // both to the left, the owner's behind: height only
  o = Ease(in);
  CHECK(o.move && Near(o.dx, 0.f) && o.dy > 0.f);
  in.est.vx = 0.f;
  CHECK(!Ease(in).move);
  // Extrapolation: v * age / 60, capped at 15 frames.
  in = In(0, 0, 0, 0, 100, 110);
  in.est.vx = 360.f;  // 6 px/frame
  float px = 0, py = 0;
  CHECK(Target(in, &px, &py) && Near(px, 60.f));
  in.now = 130;
  CHECK(Target(in, &px, &py) && Near(px, 90.f));
  in.est.vx = 6000.f;  // clamped to kMaxSpeed: 8 px/frame
  CHECK(Target(in, &px, &py) && Near(px, 120.f));
  in.est.vx = 360.f;
  // An EST from a frame ahead of ours (clock offset): no extrapolation backwards.
  in.now = 95;
  CHECK(Target(in, &px, &py) && Near(px, 0.f));
  // Past the cap the dead zone grows by the way the owner's copy may have gone since (360 px/s, 15 frames: 90 px).
  in = In(170, 0, 0, 0, 100, 130);  // p = 90; the copy is 80 ahead of it, where a walker of that speed is by now
  in.est.vx = 360.f;
  o = Ease(in);
  CHECK(!o.move && Near(o.err, 80.f) && Near(o.dead, 114.f));
  in.x = 210;  // 120 ahead: further than it can be
  CHECK(Ease(in).move);
  in.x = 170, in.now = 115;  // at the cap itself: the plain dead zone
  CHECK(Ease(in).move && Near(Ease(in).dead, kDeadZone));
  in.est.vx = 0.f, in.x = 30, in.now = 130;  // an enemy that stands still: the plain one at any age
  CHECK(Ease(in).move && Near(Ease(in).dead, kDeadZone));
  in = In(0, 0, 0, 0, 100, 110);
  in.est.vx = 360.f;
  // Stale.
  in.now = 100 + kStaleFrames + 1;
  CHECK(!Target(in, &px, &py));
  CHECK(!Ease(in).move);
  // Garbage local position: nothing.
  o = Ease(In(NAN, 0, 100, 100, 10, 10));
  CHECK(!o.move);
}

// Two copies of an enemy on a there-and-back path (x0..x0+200, 60 px/s, a pause of 30 frames), the second `late` frames
// behind; the owner's EST every `every` frames reaches the other `trip` frames later. As paths_core.h moves them.
struct Walker {
  float x = 1000, v = 0, owed = 0, made_up = 0;
  int dir = 1, wait = 0;
  void Frame() {
    v = 0;
    if (wait > 0) { --wait; return; }
    const float to = dir > 0 ? 1200.f : 1000.f;
    if (std::fabs(to - x) < 4.f) { dir = -dir, wait = 30; return; }
    v = 60.f * dir;
    const float part = std::max(-0.25f, std::min(owed, 0.25f));  // (catch_up)
    owed -= part, made_up += part;
    x += (1.f + part) * dir;
  }
};
// The largest gap after 30 s. pulls: the easing's moves by position (with the path's velocity: those after 30 s; a copy
// far off may get some before the first comparison).
static float WorstGap(int late, uint32_t every, uint32_t trip, bool path_velocity, int* pulls) {
  Walker a, b;
  Track track;
  std::deque<std::pair<uint32_t, Est>> wire;
  Est got;
  uint32_t got_at = 0, compared = 0;
  bool have = false, held = false;
  float worst = 0;
  *pulls = 0;
  for (uint32_t f = 1; f <= 60 * 60; ++f) {
    Est e;
    e.x = a.x, e.vx = path_velocity ? a.v : 0.f;
    if (f % every == 0) wire.push_back({f, e});
    if (path_velocity) track.Add({f, b.x, 0.f, b.v, 0.f, b.made_up});
    if (!wire.empty() && f - wire.front().first >= trip) {
      got = wire.front().second, got_at = wire.front().first, have = true;
      wire.pop_front();
      float behind = 0;
      if (path_velocity && track.Behind(got, got_at, 60.f, &behind)) b.owed = behind, held = true, compared = f;
    }
    if (have && !(held && f - compared <= kPathHold)) {
      EaseIn in;
      in.x = b.x, in.est = got, in.est_frame = got_at, in.now = f, in.same_area = true, in.on_ground = true;
      in.path_speed = path_velocity ? 60.f : 0.f;
      const EaseOut o = Ease(in);
      if (o.move) b.x += o.dx, *pulls += path_velocity ? f > 30 * 60 : 1;
    }
    a.Frame();
    if (f > static_cast<uint32_t>(late)) b.Frame();
    if (f > 30 * 60) worst = std::max(worst, std::fabs(a.x - b.x));
  }
  return worst;
}

// Two PCs' copies of an enemy on one path, moved by the real rules (paths_core.h) and compared as desync_game.cpp
// FollowPath does. b's record starts out `late` frames after a's (< 0: before), or for another point or the other way.
struct Case {
  int mode = 1, pause = 0, late = 0, dir_a = 1, wp_b = 0, dir_b = 0;  // (dir_b 0: the same record as a's)
  float speed = 60.f;
  bool square = false;  // (a flyer's loop of 4 points; else a walker's 3 points in a row)
  uint32_t every = kNearEvery, trip = 3;
};
struct Split { float worst = 0, late = 0; int turns = 0, pulls = 0; };
static Split Run(const Case& c) {
  namespace P = hod::levelrules::paths;
  P::Path p{};
  p.mode = c.mode, p.pause = c.pause, p.speed = c.speed;
  if (c.square) p.x = {1000, 1200, 1200, 1000}, p.y = {500, 500, 700, 700};
  else p.x = {1000, 1200, 1400}, p.y = {500, 500, 500};
  p.n = static_cast<int>(p.x.size());
  struct Copy { P::Rec r{}; float x = 1000, y = 500; } a, b;
  for (Copy* o : {&a, &b}) o->r.wp = 1, o->r.dir = 1, o->r.best = 1e30f, o->r.dt = 1.f / 60;
  a.r.dir = c.dir_a;
  if (c.dir_b) b.r.wp = c.wp_b, b.r.dir = c.dir_b;
  else b.r.dir = c.dir_a;
  auto frame = [&](Copy& o) {
    float vx, vy, tx, ty;
    const int k = P::step(o.r, p, o.x, o.y, c.square, c.speed, &vx, &vy, &tx, &ty, P::arrive_at(o.r, c.speed));
    o.r.on_path = !o.r.done, o.r.mvx = vx, o.r.mvy = vy;
    const float f = k == 1 ? P::catch_up(o.r, c.speed) : 0.f;
    o.x += vx * f / 60.f, o.y += vy * f / 60.f;
  };
  for (int i = 0; i < std::abs(c.late); ++i) frame(c.late > 0 ? a : b);
  Track track;
  std::deque<std::pair<uint32_t, Est>> wire;
  Est got;
  uint32_t got_at = 0, compared = 0;
  bool have = false, held = false;
  Split out;
  for (uint32_t f = 1; f <= 90 * 60; ++f) {
    Est e;
    e.x = a.x, e.y = a.y, e.vx = a.r.mvx, e.vy = a.r.mvy;
    if (f % c.every == 0) wire.push_back({f, e});
    track.Add({f, b.x, b.y, b.r.mvx, b.r.mvy, b.r.made_up});
    if (!wire.empty() && f - wire.front().first >= c.trip) {
      got = wire.front().second, got_at = wire.front().first, have = true;
      wire.pop_front();
      float behind = 0;
      bool apart = false;
      if (track.Behind(got, got_at, c.speed, &behind, &apart)) {
        b.r.owed = behind, held = true, compared = f;
      } else if (apart) {
        const int t = P::turn_to(b.r, p, c.square, got.x, got.y, got.vx, got.vy);
        if (t == 0) held = false;
        if (t == 2) held = true, compared = f, ++out.turns;
      }
    }
    if (have) {
      EaseIn in;
      in.x = b.x, in.y = b.y, in.est = got, in.est_frame = got_at, in.now = f, in.same_area = true;
      in.flier = c.square, in.on_ground = !c.square, in.path_speed = c.speed;
      const float v = std::hypot(b.r.mvx, b.r.mvy);
      if (held && f - compared <= kPathHold) {
        if (v > 0.f) {
          const float d = std::hypot(p.x[b.r.wp] - b.x, p.y[b.r.wp] - b.y);
          const float part = P::pull(b.r, c.speed, d, c.square ? kStepNear : kStepWalker);
          b.x += b.r.mvx / v * part, b.y += b.r.mvy / v * part;
        }
      } else if (const EaseOut o = Ease(in); o.move) {
        b.x += o.dx, b.y += o.dy, ++out.pulls;
      }
    }
    frame(a), frame(b);
    const float gap = std::hypot(a.x - b.x, a.y - b.y);
    out.worst = std::max(out.worst, gap);
    if (f > 60 * 60) out.late = std::max(out.late, gap);
  }
  return out;
}

static void TestTwoCopies() {
  int cases = 0, apart = 0, turns_in_step = 0;
  for (float speed : {60.f, 90.f, 120.f, 150.f, 180.f, 240.f, 400.f, 480.f})
    for (bool square : {false, true})
      for (int pause : {0, 30}) {
        float worst = 0, late = 0;
        auto one = [&](Case c) {
          c.speed = speed, c.square = square, c.pause = pause, c.mode = square ? 0 : 1;
          for (uint32_t every : {kNearEvery, kFarEvery})
            for (uint32_t trip : {1u, 3u, 12u}) {
              c.every = every, c.trip = trip;
              const Split s = Run(c);
              ++cases;
              worst = std::max(worst, s.worst), late = std::max(late, s.late);
              // (level: the dead zone, and what a frame or two at a turn adds)
              if (s.late > 8.f + 4.f * speed / 60.f) {
                if (++apart <= 12)
                  std::printf("    apart: %.0f px/s %s pause %d late %d dir %d, copy %d %+d, every %u trip %u: %.0f px\n", speed,
                              square ? "loop" : "walk", pause, c.late, c.dir_a, c.wp_b, c.dir_b, every, trip, s.late);
              }
              if (!c.dir_b && std::abs(c.late) <= 2) turns_in_step += s.turns + s.pulls;
            }
        };
        for (int l : {0, 1, -1, 2, -2, 10, -10, 35, -35, 60, -60, 90, -90, 120, -120}) one({.late = l});
        for (int da : {1, -1})
          for (int wb = 0; wb < (square ? 4 : 3); ++wb)
            for (int db : {1, -1})
              if ((!square || (da > 0 && db > 0))) one({.dir_a = da, .wp_b = wb, .dir_b = db});
        std::printf("  %.0f px/s %s, pause %d: at most %.0f px apart, after a minute %.1f px\n", speed, square ? "loop" : "3 points",
                    pause, worst, late);
      }
  std::printf("  %d cases, %d still apart after a minute; copies 0-2 frames apart: %d turn(s) and pull(s)\n", cases, apart, turns_in_step);
  CHECK(apart == 0);
}

static void TestPaths() {
  int pulls = 0;
  // Before: the owner sent the class's own velocity, 0. Copies in step were pulled apart at 2 Hz.
  const float before = WorstGap(0, kFarEvery, 3, false, &pulls);
  std::printf("  in step, EST without the path's velocity: %.1f px apart after %d pull(s)\n", before, pulls);
  CHECK(pulls > 0 && before > 8.f);
  for (uint32_t every : {kNearEvery, kFarEvery})
    for (uint32_t trip : {1u, 3u, 12u}) {
      const float same = WorstGap(0, every, trip, true, &pulls);
      CHECK(pulls == 0 && same < 0.01f);
      for (int late : {10, 35, 90}) {
        const float gap = WorstGap(late, every, trip, true, &pulls);
        std::printf("  %d frames late, EST every %u, trip %u: %.1f px apart, %d pull(s)\n", late, every, trip, gap, pulls);
        CHECK(pulls == 0 && gap <= 4.f);
      }
    }
  // What can't be told from an EST
  Track t;
  for (uint32_t f = 100; f <= 130; ++f) t.Add({f, static_cast<float>(f), 0.f, 60.f, 0.f, 0.f});
  Est e;
  float b = -1;
  e.x = 130, e.vx = 60;
  CHECK(t.Behind(e, 120, 60.f, &b) && Near(b, 10.f));
  e.x = 112;
  CHECK(t.Behind(e, 120, 60.f, &b) && Near(b, -8.f));
  e.x = 122;
  CHECK(t.Behind(e, 120, 60.f, &b) && b == 0.f);      // inside the dead zone
  e.x = 130;
  CHECK(t.Behind(e, 132, 60.f, &b) && b == 0.f);      // two frames past the last place: it is at 132 by then
  CHECK(!t.Behind(e, 133, 60.f, &b) && !t.Behind(e, 97, 60.f, &b));
  bool apart = true;
  CHECK(t.Behind(e, 120, 60.f, &b, &apart) && !apart);
  e.vx = -60;
  CHECK(!t.Behind(e, 120, 60.f, &b, &apart) && apart);   // the other way
  e.vx = 0;
  CHECK(!t.Behind(e, 120, 60.f, &b, &apart) && !apart);  // stands at a point
  e.vx = 90;
  CHECK(!t.Behind(e, 120, 60.f, &b));                 // not at the path's speed: awake
  e.vx = 60, e.y = 40;
  CHECK(!t.Behind(e, 120, 60.f, &b));                 // beside it
  e.y = 0;
  t.Add({131, 131.f, 0.f, 60.f, 0.f, 6.f});           // 6 px made up since frame 120
  CHECK(t.Behind(e, 120, 60.f, &b) && Near(b, 4.f));
  t.Add({50, 50.f, 0.f, 60.f, 0.f, 0.f});             // the clock went back
  CHECK(!t.Behind(e, 120, 60.f, &b));
}

// Two PCs' copies of an enemy without a path, each on its own clock and frame rate, as desync_game.cpp eases them: the
// integrate, the think (it turns), the hook, the walls. The owner's places take `delay` frames to the other PC.
enum class Kind { kPatrol, kFlyingPatrol, kFlier, kHopper, kChaser };
struct Two {
  Kind kind = Kind::kPatrol;
  float speed = 60.f, other_speed = 0.f;  // (the copy's; 0: the same)
  float left = 172.f, right = 452.f;      // the walls, or the leash's ends
  int fps = 60, other_fps = 60;
  int delay = 0;                          // net frames
  uint32_t every = kNearEvery;
  float start = 0.f;                      // px the copy begins ahead
  int stutter = 0;                        // frames the owner's game stands still, every 10 s
  int other_stutter = 0;                  // the same of the copy's
  int slow = 0;                           // the owner's real frame rate: under 30 the game loses time
};
// late: the most px apart after 20 s; back: the most px a walking copy went backwards in a frame; held: frames it was held back; spot: the most
// frames in a row in which it walked but hardly came on
struct Gap { float late = 0, back = 0; int held = 0, spot = 0; };
// (the dead zone, what the two walk apart until the next EST that tells, one at a turn doesn't, and four frames at 30 FPS: a turn there is up to two late; a slower owner's frame is longer)
static float Bound(const Two& c) {
  const float fast = std::max(c.speed, c.other_speed), apart = c.other_speed > 0.f ? std::fabs(c.speed - c.other_speed) : 0.f;
  const float lost = c.slow ? c.speed * (1.f - static_cast<float>(c.slow) / 30.f) : 0.f;
  return kDeadZone + 8.f * fast / 60.f + (apart + lost) * static_cast<float>(2 * c.every + static_cast<uint32_t>(c.delay)) / 60.f +
         static_cast<float>(std::max(c.stutter, c.other_stutter)) * fast / 60.f + (c.slow ? fast / static_cast<float>(c.slow) : 0.f);
}
static Gap RunTwo(const Two& c) {
  struct Copy {
    float x = 312.f, y = 0.f, vx = 0.f, vy = 0.f, last = 312.f, rest = 0.f;
    int dir = -1;
    bool air = false;
  } a, b;
  const bool flier = c.kind == Kind::kFlier, level = flier || c.kind == Kind::kFlyingPatrol;
  const float player = c.left + 40.f;
  b.x = b.last = 312.f - c.start;  // (both set out to the left)
  if (b.x < c.left) b.x = b.last = 2.f * c.left - b.x, b.dir = 1;
  Walk walk;
  Est got;
  uint32_t got_at = 0;
  bool have = false;
  std::deque<std::pair<uint32_t, Est>> wire;
  Gap g;
  int spot = 0;
  auto frame = [&](Copy& o, float speed, float dt, bool eased, uint32_t now) {
    const float set_out = o.vx;
    o.x += o.vx * dt;
    if (o.air) o.y += o.vy * dt;
    // the think
    if (c.kind == Kind::kChaser) {
      // (a player who runs to and fro past it: every PC sees him there)
      const float at = player + 180.f * std::fabs(std::fmod(static_cast<float>(now) / 240.f, 2.f) - 1.f);
      o.vx = std::fabs(at - o.x) < 20.f ? 0.f : at > o.x ? speed : -speed;
    } else if (c.kind == Kind::kHopper) {
      if (!o.air) {
        o.vx = 0.f, o.rest += dt;
        if (o.rest > 0.3f) o.rest = 0.f, o.air = true, o.vy = -240.f, o.vx = speed * static_cast<float>(o.dir);
      } else {
        o.vy += 600.f * dt;
        if (o.y > 0.f) o.y = 0.f, o.air = false, o.vx = 0.f;
      }
      if (o.vx != 0.f && (o.x <= c.left ? o.dir < 0 : o.x >= c.right && o.dir > 0)) o.dir = -o.dir, o.vx = -o.vx;
    } else {
      if (o.dir < 0 ? o.x <= c.left + 1.f : o.x >= c.right - 1.f) o.dir = -o.dir;
      o.vx = speed * static_cast<float>(o.dir);
    }
    if (eased && have) {
      EaseIn in;
      in.x = o.x, in.y = o.y, in.est = got, in.est_frame = got_at, in.now = now, in.same_area = true;
      in.flier = flier, in.vx_local = o.vx, in.on_ground = !level && !o.air;
      float back = 0.f;
      if (now - got_at <= kStaleFrames && !flier) {
        if (level || !o.air) back = walk.Hold(o.x - o.last, o.vx);
        in.ahead = walk.ahead();
        g.held += back != 0.f;
      }
      const EaseOut out = Ease(in);
      o.x += back + out.dx;
      if (level) o.y += out.dy;
      if (out.dx != 0.f) walk.Pushed(out.dx, o.vx);
    }
    // the walls, on the side it walks to
    if (o.vx <= 0.f && o.x < c.left) o.x = c.left;
    if (o.vx >= 0.f && o.x > c.right) o.x = c.right;
    if (eased && !flier && set_out * (o.x - o.last) < 0.f && o.vx * set_out > 0.f) g.back = std::max(g.back, std::fabs(o.x - o.last));
    if (eased && !flier) {
      spot = set_out * o.vx > 0.f && o.x > c.left && o.x < c.right && std::fabs(o.x - o.last) < 0.2f * std::fabs(set_out) * dt ? spot + 1 : 0;
      g.spot = std::max(g.spot, spot);
    }
    o.last = o.x;
  };
  // Each PC's game frames on a common clock; the net frames are its 60ths. Under 30 FPS a frame counts as a 30th.
  double ta = 0, tb = 0;
  uint32_t sent = 0;
  const float other = c.other_speed > 0.f ? c.other_speed : c.speed;
  for (uint32_t f = 1; f <= 80 * 60; ++f) {
    const double t = f / 60.0;
    const bool still = c.stutter && f % 600 >= 300 && f % 600 < 300u + static_cast<uint32_t>(c.stutter);
    const int fa = c.slow ? c.slow : c.fps;
    while (ta + 1.0 / fa <= t + 1e-9) {
      ta += 1.0 / fa;
      if (still) continue;
      // (the stage update, before the enemies' frame: as the copy's place below)
      if (f - sent >= c.every) {
        Est e;
        e.x = a.x, e.y = a.y, e.vx = a.vx, e.vy = a.vy;
        sent = f, wire.push_back({f, e});
      }
      frame(a, c.speed, std::min(1.f / static_cast<float>(fa), 1.f / 30.f), false, f);
    }
    while (tb + 1.0 / c.other_fps <= t + 1e-9) {
      tb += 1.0 / c.other_fps;
      if (c.other_stutter && f % 600 >= 300 && f % 600 < 300u + static_cast<uint32_t>(c.other_stutter)) continue;
      while (!wire.empty() && f - wire.front().first >= static_cast<uint32_t>(c.delay) + 1) got = wire.front().second, got_at = wire.front().first, have = true, wire.pop_front();
      if (have && f - got_at <= kStaleFrames && !flier) walk.Add(f, b.x, b.vx), walk.Compare(got, got_at);
      frame(b, other, 1.f / static_cast<float>(c.other_fps), true, f);
    }
    if (f > 20 * 60) g.late = std::max(g.late, std::fabs(a.x - b.x));
  }
  return g;
}

static void TestWalkers() {
  struct Row { const char* name; Two c; };
  std::vector<Row> rows = {
      {"walker in a pen, in step", {}},
      {"walker in a pen, 26 px ahead", {.start = 26}},
      {"walker in a pen, 60 px ahead", {.start = 60}},
      {"walker in a pen, 60 px behind", {.start = -60}},
      {"walker, fast, in step", {.speed = 240}},
      {"walker, fast, 90 px ahead", {.speed = 240, .start = 90}},
      {"walker whose copy is faster", {.speed = 50, .other_speed = 60}},
      {"walker whose copy is slower", {.speed = 60, .other_speed = 50}},
      {"walker, the owner's game stops 0.4 s every 10 s", {.stutter = 24}},
      {"walker, the owner's game stops 2 s", {.stutter = 120}},
      {"walker, the copy's game stops 0.4 s every 10 s", {.other_stutter = 24}},
      {"walker, the copy's game stops 1 s", {.other_stutter = 60}},
      {"walker, the copy's game stops 2 s", {.other_stutter = 120}},
      {"slow walker, the copy's game stops 2 s", {.speed = 30, .other_stutter = 120}},
      {"patrol on a leash of 60 px, the copy's game stops 1 s", {.left = 252, .right = 372, .other_stutter = 60}},
      {"walker, the owner at 24 FPS", {.slow = 24}},
      {"patrol on a leash of 60 px, 40 px ahead", {.left = 252, .right = 372, .start = 40}},
      {"patrol on a leash of 60 px, the owner's game stops", {.left = 252, .right = 372, .stutter = 24}},
      {"patrol on a leash of 60 px, the owner at 24 FPS", {.left = 252, .right = 372, .slow = 24}},
      {"flying patrol that asks for walls, 60 px ahead", {.kind = Kind::kFlyingPatrol, .start = 60}},
      {"flying patrol that asks for walls, the owner's game stops", {.kind = Kind::kFlyingPatrol, .stutter = 24}},
      {"flier, in step", {.kind = Kind::kFlier}},
      {"flier, 60 px ahead", {.kind = Kind::kFlier, .start = 60}},
      {"hopper, 60 px ahead", {.kind = Kind::kHopper, .speed = 90, .start = 60}},
      {"hopper, the owner's game stops", {.kind = Kind::kHopper, .speed = 90, .stutter = 24}},
      {"chaser, in step", {.kind = Kind::kChaser}},
      {"chaser, 60 px ahead", {.kind = Kind::kChaser, .start = 60}},
      {"chaser whose copy is faster", {.kind = Kind::kChaser, .speed = 50, .other_speed = 60}},
  };
  int cases = 0, bad = 0;
  for (const Row& r : rows) {
    float near = 0.f, far = 0.f, back = 0.f;
    for (int fps : {30, 60, 120})
      for (int other : {30, 60, 120})
        for (int delay : {0, 3, 9})  // (0, 50, 150 ms)
          for (uint32_t every : {kNearEvery, kFarEvery}) {
            Two c = r.c;
            c.fps = fps, c.other_fps = other, c.delay = delay, c.every = every;
            const Gap g = RunTwo(c);
            // (a hopper is only brought nearer between its hops, so it may be a hop further)
            const float most = Bound(c) + (c.kind == Kind::kHopper ? c.speed * 0.8f : 0.f);
            ++cases;
            if (g.late > most || g.back > 0.01f || g.spot > 6) {
              if (++bad <= 12)
                std::printf("    %s, %d and %d FPS, delay %d, every %u: %.1f px apart (%.1f), %.1f backwards, %d frames on the spot\n", r.name, fps, other, delay,
                            every, g.late, most, g.back, g.spot);
            }
            float& w = every == kNearEvery ? near : far;
            w = std::max(w, g.late), back = std::max(back, g.back);
          }
    std::printf("  %-58s at most %.1f px apart at 10 Hz, %.1f at 2 Hz\n", r.name, near, far);
  }
  std::printf("  %d cases, %d too far apart\n", cases, bad);
  CHECK(bad == 0);
  // Copies in step are left alone, however late the owner's places come. (At 480 px/s and 2 Hz the easing toward p, which
  // runs on past a turn, still moves some: as it always did.)
  for (float speed : {30.f, 60.f, 120.f, 240.f})
    for (int fps : {30, 60, 120})
      for (int delay : {0, 3, 9, 18})
        for (uint32_t every : {kNearEvery, kFarEvery})
          for (float right : {372.f, 452.f, 1000.f}) {
            const Gap g = RunTwo({.speed = speed, .right = right, .fps = fps, .other_fps = fps, .delay = delay, .every = every});
            CHECK(g.held == 0 && g.late < 0.01f);
          }
}

static void TestWalk() {
  auto walk = [](float x0, float v, uint32_t from, uint32_t to) {
    Walk w;
    for (uint32_t f = from; f <= to; ++f) w.Add(f, x0 + v * static_cast<float>(f - from) / 60.f, v);
    return w;
  };
  Est e;
  e.vx = 60.f, e.x = 100.f;
  Walk w = walk(130, 60, 100, 120);  // at 140 in frame 110
  CHECK(w.Hold(1.f, 60.f) == 0.f);   // nothing known yet
  w.Compare(e, 110);
  CHECK(Near(w.ahead(), 40.f));
  CHECK(w.Hold(0.f, 60.f) == 0.f && w.Hold(-1.f, 60.f) == 0.f && w.Hold(1.f, -60.f) == 0.f && w.Hold(1.f, 0.f) == 0.f && w.Hold(NAN, 60.f) == 0.f);
  CHECK(Near(w.Hold(1.f, 60.f), -0.5f) && Near(w.ahead(), 39.5f));
  w.Compare(e, 110);                 // the same EST again
  CHECK(Near(w.ahead(), 39.5f));
  e.x = 101.f;
  w.Compare(e, 111);                 // what was given back since then no longer counts
  CHECK(Near(w.ahead(), 39.5f));
  w.Pushed(2.f, 60.f);
  CHECK(Near(w.ahead(), 41.5f));
  int frames = 0;
  while (w.Hold(1.f, 60.f) != 0.f && frames < 1000) ++frames;
  CHECK(w.ahead() <= kHoldTo && w.ahead() > kHoldTo - 1.f && frames > 60 && frames < 70);
  w = walk(100, 60, 100, 120);       // 20 ahead: inside the dead zone
  e.x = 90.f, w.Compare(e, 110);
  CHECK(Near(w.ahead(), 20.f) && w.Hold(1.f, 60.f) == 0.f);
  w = walk(300, 60, 100, 120), e.x = 100.f, w.Compare(e, 110);  // far ahead: a quarter of its speed, never on the spot or back
  CHECK(Near(w.Hold(1.f, 60.f), -0.75f) && Near(w.Hold(30.f, 60.f), -0.75f * kStepFar));
  w = walk(300, -60, 100, 120), e.vx = -60.f, e.x = 340.f, w.Compare(e, 110);  // to the left
  CHECK(Near(w.ahead(), 50.f) && w.Hold(-1.f, -60.f) > 0.f);
  w = walk(130, 60, 100, 190), e.vx = 60.f, e.x = 100.f, w.Compare(e, 110);
  e.vx = -60.f;                      // the owner's turned: what was known counts on, however long
  w.Compare(e, 120), w.Compare(e, 150);
  CHECK(Near(w.ahead(), 40.f));
  w.Compare(e, 185);
  CHECK(Near(w.ahead(), 40.f));
  e.vx = 0.f, w.Compare(e, 158);     // the owner's stands: ahead by the way it has gone off
  CHECK(Near(w.ahead(), 88.f));
  w.Pushed(3.f, 0.f), e.vx = 60.f, w.Compare(e, 140);  // moved where it stood: its places before that count no more
  CHECK(Near(w.ahead(), 88.f));
  w.Add(191, 200, 0), w.Compare(e, 191);               // it stands itself
  CHECK(w.ahead() == 0.f);
  w = walk(130, 60, 100, 190);
  e.vx = 0.f, e.x = 300.f, w.Compare(e, 160);  // the owner's stands in front of it: nothing to give back
  CHECK(w.ahead() == 0.f);
  w = walk(130, 0, 100, 120), e.vx = 60.f, w.Compare(e, 110);  // it stands itself
  CHECK(w.ahead() == 0.f);
  w = walk(130, 60, 100, 120), e.x = 100.f, w.Compare(e, 110), w.Add(50, 130, 60);  // the clock went back: all is new
  CHECK(w.ahead() == 0.f);
  // The easing: one in front is not pushed on, nor one that walks toward the owner's while that comes toward it.
  auto in = In(100, 0, 150, 0, 10, 10);
  in.on_ground = true, in.vx_local = 60.f, in.est.vx = 60.f;
  CHECK(Ease(in).move);
  in.ahead = 20.f;
  CHECK(!Ease(in).move);
  in.ahead = 0.f, in.est.vx = -60.f;
  CHECK(!Ease(in).move);
  in = In(100, 0, 150, 0, 10, 10), in.on_ground = true, in.pit_right = true;
  CHECK(!Ease(in).move);             // (it stands at a ledge)
  in.pit_right = false, in.vx_local = 60.f, in.est.vx = -60.f;
  in.est.x = 100 + kNearErr + 10;    // (far off, it is)
  CHECK(Ease(in).move);
}

// Two PCs' copies of a DLC enemy (or a copy with settings of its own), eased by Settle. The ways they move, after the modules'
// states (HoD Tools docs/research/ai_copies): the same random numbers on both PCs, as the game seeds them by the enemy.
enum class Dlc { kPatrol, kWander, kRunLeap, kHopper, kCruise, kSwoop, kGhost, kWeaver, kCross, kHigh, kEagle, kEagleHard };
struct Beast {
  float x = 312.f, y = 0.f, vx = 0.f, vy = 0.f, last = 312.f, timer = 0.f, lock = 0.f, home_y = 0.f;
  int side = -1, state = 0;
  uint32_t rng = 1;
  double clock = 0.0;
  float Rand() {
    rng = rng * 1103515245u + 12345u;
    return static_cast<float>((rng >> 8) & 0xFFFF) / 65536.f;
  }
};
struct Fight {
  Dlc kind = Dlc::kPatrol;
  float speed = 60.f, left = 172.f, right = 652.f;
  int fps = 60, other_fps = 60, delay = 0;
  uint32_t every = kNearEvery;
  int stutter = 0, other_stutter = 0;  // frames one PC's game stands still, once, 20 s in
  uint32_t seed = 1;
  bool eased = true;
  bool turns = true;     // (est.h SettleIn: false as before 2026-12-25)
  float stop_at = 20.f;  // s
};
struct Apart { float mean = 0.f, late = 0.f, back = 0.f, soon = 0.f; int moved = 0, spot = 0; };  // soon: the most from 4 s after its end on; late: from 15 s after the stop on; mean: from the stop on
static bool Flies(Dlc k) { return k == Dlc::kSwoop || k == Dlc::kGhost || k == Dlc::kWeaver || k == Dlc::kCross || k == Dlc::kCruise || k == Dlc::kHigh || k == Dlc::kEagle || k == Dlc::kEagleHard; }
static void Think(const Fight& c, Beast& o, float dt, float player_x, float player_y) {
  const auto turn = [&] { if (o.side < 0 ? o.x <= c.left + 1.f : o.x >= c.right - 1.f) o.side = -o.side; };
  const auto fall = [&](float pull) {
    o.vy += pull * dt;
    if (o.y < 0.f || o.vy < 0.f) return false;
    o.y = 0.f, o.vy = 0.f;
    return true;
  };
  o.timer += dt;
  switch (c.kind) {
    case Dlc::kHigh:  // (Hannya too high above everybody to dive)
    case Dlc::kPatrol: turn(), o.vx = c.speed * static_cast<float>(o.side); break;
    case Dlc::kWander:  // (Lance: turns every 3-5 s too)
      if (o.timer > 3.f + 2.f * static_cast<float>(o.state) / 100.f) o.timer = 0.f, o.state = static_cast<int>(100.f * o.Rand()), o.side = -o.side;
      turn(), o.vx = c.speed * static_cast<float>(o.side);
      break;
    case Dlc::kRunLeap:  // (Black Panther: runs, and leaps when the player is near)
      if (o.state == 0) {
        turn(), o.vx = c.speed * static_cast<float>(o.side);
        if (o.timer > 1.f && std::fabs(player_x - o.x) < 80.f) o.state = 1, o.vy = -260.f, o.timer = 0.f;
      } else if (fall(640.f)) {
        o.state = 0;
      }
      break;
    case Dlc::kEagle:  // (R. Eagle: turns out of his room, then not for a second; flies 1 s, rests 0.5 s; on Hard he never rests)
    case Dlc::kEagleHard:
      if (o.state == 1) {
        o.vx = 0.f;
        if (o.timer > 0.5f) o.state = 0, o.timer = 0.f;
        break;
      }
      if (o.lock > 0.f) o.lock -= dt;
      else if (o.x < c.left || o.x > c.right) o.lock = 1.f, o.side = -o.side;
      o.vx = c.speed * static_cast<float>(o.side);
      if (c.kind == Dlc::kEagle && o.timer > 1.f) o.state = 1, o.timer = 0.f;
      break;
    case Dlc::kHopper:  // (Hisyouka: stands, then hops to the player)
      if (o.state == 0) {
        o.vx = 0.f;
        if (o.timer > 0.6f) o.state = 1, o.side = player_x > o.x ? 1 : -1, o.vx = c.speed * static_cast<float>(o.side), o.vy = -220.f;
      } else if (fall(640.f)) {
        o.state = 0, o.vx = 0.f, o.timer = 0.f;
      }
      break;
    case Dlc::kCruise:  // (Hannya: to and fro, comes down to the player's height, stops, goes on)
      turn();
      if (o.state == 0) {
        o.vx = c.speed * static_cast<float>(o.side), o.vy = 0.f;
        if (o.timer > 4.f) o.state = 1, o.timer = 0.f;
      } else {
        const float to = o.state == 1 ? player_y : o.home_y;
        o.vx = 0.f, o.vy = to > o.y ? c.speed : -c.speed;
        if (std::fabs(to - o.y) <= c.speed / 30.f) o.state = o.state == 1 ? 2 : 0, o.vy = 0.f, o.timer = 0.f;
      }
      break;
    case Dlc::kSwoop:  // (Bat: down to the player and up again, then on)
      if (o.state == 0) {
        o.vx = o.vy = 0.f;
        if (o.timer > 0.8f) o.state = 1, o.timer = 0.f, o.side = player_x > o.x ? 1 : -1, o.vx = 1.5f * c.speed * static_cast<float>(o.side), o.vy = 1.5f * c.speed;
      } else {
        o.vy -= 3.f * c.speed * dt;
        if (o.timer > 1.f) o.state = 0, o.timer = 0.f;
      }
      if (o.x < c.left || o.x > c.right) o.vx = std::fabs(o.vx) * (o.x < c.left ? 1.f : -1.f);
      break;
    case Dlc::kGhost: {  // (Ghost: a new way to the player every half second)
      if (o.timer < 0.5f) break;
      o.timer = 0.f;
      const float dx = player_x - o.x, dy = player_y - o.y, n = std::max(1.f, std::hypot(dx, dy));
      o.vx = c.speed * (dx / n + 0.2f * o.Rand() - 0.1f), o.vy = c.speed * (dy / n + 0.2f * o.Rand() - 0.1f);
      break;
    }
    case Dlc::kWeaver:  // (Ukobach, Killer Fish: turn at walls all round)
      if (o.vx == 0.f) o.vx = c.speed, o.vy = 0.7f * c.speed;
      if (o.x <= c.left ? o.vx < 0.f : o.x >= c.right && o.vx > 0.f) o.vx = -o.vx;
      if (o.y <= -120.f ? o.vy < 0.f : o.y >= 0.f && o.vy > 0.f) o.vy = -o.vy;
      break;
    case Dlc::kCross:  // (Medusa Head: crosses, starts over at the edge)
      // (it fades for 0.3 s while it flies on, then starts at once from either edge, at another height)
      if (o.state && o.timer > 0.3f) o.state = 0, o.side = o.Rand() < 0.5f ? 1 : -1, o.x = o.last = o.side > 0 ? c.left : c.right, o.y = -40.f - 120.f * o.Rand();
      else if (!o.state && (o.side > 0 ? o.x > c.right : o.x < c.left)) o.state = 1, o.timer = 0.f;
      o.vx = c.speed * static_cast<float>(o.side);
      break;
  }
}
static Apart RunFight(const Fight& c) {
  Beast a, b;
  a.rng = b.rng = c.seed;
  a.y = b.y = a.home_y = b.home_y = Flies(c.kind) ? -100.f : 0.f;
  Walk walk;
  Trail trail;
  Est got;
  uint32_t got_at = 0, sent = 0, frames = 0;
  bool have = false;
  std::deque<std::pair<uint32_t, Est>> wire;
  Apart g;
  int spot = 0;
  double ta = 0, tb = 0, sum = 0;
  const uint32_t kStop = static_cast<uint32_t>(c.stop_at * 60.f);
  const bool flies = Flies(c.kind);
  const auto frame = [&](Beast& o, float dt, uint32_t f, bool copy) {
    const float set_out = o.vx;
    o.x += o.vx * dt, o.y += o.vy * dt;
    // (the player walks about; every PC sees him where he was half a second ago by the session's clock)
    const float at = c.left + 40.f + (c.right - c.left - 80.f) * std::fabs(std::fmod(static_cast<float>(f) / 420.f, 2.f) - 1.f);
    Think(c, o, dt, at, 0.f);
    const bool fades = c.kind == Dlc::kCross && o.state != 0;
    if (copy && c.eased && have && f - got_at <= kStaleFrames && !fades) {
      SettleIn in;
      in.step = o.x - o.last, in.vx = o.vx, in.flier = flies, in.on_ground = !flies && o.y >= 0.f, in.one_way = c.kind == Dlc::kCross;
      in.turns = c.turns && (c.kind == Dlc::kCruise || c.kind == Dlc::kHigh || c.kind == Dlc::kEagle || c.kind == Dlc::kEagleHard);
      in.est_vx = got.vx, in.half_way = (c.right - c.left) / 2.f;
      const SettleOut out = Settle(in, &walk, &trail);
      o.x += out.dx, o.y += out.dy, g.moved += out.move;
    }
    if (!flies) o.x = std::clamp(o.x, c.left, c.right);
    if (copy && !flies && set_out * o.vx > 0.f && o.x > c.left && o.x < c.right) {
      if ((o.x - o.last) * o.vx < 0.f) g.back = std::max(g.back, std::fabs(o.x - o.last));
      spot = std::fabs(o.x - o.last) < 0.2f * std::fabs(set_out) * dt ? spot + 1 : 0;
      g.spot = std::max(g.spot, spot);
    }
    o.last = o.x;
  };
  for (uint32_t f = 1; f <= kStop + 60 * 60; ++f) {
    const double t = f / 60.0;
    while (ta + 1.0 / c.fps <= t + 1e-9) {
      ta += 1.0 / c.fps;
      if (f >= kStop && f < kStop + static_cast<uint32_t>(c.stutter)) continue;
      const bool hidden = c.kind == Dlc::kCross && a.state != 0;
      if (f - sent >= c.every && !hidden) {
        Est e;
        e.x = a.x, e.y = a.y, e.vx = a.vx, e.vy = a.vy;
        sent = f, wire.push_back({f, e});
      }
      frame(a, 1.f / static_cast<float>(c.fps), f, false);
    }
    while (tb + 1.0 / c.other_fps <= t + 1e-9) {
      tb += 1.0 / c.other_fps;
      if (f >= kStop && f < kStop + static_cast<uint32_t>(c.other_stutter)) continue;
      while (!wire.empty() && f - wire.front().first >= static_cast<uint32_t>(c.delay) + 1) got = wire.front().second, got_at = wire.front().first, have = true, wire.pop_front();
      if (c.kind == Dlc::kCross && b.state) trail = Trail{};
      else if (have && f - got_at <= kStaleFrames) {
        trail.Add(f, b.x, b.y, b.vx, b.vy), trail.Compare(got, got_at);
        if (!flies) walk.Add(f, b.x, b.vx), walk.Compare(got, got_at);
      }
      frame(b, 1.f / static_cast<float>(c.other_fps), f, true);
    }
    if (f < kStop) continue;
    const float gap = std::hypot(a.x - b.x, a.y - b.y);
    sum += gap, ++frames;
    if (f >= kStop + static_cast<uint32_t>(std::max(c.stutter, c.other_stutter)) + 4 * 60) g.soon = std::max(g.soon, gap);
    if (f >= kStop + 15 * 60) g.late = std::max(g.late, gap);
  }
  g.mean = static_cast<float>(sum / frames);
  return g;
}

static void TestFights() {
  struct Row { const char* name; Dlc kind; float speed; };
  const Row rows[] = {{"walker (Zombie, Simon)", Dlc::kPatrol, 60},
                      {"runs and leaps (Panther)", Dlc::kRunLeap, 150}, {"hops (Hisyouka)", Dlc::kHopper, 90},
                      {"cruises and dives (Hannya)", Dlc::kCruise, 120}, {"swoops (Bat)", Dlc::kSwoop, 90},
                      {"chases (Ghost)", Dlc::kGhost, 60},             {"flies about (Ukobach)", Dlc::kWeaver, 60},
                      {"crosses one way (Medusa Head)", Dlc::kCross, 90}};
  for (const Row& r : rows) {
    // In step, nothing is ever moved: a fight in which nobody's game stops is the module's own.
    for (int fps : {30, 60, 120})
      for (int delay : {0, 3, 9, 18})
        for (uint32_t every : {kNearEvery, kFarEvery})
          for (float speed : {r.speed, 2.f * r.speed}) {
            const Apart g = RunFight({.kind = r.kind, .speed = speed, .fps = fps, .other_fps = fps, .delay = delay, .every = every});
            CHECK(g.moved == 0 && g.late < 0.01f);
          }
    for (int stop : {24, 120})
    for (bool owner : {true, false}) {
      float with = 0, without = 0, late = 0, late_without = 0, back = 0;
      int n = 0, spot = 0;
      for (int fps : {30, 60, 120})
        for (int other : {30, 60, 120})
          for (int delay : {0, 3, 9})
            for (uint32_t seed : {1u, 2u, 3u, 4u}) {
                Fight c{.kind = r.kind, .speed = r.speed, .fps = fps, .other_fps = other, .delay = delay, .stutter = owner ? stop : 0,
                        .other_stutter = owner ? 0 : stop, .seed = seed};
                const Apart e = RunFight(c);
                c.eased = false;
                const Apart u = RunFight(c);
                with += e.mean, without += u.mean, late = std::max(late, e.late), late_without = std::max(late_without, u.late);
                back = std::max(back, e.back), spot = std::max(spot, e.spot), ++n;
              }
      std::printf("  %-30s %s stops %.1f s: mean %5.1f px apart (not eased %5.1f), at most %5.1f (%5.1f)%s\n", r.name, owner ? "owner" : "copy ", stop / 60.f, with / n,
                  without / n, late, late_without, spot > 6 ? " ON THE SPOT" : "");
      CHECK(back < 0.01f && spot <= 6 && with < without);
    }
  }
  // Those that go to and fro, the stop at every place of the crossing: a copy whose owner's has turned already goes on to its own turn.
  // R. Eagle rests on Normal, and is pulled either way then: not one of them (dlckinds.h).
  struct Wide { const char* name; Dlc kind; float speed, right; };
  for (const Wide& r : {Wide{"Hannya", Dlc::kHigh, 120, 2750}, Wide{"Hannya, Hard", Dlc::kHigh, 160, 2750}, Wide{"R. Eagle, Hard", Dlc::kEagleHard, 130, 704},
                        Wide{"R. Eagle, Hard", Dlc::kEagleHard, 130, 1164}, Wide{"R. Eagle", Dlc::kEagle, 130, 704}})
    for (const bool turns : {false, true})
      for (const bool owner : {true, false})
        for (const int stop : {24, 120, 240}) {
          float late = 0.f, mean = 0.f, soon = 0.f;
          int n = 0;
          for (float at = 5.f; at < 50.f; at += 1.7f)
            for (int delay : {0, 3, 9}) {
              const Apart e = RunFight({.kind = r.kind, .speed = r.speed, .left = 64, .right = r.right, .delay = delay, .stutter = owner ? stop : 0,
                                        .other_stutter = owner ? 0 : stop, .turns = turns, .stop_at = at});
              late = std::max(late, e.late), soon = std::max(soon, e.soon), mean += e.mean, ++n;
            }
          std::printf("  %-14s room to %4.0f, %s stops %.1f s: mean %5.1f px apart, at most %6.1f from 4 s on, %6.1f from 15 s%s\n", r.name, r.right, owner ? "owner" : "copy ", stop / 60.f,
                      mean / static_cast<float>(n), soon, late, turns ? "" : " (pulled either way)");
          const bool measured = !owner && stop == 120;
          if (r.kind == Dlc::kEagle) CHECK(!measured || (turns ? soon > 300.f : soon < 200.f));  // (worse with it)
          else if (turns) CHECK(late < kDeadZone + 4.f && (!measured || soon < kDeadZone + 4.f));
          else if (measured) CHECK(soon > 300.f);  // (the fault as it was)
        }
  // One that turns after a time wherever it stands (Lance on his round) gains nothing: moved, its copy meets the walls at other
  // times and then walks the other way for good. dlckinds.h leaves it alone in that state.
  float with = 0, without = 0;
  for (uint32_t seed = 1; seed <= 12; ++seed) {
    Fight c{.kind = Dlc::kWander, .speed = 45, .delay = 3, .other_stutter = 120, .seed = seed};
    with += RunFight(c).mean;
    c.eased = false, without += RunFight(c).mean;
  }
  std::printf("  turns by a timer (Lance): mean %.1f px apart eased, %.1f not eased\n", with / 12, without / 12);
}

// Two PCs' copies of a Zombie (B-fork-est-zombie-dragged-from-home): rises at its home, walks 10 s toward the player, sinks where it is,
// is home again, waits. One PC's game stands still once; after that the copies' rounds lie apart.
struct Round2 { float home = 0.f, late = 0.f, mean = 0.f; int moved = 0; };  // home: how far from home it set out; late: most px apart, both up, from 45 s after the stop
static Round2 RunRounds(float speed, int stop_owner, int stop_copy, int delay, uint32_t every, uint32_t seed, bool eased, float wall = 1e6f) {
  struct Z { float x = 0.f, vx = 0.f, last = 0.f, clock = 0.f, wait = 0.5f; int state = 4; Beast rng; } a, b;
  a.rng.rng = b.rng.rng = seed;
  Round2 g;
  Walk walk;
  Est got;
  uint32_t got_at = 0, sent = 0, n = 0;
  bool have = false;
  double sum = 0;
  std::deque<std::pair<uint32_t, Est>> wire;
  constexpr float dt = 1.f / 60.f;
  const auto think = [&](Z& o) {
    o.x += o.vx * dt, o.clock += dt;
    if (o.x > wall) o.x = wall;
    if (o.state == 4 ? o.clock > o.wait : o.state == 0 ? o.clock > 1.2f : o.state == 3 ? o.clock > 0.8f : false) {
      if (o.state == 4) o.state = 0;
      else if (o.state == 0) o.state = 2, o.vx = speed;
      else o.state = 4, o.x = o.last = 0.f, o.wait = 0.1f * (1.f + std::floor(9.f * o.rng.Rand()));
      o.clock = 0.f;
    } else if (o.state == 2 && (o.clock > 10.f || o.x >= wall)) {
      o.state = 3, o.vx = 0.f, o.clock = 0.f;
    }
  };
  for (uint32_t f = 1; f <= 200 * 60; ++f) {
    if (!(f >= 1500 && f < 1500u + static_cast<uint32_t>(stop_owner))) {
      if (f - sent >= every && a.state != 4) {
        Est e;
        e.x = a.x, e.vx = a.vx;
        sent = f, wire.push_back({f, e});
      }
      think(a), a.last = a.x;
    }
    while (!wire.empty() && f - wire.front().first > static_cast<uint32_t>(delay)) got = wire.front().second, got_at = wire.front().first, have = true, wire.pop_front();
    if (!(f >= 1500 && f < 1500u + static_cast<uint32_t>(stop_copy))) {
      if (b.state != 4 && have && f - got_at <= kStaleFrames) walk.Add(f, b.x, b.vx), walk.Compare(got, got_at);
      else walk = Walk{};
      const int before = b.state;
      think(b);
      if (before == 0 && b.state == 2) g.home = std::max(g.home, std::fabs(b.x));
      EaseIn in;
      in.x = b.x, in.est = got, in.est_frame = got_at, in.now = f, in.same_area = true, in.vx_local = b.vx, in.on_ground = true;
      if (eased && have && f - got_at <= kStaleFrames && b.state == 2 && SameRound(in)) {
        const float back = walk.Hold(b.x - b.last, b.vx);
        in.ahead = walk.ahead();
        const EaseOut out = Ease(in);
        if (out.dx != 0.f) walk.Pushed(out.dx, b.vx);
        if (back + out.dx != 0.f) b.x += back + out.dx, b.clock = RoundClock(b.clock, back + out.dx, b.vx), ++g.moved;
      }
      b.last = b.x;
    }
    if (f < 1500 + 45 * 60 || a.state == 4 || b.state == 4) continue;
    const float gap = std::fabs(a.x - b.x);
    sum += gap, ++n, g.late = std::max(g.late, gap);
  }
  g.mean = static_cast<float>(sum / std::max(n, 1u));
  return g;
}

static void TestRounds() {
  for (float speed : {30.f, 45.f})
    for (float wall : {1e6f, 120.f})
      for (int delay : {0, 3, 9, 18})
        for (uint32_t every : {kNearEvery, kFarEvery}) {
          const Round2 g = RunRounds(speed, 0, 0, delay, every, 1, true, wall);
          CHECK(g.moved == 0 && g.late < 0.01f && g.home < 0.01f);
        }
  for (int stop : {24, 60, 120, 240, 360, 480, 660})
    for (bool owner : {true, false}) {
      float with = 0, without = 0, home = 0;
      int n = 0;
      for (float speed : {30.f, 45.f})
        for (float wall : {1e6f, 120.f})
          for (int delay : {0, 3, 9})
            for (uint32_t seed : {1u, 2u, 3u, 4u}) {
              const Round2 e = RunRounds(speed, owner ? stop : 0, owner ? 0 : stop, delay, kNearEvery, seed, true, wall);
              const Round2 u = RunRounds(speed, owner ? stop : 0, owner ? 0 : stop, delay, kNearEvery, seed, false, wall);
              with += e.mean, without += u.mean, home = std::max(home, e.home), ++n;
            }
      std::printf("  Zombie, %s stops %4.1f s: mean %5.1f px apart (not eased %5.1f), sets out %.1f px from home\n", owner ? "owner" : "copy ", stop / 60.f, with / n, without / n, home);
      CHECK(home < 0.01f && with <= without + 0.01f);
    }
  EaseIn in;
  in.now = in.est_frame = 100, in.vx_local = in.est.vx = 30.f, in.est.x = 149.f;
  CHECK(SameRound(in));
  in.est.x = 151.f;  // (half a round and more: another one)
  CHECK(!SameRound(in));
  in.vx_local = in.est.vx = 45.f;
  CHECK(SameRound(in));
  in.est.vx = -45.f;
  CHECK(!SameRound(in));
  in.est.vx = 0.f;   // (it rises or sinks)
  CHECK(!SameRound(in));
  in.est.vx = 45.f, in.now = 100 + kStaleFrames + 1;
  CHECK(!SameRound(in));
  CHECK(Near(RoundClock(2.f, 3.f, 30.f), 2.1f) && Near(RoundClock(2.f, -3.f, -30.f), 2.1f) && Near(RoundClock(2.f, -3.f, 30.f), 1.9f));
  CHECK(RoundClock(0.01f, -3.f, 30.f) == 0.f && RoundClock(2.f, 3.f, 0.f) == 2.f);
}

static void TestTrail() {
  Trail t;
  Est e;
  e.x = 130.f, e.y = 40.f;
  CHECK(!t.known() && !t.Pulling());
  t.Compare(e, 100);
  CHECK(!t.known());  // (no place of ours near that frame)
  for (uint32_t f = 100; f <= 120; ++f) t.Add(f, static_cast<float>(f), 0.f, 60.f, 0.f);
  t.Compare(e, 110);
  CHECK(t.known() && Near(t.ex(), 20.f) && Near(t.ey(), 40.f) && t.Pulling());
  t.Moved(0.f, 30.f);
  CHECK(Near(t.ey(), 10.f) && t.Pulling());  // (on until kHoldTo)
  t.Compare(e, 110);                         // the same EST again
  CHECK(Near(t.ey(), 10.f));
  e.x = 131.f;
  t.Compare(e, 111);                         // what was given since then counts
  CHECK(Near(t.ex(), 20.f) && Near(t.ey(), 10.f));
  t.Moved(18.f, 8.f);
  CHECK(!t.Pulling());
  t.Compare(e, 122);                         // two frames past our last place
  CHECK(Near(t.ex(), 131.f - 122.f - 18.f));
  t.Compare(e, 130);                         // too far past it: what was known stays
  CHECK(Near(t.ex(), 131.f - 122.f - 18.f));
  t.Add(50, 0.f, 0.f, 0.f, 0.f);             // the clock went back
  CHECK(!t.known());

  const auto far = [](float ex, float ey) {
    Trail a;
    a.Add(10, 0.f, 0.f, 0.f, 0.f);
    Est to;
    to.x = ex, to.y = ey;
    a.Compare(to, 10);
    return a;
  };
  Walk w;
  Trail a = far(300.f, 400.f);
  SettleIn in;
  in.flier = true;
  SettleOut o = Settle(in, &w, &a);
  CHECK(o.move && Near(std::hypot(o.dx, o.dy), kStepNear) && Near(o.err, 500.f) && Near(std::hypot(a.ex(), a.ey()), 500.f - kStepNear));
  a = far(15.f, 15.f);
  CHECK(!Settle(in, &w, &a).move);           // the dead zone
  in.turns = true, in.vx = 120.f, in.est_vx = -120.f, a = far(-300.f, 0.f);  // (the owner's has turned: on to its own turn)
  CHECK(!Settle(in, &w, &a).move);
  a = far(300.f, 0.f), o = Settle(in, &w, &a);
  CHECK(Near(o.dx, kStepNear));
  in.est_vx = 120.f, a = far(-300.f, 0.f), o = Settle(in, &w, &a);  // (the same way: back)
  CHECK(Near(o.dx, -kStepNear));
  in.turns = false, in.one_way = true, in.vx = 90.f, in.est_vx = 90.f, a = far(-100.f, 50.f);  // (never backwards)
  o = Settle(in, &w, &a);
  CHECK(o.move && o.dx == 0.f && o.dy > 0.f);
  a = far(-100.f, 0.f), in.step = 1.5f, o = Settle(in, &w, &a);  // (ahead: at half its speed)
  CHECK(Near(o.dx, -0.75f));
  a = far(kOneWayNear + 1.f, 50.f);
  CHECK(!Settle(in, &w, &a).move);           // (the owner's is still in the crossing before)
  in.est_vx = -90.f;
  CHECK(!Settle(in, &w, &a).move);
  in = SettleIn{};                            // a jump or fall is left alone; what flies inside walls is not
  a = far(100.f, 100.f);
  CHECK(!Settle(in, &w, &a).move);
  in.falls = false;
  o = Settle(in, &w, &a);
  CHECK(o.move && o.dx > 0.f && o.dy > 0.f);
  in.falls = true, in.on_ground = true, a = far(-100.f, -100.f);  // it stands on the ground: sideways only
  o = Settle(in, &w, &a);
  CHECK(o.move && Near(o.dx, -kStepWalker * 100.f / std::hypot(100.f, 100.f)) && o.dy == 0.f);
  in.pit_left = true, a = far(-100.f, 0.f);   // (no floor there)
  CHECK(!Settle(in, &w, &a).move && Near(a.ex(), -100.f));
  a = far(100.f, 0.f);
  CHECK(Settle(in, &w, &a).dx > 0.f);
  in.pit_left = false;
  in.vx = 60.f, in.step = 1.f, in.est_vx = -60.f, a = far(-200.f, 0.f);  // far off, the other way: it goes off slower
  o = Settle(in, &w, &a);
  CHECK(Near(o.dx, -kHoldMost));
  a = far(-100.f, 0.f);
  CHECK(!Settle(in, &w, &a).move);
  Walk behind;                               // behind on the same way: it hurries, to kHoldTo
  for (uint32_t f = 1; f <= 20; ++f) behind.Add(f, static_cast<float>(f), 60.f);
  e.x = 60.f, e.vx = 60.f, behind.Compare(e, 10);
  CHECK(Near(behind.ahead(), -50.f) && Near(behind.Hurry(60.f), kStepWalker) && Near(behind.ahead(), -46.f) && behind.Hurry(0.f) == 0.f);
  in.est_vx = 60.f, in.pit_right = true, a = far(100.f, 0.f);
  CHECK(!Settle(in, &behind, &a).move && Near(behind.ahead(), -46.f));  // (nor over a ledge)
  while (behind.Hurry(60.f) > 0.f) {}
  CHECK(behind.ahead() >= -kHoldTo && behind.ahead() < -kHoldTo + 1.f);
}

static void TestOwnersInfo() {
  using namespace online::game::owners;
  constexpr uint32_t A = 0x0A000001, B = 0x0A000002;
  Owners o;
  o.Reset(A);
  uint32_t owner = 0;
  uint16_t epoch = 9;
  CHECK(o.Info(5, 0, &owner, &epoch) && owner == A && epoch == 0);  // not seen: the host
  CHECK(o.Apply(Own{5, 2, 3, B, kHandoff, 0}));
  CHECK(o.Info(5, 2, &owner, &epoch) && owner == B && epoch == 3);
  CHECK(!o.Info(5, 1, &owner, &epoch));                             // older life
  CHECK(o.Info(5, 3, &owner, &epoch) && owner == A && epoch == 0);  // newer life: host
}

// A Panther's copy at one wall of a closed pen, its owner's at the other: each runs on the spot (B-fork-panther-wrong-wall-online)
void TestOnTheSpot() {
  SettleIn in;
  in.on_ground = true, in.vx = -150.f, in.est_vx = 150.f;
  in.step = -2.5f;  // (its own, before the wall gives it back)
  CHECK(OnTheSpot(in, 0.f));
  CHECK(!OnTheSpot(in, -2.5f));  // (it still runs)
  in.est_vx = -150.f;
  CHECK(!OnTheSpot(in, 0.f));  // (at the same wall)
  in.est_vx = 0.f;
  CHECK(!OnTheSpot(in, 0.f));  // (the owner's crouches)
  in.vx = 150.f, in.step = 2.5f, in.est_vx = -150.f;
  CHECK(OnTheSpot(in, 0.f));
  in.on_ground = false;
  CHECK(!OnTheSpot(in, 0.f));
  // both PCs' panthers in a pen of 700 px, in the game's order: the think with the probe's answer (8 px, or 12), the step,
  // this rule, the wall
  for (const float fps : {60.f, 120.f, 144.f}) {
    float x[2] = {0.f, 700.f}, v[2] = {-150.f, 150.f}, left_at = 1e6f;  // (x: its body's edge, 11 px beside its middle)
    bool far = false;
    int turned = 0;
    for (int f = 0; f < 1200; ++f) {
      for (int i = 0; i < 2; ++i) {
        const float reach = (i && far ? 12.f : 8.f) - 11.f, last = x[i];
        if ((v[i] > 0.f && x[i] + reach >= 700.f) || (v[i] < 0.f && x[i] - reach <= 0.f)) v[i] = -v[i], turned += i;
        x[i] += v[i] / fps;
        if (i) {
          in.on_ground = true, in.step = x[1] - last, in.vx = v[1], in.est_vx = v[0];
          far = OnTheSpot(in, last - left_at), left_at = last;
        }
        x[i] = std::clamp(x[i], 0.f, 700.f);
      }
    }
    CHECK(turned == 1 && x[0] == x[1]);
  }
}

int main() {
  TestOnTheSpot();
  TestWire();
  TestSchedule();
  TestEase();
  TestPaths();
  TestTwoCopies();
  TestWalk();
  TestWalkers();
  TestTrail();
  TestFights();
  TestRounds();
  TestOwnersInfo();
  if (g_failures) {
    std::printf("test_est: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_est: all passed\n");
  return 0;
}
