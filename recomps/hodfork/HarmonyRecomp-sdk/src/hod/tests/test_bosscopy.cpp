// hodfork: offline tests of the boss copies' room values (bosscopy.h) on a fake guest: a 4 GB reservation with the
// pages the tests use committed (so the VirtualQuery checks work as in the game), a fake stage, fake objects and a
// fake Guest (copy lookup and game calls).
//   - room rect and floor span finding on a fake stage;
//   - a copy's think: its table's words hold its room's values during the call and the stock values after;
//   - nesting: the same copy's nested call keeps the outer values; another copy's nested call writes its own and
//     puts the outer ones back;
//   - not a copy, and not armed: the original only, every word stock, no call counted;
//   - RoomValuesReset: words back to stock, the calls logged;
//   - the vtable check (armed / off), Brauner's intro gate, Menace's clamp and online rects, Dracula's forms adopted.
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <tuple>
#include <vector>

#include "../bosscopy.h"
#include "../clones.h"

namespace bc = hod::bosscopy;

static int g_n = 0, g_fail = 0;
#define CHECK(c)                                                 \
  do {                                                           \
    g_n++;                                                       \
    if (!(c)) {                                                  \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);   \
      g_fail++;                                                  \
    }                                                            \
  } while (0)

static std::vector<std::string> g_log;
static void log_line(const char* s) { g_log.push_back(s); }
static bool logged(const char* part) {
  for (const auto& l : g_log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

// ---- the fake guest memory
static uint8_t* B = nullptr;
static void commit(uint32_t a, uint32_t n) { CHECK(VirtualAlloc(B + a, n, MEM_COMMIT, PAGE_READWRITE) != nullptr); }
static uint32_t ld(uint32_t a) {
  uint32_t v;
  std::memcpy(&v, B + a, 4);
  return _byteswap_ulong(v);
}
static void st(uint32_t a, uint32_t v) {
  v = _byteswap_ulong(v);
  std::memcpy(B + a, &v, 4);
}
static float ldf(uint32_t a) {
  const uint32_t v = ld(a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
static void stf(uint32_t a, float f) {
  uint32_t v;
  std::memcpy(&v, &f, 4);
  st(a, v);
}

// the tables' words with their stock values (bosscopy.cpp kFafniW, kLastW, kBrauW)
struct W { uint32_t a; float v; int lanes; };
static const W kWords[] = {
    {0x821DCFE0, 3280, 1}, {0x821DCFE4, 3360, 1}, {0x821DCFE8, 3320, 1}, {0x821E0138, 3100, 1}, {0x821E013C, 3530, 1},
    {0x821F9930, 3320, 4}, {0x821DC928, 1050, 1}, {0x821DC7CC, 2350, 1}, {0x821DC7D0, 2650, 1}, {0x821DC7D8, 1875, 1},
    {0x821DFEF0, 1170, 1}, {0x821F9600, 1050, 4}, {0x821F9610, 1020, 4}, {0x821F9620, 1360, 4}, {0x821F95C0, 2410, 4},
    {0x821F95D0, 430, 4},  {0x821F95F0, 1540, 4}, {0x821F95E0, 415, 4},  {0x821DC918, 570, 1},  {0x821DC920, 1800, 1},
    {0x821DC91C, 2930, 1}, {0x821DFA74, 1987, 1}, {0x821DF9A8, 1937, 1}, {0x821E01F4, 594, 1},  {0x821F8BC0, 464, 4},
    {0x8291F514, 3568, 1}, {0x8291F518, 544, 1},  {0x8291F51C, 3488.5f, 1}, {0x8291F520, 544, 1}, {0x8291F54C, 3696, 1},
    {0x8291F550, 550, 1},  {0x8291F554, 3281, 1}, {0x8291F558, 550, 1}};
static void words_stock() {
  for (const W& w : kWords)
    for (int j = 0; j < w.lanes; j++) stf(w.a + 4 * j, w.v);
}
static bool words_are_stock() {
  for (const W& w : kWords)
    for (int j = 0; j < w.lanes; j++)
      if (ldf(w.a + 4 * j) != w.v) return false;
  return true;
}

// the vtables' slots the wrappers check (bosscopy.cpp kWraps / kFormSlots)
static void vtables() {
  st(0x821E2658 + 0x70, bc::kFafniThink), st(0x821E2658 + 0x6C, bc::kFafniVt6c);
  st(0x821E2748 + 0x70, bc::kLastThink), st(0x821E2748 + 0x6C, bc::kLastVt6c), st(0x821E2748 + 0x1C, bc::kLastVt1c);
  st(0x821E1F38 + 0x70, bc::kBrauThink), st(0x821E1F38 + 0x24, bc::kBrauVt24), st(0x821E1F38 + 0x6C, bc::kBrauVt6c);
  st(0x821E1AE8 + 0x14, bc::kDraCtlVt14);
  st(0x821E22E0 + 0x6C, bc::kDra2Vt6c), st(0x821E2478 + 0x6C, bc::kDra3Vt6c), st(0x821E2478 + 0x70, bc::kDra3Think);
}

// ---- the fake stage: 256 x 64 cells (4096 x 1024 px) at 0x40000000; g_stage = [0x8291D918]
constexpr uint32_t kStage = 0x40000000, kHdr = 0x40000100, kCells = 0x40001000;
constexpr int kW = 256, kH = 64;
static void cell(int i, int j, uint8_t room, uint8_t coll = 0) {
  B[kCells + (j * kW + i) * 2] = room;
  B[kCells + (j * kW + i) * 2 + 1] = coll;
}
static void stage() {
  std::memset(B + kCells, 0, kW * kH * 2);
  st(0x8291D918, kStage);
  st(kStage + 16, kHdr);
  st(kStage + 20, kCells);
  B[kHdr + 4] = kW >> 8, B[kHdr + 5] = kW & 0xFF, B[kHdr + 6] = 0, B[kHdr + 7] = kH;
  // room 1: x cells 0..19 (0-320), y cells 0..63; room 2: x cells 20..99 (320-1600), y cells 2..29 (32-480);
  // room 3: x cells 100..199 (1600-3200), y cells 30..63 (480-1024)
  for (int j = 0; j < kH; j++)
    for (int i = 0; i < 20; i++) cell(i, j, 1);
  for (int j = 2; j < 30; j++)
    for (int i = 20; i < 100; i++) cell(i, j, 2);
  for (int j = 30; j < 64; j++)
    for (int i = 100; i < 200; i++) cell(i, j, 3);
}

// ---- objects
constexpr uint32_t kObjA = 0x40100000, kObjB = 0x40120000, kObjC = 0x40140000, kObjD = 0x40160000;
static void object(uint32_t obj, uint32_t vt, uint32_t handle, float x, float y) {
  std::memset(B + obj, 0, 0x10000);
  st(obj, vt);
  st(obj + 4, handle);
  stf(obj + 0x58, x);
  stf(obj + 0x5C, y);
}

// ---- the fake Guest
struct FakeGuest final : bc::Guest {
  FakeGuest() : Guest(B) {}
  std::map<uint32_t, int> copies;
  std::map<uint32_t, std::function<uint64_t(const uint64_t* a, int n, const double* f1, uint8_t* data)>> fns;
  std::vector<std::pair<uint32_t, std::vector<uint64_t>>> calls;
  int ClassOfCopy(uint32_t obj) override {
    const auto it = copies.find(obj);
    return it == copies.end() ? -1 : it->second;
  }
  bool Has(uint32_t fn) override { return fns.count(fn) != 0; }
  bool Call(uint32_t fn, const uint64_t* args, int n, const double* f1, uint64_t* r3, uint8_t* data, uint32_t,
            const double*) override {
    const auto it = fns.find(fn);
    if (it == fns.end()) return false;
    calls.push_back({fn, std::vector<uint64_t>(args, args + n)});
    const uint64_t r = it->second(args, n, f1, data);
    if (r3) *r3 = r;
    return true;
  }
};

template <class F>
static bc::Original orig_of(F& f) {
  return bc::Original{[](void* u) { (*static_cast<F*>(u))(); }, &f};
}

static void fresh() {
  bc::ResetForTest();
  g_log.clear();
  words_stock();
  vtables();
  stage();
  st(0x8291D95C, 0);   // (offline)
  bc::SetWanted(true);
  CHECK(bc::CheckVtables(B));
  CHECK(bc::Armed());
}

static int cls(const char* n) { return hod::clones::ClassIndex(n); }

int main() {
  B = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS));
  if (!B) {
    std::printf("FAIL: no 4 GB reservation\n");
    return 1;
  }
  commit(0x82100000, 0x10000);   // (0.0, 1.0)
  commit(0x821D0000, 0x30000);   // (the tables' words and the vtables)
  commit(0x828F0000, 0x10000);
  commit(0x82910000, 0x30000);   // (g_stage, the session, Brauner's .bss words)
  commit(0x40000000, 0x200000);  // (the stage and the objects)
  commit(0x41000000, 0x400000);  // (many copies at once: 64 objects)
  bc::SetLog(&log_line);
  const int kFafni = cls("fafni"), kLast = cls("last"), kBrau = cls("brau"), kDra = cls("x1dr00");
  CHECK(kFafni >= 0 && kLast >= 0 && kBrau >= 0 && kDra >= 0);

  // ---- room rect and floor span
  {
    fresh();
    float l = 0, t = 0, r = 0, b = 0;
    CHECK(bc::StageRoomRect(B, 600, 200, &l, &t, &r, &b));
    CHECK(l == 320 && r == 1600 && t == 32 && b == 480);
    CHECK(bc::StageRoomRect(B, 100, 900, &l, &t, &r, &b) && l == 0 && r == 320 && t == 0 && b == 1024);
    CHECK(!bc::StageRoomRect(B, 3500, 100, &l, &t, &r, &b));   // (room 0)
    CHECK(!bc::StageRoomRect(B, 5000, 100, &l, &t, &r, &b));   // (past the stage)
    CHECK(!bc::StageRoomRect(B, NAN, 100, &l, &t, &r, &b));
    // a wall (collision 0x02) at cells x 40 for rows 20..29: the span along his feet rows ends there
    for (int j = 20; j < 30; j++) cell(40, j, 2, 0x02);
    CHECK(bc::StageXSpan(B, 800, 470, 320, 1600, &l, &r) && l == 656 && r == 1600);
    // a slope code (0x42: bit 0x02 but >= 0x40) is no wall
    for (int j = 20; j < 30; j++) cell(40, j, 2, 0x42);
    CHECK(bc::StageXSpan(B, 800, 470, 320, 1600, &l, &r) && l == 320 && r == 1600);
    // a span under 64 px: none
    for (int j = 20; j < 30; j++) cell(40, j, 2, 0x02), cell(44, j, 2, 0x02);
    CHECK(!bc::StageXSpan(B, 670, 470, 320, 1600, &l, &r));
  }

  // ---- a Gergoth copy's think: mapped during the call, stock after; the stock Gergoth: nothing
  {
    fresh();
    FakeGuest g;
    object(kObjA, 0x821E2658, 0x111, 600, 470);   // (room 2, x 320-1600, no walls: span = the room)
    g.copies[kObjA] = kFafni;
    // span table: x anchors the floor span (320-1600, centre 960) and the stock span 3088-3536 (centre 3312)
    float seen[6] = {};
    int ran = 0;
    static const uint32_t kAt[6] = {0x821DCFE0, 0x821DCFE4, 0x821DCFE8, 0x821E0138, 0x821E013C, 0x821F9930 + 12};
    auto o = [&] {
      ran++;
      for (int i = 0; i < 6; i++) seen[i] = ldf(kAt[i]);
    };
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjA, orig_of(o));
    CHECK(ran == 1);
    CHECK(seen[0] == 960 + (3280 - 3312) && seen[1] == 960 + (3360 - 3312) && seen[2] == 960 + (3320 - 3312));
    CHECK(seen[3] == 320 + (3100 - 3088) && seen[4] == 1600 - (3536 - 3530));
    CHECK(seen[5] == 960 + (3320 - 3312));   // (a 4-lane vector: every lane)
    CHECK(words_are_stock());
    CHECK(logged("Gergoth copies' room values: ready (6 words)"));
    CHECK(logged("a Gergoth copy at (600, 470): room x 320-1600 y 32-480"));

    // not a copy: the original only, every word stock
    object(kObjB, 0x821E2658, 0x222, 600, 470);
    bool stock_inside = false;
    auto o2 = [&] { stock_inside = words_are_stock(); };
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjB, orig_of(o2));
    CHECK(stock_inside);
    // a copy of another class on Gergoth's function: the original only
    g.copies[kObjB] = kLast;
    stock_inside = false;
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjB, orig_of(o2));
    CHECK(stock_inside);
    // a parked copy (0, 0): no room, stock values
    object(kObjC, 0x821E2658, 0x333, 0, 0);
    g.copies[kObjC] = kFafni;
    stock_inside = false;
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjC, orig_of(o2));
    CHECK(stock_inside);
    // the stage end: one wrapped call counted (the not-a-copy and other-class calls never reach the group)
    g_log.clear();
    bc::RoomValuesReset(B, "stage end");
    CHECK(logged("Gergoth room values, stage end: 1 wrapped calls, 0 overlapped"));

    // not armed: the original only
    bc::ResetForTest();
    words_stock();
    stock_inside = false;
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjA, orig_of(o2));
    CHECK(stock_inside);
    CHECK(!bc::Armed());
  }

  // ---- nesting
  {
    fresh();
    FakeGuest g;
    object(kObjA, 0x821E2658, 0x111, 600, 470);    // room 2 (320-1600)
    object(kObjB, 0x821E2658, 0x222, 2000, 900);   // room 3 (1600-3200)
    g.copies[kObjA] = kFafni;
    g.copies[kObjB] = kFafni;
    float same = 0, other = 0, after_other = 0, outer = 0;
    auto inner_same = [&] { same = ldf(0x821DCFE0); };
    auto inner_other = [&] { other = ldf(0x821DCFE0); };
    auto o = [&] {
      outer = ldf(0x821DCFE0);
      bc::Wrapped(bc::Fn::kFafniVt6c, g, kObjA, orig_of(inner_same));    // (the same copy: nothing written)
      bc::Wrapped(bc::Fn::kFafniVt6c, g, kObjB, orig_of(inner_other));   // (another copy: its own values)
      after_other = ldf(0x821DCFE0);
    };
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjA, orig_of(o));
    CHECK(outer == 960 - 32);
    CHECK(same == outer);
    CHECK(other == 2400 - 32);   // (room 3: 1600-3200, centre 2400)
    CHECK(after_other == outer);
    CHECK(words_are_stock());
  }

  // ---- RoomValuesReset: every checked word back to stock
  {
    fresh();
    FakeGuest g;
    object(kObjA, 0x821E2748, 0x111, 600, 470);
    g.copies[kObjA] = kLast;
    auto o = [] {};
    bc::Wrapped(bc::Fn::kLastThink, g, kObjA, orig_of(o));   // (checks Menace's table: ok 1)
    for (const W& w : kWords) stf(w.a, 12345);              // (as if a call had been cut off)
    bc::RoomValuesReset(B, "stage start");
    bool menace_stock = true;
    for (const W& w : kWords)
      if (w.a >= 0x821DC7CC && w.a <= 0x821DFEF0 && w.a != 0x821DCFE0 && w.a != 0x821DCFE4 && w.a != 0x821DCFE8)
        menace_stock = menace_stock && ldf(w.a) == w.v;
    CHECK(menace_stock);
    CHECK(ldf(0x821F9600) == 1050 && ldf(0x821F95E0) == 415);
    CHECK(ldf(0x821DCFE0) == 12345);   // (Gergoth's table was never checked: not written)
    CHECK(logged("Menace room values, stage start: 1 wrapped calls"));
  }

  // ---- a word off: that table stays off
  {
    fresh();
    FakeGuest g;
    stf(0x821DCFE4, 3361);
    object(kObjA, 0x821E2658, 0x111, 600, 470);
    g.copies[kObjA] = kFafni;
    float seen = 0;
    auto o = [&] { seen = ldf(0x821DCFE0); };
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjA, orig_of(o));
    CHECK(seen == 3280);
    CHECK(logged("Gergoth copies' room values: off (word 821DCFE4 is not 3360"));
  }

  // ---- the vtable check: another function in a slot -> off for the session
  {
    bc::ResetForTest();
    g_log.clear();
    vtables();
    st(0x821E2748 + 0x1C, 0x82000000);
    bc::SetWanted(true);
    CHECK(!bc::CheckVtables(B));
    CHECK(!bc::Armed());
    CHECK(logged("off (last vtable 821E2748 +0x1C is not 8229E898"));
    vtables();
    CHECK(!bc::CheckVtables(B));   // (decided once)
    bc::ResetForTest();
    CHECK(!bc::CheckVtables(B));   // (not wanted: nothing)
  }

  // ---- Brauner: home room, think's intro gate run again with his room's rect
  {
    fresh();
    FakeGuest g;
    // room 3: x 1600-3200, y 480-1024 (stock 3152-3824, 448-640: x from the left, y from the bottom)
    object(kObjA, 0x821E1F38, 0x111, 2000, 900);
    g.copies[kObjA] = kBrau;
    st(kObjA + 0xF3A4, 0), st(kObjA + 0xF3A8, 2);
    // his target point inside the mapped rect: x 1600 + (3169..3808 - 3152), y 1024 - (640 - 464..624)
    stf(kObjA + 96, 1700), stf(kObjA + 100, 1000);
    // the intro's "done" object: [[obj+264]+0] with a vtable whose +8 answers 0
    const uint32_t holder = 0x40180000, done_obj = 0x40180100, done_vt = 0x40180200, done_fn = 0x82500000;
    st(kObjA + 264, holder), st(holder, done_obj), st(done_obj, done_vt), st(done_vt + 8, done_fn);
    g.fns[done_fn] = [](const uint64_t*, int, const double*, uint8_t*) -> uint64_t { return 0; };
    uint64_t start_a = 99, start_b = 99;
    g.fns[0x82224210] = [&](const uint64_t* a, int, const double*, uint8_t*) -> uint64_t {
      start_a = a[0], start_b = a[1];
      return 0;
    };
    float centre = 0;
    auto o = [&] { centre = ldf(0x8291F51C); };
    bc::Wrapped(bc::Fn::kBrauThink, g, kObjA, orig_of(o));
    CHECK(centre == 1600 + (3488.5f - 3152));
    CHECK(ld(kObjA + 0xF3A8) == 3);
    CHECK(start_a == 5 && start_b == 0);
    CHECK(words_are_stock());
    CHECK(logged("a Brauner copy 40100000 at (2000, 900): its home room x 1600-3200 y 480-1024"));
    CHECK(logged("a Brauner copy's intro point (1700, 1000) is inside its room's rect: his fight starts"));
    // his home room is kept when he leaves it
    stf(kObjA + 0x58, 600), stf(kObjA + 0x5C, 470);
    auto o2 = [&] { centre = ldf(0x8291F51C); };
    bc::Wrapped(bc::Fn::kBrauVt6c, g, kObjA, orig_of(o2));
    CHECK(centre == 1600 + (3488.5f - 3152));
    CHECK(logged("is in another room (room there x 320-1600): its home room x 1600-3200 kept"));
    // outside the rect: the gate stays
    st(kObjA + 0xF3A8, 2);
    stf(kObjA + 96, 1500);
    start_a = 99;
    bc::Wrapped(bc::Fn::kBrauThink, g, kObjA, orig_of(o));
    CHECK(ld(kObjA + 0xF3A8) == 2 && start_a == 99);
  }

  // ---- Menace: vt+0x6C offline (clamp and ledge flag again), online (his four rects published for the rect test)
  {
    fresh();
    FakeGuest g;
    object(kObjA, 0x821E2748, 0x111, 600, 470);   // room 2: x 320-1600 (shift -240), y 32-480 (shift -1504)
    g.copies[kObjA] = kLast;
    st(kObjA + 0xF3F8, 0x40190000);
    float lo_in = 0;
    auto o = [&] {
      lo_in = ldf(0x821DC928);
      stf(kObjA + 0xF414, 100), stf(kObjA + 0xF418, 0);   // (the pick's target, before the clamp)
    };
    bc::Wrapped(bc::Fn::kLastVt6c, g, kObjA, orig_of(o));
    CHECK(lo_in < -1e37f);   // (the clamp word open for the call)
    CHECK(ldf(kObjA + 0xF414) == 1050 - 240);   // (clamped to the room's 1050)
    CHECK(B[kObjA + 0xF763] == 0);
    CHECK(words_are_stock());
    // inside the room's ledge rect (550,1250)-(900,1800) -> (310,-254)-(660,296)
    auto o2 = [&] { stf(kObjA + 0xF414, 500), stf(kObjA + 0xF418, 100); };
    bc::Wrapped(bc::Fn::kLastVt6c, g, kObjA, orig_of(o2));
    CHECK(B[kObjA + 0xF763] == 1 && ldf(kObjA + 0xF414) == 1050 - 240);
    CHECK(logged("a Menace copy's target (100, 0): ledge flag 0, clamp 810-2410 (its room's)"));   // (logged once)
    // online: the rect test of his pick (return 822AB420, r15 = him) sees his room's ledge rect
    st(0x8291D95C, 0x40190100);
    double f1 = 550, f2 = 1250, f3 = 900, f4 = 1800, seen[4] = {};
    double* const f[4] = {&f1, &f2, &f3, &f4};
    auto test = [&] { seen[0] = f1, seen[1] = f2, seen[2] = f3, seen[3] = f4; };
    auto o3 = [&] {
      bc::RectTest(0x822AB420, kObjA, f, orig_of(test));
    };
    bc::Wrapped(bc::Fn::kLastVt6c, g, kObjA, orig_of(o3));
    CHECK(seen[0] == 550 - 240 && seen[1] == 1250 - 1504 && seen[2] == 900 - 240 && seen[3] == 1800 - 1504);
    CHECK(f1 == 550 && f2 == 1250 && f3 == 900 && f4 == 1800);   // (put back)
    CHECK(logged("a Menace copy's online target rects follow its room (ledge 310,-254-660,296)"));
    // another call site, or after the call: as it is
    seen[0] = 0;
    bc::RectTest(0x822AB420, kObjA, f, orig_of(test));
    CHECK(seen[0] == 550);
    auto o4 = [&] { bc::RectTest(0x8226B200, kObjA, f, orig_of(test)); };
    bc::Wrapped(bc::Fn::kLastVt6c, g, kObjA, orig_of(o4));
    CHECK(seen[0] == 550);
    // vt+0x1C: the floor flag with his room's floor rect (570,1800)-(2930,2000) -> (330,296)-(2690,496)
    st(0x8291D95C, 0);
    B[kObjA + 0x116] = 1;
    st(0x40190000 + 8, 3);
    stf(kObjA + 0xF414, 400), stf(kObjA + 0xF418, 400);
    auto o5 = [] {};
    bc::Wrapped(bc::Fn::kLastVt1c, g, kObjA, orig_of(o5));
    CHECK(B[kObjA + 0xF762] == 1);
    stf(kObjA + 0xF418, 1900);   // (the stock floor's y: not his room's)
    bc::Wrapped(bc::Fn::kLastVt1c, g, kObjA, orig_of(o5));
    CHECK(B[kObjA + 0xF762] == 0);
  }

  // ---- Menace's edge bands: parked for the think, his decision run after it in the stock frame
  {
    fresh();
    FakeGuest g;
    object(kObjA, 0x821E2748, 0x111, 600, 470);   // shift -240: moved edges 460/2760, 810/2410, 1160/2110
    g.copies[kObjA] = kLast;
    st(kObjA + 0xF3A4, 0), st(kObjA + 0xF3A8, 1);
    st(kObjA + 0xF3F8, 0x40190000);
    st(0x40190000 + 72, 4);
    // body points L 680, R 900: moved edges give band 1 (680 >= 460, < 810), the game's 2 (680 < 700): differs
    stf(kObjA + 0xF404, 680), stf(kObjA + 0xF40C, 900);
    uint32_t step_in_think = 0;
    float l_in_decide = 0, w_in_decide = 0;
    g.fns[0x822A67D0] = [&](const uint64_t*, int, const double*, uint8_t*) -> uint64_t {
      l_in_decide = ldf(kObjA + 0xF404);
      w_in_decide = ldf(0x821DC928);
      st(kObjA + 0xF4E8, 1);
      return 0;
    };
    auto o = [&] { step_in_think = ld(kObjA + 0xF3A8); };
    bc::Wrapped(bc::Fn::kLastThink, g, kObjA, orig_of(o));
    CHECK(step_in_think == 0x7E57u);
    CHECK(l_in_decide == 680 + 240 && w_in_decide == 1050);
    CHECK(ldf(kObjA + 0xF404) == 680 && ld(kObjA + 0xF3A8) == 1);
    CHECK(words_are_stock());
    CHECK(logged("a Menace copy's edge band (body x 680-900, room shift -240): 1, not the game's 2"));
  }

  // ---- 40 Brauner copies at once: each keeps the room it was first seen in (the list had 8 places once)
  {
    fresh();
    FakeGuest g;
    constexpr int kMany = 40;
    auto at = [](int i) { return 0x41000000u + static_cast<uint32_t>(i) * 0x10000u; };
    auto put = [&](int i, bool third) { stf(at(i) + 0x58, third ? 2000.f : 600.f), stf(at(i) + 0x5C, third ? 900.f : 470.f); };
    float centre = 0;
    auto o = [&] { centre = ldf(0x8291F51C); };
    const float off = 3488.5f - 3152;
    for (int i = 0; i < kMany; i++) {
      object(at(i), 0x821E1F38, 0x1000 + i, 0, 0);
      put(i, i % 2 != 0);
      g.copies[at(i)] = kBrau;
      bc::Wrapped(bc::Fn::kBrauVt6c, g, at(i), orig_of(o));
      CHECK(centre == (i % 2 ? 1600 : 320) + off);
    }
    for (int i = 0; i < kMany; i++) put(i, i % 2 == 0);   // (every one crosses into the other room)
    int kept = 0;
    for (int i = 0; i < kMany; i++) {
      bc::Wrapped(bc::Fn::kBrauVt6c, g, at(i), orig_of(o));
      kept += centre == (i % 2 ? 1600 : 320) + off;
    }
    CHECK(kept == kMany);
    // another object at a copy's address (a new handle): the room it is in now, the others as before
    st(at(0) + 4, 0x2000);
    bc::Wrapped(bc::Fn::kBrauVt6c, g, at(0), orig_of(o));
    CHECK(centre == 1600 + off);
    bc::Wrapped(bc::Fn::kBrauVt6c, g, at(2), orig_of(o));
    CHECK(centre == 320 + off);
    CHECK(words_are_stock());
    // the stage end forgets every home
    bc::RoomValuesReset(B, "stage end");
    bc::Wrapped(bc::Fn::kBrauVt6c, g, at(2), orig_of(o));
    CHECK(centre == 1600 + off);
  }

  // ---- Dracula: a copy controller's forms adopted from its handles; the stock forms never
  {
    fresh();
    FakeGuest g;
    const uint32_t ctl = 0x401A0000, root = 0x401B0000, table = 0x401C0000;
    object(ctl, 0x821E1AE8, 0x10001, 320, 400);
    g.copies[ctl] = kDra;
    object(kObjA, 0x821E22E0, 0x20005, 600, 470);   // the 2nd form, handle 0x20005
    object(kObjB, 0x821E2478, 0x30006, 600, 470);   // DRA3, handle 0x30006
    object(kObjC, 0x821E22E0, 0x40007, 600, 470);   // the stock Dracula's 2nd form
    st(0x8291D9F0, root), st(root + 0xAC, table);
    st(table + 5 * 16, 0x20005), st(table + 5 * 16 + 4, kObjA);
    st(table + 6 * 16, 0x30006), st(table + 6 * 16 + 4, kObjB);
    st(table + 7 * 16, 0x40007), st(table + 7 * 16 + 4, kObjC);
    st(ctl + 0xF3BC, 0x20005), st(ctl + 0xF3C0, 0x30006);
    int ran = 0;
    auto o = [&] { ran++; };
    CHECK(bc::DraFormCount() == 0);
    bc::Wrapped(bc::Fn::kDraCtlVt14, g, ctl, orig_of(o));
    CHECK(ran == 1);
    CHECK(bc::DraFormCount() == 2);
    CHECK(bc::DraFormOf(B, kObjA) == 0 && bc::DraFormOf(B, kObjB) == 1 && bc::DraFormOf(B, kObjC) == -1);
    CHECK(logged("a Dracula copy's 2nd form 40100000 runs in its own room (handle 00020005)"));
    // the stock controller adopts nothing
    object(kObjD, 0x821E1AE8, 0x50008, 320, 400);
    st(kObjD + 0xF3BC, 0x40007);
    bc::Wrapped(bc::Fn::kDraCtlVt14, g, kObjD, orig_of(o));
    CHECK(ran == 2 && bc::DraFormOf(B, kObjC) == -1);
    // DRA3's walk (state 7, step 0 -> 1 in the call): its velocity aims at its room's centre (960), not 320
    st(kObjB + 0xF3A4, 7), st(kObjB + 0xF3A8, 0);
    auto walk = [&] {
      ran++;
      st(kObjB + 0xF3A8, 1);
      stf(kObjB + 0x80, 320 - 600);
    };
    bc::DraForm(1, 1, g, kObjB, 1.0 / 60, orig_of(walk));
    CHECK(ldf(kObjB + 0x80) == 960 - 600);
    CHECK(logged("a Dracula copy's 3rd form (state 7) walks from x 600 to its room's centre 960"));
    // DRA3's brain (mode 1): he slides toward the middle he can reach, whatever side is roomier, and rests there. His walls
    // are px, from the game's rays; a slide is 114 px, as in the game (B-fork-dra3-slides-forever)
    {
      float wall_l = 320, wall_r = 1600;
      int decides = 1, slides = 0;   // (decides: -1 offline, 0 another PC, 1 the host)
      uint32_t state = 0;
      const auto ray = [&](const uint64_t* a, int, const double*, uint8_t* data) -> uint64_t {
        const bool right = static_cast<int32_t>(a[3]) > static_cast<int32_t>(a[1]);
        const float hit = right ? wall_r : wall_l;
        if (std::fabs(hit - static_cast<float>(static_cast<int32_t>(a[1]))) > 2048) return 0;
        const auto put = [&](int at, float f) {
          uint32_t v;
          std::memcpy(&v, &f, 4), v = _byteswap_ulong(v), std::memcpy(data + at, &v, 4);
        };
        put(8, hit), put(12, static_cast<float>(static_cast<int32_t>(a[2])));
        return 1;
      };
      const auto none = [](const uint64_t*, int, const double*, uint8_t*) -> uint64_t { return 0; };
      g.fns[0x823C37D0] = ray, g.fns[0x823C2720] = none, g.fns[0x823C2468] = none;
      g.fns[0x82281D60] = [&](const uint64_t* a, int, const double*, uint8_t*) -> uint64_t { return slides++, state = static_cast<uint32_t>(a[1]), 0; };
      g.fns[0x8243F6D0] = [&](const uint64_t*, int, const double*, uint8_t*) -> uint64_t { return decides >= 0; };
      g.fns[0x82441B00] = [](const uint64_t*, int, const double*, uint8_t*) -> uint64_t { return 0x7001; };
      g.fns[0x82441F48] = [&](const uint64_t* a, int, const double*, uint8_t*) -> uint64_t { return a[0] == 0x7001 && decides == 1; };
      const auto fabs320 = [&](float x) { return std::fabs(x - 320) > 64; };
      // one frame of his brain from x: the slide it starts (5 left, 4 right, 0 none); the fake original is the game's rule
      const auto brain = [&](float x) {
        stf(kObjB + 0x58, x), stf(kObjB + 0x5C, 200), stf(kObjB + 0x60, 9000);
        B[kObjB + 0xF664] = 1, st(kObjB + 0xF3A4, 1), st(kObjB + 0xF3B0, 1), st(kObjB + 44, 1), state = 0;
        auto think = [&] {
          if (ld(kObjB + 0xF3B0) != 1) return;
          if (fabs320(x)) state = wall_r - x < x - wall_l ? 5 : 4;
          st(kObjB + 0xF3B0, 0);
        };
        bc::DraForm(1, 1, g, kObjB, 1.0 / 60, orig_of(think));
        CHECK(ld(kObjB + 0xF3B0) == 0);
        return state;
      };
      const auto rests = [&](float x) {   // (the x he rests at, or -1: he slides for good)
        for (int i = 0; i < 40; i++) {
          const uint32_t s = brain(x);
          if (!s) return x;
          x += s == 5 ? -114.f : 114.f;
          x = x < wall_l + 40 ? wall_l + 40 : x > wall_r - 40 ? wall_r - 40 : x;
        }
        return -1.f;
      };
      for (int d : {-1, 1}) {   // (offline, and online on the PC that decides for him)
        decides = d, st(0x8291D95C, d >= 0 ? 0x7100 : 0);
        for (auto [l, r, to] : {std::tuple{320.f, 1600.f, 960.f}, std::tuple{700.f, 1412.f, 960.f},     // (the room's walls; the row's: their middle 96 px off)
                                std::tuple{320.f, 3000.f, 960.f}, std::tuple{-3000.f, 1200.f, 960.f},   // (a wall far outside the room, or none)
                                std::tuple{1040.f, 1600.f, 1104.f}, std::tuple{320.f, 800.f, 736.f},    // (a wall before the middle)
                                std::tuple{900.f, 1010.f, 955.f}}) {
          wall_l = l, wall_r = r;
          for (float x = std::fmax(l, 320) + 40; x < std::fmin(r, 1600) - 39; x += 7) {
            const float at = rests(x);
            CHECK(at > 0 && std::fabs(at - to) <= 64);
            if (at <= 0 || std::fabs(at - to) > 64) std::printf("  walls %g-%g from %g: %g\n", l, r, x, at);
          }
        }
      }
      // on a PC that doesn't decide for him: the game's think only
      decides = 0, slides = 0, wall_l = 700, wall_r = 1412;
      brain(1050);
      CHECK(slides == 0);
      st(0x8291D95C, 0);
      // where the game slides the same way it is left to it
      decides = -1, slides = 0, wall_l = 320, wall_r = 1600;
      CHECK(brain(1300) == 5 && brain(500) == 4 && slides == 0 && brain(990) == 0 && slides == 0);
    }
    // a form not adopted: the original only
    stf(kObjC + 0x80, 5);
    auto walk2 = [&] { ran++; };
    bc::DraForm(0, 0, g, kObjC, 0, orig_of(walk2));
    CHECK(ldf(kObjC + 0x80) == 5);
    // a form whose address was given to another object (another handle): no longer adopted
    st(kObjA + 4, 0x20099);
    CHECK(bc::DraFormOf(B, kObjA) == -1);
    // the stage end forgets them
    bc::RoomValuesReset(B, "stage end");
    CHECK(bc::DraFormCount() == 0 && bc::DraFormOf(B, kObjB) == -1);
  }

  // ---- 12 Dracula copies at once: all 24 forms stay adopted (the list had 16 places once)
  {
    fresh();
    FakeGuest g;
    constexpr int kMany = 12;
    const uint32_t root = 0x401B0000, table = 0x401C0000;
    st(0x8291D9F0, root), st(root + 0xAC, table);
    auto ctl = [](int i) { return 0x41000000u + static_cast<uint32_t>(i) * 0x30000u; };
    auto form = [&](int i, int f) { return ctl(i) + 0x10000u * static_cast<uint32_t>(f + 1); };
    auto handle = [](int i, int f) { return 0x50000u + static_cast<uint32_t>(0x100 + i * 2 + f); };
    auto o = [] {};
    for (int i = 0; i < kMany; i++) {
      object(ctl(i), 0x821E1AE8, 0x10100 + i, 320, 400);
      g.copies[ctl(i)] = kDra;
      for (int f = 0; f < 2; f++) {
        object(form(i, f), f ? 0x821E2478 : 0x821E22E0, handle(i, f), 600, 470);
        st(table + (handle(i, f) & 0xFFFF) * 16, handle(i, f));
        st(table + (handle(i, f) & 0xFFFF) * 16 + 4, form(i, f));
        st(ctl(i) + 0xF3BC + 4 * f, handle(i, f));
      }
    }
    for (int round = 0; round < 2; round++)   // (a second call of each controller adopts nothing twice)
      for (int i = 0; i < kMany; i++) bc::Wrapped(bc::Fn::kDraCtlVt14, g, ctl(i), orig_of(o));
    CHECK(bc::DraFormCount() == 2 * kMany);
    int known = 0;
    for (int i = 0; i < kMany; i++) known += (bc::DraFormOf(B, form(i, 0)) == 0) + (bc::DraFormOf(B, form(i, 1)) == 1);
    CHECK(known == 2 * kMany);
    // a new form at an old one's address (a new handle): adopted in its place
    const uint32_t h = 0x60000u + (handle(0, 0) & 0xFFFF);
    st(form(0, 0) + 4, h), st(table + (h & 0xFFFF) * 16, h), st(ctl(0) + 0xF3BC, h);
    CHECK(bc::DraFormOf(B, form(0, 0)) == -1);
    bc::Wrapped(bc::Fn::kDraCtlVt14, g, ctl(0), orig_of(o));
    CHECK(bc::DraFormOf(B, form(0, 0)) == 0 && bc::DraFormCount() == 2 * kMany);
    bc::RoomValuesReset(B, "stage end");
    CHECK(bc::DraFormCount() == 0);
  }

  // ---- the title started again: its image is new, the words' pages read-only again. Nothing is written before a copy
  // fights there (a write would fault), and then the pages are made writable again
  {
    fresh();
    FakeGuest g;
    object(kObjA, 0x821E2658, 0x111, 600, 470);
    g.copies[kObjA] = kFafni;
    int ran = 0;
    float in = 0;
    auto o = [&] { ran++, in = ldf(0x821DCFE0); };
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjA, orig_of(o));
    CHECK(ran == 1 && in == 960 + (3280 - 3312));
    DWORD old = 0;
    CHECK(VirtualProtect(B + 0x821D0000, 0x30000, PAGE_READONLY, &old));
    bc::NewLaunch();
    CHECK(!bc::Armed());
    bc::RoomValuesReset(B, "stage start");
    CHECK(bc::CheckVtables(B));
    bc::Wrapped(bc::Fn::kFafniThink, g, kObjA, orig_of(o));
    CHECK(ran == 2 && in == 960 + (3280 - 3312) && words_are_stock());
  }

  std::printf("%s: %d of %d checks passed\n", g_fail ? "FAIL" : "PASS", g_n - g_fail, g_n);
  return g_fail ? 1 : 0;
}
