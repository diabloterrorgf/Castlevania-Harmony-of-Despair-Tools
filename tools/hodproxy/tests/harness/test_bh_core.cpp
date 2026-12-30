// Tests of the behaviour engine's core (tools/hodproxy/behaviour): handles, mod locks, snapshots, draw lists, the
// time guard, the memory decisions. Multi-threaded stress parts run a few seconds each.
#include <windows.h>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_clock.h"
#include "../../../../tools/hodproxy/behaviour/bh_handles.h"
#include "../../../../tools/hodproxy/behaviour/bh_modlock.h"
#include "../../../../tools/hodproxy/behaviour/bh_snapshot.h"
#include "../../../../tools/hodproxy/behaviour/bh_drawlist.h"
#include "../../../../tools/hodproxy/behaviour/bh_timeguard.h"
#include "../../../../tools/hodproxy/behaviour/bh_memory.h"

using namespace bh;
static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                   \
  do {                                                   \
    if (c) {                                             \
      g_ok++;                                            \
    } else {                                             \
      g_fail++;                                          \
      printf("FAIL %s (line %d)\n", what, __LINE__);    \
    }                                                    \
  } while (0)

namespace bh {
struct Mod {
  ModLock lock;
};
}  // namespace bh

static void test_handles() {
  HandleTable t;
  CHECK(handles_init(t, 8), "init");
  uint64_t now = 100000;
  uint64_t a = handle_make(t, K_ACTOR, 3, 0, 0x1234, now);
  CHECK(a && handle_kind(a) == K_ACTOR && handle_index(a) == 1 && handle_gen(a) == 1, "first handle");
  HandleSlot s;
  CHECK(handle_get(t, a, K_ACTOR, &s) && s.ref == 0x1234 && s.mod == 3, "get");
  CHECK(!handle_get(t, a, K_SHOT, &s), "wrong kind refused");
  CHECK(!handle_get(t, a ^ (1ull << 32), K_ACTOR, &s), "wrong generation refused");
  CHECK(!handle_get(t, handle_pack(K_ACTOR, 5, 1), K_ACTOR, &s), "never-used slot refused");
  CHECK(!handle_get(t, 0, K_NONE, &s), "zero refused");
  CHECK(handle_release(t, a, now), "release");
  CHECK(!handle_get(t, a, K_ACTOR, &s), "stale after release");
  CHECK(!handle_release(t, a, now), "double release refused");
  // slots 2..7 are still new: they are used before slot 1 comes back
  std::vector<uint64_t> hs;
  for (int i = 0; i < 6; i++) hs.push_back(handle_make(t, K_SHOT, 1, 0, i, now + 10));
  bool fresh = true;
  for (auto h : hs) fresh = fresh && h && handle_index(h) != 1;
  CHECK(fresh, "new slots before reusing a recent one");
  CHECK(handle_make(t, K_SHOT, 1, 0, 9, now + 500) == 0, "full: no reuse before 1 s");
  uint64_t b = handle_make(t, K_SHOT, 1, 0, 9, now + 1000);
  CHECK(b && handle_index(b) == 1 && handle_gen(b) == 3, "reuse after 1 s, generation moved on");
  CHECK(!handle_get(t, a, K_NONE, &s), "old handle still stale after reuse");
  CHECK(handle_count(t, 1, 0, K_SHOT) == 7, "count per owner");
  int n = handle_release_mod(t, 1, now + 2000, [](const HandleSlot&, uint64_t) {});
  CHECK(n == 7 && !handle_get(t, b, K_NONE, &s), "release a mod's handles");
  void* lud = (void*)(uintptr_t)b;
  CHECK(lud != nullptr && (uint64_t)(uintptr_t)lud == b, "fits a light userdata");
}

static void test_modlock() {
  Mod m1 = {}, m2 = {};
  CHECK(modlock_acquire(m1.lock, &m1, WAIT_OTHER) == LOCK_OK, "take");
  for (int i = 2; i <= 4; i++) CHECK(modlock_acquire(m1.lock, &m1, WAIT_OTHER) == LOCK_OK, "re-enter");
  CHECK(modlock_acquire(m1.lock, &m1, WAIT_OTHER) == LOCK_DEPTH, "depth 5 refused");
  CHECK(modlock_acquire(m2.lock, &m2, WAIT_OTHER) == LOCK_OTHER, "a second mod's lock refused");
  // another thread: busy within the wait cap
  LockResult r = LOCK_OK;
  double waited = 0;
  std::thread th([&] {
    int64_t q = qpc_now();
    r = modlock_acquire(m1.lock, &m1, WAIT_HIT);
    waited = qpc_to_ms(qpc_now() - q);
  });
  th.join();
  CHECK(r == LOCK_BUSY && waited < 20, "busy after the 0.25 ms cap");
  // the collision lock held: try only
  std::thread th2([&] {
    ts()->collision_lock = 1;
    int64_t q = qpc_now();
    r = modlock_acquire(m1.lock, &m1, WAIT_OWNER_UPDATE);
    waited = qpc_to_ms(qpc_now() - q);
  });
  th2.join();
  CHECK(r == LOCK_BUSY && waited < 5, "try-lock under the collision lock");
  for (int i = 0; i < 4; i++) modlock_release(m1.lock);
  CHECK(!modlock_held_here(m1.lock) && ts()->held_mod == nullptr, "released");
  CHECK(modlock_acquire(m2.lock, &m2, WAIT_OTHER) == LOCK_OK, "second mod after the first is released");
  modlock_release(m2.lock);
  // owner update: 50 ms total across waits
  CHECK(modlock_acquire(m1.lock, &m1, WAIT_OTHER) == LOCK_OK, "hold for the update test");
  std::thread th3([&] {
    OwnerScope sc(0, 1, true);
    int64_t q = qpc_now();
    int busy = 0;
    for (int i = 0; i < 4; i++) busy += modlock_acquire(m1.lock, &m1, WAIT_OWNER_UPDATE) == LOCK_BUSY;
    waited = qpc_to_ms(qpc_now() - q);
    r = busy == 4 ? LOCK_BUSY : LOCK_OK;
  });
  th3.join();
  CHECK(r == LOCK_BUSY && waited >= 45 && waited < 90, "owner update waits 50 ms in total, not per wait");
  modlock_release(m1.lock);
  // contention: 4 workers increment a counter under the lock
  long counter = 0;
  std::atomic<int> got{0};
  std::vector<std::thread> ws;
  for (int w = 0; w < 4; w++)
    ws.emplace_back([&] {
      for (int i = 0; i < 20000; i++) {
        if (modlock_acquire(m1.lock, &m1, WAIT_OTHER) != LOCK_OK) continue;
        long c = counter;
        counter = c + 1;
        got++;
        modlock_release(m1.lock);
      }
    });
  for (auto& w : ws) w.join();
  CHECK(counter == got.load() && got.load() > 0, "mutual exclusion under contention");
}

struct Snap {
  int magic;
  int value[64];
  Snap(int v) : magic(0x5AFE) {
    for (int& x : value) x = v;
  }
  ~Snap() { magic = 0xDEAD; }
};

static void test_snapshot() {
  SnapTable<Snap> t;
  snap_init<Snap>(t, new Snap(0));
  std::atomic<bool> stop{false};
  std::atomic<long> reads{0}, bad{0};
  std::vector<std::thread> rs;
  for (int w = 0; w < 4; w++)
    rs.emplace_back([&] {
      while (!stop.load()) {
        SnapRead<Snap> r;
        const Snap* s = snap_read_begin(t, r);
        if (s) {
          int v = s->value[0];
          for (int i = 0; i < 64; i++)
            if (s->value[i] != v || s->magic != 0x5AFE) bad++;
        }
        snap_read_end(r);
        reads++;
      }
    });
  int published = 0, pending = 0;
  for (int i = 1; i <= 200000; i++) {
    if (snap_publish(t, new Snap(i)))
      published++;
    else
      pending++;
    if ((i & 1023) == 0) snap_flush(t);
  }
  int64_t end = qpc_now() + (int64_t)(g_clock.qpc_per_ms * 200);
  while (!snap_flush(t) && qpc_now() < end) {
  }
  stop = true;
  for (auto& r : rs) r.join();
  SnapRead<Snap> r;
  const Snap* last = snap_read_begin(t, r);
  CHECK(last && last->value[0] == 200000, "the last publish wins (a pending one goes out at a flush)");
  snap_read_end(r);
  CHECK(bad.load() == 0, "readers never see a torn or freed snapshot");
  printf("  snapshots: %d published at once, %d pending first, %ld reads\n", published, pending, reads.load());
}

static void test_drawlist() {
  DrawList d;
  drawlist_init(d);
  std::atomic<bool> stop{false};
  std::atomic<long> reads{0}, bad{0};
  std::vector<std::thread> rs;
  for (int w = 0; w < 3; w++)
    rs.emplace_back([&] {
      while (!stop.load()) {
        const DrawBuf* b = drawlist_read_begin(d);
        if (b) {
          uint32_t n = b->ncmd;
          for (uint32_t i = 0; i < n; i++)
            if (b->cmd[i].frame != (uint32_t)b->frame) bad++;
          if (n != (uint32_t)(b->frame % 100)) bad++;
        }
        drawlist_read_end(b);
        reads++;
      }
    });
  uint64_t frames = 0, drops = 0;
  for (uint64_t f = 1; f <= 100000; f++) {
    DrawBuf* b = drawlist_back(d, f);
    if (!b) {
      drops++;
      continue;
    }
    DrawCmd c = {};
    c.frame = (uint32_t)f;
    for (uint64_t i = 0; i < f % 100; i++) drawlist_add(b, c);
    // a stopped handler's extra draws are cut
    DrawMark m = drawlist_mark(d);
    for (int i = 0; i < 5; i++) drawlist_add(b, DrawCmd{});
    drawlist_cut(d, m);
    drawlist_publish(d);
    frames++;
  }
  stop = true;
  for (auto& r : rs) r.join();
  CHECK(bad.load() == 0, "a reader never sees a buffer being rewritten");
  CHECK(frames > 0, "frames published");
  printf("  draw lists: %llu frames, %llu dropped, %ld reads\n", (unsigned long long)frames,
         (unsigned long long)drops, reads.load());
  DrawBuf* b = drawlist_back(d, 1);
  uint32_t added = 0;
  while (drawlist_add(b, DrawCmd{})) added++;
  CHECK(added == kMaxDraws, "512 draws per frame");
  QuadVert v[16] = {};
  drawlist_publish(d);
  b = drawlist_back(d, 2);
  uint32_t vs = 0;
  while (drawlist_add_quads(b, DrawCmd{}, v, 16)) vs += 16;
  CHECK(vs == kMaxQuadVerts, "2048 quad vertices per frame");
  // the game's memory ran low after 100 draws: the next frames may queue that many, a little more each time it is used
  // up, and any number again after a frame with fewer
  drawlist_publish(d);
  drawlist_low(d, 100);
  auto frame = [&](uint64_t f, uint32_t want) {
    DrawBuf* w = drawlist_back(d, f);
    uint32_t n = 0;
    while (w && n < want && w->ncmd < d.room.load() && drawlist_add(w, DrawCmd{})) n++;
    drawlist_publish(d);
    return n;
  };
  CHECK(frame(3, 400) == 100, "low: as many as the last pass drew");
  CHECK(frame(4, 400) == 189, "then a little more");
  CHECK(frame(5, 10) == 10 && d.room.load() == kAnyRoom, "a frame with fewer: free again");
  CHECK(frame(6, 400) == 400, "and any number");
  drawlist_low(d, 0);
  CHECK(frame(7, 400) == 0 && frame(8, 400) == 64, "from none at all");
  drawlist_low(d, kAnyRoom - 1);
  drawlist_back(d, 9)->ncmd = kAnyRoom - 1, drawlist_publish(d);
  CHECK(d.room.load() == kAnyRoom, "never past the end of the number");
  d.buf[d.cur.load()]->ncmd = 0;
  DrawCmd qc = {};
  b = drawlist_back(d, 10);
  CHECK(drawlist_add(b, DrawCmd{}) && drawlist_add_quads(b, qc, v, 16) && drawbuf_pictures(b) == 6 &&
            drawcmd_pictures(b->cmd[0]) + drawcmd_pictures(b->cmd[1]) == 6, "a quad is a picture too");
  drawlist_publish(d);
  drawlist_low(d, 5), drawlist_clear(d);
  CHECK(d.room.load() == kAnyRoom, "withdrawn: forgotten");
}

static void test_timeguard() {
  TimeGuard g;
  // a busy script stops after ~20 ms of CPU
  guard_start(g, 20);
  int64_t q = qpc_now();
  uint64_t c0 = cycles_now();
  volatile uint64_t x = 0;
  while (!guard_check(g)) x = x + 1;
  double ms = cycles_to_ms(cycles_now() - c0);   // (CPU, not the clock: on a busy PC the thread waits for its turn)
  CHECK(ms >= 19 && ms < 60, "busy handler stopped at ~20 ms");
  printf("  time guard: busy stop after %.1f ms CPU, %.1f ms wall\n", ms, qpc_to_ms(qpc_now() - q));
  // sleeping isn't CPU: 40 ms asleep then still running
  guard_start(g, 20);
  Sleep(40);
  CHECK(!guard_check(g), "sleep doesn't count as the script's CPU");
  // an excluded CPU-heavy engine call doesn't count
  guard_start(g, 20);
  Exclusion e;
  exclusion_begin(e, g, true);
  int64_t end = qpc_now() + (int64_t)(g_clock.qpc_per_ms * 40);
  while (qpc_now() < end) x = x + 1;
  exclusion_end(e);
  CHECK(!guard_check(g) && guard_cpu_ms(g) < 5, "excluded call's CPU subtracted");
  // nested entry inside an exclusion: its CPU counts again
  guard_start(g, 20);
  exclusion_begin(e, g, true);
  c0 = cycles_now();
  int64_t q0 = qpc_now();
  while (cycles_to_ms(cycles_now() - c0) < 25) x = x + 1;   // (25 ms of CPU)
  guard_nested_ran(g, cycles_now() - c0, qpc_now() - q0);
  exclusion_end(e);
  bool stopped = false;
  for (int i = 0; i < 1000 && !stopped; i++) stopped = guard_check(g);
  CHECK(stopped, "a nested entry's CPU inside an exclusion counts");
}

static void test_memory() {
  ModMem m;
  mem_init(m);
  StopWhy why;
  AllocCtx out = {0, false, false, true}, in = {1, false, false, true};
  CHECK(mem_decide(m, out, 0, 1000, &why) == ALLOC_OK, "small grow");
  m.total = kModMemCap - 100;
  CHECK(mem_decide(m, out, 0, 1000, &why) == ALLOC_REFUSE_STOP && why == STOP_MEMORY, "cap: refuse and stop");
  CHECK(mem_decide(m, out, 2000, 100, &why) == ALLOC_OK, "shrink always ok");
  CHECK(mem_decide(m, out, 2000, 0, &why) == ALLOC_OK, "free always ok");
  CHECK(mem_decide(m, in, 0, 1000, &why) == ALLOC_OK_STOP && why == STOP_MEMORY, "in engine: from the reserve");
  CHECK(m.reserve_left == kModReserve - 1000, "reserve spent");
  CHECK(mem_decide(m, in, 0, kModReserve, &why) == ALLOC_REFUSE_DROP, "reserve spent: drop");
  AllocCtx spent = {0, true, false, true};
  m.total = 0;
  CHECK(mem_decide(m, spent, 0, 10, &why) == ALLOC_REFUSE_STOP && why == STOP_BUDGET, "budget spent: refuse");
  AllocCtx tm = {0, false, true, true};
  CHECK(mem_decide(m, tm, 0, 10, &why) == ALLOC_OK_TIME && why == STOP_TIME, "time: served, stop for time");
  CHECK(mem_wasm_grow(m, 0, 64) && m.total == (64u << 16), "wasm pages count");
  CHECK(!mem_wasm_grow(m, 64, 257), "wasm past 16 MB refused");
  m.total = 13u << 20;
  m.lua_heap = 4u << 20;
  CHECK(mem_wants_collect(m, 1u << 20), "75% collection when the Lua heap grew");
  CHECK(!mem_wants_collect(m, (4u << 20) - 1000), "no collection without growth");
}

int main() {
  thread_init();
  if (!clock_calibrate()) return printf("no clock\n"), 2;
  printf("cycles/ms %.0f\n", g_clock.cycles_per_ms);
  test_handles();
  test_modlock();
  test_snapshot();
  test_drawlist();
  test_timeguard();
  test_memory();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
