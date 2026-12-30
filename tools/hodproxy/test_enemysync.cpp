// Offline checks for enemysync.h (scripted enemies online) and enemystone.h. Build (tests/harness/build_enemysync.cmd)
// and run: test_enemysync.exe the proxy's form (12-bit net ids), test_enemysync_fork.exe OpenHoD's (-DHOD_FORK_HOST=1:
// the whole 16-bit id, T-recomp-fork-net-id-wide)
#include "enemysync.h"
#include "enemystone.h"
#include <cstdio>
#include <functional>
#include <initializer_list>
#include <vector>

static int g_fail = 0, g_n = 0;
#define CHECK(c)                                                       \
  do {                                                                 \
    g_n++;                                                             \
    if (!(c)) g_fail++, std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); \
  } while (0)
static bool approx(double a, double b, double e = 1e-3) { return a - b < e && b - a < e; }

static void reset() {
  memset(esync::g_tx, 0, sizeof esync::g_tx);
  memset(esync::g_rx, 0, sizeof esync::g_rx);
  esync::g_nnoted = 0, esync::g_tokens = esync::kBurst, esync::g_tokens_at = 0, esync::g_rate = esync::kPerSecond, esync::g_turn = 0;
}
// What the other PC gets: r4 as u16, r7 / r8 as bytes, r9 / r10 as u16, f1 as f32
static bool over_wire(const esync::Packed& p, uint32_t* id, float* x, float* y, bool* still) {
  CHECK(p.r7 <= 255 && p.r8 <= 255 && p.r4 <= 0xFFFF && p.r10 <= 0xFFFF && esync::is_record(p.r10));
  return esync::unpack(p.r4, p.r7, p.r8, p.r10, (float)p.f1, id, x, y, still);
}

static void test_pack() {
  struct V {
    uint32_t id;
    float x, y;
  };
  std::vector<V> v = {{0, 0, 0}, {1, 0, 0}, {4095, 12345.75f, -32768}, {77, -40.5f, 32767}, {3, 1e5f, 1234.4f}, {9, 5, -0.6f}};
  if (esync::kWide)
    for (uint32_t id : {4096u, 0x7000u, 0x8005u, 60000u, 0xFFFEu})
      for (float y : {-262144.f, -32769.f, -1.f, 0.f, 32768.f, 65519.f, 65536.f, 131071.f, 262143.f}) v.push_back({id, 65519.5f, y});
  uint32_t id;
  float x, y;
  bool st;
  for (auto& t : v) {
    for (int s = 0; s < 2; s++) {
      CHECK(over_wire(esync::pack(t.id, t.x, t.y, s == 1), &id, &x, &y, &st));
      CHECK(id == t.id && x == t.x && approx(y, std::floor(t.y + 0.5)) && st == (s == 1));
    }
  }
  const float top = esync::kWide ? 262143.f : 32767.f;
  CHECK(over_wire(esync::pack(5, 0, 9e9f, true), &id, &x, &y, &st) && y == top && st && id == 5);   // (clamped)
  CHECK(over_wire(esync::pack(5, 0, -9e9f, false), &id, &x, &y, &st) && y == -top - 1 && !st);
  CHECK(over_wire(esync::pack(5, 0, std::nanf(""), false), &id, &x, &y, &st));
  const uint32_t tag = esync::pack(5, 0, 0, false).r10;
  CHECK(!esync::unpack(5, 0, 0, tag, std::nan(""), &id, &x, &y, &st));   // (untrusted f1)
  CHECK(!esync::unpack(5, 0, 0, tag, 3e7, &id, &x, &y, &st));
  // the tags: this build's records only, never one of the other messages with r9 = 0
  for (uint32_t t = 0; t <= 0xFFFF; t++)
    if (esync::is_record(t) != (esync::kWide ? t >= 0x0E10 && t <= 0x0E1F : t == 0x0E01)) CHECK(!"a tag");
  CHECK(esync::is_record(0xABCD0000u | tag));   // (the wire's u16 only)
  if (esync::kWide) {
    CHECK(!esync::unpack(0xFFFF, 0, 0, tag, 1, &id, &x, &y, &st));   // (never shared)
    CHECK(esync::unpack(0x1EA60, 0, 0, tag, 1, &id, &x, &y, &st) && id == 60000 && !st);
  } else {
    CHECK(!esync::unpack(5000, 0, 0, tag, 0, &id, &x, &y, &st));   // (id out of range: bit 12)
    CHECK(esync::unpack(0x18005, 0, 0, tag, 1, &id, &x, &y, &st) && id == 5 && st);
  }
}

// The noted list: every id once, dead ones off it, the walk's length (T-recomp-fork-net-id-wide)
static void test_noted() {
  reset();
  esync::Out o[4];
  const uint32_t last = esync::kMaxId - 1;
  for (uint32_t id = 0; id <= last; id++) esync::note(id, 1, (float)id, 0, 1000), esync::note(id, 1, (float)id, 0, 1001);
  CHECK(esync::g_nnoted == esync::kMaxId);
  esync::note(esync::kMaxId, 1, 0, 0, 1001), esync::note(0xFFFF, 1, 0, 0, 1001), esync::note(0x12345, 1, 0, 0, 1001);
  CHECK(esync::g_nnoted == esync::kMaxId);   // (not a record's id: not kept)
  LARGE_INTEGER qf, qa, qb;
  QueryPerformanceFrequency(&qf), QueryPerformanceCounter(&qa);
  int n = esync::pick(1, 1001, o, 2);
  QueryPerformanceCounter(&qb);
  std::printf("pick: %d noted, %.0f us\n", esync::g_nnoted, (double)(qb.QuadPart - qa.QuadPart) * 1e6 / (double)qf.QuadPart);
  CHECK(n == 2 && o[0].id == 0 && o[1].id == 1);   // (never sent, the lowest ids first)
  // only the last one lives on: the others leave the list, and its records go out
  esync::note(last, 1, 5000, 70, 4500);
  esync::g_tokens = esync::kBurst;
  n = esync::pick(1, 4500, o, 4);
  CHECK(n == 1 && o[0].id == last && o[0].x == 5000 && o[0].y == 70 && esync::g_nnoted == 1);
  // one noted again comes back once, its sent time kept (no second record within 100 ms)
  esync::note(last, 1, 5000, 70, 8000), esync::g_tokens = esync::kBurst;
  CHECK(esync::pick(1, 8000, o, 4) == 1);
  esync::forget(last);
  CHECK(esync::pick(1, 8010, o, 4) == 0 && esync::g_nnoted == 0);
  esync::note(last, 1, 5100, 70, 8050), esync::note(last, 1, 5100, 70, 8051), esync::g_tokens = esync::kBurst;
  CHECK(esync::g_nnoted == 1 && esync::pick(1, 8051, o, 4) == 0);
  CHECK(esync::pick(1, 8100, o, 4) == 1 && o[0].id == last);
  // the next stage: the same id anew, still listed once; the old stage's are dropped
  esync::note(3, 1, 0, 0, 8100), esync::note(last, 2, 1, 2, 8110), esync::g_tokens = esync::kBurst;
  CHECK(esync::g_nnoted == 2 && esync::pick(2, 8110, o, 4) == 1 && o[0].id == last && o[0].x == 1 && esync::g_nnoted == 1);
  // a note a moment after pick's clock (another thread's): kept
  esync::note(5, 2, 0, 0, 9000), esync::g_tokens = esync::kBurst;
  CHECK(esync::pick(2, 8990, o, 4) == 1 && o[0].id == 5);
}

// pick's one walk against the rule written out (moved or just stopped ones, and never sent ones and still ones due for 2 s, each oldest sent first, lowest id;
// half the places for each kind and what the other leaves, the odd one in turn): random stages, the budget full each time
static void test_pick_order() {
  reset();
  uint32_t seed = 12345;
  auto rnd = [&](uint32_t n) { return seed = seed * 1664525u + 1013904223u, (seed >> 8) % n; };
  uint64_t now = 100000;
  int wrong = 0, sent = 0, turn = 0, shared = 0;
  for (int f = 0; f < 4000; f++) {
    now += 5 + rnd(60);
    for (int k = 0; k < 12; k++) {
      const uint32_t id = rnd(40) * 97;
      if (rnd(40) == 0) esync::forget(id);
      else esync::note(id, 1, (float)(rnd(3) ? 100 : rnd(400)), 0, now);
    }
    const int cap = f / 100 % 2 ? 1 + (int)rnd(4) : rnd(4) ? 0 : 1;   // (and times with hardly any room: both kinds wait)
    std::vector<uint32_t> want;
    std::vector<esync::Tx> t(esync::g_tx, esync::g_tx + 40 * 97);
    std::vector<uint32_t> kind[2];   // (all that may go, best first)
    for (int pass = 0; pass < 2; pass++)
      for (;;) {
        int best = -1;
        for (int j = 0; j < (int)t.size(); j++) {
          const esync::Tx& e = t[j];
          if (e.gen != 1 || !e.noted || now - e.noted > esync::kHostLiveMs) continue;
          const bool moved = !e.sent ? now - e.first > esync::kNewMs
                                     : (e.still && !e.sstill) || std::fabs(e.x - e.sx) > esync::kMovedPx || std::fabs(e.y - e.sy) > esync::kMovedPx;
          const uint64_t least = moved ? esync::kMovedMinMs : esync::kStillMs;
          const bool ok = moved == (pass == 0) && (!e.sent || now - e.sent >= least);
          if (ok && (best < 0 || e.sent < t[best].sent)) best = j;
        }
        if (best < 0) break;
        kind[pass].push_back((uint32_t)best);
        t[best].gen = 0;
      }
    // (places handed out one at a time: to the kind with fewer so far, the first of an odd number to whose turn it is)
    const bool full = !kind[0].empty() && !kind[1].empty() && (int)(kind[0].size() + kind[1].size()) > cap;
    if (full && cap % 2) turn = !turn;
    size_t got[2] = {0, 0};
    while ((int)(got[0] + got[1]) < cap && got[0] + got[1] < kind[0].size() + kind[1].size()) {
      int k = got[0] != got[1] ? got[0] > got[1] : turn ? 0 : 1;
      if (got[k] == kind[k].size()) k = !k;
      got[k]++;
    }
    shared += full && got[0] && got[1];
    for (int k = 0; k < 2; k++) want.insert(want.end(), kind[k].begin(), kind[k].begin() + got[k]);
    esync::Out o[4];
    esync::g_tokens = esync::kBurst, esync::g_tokens_at = now;
    const int n = esync::pick(1, now, o, cap);
    bool same = n == (int)want.size();
    for (int i = 0; same && i < n; i++) same = o[i].id == want[i];
    wrong += !same, sent += n;
  }
  CHECK(wrong == 0 && sent > 1000 && shared > 100);
}

// An enemy that stops within 2 px of its last record (T-recomp-fork-net-enemy-stop-record): the record that says still
// follows within 100 ms and a frame, not 2 s later, and the other PC's copy stands where it does
static void test_stop() {
  int near_stops = 0;
  for (int stop = 60; stop < 90; stop++) {   // (the frame of its last step: every phase of the 100 ms)
    reset();
    float x = 0, gx = 0;
    uint64_t stopped = 0, told = 0;
    int records = 0;
    for (int f = 0; f < 240; f++) {
      const uint64_t now = 100000 + (uint64_t)f * 1000 / 60;
      if (f <= stop) x = f * 2.5f, stopped = now;   // (150 px/s)
      esync::note(7, 1, x, 0, now);
      if (f == stop + 1) near_stops += std::fabs(x - esync::g_tx[7].sx) <= esync::kMovedPx;
      esync::Out o[4];
      const int n = esync::pick(1, now, o, 4);
      for (int i = 0; i < n; i++) {
        esync::receive(7, 1, o[i].x, o[i].y, o[i].still, now);
        records += now > stopped;
        if (o[i].still && now > stopped && !told) told = now;
      }
      double vx, vy;
      if (esync::steer(7, 1, gx, 0, now, 1.0 / 60, &vx, &vy)) gx += (float)(vx / 60);
      if (f == stop + 60) CHECK(std::fabs(gx - x) < 1);
    }
    CHECK(told && told - stopped <= 117 && records <= 3);   // (then it is a still one: one every 2 s)
  }
  CHECK(near_stops >= 3);
  // one that trembles on the spot: no more than the two records of a stop each 2 s
  reset();
  int sent = 0;
  for (int f = 0; f < 600; f++) {
    esync::Out o[4];
    const uint64_t now = 100000 + (uint64_t)f * 1000 / 60;
    esync::note(7, 1, (float)(f / 3 % 2), 0, now);
    sent += esync::pick(1, now, o, 4);
  }
  CHECK(sent <= 12);
}

// A wave of 50 new enemies, standing or walking (the same row): the 12 moving ones' records go on beside it, and the new
// ones have theirs soon
static void test_wave() {
  for (const int walk : {0, 1}) {
    reset();
    std::vector<uint64_t> got(62, 0);
    uint64_t worst = 0, all_new = 0;
    for (int f = 0; f < 360; f++) {
      const uint64_t now = 100000 + (uint64_t)f * 1000 / 60;
      for (int i = 0; i < (f < 180 ? 12 : 62); i++)   // (the new ones' ids: the higher ones; noted twice, so they walk at once)
        for (int k = 0; k < 2; k++) esync::note((uint32_t)i, 1, i < 12 || walk ? (float)((f * 2 + k) * 1.5 + i) : (float)i, 0, now);
      esync::Out o[esync::kRoom];
      const int n = esync::pick(1, now, o, esync::room(0));
      for (int i = 0; i < n; i++) got[o[i].id] = now;
      int have = 0;
      for (int i = 12; i < 62; i++) have += got[i] != 0;
      if (have == 50 && !all_new) all_new = now - 103000;
      for (int i = 0; i < 12 && f > 60 && f < 240; i++)   // (the second of the wave)
        if (now - got[i] > worst) worst = now - got[i];
    }
    std::printf("wave: 50 new %s: the moving ones' oldest record %d ms, all new ones sent after %d ms\n", walk ? "walking" : "standing", (int)worst, (int)all_new);
    CHECK(worst <= 300 && all_new && all_new <= 700);
  }
}

// Net id 60,000 gets its record and its stone, end to end (OpenHoD); a build of the other form takes neither
static void test_wide_ids() {
  if (!esync::kWide) return;
  reset();
  CHECK(esync::id_ok(60000) && esync::id_ok(0xFFFE) && !esync::id_ok(0xFFFF) && !esync::id_ok(0x10000));
  // 60,000 and the id of its low 12 bits: neither is taken for the other
  esync::Out o[4];
  uint32_t id;
  float x, y;
  bool st;
  double vx, vy;
  const uint32_t twin = 60000 & 0x0FFF;
  esync::note(60000, 1, 400, 40000, 5000), esync::note(twin, 1, 900, 10, 5000);
  const int n = esync::pick(1, 5000, o, 4);
  CHECK(n == 2 && o[0].id == twin && o[1].id == 60000);
  for (int i = 0; i < n; i++) {
    CHECK(over_wire(esync::pack(o[i].id, o[i].x, o[i].y, o[i].still), &id, &x, &y, &st));
    esync::receive(id, 1, x, y, st, 5010);
  }
  CHECK(esync::steer(60000, 1, 390, 40000, 5010, 1.0 / 60, &vx, &vy) && approx(vx, 80) && approx(vy, 0));
  CHECK(esync::steer(twin, 1, 890, 10, 5010, 1.0 / 60, &vx, &vy) && approx(vx, 80) && approx(vy, 0));
  // the old record's tag is not this build's, nor the other way round
  CHECK(!esync::is_record(0x0E01) && !esync::is_record(0x0E04) && !esync::is_record(0x0E0F) && !esync::is_record(0x0E20));
}

static void test_pick() {
  reset();
  esync::Out o[4];
  uint64_t t = 10000;
  esync::note(10, 1, 100, 50, t);
  esync::note(11, 1, 200, 50, t);
  esync::note(12, 1, 300, 50, t);
  int n = esync::pick(1, t, o, 2);   // (never sent: all due as "still"; two per call)
  CHECK(n == 2);
  int n2 = esync::pick(1, t, o + 2, 2);
  CHECK(n2 == 1 && o[2].id == 12);   // (10 and 11 were just sent)
  CHECK(esync::pick(1, t, o, 2) == 0);    // (all sent, budget spent)
  t += 50;                                // (6 tokens back, cap 4)
  esync::note(11, 1, 260, 50, t);         // (moved, but sent < 100 ms ago)
  CHECK(esync::pick(1, t, o, 2) == 0);
  t += 60;
  esync::note(11, 1, 270, 50, t);
  n = esync::pick(1, t, o, 2);
  CHECK(n == 1 && o[0].id == 11 && o[0].x == 270);
  t += 20;   // (11 stops: the next note is still, and its record says so)
  esync::note(11, 1, 300, 50, t);
  esync::note(11, 1, 300, 50, t + 1);
  t += 100;
  n = esync::pick(1, t, o, 2);
  CHECK(n == 1 && o[0].id == 11 && o[0].x == 300 && o[0].still);
  t += 2100;   // (still ones are due again; 11 was sent later, so 10 and 12 first)
  esync::note(10, 1, 100, 50, t), esync::note(11, 1, 300, 50, t), esync::note(12, 1, 300, 50, t);
  n = esync::pick(1, t, o, 2);
  CHECK(n == 2 && o[0].id != 11 && o[1].id != 11);
  CHECK(esync::pick(2, t + 500, o, 2) == 0);   // (another stage: nothing from the old one)
  t += 4000;                                   // (not noted for over 3 s: dead or gone)
  CHECK(esync::pick(1, t, o, 2) == 0);
  // the rate over a long run: 120 a second and 2 for each of the 40 moving enemies, at most
  reset();
  int sent = 0;
  for (int f = 0; f < 600; f++) {   // (10 s at 60 fps, 40 enemies all moving)
    uint64_t now = 100000 + (uint64_t)f * 1000 / 60;
    for (uint32_t i = 1; i <= 40; i++) esync::note(i, 1, (float)(f * 3 + i), 0, now);
    sent += esync::pick(1, now, o, 4);
  }
  CHECK(sent <= 2000 + 10 && sent >= 1900);
}

// Many scripted enemies at once (T-recomp-fork-net-record-rate): every one's record stays under kRecordFreshMs old on
// the other PC, the moving ones' much younger however many stand still beside them, and no packet gets more than its
// room; a list that is never sent stops the records
static void test_many() {
  struct Case {
    int moving, still, fps, queued, worst, worst_still;   // (the oldest record allowed, ms)
  };
  // (900 still: their first records went out in one block, which comes due in one block: 2.9 s once, then under 2.4)
  for (const Case& c : {Case{1000, 0, 60, 0, 1200, 0}, Case{1000, 0, 30, 0, 2400, 0}, Case{300, 900, 60, 0, 800, 3000}, Case{59, 0, 60, 0, 350, 0},
                        Case{10, 49, 60, 0, 250, 2400}, Case{12, 100, 60, 3, 250, 2400}, Case{12, 100, 144, 0, 250, 2400}, Case{59, 60, 144, 0, 600, 2400},
                        Case{12, 300, 30, 0, 250, 2400}, Case{12, 1000, 60, 0, 250, 2400}, Case{400, 0, 60, 12, 2400, 0}}) {
    reset();
    const int all = c.moving + c.still;
    std::vector<uint64_t> got(all, 0);
    uint64_t worst[2] = {0, 0};   // (moving, still)
    int sent = 0;
    for (int f = 0; f < 12 * c.fps; f++) {
      const uint64_t now = 100000 + (uint64_t)f * 1000 / c.fps;
      for (int i = 0; i < all; i++) esync::note((uint32_t)i, 1, i < c.moving ? (float)(f * 180.0 / c.fps + i) : (float)i, 0, now);
      esync::Out o[esync::kRoom];
      const int cap = esync::room((uint32_t)c.queued), n = esync::pick(1, now, o, cap);
      CHECK(n <= cap);
      sent += n;
      for (int i = 0; i < n; i++) got[o[i].id] = now;
      if (f > 4 * c.fps)
        for (int i = 0; i < all; i++) {
          uint64_t& w = worst[i >= c.moving];
          const uint64_t age = got[i] ? now - got[i] : 1000000;
          if (age > w) w = age;
        }
    }
    std::printf("many: %d moving, %d still, %d fps, %d waiting: %d records/s, oldest %d ms moving, %d ms still\n", c.moving, c.still, c.fps, c.queued, sent / 12, (int)worst[0], (int)worst[1]);
    CHECK(worst[0] <= (uint64_t)c.worst && worst[1] <= (uint64_t)c.worst_still);
  }
  CHECK(esync::room(0) == esync::kRoom && esync::room(15) == 1 && esync::room(16) == 0 && esync::room(0x0FFFFFFF) == 0 && esync::kRoom < esync::kPacket);
}

static void test_steer() {
  reset();
  double vx, vy;
  CHECK(!esync::steer(7, 1, 0, 0, 1000, 1.0 / 60, &vx, &vy));   // (no record)
  esync::receive(7, 1, 100, 200, false, 1000);
  CHECK(esync::steer(7, 1, 90, 200, 1000, 1.0 / 60, &vx, &vy) && approx(vx, 80) && approx(vy, 0));   // (gain 8, no velocity yet)
  CHECK(esync::steer(7, 1, 100, 200, 1000, 1.0 / 60, &vx, &vy) && approx(vx, 0) && approx(vy, 0));
  esync::receive(7, 1, 130, 200, false, 1100);   // (30 px in 100 ms: 300 px/s)
  CHECK(esync::steer(7, 1, 130, 200, 1100, 1.0 / 60, &vx, &vy) && approx(vx, 300) && approx(vy, 0));
  CHECK(esync::steer(7, 1, 145, 200, 1150, 1.0 / 60, &vx, &vy) && approx(vx, 300));   // (on the lead: 130 + 300 x 0.05)
  CHECK(esync::steer(7, 1, 130, 200, 2000, 1.0 / 60, &vx, &vy) && approx(vx, 300 + (75 + 0) * 8));   // (lead capped at 0.25 s)
  CHECK(!esync::steer(7, 1, 130, 200, 1100 + 2600, 1.0 / 60, &vx, &vy));   // (stale)
  CHECK(!esync::steer(7, 2, 130, 200, 1100, 1.0 / 60, &vx, &vy));          // (another stage)
  esync::receive(8, 1, 1000, 0, false, 5000);
  CHECK(esync::steer(8, 1, 700, 0, 5000, 1.0 / 60, &vx, &vy) && approx(vx, 12000) && approx(vy, 0));   // (far: snap, clamped)
  CHECK(esync::steer(8, 1, 850, 0, 5000, 1.0 / 60, &vx, &vy) && approx(vx, 1200));                   // (inside 160: gain)
  CHECK(esync::steer(8, 1, 1000, -170, 5000, 1.0 / 60, &vx, &vy) && approx(vy, 170 * 60) && approx(vx, 0));
  esync::receive(8, 1, 1100, 0, false, 5000 + 1100);   // (records 1.1 s apart: no velocity)
  CHECK(esync::steer(8, 1, 1100, 0, 6100, 1.0 / 60, &vx, &vy) && approx(vx, 0));
  esync::receive(8, 1, 1200, 0, false, 6100 + 500);    // (0.5 s apart: 200 px/s)
  CHECK(esync::steer(8, 1, 1200, 0, 6600, 1.0 / 60, &vx, &vy) && approx(vx, 200));
  // a slow frame (dt 1/20): the gains never step past the target
  esync::receive(9, 1, 500, 0, false, 9000);
  CHECK(esync::steer(9, 1, 200, 0, 9000, 1.0 / 20, &vx, &vy) && approx(vx * (1.0 / 20), 300));   // (snap: the whole error)
  CHECK(esync::steer(9, 1, 400, 0, 9000, 0.25, &vx, &vy) && approx(vx * 0.25, 100));             // (near: k = 1/dt = 4)
  CHECK(esync::steer(9, 1, 400, 0, 9000, 0, &vx, &vy) && approx(vx, 800));                       // (dt 0: 1/240, k 8)
  esync::receive(8, 1, 1300, 0, true, 6700);   // (stopped: the old velocity is dropped)
  CHECK(esync::steer(8, 1, 1300, 0, 6800, 1.0 / 60, &vx, &vy) && approx(vx, 0));
  CHECK(!esync::steer(esync::kMaxId, 1, 0, 0, 6600, 1.0 / 60, &vx, &vy) && !esync::steer(8, 1, std::nanf(""), 0, 6600, 1.0 / 60, &vx, &vy));
}

// Net id 0 (a stage's first enemy: the manager's counter starts at 0) is kept end to end: note -> pick -> pack/unpack ->
// receive -> steer (B-proxy-esync-net-id-zero: the think thunk dropped it as "no id")
static void test_id_zero() {
  CHECK(esync::id_ok(0) && esync::id_ok(4095) && esync::id_ok(4096) == esync::kWide && !esync::id_ok(0xFFFF));
  reset();
  esync::Out o[2];
  esync::note(0, 3, 400, 120, 20000);
  int n = esync::pick(3, 20000, o, 2);
  CHECK(n == 1 && o[0].id == 0 && o[0].x == 400 && o[0].y == 120);
  esync::Packed p = esync::pack(o[0].id, o[0].x, o[0].y, o[0].still);
  uint32_t id = 99;
  float x, y;
  bool st;
  CHECK(over_wire(p, &id, &x, &y, &st) && id == 0 && x == 400 && y == 120);
  esync::receive(id, 3, x, y, st, 20010);
  double vx, vy;
  CHECK(esync::steer(0, 3, 390, 120, 20010, 1.0 / 60, &vx, &vy) && approx(vx, 80) && approx(vy, 0));
}

// OE-1: the game's three-call host check, with a fake session (each call's answer, whether it failed, what it was given)
struct FakeSession {
  uint64_t on, me, host;
  bool fail_on = false, fail_me = false, fail_host = false;
  int asked[3] = {0, 0, 0};
  uint64_t host_arg = ~0ull;
};
static int role_with(FakeSession& s) {
  return esync::role_of([&](uint32_t fn, uint64_t arg, uint64_t* ret) {
    if (fn == esync::kFnOnline) return s.asked[0]++, *ret = s.on, !s.fail_on;
    if (fn == esync::kFnLocalMember) return s.asked[1]++, *ret = s.me, !s.fail_me;
    if (fn == esync::kFnMemberIsHost) return s.asked[2]++, s.host_arg = arg, *ret = s.host, !s.fail_host;
    return false;
  });
}
static void test_role() {
  // offline / solo (8243F6D0 0): offline, nothing else asked (hod.is_host true)
  FakeSession off{0, 7, 1};
  CHECK(role_with(off) == esync::ROLE_OFFLINE && off.asked[1] == 0 && off.asked[2] == 0);
  FakeSession hi{0x100, 7, 1};   // (only the low byte counts, as the game's clrlwi.)
  CHECK(role_with(hi) == esync::ROLE_OFFLINE && hi.asked[1] == 0);
  FakeSession offfail{1, 7, 1};
  offfail.fail_on = true;
  CHECK(role_with(offfail) == esync::ROLE_OFFLINE && offfail.asked[1] == 0);
  // the host: its own member id, and the session says that member hosts; 82441F48 gets the full id
  FakeSession host{1, 0x12345603, 1};
  CHECK(role_with(host) == esync::ROLE_HOST && host.asked[2] == 1 && host.host_arg == 0x12345603);
  // a guest: a non-zero member id too (the old one-call check made every machine the host), the session says no
  FakeSession guest{1, 0x12345604, 0};
  CHECK(role_with(guest) == esync::ROLE_GUEST && guest.asked[2] == 1 && guest.host_arg == 0x12345604);
  FakeSession guest2{1, 5, 0x100};   // (82441F48: low byte 0 -> not host)
  CHECK(role_with(guest2) == esync::ROLE_GUEST);
  // member id low byte 0: not host, and 82441F48 is never asked (it doesn't check the member lookup)
  FakeSession nome{1, 0x300, 1};
  CHECK(role_with(nome) == esync::ROLE_GUEST && nome.asked[2] == 0);
  FakeSession mefail{1, 5, 1};
  mefail.fail_me = true;
  CHECK(role_with(mefail) == esync::ROLE_GUEST && mefail.asked[2] == 0);
  FakeSession hostfail{1, 5, 1};
  hostfail.fail_host = true;
  CHECK(role_with(hostfail) == esync::ROLE_GUEST);
}

// --- the owner (v0.74 hod.owns, T-api-owner-not-host) ---------------------------------------------------------------
static int g_fake_owner[8];   // net id -> 1 mine, 0 another PC's, -1 unknown
static int fake_owner(uint32_t id) { return id < 8 ? g_fake_owner[id] : -1; }
static void test_owner() {
  reset();
  esync::g_owner_fn.store(nullptr);
  // the proxy (no owner table): offline always, else the host decides for every enemy
  CHECK(esync::owns(3, esync::ROLE_OFFLINE) && esync::owns(3, esync::ROLE_HOST) && !esync::owns(3, esync::ROLE_GUEST));
  // OpenHoD: the table's answer wins; unknown falls back to the role; offline is still always this machine
  esync::g_owner_fn.store(&fake_owner);
  g_fake_owner[1] = 1, g_fake_owner[2] = 0, g_fake_owner[3] = -1;
  CHECK(esync::owns(1, esync::ROLE_GUEST) && esync::owns(1, esync::ROLE_HOST));
  CHECK(!esync::owns(2, esync::ROLE_HOST) && !esync::owns(2, esync::ROLE_GUEST));
  CHECK(esync::owns(3, esync::ROLE_HOST) && !esync::owns(3, esync::ROLE_GUEST));
  CHECK(esync::owns(2, esync::ROLE_OFFLINE));
  // a handoff: the old owner forgets its entry and sends nothing more for it; the new owner's notes go out
  uint64_t t = 10000;
  esync::note(4, 1, 10, 20, t);
  esync::note(4, 1, 30, 20, t + 50);
  esync::Out out[2];
  CHECK(esync::pick(1, t + 200, out, 2) == 1 && out[0].id == 4);
  esync::note(4, 1, 60, 20, t + 300);
  esync::forget(4);
  esync::g_tokens = esync::kBurst;
  CHECK(esync::pick(1, t + 2500, out, 2) == 0);   // (moved and old enough, but forgotten: not sent)
  CHECK(esync::pick(1, t + 5000, out, 2) == 0);   // (nor as a still resend)
  esync::note(4, 1, 90, 20, t + 6000);            // (owned here again: sent)
  esync::g_tokens = esync::kBurst;
  CHECK(esync::pick(1, t + 6100, out, 2) == 1 && out[0].id == 4 && approx(out[0].x, 90));
  esync::forget(0xFFFF);                          // (out of range: ignored)
  esync::g_owner_fn.store(nullptr);
}

// --- enemystone.h (v0.73 status_seconds: timed enemy stones) ---------------------------------------------------------
using Each = std::function<bool(uint32_t id, uint32_t obj, uint32_t handle)>;
struct FakeStone {
  struct E {
    uint32_t obj, handle, id;
    bool stoned, dying, gone;
  } e[4];
  int ne = 0, ends = 0, finds = 0;
  bool mod_is_on = true, end_fails = false;
  E* at(uint32_t obj) {
    for (int i = 0; i < ne; i++)
      if (e[i].obj == obj) return &e[i];
    return nullptr;
  }
  void each_stoned(const Each& fn) {   // (finds: the walks)
    finds++;
    for (int i = 0; i < ne; i++)
      if (e[i].stoned && !e[i].dying && !e[i].gone && !fn(e[i].id, e[i].obj, e[i].handle)) return;
  }
  int state(uint32_t obj, uint32_t handle) {
    E* x = at(obj);
    return x && x->handle == handle && !x->gone && x->stoned && !x->dying ? 1 : 0;
  }
  bool mod_on(const void*) { return mod_is_on; }
  bool end(uint32_t obj) {
    if (end_fails) return false;
    E* x = at(obj);
    if (!x || !x->stoned) return false;
    x->stoned = false, ends++;
    return true;
  }
};
static int stone_live() {
  int n = 0;
  for (uint32_t i = 0; i < estone::g_narms; i++) n += estone::g_arms[i].gen != 0;
  return n;
}
static void test_stone() {
  // the record: the net id (12 bits on the proxy, 16 on OpenHoD), tenths 1..36000 in r7 / r8; anything else refused (payloads are untrusted)
  CHECK(estone::tenths(0.1) == 1 && estone::tenths(2.5) == 25 && estone::tenths(3600) == 36000 && estone::tenths(1e9) == 36000);
  CHECK(estone::tenths(0.01) == 1);
  for (uint32_t id : {0u, 1u, 77u, 4095u, esync::kWide ? 4096u : 2u, esync::kWide ? 60000u : 3u, (uint32_t)esync::kMaxId - 1})
    for (uint32_t ds : {1u, 25u, 255u, 256u, 36000u}) {
      estone::Packed p = estone::pack(id, ds);
      uint32_t i2 = 9, d2 = 9;
      CHECK(p.r7 <= 255 && p.r8 <= 255 && estone::unpack(p.r4, p.r7, p.r8, &i2, &d2) && i2 == id && d2 == ds);
    }
  uint32_t i2, d2;
  CHECK(!estone::unpack(0, 0, 0, &i2, &d2));                     // (0 tenths)
  CHECK(!estone::unpack(5, 36001 & 0xFF, 36001 >> 8, &i2, &d2));   // (past 3600 s)
  CHECK(estone::unpack(0x1005, 10, 0, &i2, &d2) == esync::kWide);   // (a net id past 4095)
  CHECK(!estone::unpack(0xFFFF, 10, 0, &i2, &d2));                // (never shared)
  CHECK(estone::unpack(0xFFFF0005u, 10, 0, &i2, &d2) && i2 == 5);  // (the wire's u16 only)
  CHECK(estone::kRecordTag == 0x0E04 && !esync::is_record(estone::kRecordTag));

  // the attacker's machine: armed at the take, ended when due through ops.end, then gone
  estone::clear();
  int modA = 0;
  FakeStone g;
  g.e[g.ne++] = {0x40001000, 0x10001, 12, true, false, false};
  CHECK(!estone::arm_local(1, 0x40001000, 0x10001, 12, &modA, 5000, false));   // (an extension of no timer: refused)
  CHECK(estone::arm_local(1, 0x40001000, 0x10001, 12, &modA, 5000, true) && estone::armed(1, 0x40001000, 0x10001));
  CHECK(!estone::armed(1, 0x40001000, 0x10002) && !estone::armed(2, 0x40001000, 0x10001));
  CHECK(estone::tick(1, 4999, g) == 0 && g.e[0].stoned && stone_live() == 1);
  CHECK(estone::arm_local(1, 0x40001000, 0x10001, 12, &modA, 4000, false));   // (an earlier end never shortens it)
  CHECK(estone::tick(1, 4999, g) == 0 && g.e[0].stoned);
  CHECK(estone::arm_local(1, 0x40001000, 0x10001, 12, &modA, 8000, false));   // (a later one extends it)
  CHECK(estone::tick(1, 5000, g) == 0 && g.e[0].stoned);
  CHECK(estone::tick(1, 8000, g) == 1 && !g.e[0].stoned && g.ends == 1 && stone_live() == 0);
  CHECK(estone::tick(1, 9000, g) == 0 && g.ends == 1);

  // dropped, never ended: the enemy died, its stone was cured, another object took its address, the mod went off,
  // the stage changed
  struct {
    int how;
  } cases[] = {{0}, {1}, {2}, {3}, {4}};
  for (auto& k : cases) {
    estone::clear();
    FakeStone h;
    h.e[h.ne++] = {0x40002000, 0x20001, 3, true, false, false};
    CHECK(estone::arm_local(1, 0x40002000, 0x20001, 3, &modA, 1000, true));
    if (k.how == 0) h.e[0].dying = true;
    if (k.how == 1) h.e[0].stoned = false;
    if (k.how == 2) h.e[0].handle = 0x20002;
    if (k.how == 3) h.mod_is_on = false;
    uint32_t gen = k.how == 4 ? 2 : 1;
    CHECK(estone::tick(gen, 2000, h) == 0 && h.ends == 0 && stone_live() == 0);
  }
  // a failed end call: kept, tried again at the next tick
  estone::clear();
  FakeStone f;
  f.e[f.ne++] = {0x40003000, 0x30001, 4, true, false, false};
  CHECK(estone::arm_local(1, 0x40003000, 0x30001, 4, &modA, 100, true));
  f.end_fails = true;
  CHECK(estone::tick(1, 200, f) == 0 && stone_live() == 1);
  f.end_fails = false;
  CHECK(estone::tick(1, 300, f) == 1 && !f.e[0].stoned);

  // a receiver: the record waits for this machine's copy to be stoned (found by net id), then ends it when due
  estone::clear();
  FakeStone r;
  r.e[r.ne++] = {0x40004000, 0x40001, 9, false, false, false};
  estone::receive(1, 9, 100, 1000);   // (10 s from 1000)
  CHECK(stone_live() == 1 && estone::tick(1, 1100, r) == 0 && r.finds == 1 && stone_live() == 1);
  r.e[0].stoned = true;   // (the send mask arrived: its own 82241300 stoned the copy)
  CHECK(estone::tick(1, 1200, r) == 0 && stone_live() == 1);
  bool found = false;
  for (uint32_t i = 0; i < estone::g_narms; i++) {
    const estone::Arm& a = estone::g_arms[i];
    found = found || (a.gen == 1 && a.obj == 0x40004000 && a.handle == 0x40001);
  }
  CHECK(found);
  CHECK(estone::tick(1, 1000 + estone::kPendingMs + 500, r) == 0 && stone_live() == 1);   // (found: no pending timeout)
  CHECK(estone::tick(1, 10999, r) == 0 && r.e[0].stoned);
  CHECK(estone::tick(1, 11000, r) == 1 && !r.e[0].stoned && stone_live() == 0);
  // a later record of the same enemy extends it; an earlier one never shortens it
  estone::clear();
  r.e[0].stoned = true;
  estone::receive(1, 9, 20, 0);
  estone::receive(1, 9, 50, 0);
  estone::receive(1, 9, 10, 0);
  CHECK(stone_live() == 1 && estone::tick(1, 4999, r) == 0 && r.e[0].stoned);
  CHECK(estone::tick(1, 5000, r) == 1 && !r.e[0].stoned);
  // a copy never stoned: the record goes after kPendingMs
  estone::clear();
  r.e[0].stoned = false;
  estone::receive(1, 9, 100, 0);
  CHECK(estone::tick(1, estone::kPendingMs, r) == 0 && stone_live() == 1);
  CHECK(estone::tick(1, estone::kPendingMs + 1, r) == 0 && stone_live() == 0);
  // a record of another stage's net id is dropped at the next tick
  estone::clear();
  estone::receive(1, 9, 100, 0);
  CHECK(estone::tick(2, 10, r) == 0 && stone_live() == 0);

  // the send queue: one per net id (the longer kept), oldest first, at most cap per take; other stages' dropped
  estone::clear();
  CHECK(estone::queue(1, 5, 30) && estone::queue(1, 6, 40) && estone::queue(1, 5, 90) && estone::queue(1, 5, 10));
  CHECK(estone::queue(2, 7, 40));
  estone::Out out[4];
  int n = estone::take_out(1, out, 1);
  CHECK(n == 1 && out[0].id == 5 && out[0].ds == 90);
  n = estone::take_out(2, out, 4);   // (the stage moved on: stage 1's record goes unsent)
  CHECK(n == 1 && out[0].id == 7 && estone::g_nout_any.load() == 0);
  // no count of waiting records (before: 64, the 65th not sent): 5,000 distinct ids all go out, oldest first
  for (int i = 0; i < 5000; i++) CHECK(estone::queue(1, (uint32_t)i % 4096, 1 + i / 4096));
  int sent = 0, in_order = 1;
  for (int got; (got = estone::take_out(1, out, 4)) > 0;)
    for (int i = 0; i < got; i++) in_order &= out[i].id == (uint32_t)sent % 4096, sent++;
  CHECK(sent == 4096 && in_order);   // (4,096 ids: the same id waiting keeps one record)
  // no count of timers (before: 128, a later take not armed): 5,000 enemies stoned at once, each ended when due
  estone::clear();
  struct Many {
    int ends = 0;
    void each_stoned(const Each&) {}
    int state(uint32_t, uint32_t) { return 1; }
    bool mod_on(const void*) { return true; }
    bool end(uint32_t) { return ++ends, true; }
  } many;
  const int kMany = 5000;
  int armed_all = 1;
  for (int i = 0; i < kMany; i++) armed_all &= estone::arm_local(1, 0x50000000 + 16 * i, i + 1, i & 0xFFF, &modA, 1000 + i, true);
  CHECK(armed_all && stone_live() == kMany);
  CHECK(estone::armed(1, 0x50000000 + 16 * (kMany - 1), kMany) && estone::armed(1, 0x50000000, 1));
  LARGE_INTEGER qf, qa, qb;
  QueryPerformanceFrequency(&qf), QueryPerformanceCounter(&qa);
  int ticked = estone::tick(1, 500, many);   // (none due: every timer looked at)
  QueryPerformanceCounter(&qb);
  std::printf("stone timers: %d held, one tick: %.0f us\n", kMany, (double)(qb.QuadPart - qa.QuadPart) * 1e6 / (double)qf.QuadPart);
  CHECK(ticked == 0 && stone_live() == kMany);
  CHECK(estone::tick(1, 1000 + kMany / 2 - 1, many) == kMany / 2 && stone_live() == kMany - kMany / 2);
  CHECK(estone::armed(1, 0x50000000 + 16 * (kMany - 1), kMany) && !estone::armed(1, 0x50000000, 1));
  CHECK(estone::tick(1, 1000 + kMany, many) == kMany - kMany / 2 && stone_live() == 0 && many.ends == kMany);
  // many records waiting for their copies: one walk of the enemies a tick, each record finds its own (before: a walk per
  // record); on OpenHoD their ids go past 4,095, two of them 4,096 apart stay two
  estone::clear();
  struct Stage {
    uint32_t n = 0, walks = 0, seen = 0, ends = 0;
    uint32_t id(uint32_t i) const { return (i * 13) % (uint32_t)esync::kMaxId; }
    void each_stoned(const Each& fn) {
      walks++;
      for (uint32_t i = 0; i < n; i++)
        if (seen++; !fn(id(i), 0x60000000 + 16 * i, i + 1)) return;
    }
    int state(uint32_t obj, uint32_t handle) { return obj == 0x60000000 + 16 * (handle - 1) ? 1 : 0; }
    bool mod_on(const void*) { return true; }
    bool end(uint32_t) { return ++ends, true; }
  } big;
  const uint32_t kWait = 4000;
  for (uint32_t i = 0; i < kWait; i++) estone::receive(1, big.id(i), 100, 1000);
  CHECK(stone_live() == (int)kWait && estone::tick(1, 1001, big) == 0 && big.walks == 1);   // (none stoned yet)
  big.n = kWait;
  CHECK(estone::tick(1, 1002, big) == 0 && big.walks == 2 && big.seen == kWait);
  int own = 0;
  for (uint32_t i = 0; i < estone::g_narms; i++) own += estone::g_arms[i].obj && estone::g_arms[i].id == big.id(estone::g_arms[i].handle - 1);
  CHECK(own == (int)kWait);
  CHECK(estone::tick(1, 1003, big) == 0 && big.walks == 2);   // (all found: no walk)
  CHECK(estone::tick(1, 11000, big) == (int)kWait && big.ends == kWait && stone_live() == 0);
  if (esync::kWide) {
    const uint32_t low = 60000 & 0x0FFF;
    FakeStone w;
    w.e[w.ne++] = {0x40005000, 0x50001, low, true, false, false};
    w.e[w.ne++] = {0x40006000, 0x50002, 60000, true, false, false};
    CHECK(estone::queue(1, 60000, 20) && estone::queue(1, low, 90));
    CHECK(estone::take_out(1, out, 4) == 2 && out[0].id == 60000 && out[0].ds == 20 && out[1].id == low && out[1].ds == 90);
    for (int i = 0; i < 2; i++) {
      estone::Packed p = estone::pack(out[i].id, out[i].ds);
      CHECK(estone::unpack(p.r4, p.r7, p.r8, &i2, &d2));
      estone::receive(1, i2, d2, 0);
    }
    CHECK(stone_live() == 2 && estone::tick(1, 2000, w) == 1 && w.e[0].stoned && !w.e[1].stoned);   // (60,000's, 2 s)
    CHECK(estone::tick(1, 9000, w) == 1 && !w.e[0].stoned && stone_live() == 0);
  }
  // a timer of an older stage goes at the next tick; the new stage's are kept
  CHECK(estone::arm_local(1, 0x5F000000, 999, 1, &modA, 100, true) && estone::arm_local(2, 0x5F000010, 998, 2, &modA, 100000, true));
  CHECK(estone::tick(2, 10, many) == 0 && stone_live() == 1 && estone::armed(2, 0x5F000010, 998));
  estone::clear();
}

int main() {
  test_pack();
  test_pick();
  test_many();
  test_stop();
  test_wave();
  test_noted();
  test_pick_order();
  test_wide_ids();
  test_steer();
  test_role();
  test_owner();
  test_id_zero();
  test_stone();
  std::printf("test_enemysync%s: %d checks, %d failed\n", esync::kWide ? " (OpenHoD)" : "", g_n, g_fail);
  return g_fail ? 1 : 0;
}
