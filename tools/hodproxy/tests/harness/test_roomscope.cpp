// Offline test of the boss copies' room-word scopes (tools/hodproxy/roomscope.h; hodproxy.cpp RoomScope; review F1 of
// 2026-12-07) on fake guest memory:
//   - one scope: the words hold its values while it is open, the stock values after;
//   - nesting on one thread: another copy or another table of the group (shared word) writes its own values and puts
//     back the outer scope's; the same copy writes nothing; a word only the inner one wrote comes back as found;
//   - two threads: the second waits for the first (bounded) and then writes; past the wait it runs without writing,
//     counted and logged, and the holder's values stay until the holder ends; overlaps are counted;
//   - a stress run of several threads with nested scopes: no call ever sees another thread's values in its words,
//     every word is stock at the end, the lock is free and nothing is in flight;
//   - the stage reset (free: stock written; held by this thread: -1; held by another: -2, the holder restores);
//   - the report line, the write stack's bound;
//   - a source check of hodproxy.cpp: no table writes a word other code reads (the exe-wide literals of the review).
// Build: build_roomscope.cmd; run from tools\hodproxy\tests\harness (the source check reads ..\..\hodproxy.cpp).
#include <windows.h>
#include <atomic>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <regex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

static SRWLOCK g_log_lk = SRWLOCK_INIT;
static std::string g_logtext;
static int g_loglines;
static void logf(const char* fmt, ...) {
  char buf[1024];
  va_list a;
  va_start(a, fmt);
  vsnprintf(buf, sizeof buf, fmt, a);
  va_end(a);
  AcquireSRWLockExclusive(&g_log_lk);
  g_logtext += buf;
  g_logtext += '\n';
  g_loglines++;
  ReleaseSRWLockExclusive(&g_log_lk);
}

#include "../../roomscope.h"

static int g_fail = 0;
#define CHECK(c)                                                       \
  do {                                                                 \
    if (!(c)) {                                                        \
      printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);              \
      g_fail++;                                                        \
    }                                                                  \
  } while (0)

static std::vector<uint8_t> g_mem(0x10000);
static uint8_t* B = g_mem.data();
static float rd(uint32_t a) {
  uint32_t v = roomx::be_ld(B, a);
  float f;
  memcpy(&f, &v, 4);
  return f;
}
static void wr(uint32_t a, float f) { roomx::be_st(B, a, roomx::fbits(f)); }

// Two tables of one group sharing the word 0x110; tA has a 4-lane vector at 0x200
static const roomx::Word kA[] = {{0x100, 100, 1, 'x', 'L'}, {0x110, 450, 1, 'y', 'B'}, {0x200, 320, 4, 'x', 'C'}};
static const roomx::Word kB[] = {{0x110, 450, 1, 'y', 'B'}, {0x120, 700, 1, 'x', 'L'}};
static roomx::Group g_g{"Test", {"roomx test wait", roomx::kWaitMs, 0}};
static roomx::Table g_ta{"A", &g_g, 0, 0, 100, 100, kA, 3, 1};
static roomx::Table g_tb{"B", &g_g, 0, 0, 100, 100, kB, 2, 1};
static roomx::Table* const kTabs[] = {&g_ta, &g_tb};

static void stock_all() {
  for (auto* t : kTabs)
    for (int i = 0; i < t->n; i++)
      for (int j = 0; j < t->w[i].lanes; j++) wr(t->w[i].a + 4 * j, t->w[i].v);
}
static bool is_stock() {
  for (auto* t : kTabs)
    for (int i = 0; i < t->n; i++)
      for (int j = 0; j < t->w[i].lanes; j++)
        if (rd(t->w[i].a + 4 * j) != t->w[i].v) return false;
  return true;
}
// a table's words written as base + i (each lane), as a scope would
static bool put_tab(roomx::Lease& L, const roomx::Table& t, float base_v) {
  bool ok = true;
  for (int i = 0; i < t.n; i++)
    for (int j = 0; j < t.w[i].lanes; j++) ok = roomx::put(L, B, t.w[i].a + 4 * j, base_v + i, t.w[i].v) && ok;
  return ok;
}
static bool tab_is(const roomx::Table& t, float base_v) {
  for (int i = 0; i < t.n; i++)
    for (int j = 0; j < t.w[i].lanes; j++)
      if (rd(t.w[i].a + 4 * j) != base_v + i) return false;
  return true;
}
static bool group_free() { return g_g.owner.load() == 0 && g_g.rec == 0 && g_g.inflight.load() == 0 && !g_g.cur_tab; }

static void t_single() {
  stock_all();
  roomx::Lease L;
  CHECK(roomx::open(L, g_g));
  CHECK(L.held && L.outer);
  CHECK(!roomx::in_place(L, &g_ta, 1));
  CHECK(put_tab(L, g_ta, 1000));
  roomx::mark(L, &g_ta, 1);
  CHECK(tab_is(g_ta, 1000));
  CHECK(roomx::in_place(L, &g_ta, 1));
  roomx::close(L, B);
  CHECK(is_stock());
  CHECK(group_free());
}

static void t_nested() {
  stock_all();
  roomx::Lease o;
  CHECK(roomx::open(o, g_g));
  put_tab(o, g_ta, 1000);
  roomx::mark(o, &g_ta, 1);
  {  // another copy of the same table: its own values, then the outer's back
    roomx::Lease i;
    CHECK(roomx::open(i, g_g));
    CHECK(i.held && !i.outer && g_g.rec == 2);
    CHECK(!roomx::in_place(i, &g_ta, 2));
    put_tab(i, g_ta, 2000);
    roomx::mark(i, &g_ta, 2);
    CHECK(tab_is(g_ta, 2000));
    roomx::close(i, B);
    CHECK(tab_is(g_ta, 1000));
    CHECK(g_g.cur_tab == &g_ta && g_g.cur_obj == 1);
  }
  {  // the same copy: nothing written, the outer's stay
    roomx::Lease i;
    CHECK(roomx::open(i, g_g));
    CHECK(roomx::in_place(i, &g_ta, 1));
    roomx::close(i, B);
    CHECK(tab_is(g_ta, 1000));
  }
  {  // another table of the group: the shared word 0x110 is its value, then the outer's again; 0x120 back to stock
    roomx::Lease i;
    CHECK(roomx::open(i, g_g));
    put_tab(i, g_tb, 3000);
    roomx::mark(i, &g_tb, 1);
    CHECK(rd(0x110) == 3000 && rd(0x120) == 3001 && rd(0x100) == 1000);
    roomx::close(i, B);
    CHECK(tab_is(g_ta, 1000));
    CHECK(rd(0x120) == 700);
  }
  {  // one more word for an inner call of the same copy (the clamp words of last_vt6c): back as found
    roomx::Lease i;
    CHECK(roomx::open(i, g_g));
    CHECK(roomx::in_place(i, &g_ta, 1));
    CHECK(roomx::put(i, B, 0x100, -3.0e38f, 100));
    CHECK(rd(0x100) == -3.0e38f);
    roomx::close(i, B);
    CHECK(rd(0x100) == 1000);
  }
  roomx::close(o, B);
  CHECK(is_stock());
  CHECK(group_free());
}

static double ms_since(LARGE_INTEGER t0) {
  LARGE_INTEGER f, t;
  QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&t);
  return (t.QuadPart - t0.QuadPart) * 1000.0 / f.QuadPart;
}

static void t_timeout() {
  stock_all();
  const LONG to0 = g_g.wait.timeouts;
  const long ov0 = g_g.overlaps.load();
  HANDLE go = CreateEventW(nullptr, TRUE, FALSE, nullptr), held = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  std::thread a([&] {
    roomx::Lease L;
    roomx::open(L, g_g);
    put_tab(L, g_ta, 5000);
    roomx::mark(L, &g_ta, 9);
    SetEvent(held);
    WaitForSingleObject(go, 5000);
    roomx::close(L, B);
  });
  WaitForSingleObject(held, 5000);
  LARGE_INTEGER t0;
  QueryPerformanceCounter(&t0);
  roomx::Lease L;
  const bool got = roomx::open(L, g_g);
  const double waited = ms_since(t0);
  CHECK(!got && !L.held);
  CHECK(waited >= roomx::kWaitMs * 0.9 && waited < 200);
  CHECK(!roomx::put(L, B, 0x100, 1, 100));   // (not held: nothing written)
  CHECK(tab_is(g_ta, 5000));                  // (the holder's values while it runs)
  roomx::close(L, B);
  CHECK(tab_is(g_ta, 5000));
  CHECK(g_g.wait.timeouts == to0 + 1);
  CHECK(g_g.overlaps.load() >= ov0 + 1);
  CHECK(g_logtext.find("roomx test wait: the lock was held") != std::string::npos);
  CHECK(g_logtext.find("Test room values: a call overlapped another thread's") != std::string::npos);
  SetEvent(go);
  a.join();
  CHECK(is_stock());
  CHECK(group_free());
  CloseHandle(go);
  CloseHandle(held);
}

static void t_handoff() {
  stock_all();
  HANDLE held = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  std::atomic<int> b_state{0};
  std::thread a([&] {
    roomx::Lease L;
    roomx::open(L, g_g);
    put_tab(L, g_ta, 6000);
    roomx::mark(L, &g_ta, 1);
    SetEvent(held);
    while (b_state.load() == 0) SwitchToThread();   // (B is about to wait)
    LARGE_INTEGER t0;
    QueryPerformanceCounter(&t0);
    while (ms_since(t0) < 1.0) YieldProcessor();   // (1 ms: well inside B's wait; Sleep(1) can take a 15 ms tick)
    CHECK(tab_is(g_ta, 6000));
    roomx::close(L, B);
  });
  WaitForSingleObject(held, 5000);
  b_state = 1;
  roomx::Lease L;
  CHECK(roomx::open(L, g_g));   // (A ends within the wait)
  CHECK(is_stock());            // (A put the stock values back before B got the lock)
  put_tab(L, g_ta, 7000);
  roomx::mark(L, &g_ta, 2);
  CHECK(tab_is(g_ta, 7000));
  roomx::close(L, B);
  a.join();
  CHECK(is_stock());
  CHECK(group_free());
  CloseHandle(held);
}

static void t_stress() {
  stock_all();
  const int kThreads = 8, kIters = 20000;
  const long calls0 = g_g.calls.load();
  const LONG to0 = g_g.wait.timeouts;
  std::atomic<int> bad{0}, unheld{0}, opened{0};
  std::vector<std::thread> th;
  for (int k = 0; k < kThreads; k++)
    th.emplace_back([&, k] {
      uint32_t r = 12345u + k;
      for (int it = 0; it < kIters; it++) {
        opened++;
        roomx::Lease L;
        if (!roomx::open(L, g_g)) {
          unheld++;
          if (roomx::put(L, B, 0x100, 1, 100)) bad++;
          roomx::close(L, B);
          continue;
        }
        const float mine = 10000.0f * (k + 1) + (it % 7) * 100.0f;
        const roomx::Table& t = (it & 1) ? g_ta : g_tb;
        if (!roomx::in_place(L, &t, 100 + k)) put_tab(L, t, mine);
        roomx::mark(L, &t, 100 + k);
        if (!tab_is(t, mine)) bad++;
        r = r * 1103515245u + 12345u;
        if ((r >> 16) % 4 == 0) {   // nested: another object of the other table
          const roomx::Table& u = (it & 1) ? g_tb : g_ta;
          roomx::Lease I;
          if (!roomx::open(I, g_g) || I.outer) bad++;
          put_tab(I, u, mine + 50);
          roomx::mark(I, &u, 900 + k);
          if (!tab_is(u, mine + 50)) bad++;
          roomx::close(I, B);
        }
        if (!tab_is(t, mine)) bad++;   // (the nested one put ours back; no other thread wrote meanwhile)
        if ((r >> 20) % 16 == 0) SwitchToThread();
        roomx::close(L, B);
      }
    });
  for (auto& t : th) t.join();
  CHECK(bad.load() == 0);
  CHECK(is_stock());
  CHECK(group_free());
  CHECK(g_g.calls.load() - calls0 >= (long)kThreads * kIters);
  CHECK(g_g.wait.timeouts - to0 == unheld.load());
  printf("  stress: %d calls on %d threads, %d ran without the lock (timed out), peak in flight %d\n", opened.load(),
         kThreads, unheld.load(), g_g.peak.load());
}

static void t_reset() {
  stock_all();
  wr(0x100, 1);
  wr(0x204, 2);
  wr(0x120, 3);
  CHECK(roomx::reset(g_g, B, kTabs, 2) == 8);   // (A: 1 + 1 + 4 lanes, B: 2; the shared word is written for each)
  CHECK(is_stock());
  {  // held by this thread: skipped, the scope restores
    roomx::Lease L;
    roomx::open(L, g_g);
    put_tab(L, g_ta, 8000);
    CHECK(roomx::reset(g_g, B, kTabs, 2) == -1);
    CHECK(tab_is(g_ta, 8000));
    roomx::close(L, B);
    CHECK(is_stock());
  }
  {  // held by another thread past the wait: skipped, the holder restores at its end
    HANDLE go = CreateEventW(nullptr, TRUE, FALSE, nullptr), held = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    std::thread a([&] {
      roomx::Lease L;
      roomx::open(L, g_g);
      put_tab(L, g_ta, 9000);
      SetEvent(held);
      WaitForSingleObject(go, 5000);
      roomx::close(L, B);
    });
    WaitForSingleObject(held, 5000);
    CHECK(roomx::reset(g_g, B, kTabs, 2) == -2);
    CHECK(tab_is(g_ta, 9000));
    SetEvent(go);
    a.join();
    CHECK(is_stock());
    CloseHandle(go);
    CloseHandle(held);
  }
  {  // an unchecked table (ok 0) is never written by the reset
    roomx::Table off{"off", &g_g, 0, 0, 1, 1, kB, 2, 0};
    roomx::Table* const t1[] = {&off};
    wr(0x120, 5);
    CHECK(roomx::reset(g_g, B, t1, 1) == 0);
    CHECK(rd(0x120) == 5);
    wr(0x120, 700);
  }
  CHECK(group_free());
}

static void t_report() {
  roomx::Group g{"Rep", {"rep wait", roomx::kWaitMs, 0}};
  roomx::Lease L;
  roomx::open(L, g);
  roomx::close(L, B);
  const int n0 = g_loglines;
  roomx::report(g, "stage end");
  CHECK(g_loglines == n0 + 1);
  CHECK(g_logtext.find("Rep room values, stage end: 1 wrapped calls, 0 overlapped") != std::string::npos);
  roomx::report(g, "stage start");
  CHECK(g_loglines == n0 + 1);   // (no calls since: no line)
}

static void t_bound() {
  stock_all();
  roomx::Lease L;
  roomx::open(L, g_g);
  for (int i = 0; i < roomx::kMaxPut; i++) CHECK(roomx::put(L, B, 0x1000 + 4 * i, 1.0f + i, 0.5f));
  CHECK(!roomx::put(L, B, 0x1000 + 4 * roomx::kMaxPut, 1, 0.5f));
  CHECK(roomx::put(L, B, 0x1000, 77, 0.5f));   // (an address already on the stack: written again)
  CHECK(rd(0x1000) == 77);
  roomx::close(L, B);
  for (int i = 0; i < roomx::kMaxPut; i++) CHECK(rd(0x1000 + 4 * i) == 0.5f);   // (outermost: the stock values)
  CHECK(rd(0x1000 + 4 * roomx::kMaxPut) == 0);
  CHECK(group_free());
}

// hodproxy.cpp: the words of every RoomWord table, none of them a word other code reads (whole-exe scan, 2026-12-07:
// work/live_checks_1206/menace_analysis/reads_all.txt and the review's list; Brauner's and Dracula's from the same
// scan over their words)
static void t_source() {
  std::ifstream f("..\\..\\hodproxy.cpp", std::ios::binary);
  std::stringstream ss;
  ss << f.rdbuf();
  const std::string src = ss.str();
  CHECK(!src.empty());
  static const char* kShared[] = {"82103664", "82103C28", "821BD808", "821D7AA4", "821DC7C4", "821DC8E8", "821DC8F0",
                                  "821DC908", "821DC910", "821DD554", "821DD55C", "821DD560", "821EE0B8", "821EFA70",
                                  "821F90C0"};
  std::regex arr(R"(static const RoomWord (k\w+)\[\] = \{([^;]*)\};)");
  int tables = 0;
  for (auto it = std::sregex_iterator(src.begin(), src.end(), arr); it != std::sregex_iterator(); ++it) {
    tables++;
    const std::string body = (*it)[2];
    for (const char* w : kShared)
      if (body.find(std::string("0x") + w) != std::string::npos) {
        printf("FAIL: table %s writes the shared word %s\n", (*it)[1].str().c_str(), w);
        g_fail++;
      }
  }
  CHECK(tables == 3);   // (kFafniW, kLastW, kBrauW)
  // Brauner's arena centres (B-proxy-brauner-copy-leaves-room): the four static-init floats in his table, from the
  // left / bottom like his other words, and his draw (vt+0x24) and update (vt+0x6C) wrapped in his copies' vtable
  {
    std::smatch m;
    const std::regex brau(R"(static const RoomWord kBrauW\[\] = \{([^;]*)\};)");
    CHECK(std::regex_search(src, m, brau));
    const std::string body = m.size() > 1 ? m[1].str() : std::string();
    std::string flat;
    for (char ch : body)
      if (ch != ' ' && ch != '\n' && ch != '\r') flat += ch;
    for (const char* w : {"{0x8291F514,3568,1,'x','L'}", "{0x8291F518,544,1,'y','B'}", "{0x8291F51C,3488.5f,1,'x','L'}",
                          "{0x8291F520,544,1,'y','B'}", "{0x821E01F4,594,1,'y','B'}",
                          // (his perches, the second live FAIL: 8226AD30's `ld` into his flight target +0xF52C)
                          "{0x8291F54C,3696,1,'x','L'}", "{0x8291F550,550,1,'y','B'}", "{0x8291F554,3281,1,'x','L'}",
                          "{0x8291F558,550,1,'y','B'}"})
      if (flat.find(w) == std::string::npos) {
        printf("FAIL: kBrauW lacks %s\n", w);
        g_fail++;
      }
    CHECK(flat.rfind("{0x821E01F4,594,1,'y','B'}", 0) == 0);   // (first word: the kit's log regex reads 594 -> ...)
    CHECK(src.find("kBrauVt24 = 0x82269628, kBrauVt6c = 0x82269CC0") != std::string::npos);
    CHECK(src.find("st32(base, cp + off, bv.th);") != std::string::npos);
    CHECK(src.find("RoomScope s(base, (uint32_t)reg(ctx, 3), &g_rt_brau);") != std::string::npos);
    // (live FAIL 11:18: a copy keeps its first room; only Brauner's table, and the list is cleared per stage)
    CHECK(src.find("kBrauW, (int)std::size(kBrauW),\n                           0, false, 0, 0, false, 0, true};") !=
          std::string::npos);
    CHECK(src.find("t->home ? !copy_home(") != std::string::npos);
    CHECK(src.find("home_rooms_clear();   // (copies' home rooms belong to one stage)") != std::string::npos);
    roomx::Table d{};
    CHECK(!d.home);   // (every other table finds the room at each call)
  }
  CHECK(src.find("g_rt_dra2{\"Dracula (2nd form)\", &g_rg_last, 64, 208, 576, 512, nullptr, 0}") != std::string::npos);
  CHECK(src.find("g_rt_dra3{\"Dracula (3rd form)\", &g_rg_last, 64, 208, 576, 512, nullptr, 0}") != std::string::npos);
  CHECK(src.find("int depth = 0;      // (a nested wrapped call") == std::string::npos);   // (the old counter)
  CHECK(src.find("room_values_reset(base, \"stage start\")") != std::string::npos);
  CHECK(src.find("room_values_reset(base, \"stage end\")") != std::string::npos);
}

int main() {
  struct {
    const char* name;
    void (*fn)();
  } tests[] = {{"single", t_single},   {"nested", t_nested}, {"timeout", t_timeout}, {"handoff", t_handoff},
               {"stress", t_stress},   {"reset", t_reset},   {"report", t_report},   {"bound", t_bound},
               {"source", t_source}};
  for (auto& t : tests) {
    const int f0 = g_fail;
    t.fn();
    printf("%s %s\n", g_fail == f0 ? "ok  " : "FAIL", t.name);
  }
  printf("%s (%d failures)\n", g_fail ? "RESULT: FAIL" : "RESULT: PASS", g_fail);
  return g_fail ? 1 : 0;
}
