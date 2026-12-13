// Offline checks for enemysync.h (scripted enemies online). Build and run:
//   clang++ -std=c++20 -O1 tools/hodproxy/test_enemysync.cpp -o work/behaviour_dev/out/test_enemysync.exe
#include "enemysync.h"
#include "enemystone.h"
#include <cstdio>
#include <initializer_list>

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
  esync::g_tx_top = 0, esync::g_tokens = esync::kBurst, esync::g_tokens_at = 0;
}

static void test_pack() {
  struct {
    uint32_t id;
    float x, y;
  } v[] = {{1, 0, 0}, {4095, 12345.75f, -32768}, {77, -40.5f, 32767}, {3, 1e5f, 1234.4f}, {9, 5, -0.6f}};
  for (auto& t : v) {
    for (int st = 0; st < 2; st++) {
      esync::Packed p = esync::pack(t.id, t.x, t.y, st == 1);
      CHECK(p.r7 <= 255 && p.r8 <= 255 && p.r4 <= 0xFFFF);
      float f1 = (float)p.f1;   // (the wire keeps f1 as f32)
      uint32_t id;
      float x, y;
      bool still;
      CHECK(esync::unpack(p.r4, p.r7, p.r8, f1, &id, &x, &y, &still));
      CHECK(id == t.id && x == t.x && approx(y, std::floor(t.y + 0.5)) && still == (st == 1));
    }
  }
  esync::Packed p = esync::pack(5, 0, 99999, false);   // (clamped)
  uint32_t id;
  float x, y;
  bool st;
  CHECK(esync::unpack(p.r4, p.r7, p.r8, p.f1, &id, &x, &y, &st) && y == 32767);
  CHECK(!esync::unpack(5000, 0, 0, 0, &id, &x, &y, &st));          // (id out of range: bit 12)
  CHECK(!esync::unpack(5, 0, 0, std::nan(""), &id, &x, &y, &st));  // (untrusted f1)
  CHECK(!esync::unpack(5, 0, 0, 3e7, &id, &x, &y, &st));
  CHECK(esync::unpack(0x18005, 0, 0, 1, &id, &x, &y, &st) && id == 5 && st);   // (the wire's u16 only)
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
  // the rate: 120 a second at most over a long run
  reset();
  int sent = 0;
  for (int f = 0; f < 600; f++) {   // (10 s at 60 fps, 40 enemies all moving)
    uint64_t now = 100000 + (uint64_t)f * 1000 / 60;
    for (uint32_t i = 1; i <= 40; i++) esync::note(i, 1, (float)(f * 3 + i), 0, now);
    sent += esync::pick(1, now, o, 2);
  }
  CHECK(sent <= 1200 + esync::kBurst && sent >= 1100);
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
  CHECK(!esync::steer(5000, 1, 0, 0, 6600, 1.0 / 60, &vx, &vy) && !esync::steer(8, 1, std::nanf(""), 0, 6600, 1.0 / 60, &vx, &vy));
}

// Net id 0 (a stage's first enemy: the manager's counter starts at 0) is kept end to end: note -> pick -> pack/unpack ->
// receive -> steer (B-proxy-esync-net-id-zero: the think thunk dropped it as "no id")
static void test_id_zero() {
  CHECK(esync::id_ok(0) && esync::id_ok(4095) && !esync::id_ok(4096));
  reset();
  esync::Out o[2];
  esync::note(0, 3, 400, 120, 20000);
  int n = esync::pick(3, 20000, o, 2);
  CHECK(n == 1 && o[0].id == 0 && o[0].x == 400 && o[0].y == 120);
  esync::Packed p = esync::pack(o[0].id, o[0].x, o[0].y, o[0].still);
  uint32_t id = 99;
  float x, y;
  bool st;
  CHECK(esync::unpack(p.r4, p.r7, p.r8, (float)p.f1, &id, &x, &y, &st) && id == 0 && x == 400 && y == 120);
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
  // an owner table: its answer wins; unknown falls back to the role; offline is still always this machine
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
  esync::forget(5000);                            // (out of range: ignored)
  esync::g_owner_fn.store(nullptr);
}

// --- enemystone.h (v0.73 status_seconds: timed enemy stones) ---------------------------------------------------------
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
  bool find(uint32_t id, uint32_t* obj, uint32_t* handle) {
    finds++;
    for (int i = 0; i < ne; i++)
      if (e[i].id == id && e[i].stoned && !e[i].dying && !e[i].gone) return *obj = e[i].obj, *handle = e[i].handle, true;
    return false;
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
  for (const estone::Arm& a : estone::g_arms) n += a.gen != 0;
  return n;
}
static void test_stone() {
  // the record: 12-bit net id, tenths 1..36000 in r7 / r8; anything else refused (payloads are untrusted)
  CHECK(estone::tenths(0.1) == 1 && estone::tenths(2.5) == 25 && estone::tenths(3600) == 36000 && estone::tenths(1e9) == 36000);
  CHECK(estone::tenths(0.01) == 1);
  for (uint32_t id : {0u, 1u, 77u, 4095u})
    for (uint32_t ds : {1u, 25u, 255u, 256u, 36000u}) {
      estone::Packed p = estone::pack(id, ds);
      uint32_t i2 = 9, d2 = 9;
      CHECK(p.r7 <= 255 && p.r8 <= 255 && estone::unpack(p.r4, p.r7, p.r8, &i2, &d2) && i2 == id && d2 == ds);
    }
  uint32_t i2, d2;
  CHECK(!estone::unpack(0, 0, 0, &i2, &d2));                     // (0 tenths)
  CHECK(!estone::unpack(5, 36001 & 0xFF, 36001 >> 8, &i2, &d2));   // (past 3600 s)
  CHECK(!estone::unpack(0x1005, 10, 0, &i2, &d2));                // (a net id past 4095)
  CHECK(estone::unpack(0xFFFF0005u, 10, 0, &i2, &d2) && i2 == 5);  // (the wire's u16 only)
  CHECK(estone::kRecordTag == 0x0E04 && estone::kRecordTag != esync::kRecordTag);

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
  for (const estone::Arm& a : estone::g_arms) found = found || (a.gen == 1 && a.obj == 0x40004000 && a.handle == 0x40001);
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
  for (int i = 0; i < estone::kMaxOut; i++) CHECK(estone::queue(1, (uint32_t)i, 1));
  CHECK(!estone::queue(1, 999, 1));
  CHECK(estone::take_out(1, out, 4) == 4 && out[0].id == 0 && out[3].id == 3);
  // the table full: a later take is not armed (it keeps the game's stone)
  estone::clear();
  for (int i = 0; i < estone::kMaxArms; i++) CHECK(estone::arm_local(1, 0x50000000 + 16 * i, i + 1, i, &modA, 100, true));
  CHECK(!estone::arm_local(1, 0x5F000000, 999, 1, &modA, 100, true));
  // a slot of an older stage is free for the new one
  CHECK(estone::arm_local(2, 0x5F000000, 999, 1, &modA, 100, true));
  estone::clear();
}

int main() {
  test_pack();
  test_pick();
  test_steer();
  test_role();
  test_owner();
  test_id_zero();
  test_stone();
  std::printf("test_enemysync: %d checks, %d failed\n", g_n, g_fail);
  return g_fail ? 1 : 0;
}
