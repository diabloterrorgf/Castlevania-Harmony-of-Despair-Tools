// Offline stress test of the bounded waits on the proxy's SRW locks held across game calls (srwwait.h; plan
// work/proxy_followups_1206/BOUNDED_WAITS_PLAN.md):
//   - srw_for itself: free, shared over shared, a holder past the bound (false within the bound plus a little), a holder
//     that lets go in time (true), the log's rate limit, and many threads on one lock (no timeout, no lost update);
//   - the real voice-language and Martial Arts sites (extracted from features.h, build_waits.cmd) on fake guest memory,
//     with their lock held by another thread: the waiter times out and degrades (the bank queued without the switch;
//     the game's line kept and our line written again after);
//   - a source check of features.h and roster.h: every wait on the four locks goes through srw_for with its own Wait,
//     except the roster's table build and save sites (unbounded on purpose).
// Build: build_waits.cmd; run from tools\hodproxy\tests\harness.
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
static uint64_t& reg(void* ctx, int n) { return ((uint64_t*)ctx)[n]; }

namespace hub {
struct Next {
  void (*fn)(void*, uint8_t*);
  void operator()(void* c, uint8_t* b) const {
    if (fn) fn(c, b);
  }
};
static const uint32_t kRefused = 0xFFFFFFFFu;
static std::vector<uint32_t> calls;   // (the game functions called, in order)
static uint32_t g_scratch = 0x50000000;
static bool call(void*, uint8_t*, uint32_t fn, const uint64_t*, int, uint64_t* = nullptr, const double* = nullptr) {
  calls.push_back(fn);
  return true;
}
static uint32_t block(const char*, uint32_t, void*, uint8_t*) { return g_scratch; }
}  // namespace hub

#include "../../../../tools/hodproxy/hubcore.h"
namespace gc {
using hubcore::rd;
}
namespace bh {
static std::atomic<int> g_mitems_n{1};
enum : uint8_t { MI_FOOTER = 2 };
enum : uint8_t { EV_MENU = 1 };
enum : uint8_t { MS_MARTIAL = 6 };
static int32_t g_lv = 3, g_mp = 5;
static bool menu_item_get(uint8_t, uint32_t, int32_t* a, int32_t* b) {
  *a = g_lv, *b = g_mp;
  return true;
}
static bool ev_has(uint8_t) { return false; }
static void ev_menu(int, int) {}
struct GameScope {
  GameScope(void*, uint8_t*) {}
};
}  // namespace bh

#include "out/waits_extract.inc"

static int g_fail, g_pass;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) g_pass++;                                  \
    else {                                            \
      g_fail++;                                       \
      printf("FAIL: %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static double now_ms() {
  LARGE_INTEGER f, t;
  QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&t);
  return (double)t.QuadPart * 1000.0 / (double)f.QuadPart;
}
// The overshoot allowed past a bound: the plan's 5 ms, plus scheduling noise on a busy test PC
static const double kSlackMs = 15.0;

// --- a holder thread: takes the lock (shared or not), says so, keeps it hold_ms, lets go
struct Holder {
  SRWLOCK* l;
  bool shared;
  double hold_ms;
  HANDLE ready, th;
};
static DWORD WINAPI holder_main(void* p) {
  Holder* h = (Holder*)p;
  if (h->shared) AcquireSRWLockShared(h->l);
  else AcquireSRWLockExclusive(h->l);
  SetEvent(h->ready);
  Sleep((DWORD)h->hold_ms);
  if (h->shared) ReleaseSRWLockShared(h->l);
  else ReleaseSRWLockExclusive(h->l);
  return 0;
}
static Holder* hold(SRWLOCK* l, bool shared, double ms) {
  Holder* h = new Holder{l, shared, ms, CreateEventW(nullptr, TRUE, FALSE, nullptr), nullptr};
  h->th = CreateThread(nullptr, 0, holder_main, h, 0, nullptr);
  WaitForSingleObject(h->ready, INFINITE);
  return h;
}
static void join(Holder* h) {
  WaitForSingleObject(h->th, INFINITE);
  CloseHandle(h->th);
  CloseHandle(h->ready);
  delete h;
}

// ------------------------------------------------------------------------------------------------ srw_for itself
static void test_srw_for() {
  SRWLOCK l = SRWLOCK_INIT;
  srwwait::Wait w = {"test", 20.0, 0};
  CHECK(srwwait::srw_for(&l, false, w, "x"), "a free lock: held at once");
  ReleaseSRWLockExclusive(&l);
  // shared over shared: at once
  Holder* h = hold(&l, true, 200);
  double t0 = now_ms();
  bool got = srwwait::srw_for(&l, true, w, "x");
  CHECK(got && now_ms() - t0 < 5, "shared over a shared holder: held at once");
  if (got) ReleaseSRWLockShared(&l);
  // exclusive over shared: times out
  t0 = now_ms();
  got = srwwait::srw_for(&l, false, w, "x");
  double el = now_ms() - t0;
  CHECK(!got && el >= 19.9 && el < 20 + kSlackMs, "exclusive over a shared holder: false within the bound");
  if (got) ReleaseSRWLockExclusive(&l);
  join(h);
  // a holder past the bound: false in [bound, bound + slack], counted, one log line naming the lock and the skip
  int lines0 = g_loglines;
  w.timeouts = 0;
  h = hold(&l, false, 300);
  double worst = 0;
  for (int i = 0; i < 5; i++) {
    t0 = now_ms();
    got = srwwait::srw_for(&l, i & 1, w, "the test's skip");
    el = now_ms() - t0;
    worst = el > worst ? el : worst;
    CHECK(!got && el >= 19.9 && el < 20 + kSlackMs, "a held lock: false within the bound");
    if (got) (i & 1) ? ReleaseSRWLockShared(&l) : ReleaseSRWLockExclusive(&l);   // (a busy PC: the holder was done first; kept, the next hold() waits for good)
  }
  printf("srw_for: worst timed-out wait %.2f ms (bound 20)\n", worst);
  CHECK(w.timeouts == 5, "every timeout counted");
  CHECK(g_loglines - lines0 == 5 && g_logtext.find("test: the lock was held 20 ms") != std::string::npos &&
            g_logtext.find("the test's skip (timeout 5)") != std::string::npos,
        "each of the first timeouts logged, with the lock's name and the skip");
  join(h);
  // a holder that lets go in time: true
  h = hold(&l, false, 5);
  srwwait::Wait w50 = {"test50", 50.0, 0};
  t0 = now_ms();
  got = srwwait::srw_for(&l, false, w50, "x");
  el = now_ms() - t0;
  CHECK(got && el < 50, "a holder that lets go within the bound: held");
  CHECK(w50.timeouts == 0, "no timeout counted");
  if (got) ReleaseSRWLockExclusive(&l);
  join(h);
  // the log's rate limit: the first 8, then every 1000th
  h = hold(&l, false, 2000);
  srwwait::Wait tiny = {"tiny", 0.001, 0};
  lines0 = g_loglines;
  for (int i = 0; i < 2000; i++)
    if (srwwait::srw_for(&l, false, tiny, "x")) ReleaseSRWLockExclusive(&l);
  CHECK(tiny.timeouts == 2000, "2000 timeouts counted");
  CHECK(g_loglines - lines0 == 10, "logged 8 + the 1000th + the 2000th");
  join(h);
}

// --------------------------------------------------------------- many threads on one lock: no timeout, no lost update
static SRWLOCK g_st_lk = SRWLOCK_INIT;
static srwwait::Wait g_st_wait = {"stress", 20.0, 0};
static volatile long g_st_count;
static long g_st_plain;   // (written under the lock only)
static std::atomic<long> g_st_skipped;
static DWORD WINAPI stress_main(void* p) {
  uint32_t r = (uint32_t)(uintptr_t)p * 2654435761u;
  for (int i = 0; i < 20000; i++) {
    r = r * 1664525u + 1013904223u;
    bool shared = (r >> 28) < 6;
    if (!srwwait::srw_for(&g_st_lk, shared, g_st_wait, "x")) {
      g_st_skipped++;
      continue;
    }
    if (shared) {
      (void)g_st_plain;
      ReleaseSRWLockShared(&g_st_lk);
    } else {
      long v = g_st_plain;
      for (int k = 0; k < (int)(r & 63); k++) YieldProcessor();
      g_st_plain = v + 1;
      InterlockedIncrement(&g_st_count);
      ReleaseSRWLockExclusive(&g_st_lk);
    }
  }
  return 0;
}
static void test_stress() {
  HANDLE th[8];
  for (int i = 0; i < 8; i++) th[i] = CreateThread(nullptr, 0, stress_main, (void*)(uintptr_t)(i + 1), 0, nullptr);
  WaitForMultipleObjects(8, th, TRUE, INFINITE);
  for (HANDLE t : th) CloseHandle(t);
  printf("stress: 8 threads x 20000 waits, %ld exclusive, %ld timeouts\n", (long)g_st_count, (long)g_st_skipped.load());
  CHECK(g_st_skipped == 0 && g_st_wait.timeouts == 0, "short holders: no wait timed out");
  CHECK(g_st_plain == g_st_count, "no update lost under the lock");
}

// ----------------------------------------------------------------------------------- fake guest memory for the sites
static uint8_t* B;
static void commit(uint32_t a, uint32_t n) { VirtualAlloc(B + (a & ~0xFFFu), n + (a & 0xFFF), MEM_COMMIT, PAGE_READWRITE); }
static void put(uint32_t a, uint32_t v) { *(uint32_t*)(B + a) = _byteswap_ulong(v); }
static uint32_t get(uint32_t a) { return _byteswap_ulong(*(uint32_t*)(B + a)); }

// --- the voice language: vl_with_switch (owner-recursive g_vl_lk)
static int g_vl_calls;
static uint32_t g_vl_seen[4];
static bool g_vl_nest;
static void vl_next(void* c, uint8_t* b) {
  g_vl_seen[g_vl_calls++ & 3] = get(kVlSwitch);
  if (g_vl_nest) {   // (a nested bank queue on the same thread: re-enters, never waits on itself)
    g_vl_nest = false;
    vl_with_switch(hub::Next{&vl_next}, c, b, 0, "inner");
  }
}
static void test_vl() {
  uint64_t ctx[40] = {};
  commit(kVlSwitch, 4);
  put(kVlSwitch, 0);
  g_vl_calls = 0;
  vl_with_switch(hub::Next{&vl_next}, ctx, B, 1, "VX_TEST");
  CHECK(g_vl_calls == 1 && g_vl_seen[0] == 1, "vl free: the bank queued with the switch set");
  CHECK(get(kVlSwitch) == 0 && g_vl_owner == 0, "vl free: the switch and owner put back");
  g_vl_calls = 0, g_vl_nest = true;
  vl_with_switch(hub::Next{&vl_next}, ctx, B, 1, "VX_TEST");
  CHECK(g_vl_calls == 2 && g_vl_seen[0] == 1 && g_vl_seen[1] == 0, "vl nested on one thread: no self-wait");
  CHECK(get(kVlSwitch) == 0 && g_vl_owner == 0, "vl nested: the switch and owner put back");
  // another thread holds g_vl_lk past the bound: the bank is still queued (never skipped), in the switch's own language
  Holder* h = hold(&g_vl_lk, false, 300);
  LONG t0n = g_vl_wait.timeouts;
  g_vl_calls = 0;
  double t0 = now_ms();
  vl_with_switch(hub::Next{&vl_next}, ctx, B, 1, "VX_TEST");
  double el = now_ms() - t0;
  CHECK(g_vl_calls == 1 && g_vl_seen[0] == 0, "vl held: the bank queued once, without the switch");
  CHECK(el >= 19.9 && el < 20 + kSlackMs, "vl held: waited the bound, not the holder");
  CHECK(g_vl_wait.timeouts == t0n + 1 && g_vl_owner == 0 && get(kVlSwitch) == 0, "vl held: counted; nothing changed");
  CHECK(g_logtext.find("voice language: the lock was held 20 ms") != std::string::npos, "vl held: logged");
  join(h);
}

// --- the Martial Arts cost line: behaviour_martial_detail / _update (g_bh_mcost_lk)
static const uint32_t kPage = 0x40000000, kWidget = 0x40001000, kHolderObj = 0x40001100, kLabel = 0x40001200,
                      kVt = 0x40001300, kSetLine = 0x82000008, kItem = 0x1234;
static int g_mc_next;
static void mc_next(void*, uint8_t*) { g_mc_next++; }
static int set_line_calls() {
  int n = 0;
  for (uint32_t f : hub::calls) n += f == kSetLine;
  return n;
}
static void test_mcost() {
  uint64_t ctx[40] = {};
  commit(kPage, 0x2000);
  commit(hub::g_scratch, 0x300);
  put(kPage + 0xB8, 1), put(kPage + 0xB4, 0), put(kPage + 0xC4, kItem), put(kPage + 0x5C, kWidget);
  put(kWidget + 0x10, kHolderObj), put(kHolderObj, kLabel), put(kLabel, kVt), put(kVt + 8, kSetLine);
  reg(ctx, 3) = kPage;
  hub::Next nx{&mc_next};
  hub::calls.clear();
  behaviour_martial_update(nx, ctx, B);
  CHECK(set_line_calls() == 1 && g_bh_mcost.item == kItem, "mcost free: our line written");
  hub::calls.clear();
  behaviour_martial_update(nx, ctx, B);
  CHECK(set_line_calls() == 0, "mcost free, unchanged: not written again");
  // held: the detail call (the game has just written its own line) times out and leaves the stale mark
  Holder* h = hold(&g_bh_mcost_lk, false, 300);
  hub::calls.clear();
  g_mc_next = 0;
  double t0 = now_ms();
  behaviour_martial_detail(nx, ctx, B);
  double el = now_ms() - t0;
  CHECK(g_mc_next == 1 && hub::calls.empty(), "mcost held: detail ran the game's own only");
  CHECK(el >= 19.9 && el < 20 + kSlackMs, "mcost held: waited the bound, not the holder");
  CHECK(g_bh_mcost_stale == 1, "mcost held: the shown line marked as the game's");
  // held: the update times out and changes nothing
  t0 = now_ms();
  behaviour_martial_update(nx, ctx, B);
  el = now_ms() - t0;
  CHECK(hub::calls.empty() && g_bh_mcost_stale == 1 && el < 20 + kSlackMs, "mcost held: update skipped this frame");
  CHECK(g_logtext.find("behaviour-mcost: the lock was held 20 ms") != std::string::npos, "mcost held: logged");
  join(h);
  // free again: the stale mark makes the next update write our line again (the row itself did not change)
  hub::calls.clear();
  behaviour_martial_update(nx, ctx, B);
  CHECK(set_line_calls() == 1 && g_bh_mcost_stale == 0 && g_bh_mcost.item == kItem, "mcost after: our line written again");
}

// ------------------------------------------------------------------------------ source check: every wait is bounded
static std::string slurp(const char* p) {
  std::ifstream f(p, std::ios::binary);
  std::stringstream s;
  s << f.rdbuf();
  return s.str();
}
static int count(const std::string& s, const std::string& re) {
  std::regex r(re);
  return (int)std::distance(std::sregex_iterator(s.begin(), s.end(), r), std::sregex_iterator());
}
static void test_source() {
  std::string f = slurp("../../features.h"), r = slurp("../../roster.h");
  CHECK(f.size() > 100000 && r.size() > 10000, "features.h and roster.h read (run from tests\\harness)");
  for (const char* n : {"g_bh_art_lk", "g_vl_lk", "g_bh_mcost_lk"})
    CHECK(count(f, std::string("AcquireSRWLock(Exclusive|Shared)\\(&") + n + "\\)") == 0, n);
  CHECK(count(f, "srw_for\\(&g_bh_art_lk, (true|false), g_bh_art_wait,") == 4, "art: 4 bounded sites (keep, pass, frame, menu)");
  CHECK(count(f, "srw_for\\(&g_bh_art_lk") == 4, "art: no site with another wait");
  CHECK(count(f, "srw_for\\(&g_vl_lk, false, g_vl_wait,") == 1 && count(f, "srw_for\\(&g_vl_lk") == 1, "vl: 1 bounded site");
  CHECK(count(f, "srw_for\\(&g_bh_mcost_lk, false, g_bh_mcost_wait,") == 2 && count(f, "srw_for\\(&g_bh_mcost_lk") == 2,
        "mcost: 2 bounded sites");
  CHECK(count(r, "srw_for\\(&g->lk, (true|false), g_wait,") == 9 && count(r, "srw_for\\(&g->lk") == 9,
        "roster: 9 bounded sites (net_tick 3, id_lookup, net_received, stage_enter, select_run 3)");
  CHECK(count(r, "AcquireSRWLock(Exclusive|Shared)\\(&g->lk\\)") == 4, "roster: only table_built, save_request, save_write x2 unbounded");
  // the unbounded ones are in those three functions
  std::regex fn("\\nstatic void (\\w+)\\(");
  std::vector<std::pair<size_t, std::string>> fns;
  for (auto it = std::sregex_iterator(r.begin(), r.end(), fn); it != std::sregex_iterator(); ++it)
    fns.push_back({(size_t)it->position(), (*it)[1]});
  std::regex acq("AcquireSRWLock(Exclusive|Shared)\\(&g->lk\\)");
  for (auto it = std::sregex_iterator(r.begin(), r.end(), acq); it != std::sregex_iterator(); ++it) {
    std::string in;
    for (auto& p : fns)
      if (p.first < (size_t)it->position()) in = p.second;
    CHECK(in == "table_built" || in == "save_request" || in == "save_write", ("roster: unbounded wait in " + in).c_str());
  }
}

int main() {
  B = (uint8_t*)VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS);
  if (!B) return printf("no guest reserve\n"), 1;
  test_srw_for();
  test_stress();
  test_vl();
  test_mcost();
  test_source();
  printf("waits: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
