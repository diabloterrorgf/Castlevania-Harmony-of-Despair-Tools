// A hit gets its handlers' answers while another worker is in the same mod (bh_hitlocks.h, features.h behaviour_query;
// B-fork-hurt-handler-skipped-when-busy). Real: the engine with Lua mods, the mod locks, the collision lock
// (hubcore.h collision_locked), the hook itself (cut out of features.h by build_query.cmd). Fake: the game's query
// behind them (it goes through the attacks that touch, as the game's does; a hit is ev_hurt on player 0x1000).
//   test_bh_query.exe            the checks, then 4 workers at 60 frames/s for about 20 s: with the hook no hit loses its
//                                answer; the same without the hook does (else the test proves nothing)
//   test_bh_query.exe measure    the shares of lost answers at 120 FPS for four lengths of a handler, before and with allowances of
//                                2, 4 and 8 ms (about 55 s)
#define HOD_FEATURE_BEHAVIOUR 1
#include <windows.h>
#include <atomic>
#include <cstdarg>
#include <cstdio>
#include <fstream>
#include <random>
#include <regex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_thread.h"
#include "../../../../tools/hodproxy/behaviour/bh_engine.h"

static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                               \
  do {                                               \
    if (c) {                                         \
      g_ok++;                                        \
    } else {                                         \
      g_fail++;                                      \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                \
  } while (0)

static std::string g_log;
static SRWLOCK g_log_lk = SRWLOCK_INIT;
static void sink(const char* line) {
  AcquireSRWLockExclusive(&g_log_lk);
  g_log += line;
  g_log += '\n';
  ReleaseSRWLockExclusive(&g_log_lk);
}
static std::atomic<int> g_col_said{0};   // (the collision lock's "held 20 ms" lines)
static void logf(const char* fmt, ...) {
  char buf[1024];
  va_list a;
  va_start(a, fmt);
  vsnprintf(buf, sizeof buf, fmt, a);
  va_end(a);
  if (strstr(buf, "was held 20 ms")) g_col_said++;
  sink(buf);
}
static uint64_t& reg(void* ctx, int n) { return ((uint64_t*)ctx)[n]; }
namespace hub {
struct Next {
  void (*fn)(void*, uint8_t*);
  void operator()(void* c, uint8_t* b) const { fn(c, b); }
};
static bool call(void*, uint8_t*, uint32_t, const uint64_t*, int, uint64_t* r3) { return *r3 = 0, true; }   // (offline)
}  // namespace hub
#include "../../../../tools/hodproxy/hubcore.h"
static const uint32_t kEnemy = 0x40000, kPlayer = 0x51000, kTable = 0x52000, kList = 0x53000, kEntries = 0x54000;
namespace gc {
static uint32_t entity_of(uint8_t*, uint32_t h) { return h == 0x51 ? kEnemy : h == 0x52 ? kPlayer : 0; }
static bool is_enemy(uint8_t* b, uint32_t o) { return (hubcore::rd(b, o + 8) & 4) != 0; }
}  // namespace gc
namespace feat {
#include "out/query_extract.inc"
}
using namespace bh;

// ---- the fake game: registers in an array, the query's result at kResult in fake guest memory
static uint8_t* g_base;
static const uint32_t kResult = 0x20000, kRequest = 0x21000, kBox = 0x22000;
static bool g_with_collision = true;       // (the collision lock's row: only there when a mod asks for it)
static std::atomic<bool> g_empty{false};   // (the query finds nothing)
// The attacks: kBox can hit; kLasting touches too but the enemy's repeat time for it isn't over (tables())
static const uint32_t kLasting = 0x23000;
static thread_local std::vector<uint32_t> g_attacks{kBox};
static bool g_look_past = true;   // (OpenHoD's look asks behaviour_look_pass; false: as before it)
struct Seen {
  int looks, hits, held_at_look, broken_args, refused, kept_at_refusal;
  double amount;
  bool cancel;
  bool nested;   // (the hit makes a query of its own)
};
static thread_local Seen g_seen;
static thread_local uint32_t g_result = kResult;
static void game_query(void* c, uint8_t* b);
static void chain(void* c, uint8_t* b) {
  const hub::Next game = {&game_query};
  if (g_with_collision) hubcore::collision_locked(game, c, b);
  else game(c, b);
}
static void game_query(void* c, uint8_t* b) {
  const uint32_t mask = (uint32_t)reg(c, 6), result = (uint32_t)reg(c, 4);
  if (reg(c, 3) != 0x11 || result != g_result || reg(c, 5) != kRequest || (mask & ~0x40000000u) != 0x03 || reg(c, 7) != 0x77)
    g_seen.broken_args++;
  uint32_t box = 0;
  for (uint32_t t : g_empty.load() ? std::vector<uint32_t>() : g_attacks) {
    if (mask & 0x40000000u ? g_look_past && feat::behaviour_look_pass(c, b, kRequest, t) : t == kLasting) {
      if (!(mask & 0x40000000u)) g_seen.refused++, g_seen.kept_at_refusal += ts()->kept != nullptr;
      continue;
    }
    box = t;
    break;
  }
  const bool found = box != 0;
  if (found) hubcore::wr(b, result, box), hubcore::wr(b, result + 4, kRequest);
  if (mask & 0x40000000u) {
    g_seen.looks++;
    if (ts()->kept) g_seen.held_at_look++;
  } else if (found) {
    if (hubcore::rd(b, result + 8) != 0xABCD0000u) g_seen.broken_args++;   // (the bytes from before the look)
    g_seen.hits++;
    if (g_seen.nested) {
      g_seen.nested = false;
      uint64_t in[16] = {0, 0, 0, 0x11, result, kRequest, 0x03, 0x77};
      hubcore::wr(b, result + 8, 0xABCD0000u);
      feat::behaviour_query({&chain}, in, b);
    }
    g_seen.amount = 100, g_seen.cancel = false;
    uint32_t bits = 0;
    ev_hurt(0x1000, K_PLAYER, 0x6000, K_ENEMY, &g_seen.amount, &bits, &g_seen.cancel);
    hubcore::wr(b, result + 8, 0);
  }
  for (int i = 3; i < 13; i++) reg(c, i) = 0xDEAD0000u + i;
  reg(c, 3) = found;
}
// One query as the game makes it; hook: through the new hook, else as before it
static void query(bool hook = true, uint32_t mask = 0x03) {
  uint64_t c[16] = {0, 0, 0, 0x11, g_result, kRequest, mask, 0x77};
  const bool nested = g_seen.nested;
  g_seen = {};
  g_seen.nested = nested;
  hubcore::wr(g_base, g_result + 8, 0xABCD0000u);
  if (hook) feat::behaviour_query({&chain}, c, g_base);
  else chain(c, g_base);
}

// ---- the mods
static std::string g_root;
static void write_mod(const char* id, const std::string& lua) {
  std::string d = g_root + "\\behaviour";
  CreateDirectoryA(d.c_str(), nullptr);
  d += std::string("\\") + id;
  CreateDirectoryA(d.c_str(), nullptr);
  for (auto& [name, text] : {std::pair<std::string, std::string>{"behaviour.txt", "api 1\nlua main\n"}, {"main.lua", lua}}) {
    std::ofstream f(d + "\\" + name, std::ios::binary);
    f << text;
  }
}
static bool load(const char* list, int want) {
  for (int i = 0; i < g_nmods; i++) loaded_free(g_mods[i]);
  g_nmods = 0;
  reload_reset();
  SetEnvironmentVariableA("HOD_BEHAVIOUR", list);
  SetEnvironmentVariableA("HOD_FEATURE_DATA", g_root.c_str());
  if (load_mods(1, sink) != want) return false;
  ev_stage_enter();
  ev_stage_start();
  return true;
}
// Another worker in a handler of mod m for ms (m's lock held; shape: it registers a shape meanwhile)
struct Holder {
  std::atomic<bool> in{false}, stop{false};
  std::thread th;
  Holder(LoadedMod* m, double ms) {
    th = std::thread([this, m, ms] {
      if (modlock_acquire(m->mod.lock, &m->mod, WAIT_THINK) != LOCK_OK) {
        in = true;
        return;
      }
      in = true;
      const int64_t end = qpc_now() + (int64_t)(ms * g_clock.qpc_per_ms);
      while (qpc_now() < end && !stop) SwitchToThread();
      modlock_release(m->mod.lock);
    });
    while (!in) SwitchToThread();
  }
  ~Holder() {
    stop = true;
    th.join();
  }
};
// The enemy (own: its class's own hit function, vt+0x30; told: the dispatcher at vt+0x28; request, body: the ids of its box
// that asks and of its body), the attacking player, the two attacks and the enemy's repeat table
static void tables(uint32_t own = 0x82247978, uint32_t told = 0x825BD770, uint32_t request = 0x900, uint32_t body = 0x900,
                   uint32_t flags = 1) {
  memset(g_base + kEnemy, 0, 0x15000);
  hubcore::wr(g_base, kRequest, request), hubcore::wr(g_base, kRequest + 4, flags), hubcore::wr(g_base, kRequest + 0x10, 0x51);
  hubcore::wr(g_base, kEnemy, kTable), hubcore::wr(g_base, kTable + 0x28, told), hubcore::wr(g_base, kTable + 0x30, own);
  hubcore::wr(g_base, kEnemy + 0x1C4, body), hubcore::wr(g_base, kEnemy + 0xF6C0, 0x902);
  hubcore::wr(g_base, kEnemy + 8, told == 0x825BD770 ? 4 : 0);
  hubcore::wr(g_base, kPlayer + 8, 2), hubcore::wr(g_base, kPlayer + 0x930, 1);
  hubcore::wr(g_base, kEnemy + 0x1D8, kList);
  hubcore::wr(g_base, kList + 4, kEntries), hubcore::wr(g_base, kList + 8, kEntries + 24);
  for (uint32_t i = 0; i < 2; i++) {
    const uint32_t box = i ? kLasting : kBox;
    hubcore::wr(g_base, box + 4, 1), hubcore::wr(g_base, box + 0x10, 0x52), hubcore::wr(g_base, box + 0x28, 7 + i);
    hubcore::wr(g_base, kEntries + 12 * i, 0x80000007u + i), hubcore::wr(g_base, kEntries + 12 * i + 4, i << 24);
  }
}
static bool all_free() {
  for (int i = 0; i < g_nmods; i++) {
    const ModLock& k = g_mods[i]->mod.lock;
    if (k.owner.load() || k.depth || k.kept || k.next_kept) return false;
  }
  return !ts()->kept && !ts()->query && !ts()->held_mod && !ts()->looking;
}

static void checks() {
  write_mod("qa", "hod.on('hurt', function(t, s, a) return {amount = a / 4} end)");
  write_mod("qb", "hod.on('hurt', function(t, s, a) return {amount = a - 5} end)");
  write_mod("qn", "hod.on('frame', function() end)");
  for (int col = 0; col < 2; col++) {
    g_with_collision = col != 0;
    printf("-- %s the collision lock's row\n", col ? "with" : "without");
    CHECK(load("qa,qb,qn", 3), "the mods load");
    g_answer_wait_ms = 2000;   // (a slow PC doesn't decide the checks; the allowance has its own below)
    g_query_misses = 0;
    LoadedMod *a = g_mods[0], *b = g_mods[1], *n = g_mods[2];
    ev_frame_mark();
    query();
    CHECK(g_seen.looks == 1 && g_seen.hits == 1 && g_seen.amount == 20 && !g_seen.broken_args, "free: one look, one hit, both answers");
    CHECK(!g_seen.held_at_look && all_free(), "free: nothing kept at the look, everything free after");
    if (col) {   // (without the collision lock a hit outside the hook waits by itself)
      Holder h(a, 5);
      query(false);
      CHECK(g_seen.amount == 95, "without the hook a busy mod's answer is lost (the bug)");
    }
    {
      Holder h(a, 10);
      query();
      CHECK(g_seen.hits == 1 && g_seen.amount == 20 && !g_seen.broken_args, "busy for 10 ms: one hit, both answers");
    }
    ev_frame_mark();
    {
      Holder h1(a, 5), h2(b, 15);
      query();
      CHECK(g_seen.hits == 1 && g_seen.amount == 20 && all_free(), "two busy mods: both answers");
    }
    ev_frame_mark();
    {
      Holder h(n, 200);
      int64_t q = qpc_now();
      query();
      CHECK(g_seen.amount == 20 && qpc_to_ms(qpc_now() - q) < 40, "a busy mod that doesn't hear hits isn't waited for");
    }
    // a handler that doesn't end: one frame's allowance, once
    g_log.clear();
    ev_frame_mark();
    g_answer_wait_ms = 20;
    {
      Holder h(a, 60000);
      int64_t q = qpc_now();
      query();
      const double first = qpc_to_ms(qpc_now() - q);
      CHECK(first >= g_answer_wait_ms * 0.9 && first < g_answer_wait_ms + 40 && g_seen.hits == 1 && g_seen.amount == 95, "stuck: the allowance, then the hit as before");
      q = qpc_now();
      for (int i = 0; i < 20; i++) query();
      CHECK(qpc_to_ms(qpc_now() - q) < 40 && g_seen.hits == 1, "stuck: no more waits in that frame");
      CHECK(g_log.find("qa was busy too long at a hit") != std::string::npos, "stuck: the log names the mod");
      double amt = 100;
      uint32_t bits = 0;
      bool cancel = false;
      q = qpc_now();
      ev_hurt(0x1000, K_PLAYER, 0x6000, K_ENEMY, &amt, &bits, &cancel);
      CHECK(qpc_to_ms(qpc_now() - q) < 20, "stuck: a hit outside a query shares the allowance");
    }
    ev_frame_mark();
    CHECK(all_free(), "stuck: everything free after");
    g_answer_wait_ms = 2000;
    {
      Holder h(a, 10);
      double amt = 100;
      uint32_t bits = 0;
      bool cancel = false;
      ev_hurt(0x1000, K_PLAYER, 0x6000, K_ENEMY, &amt, &bits, &cancel);
      CHECK(amt == 20, "a hit outside a query waits for its answer too");
    }
    // B-fork-hit-look-waits-in-repeat-window: an attack that lies on the enemy and can't hit again yet
    g_answer_wait_ms = 20;
    ev_frame_mark();
    g_query_misses = 0;
    {
      Holder h(a, 60000);
      g_attacks = {kLasting};
      const uint32_t waits = g_query_waits;
      int64_t q = qpc_now();
      for (int i = 0; i < 20; i++) query();
      CHECK(qpc_to_ms(qpc_now() - q) < 15 && g_query_waits == waits && !g_query_misses, "lasting attack: a busy mod isn't waited for");
      CHECK(g_seen.looks == 1 && !g_seen.hits && g_seen.refused == 1 && !g_seen.kept_at_refusal && !g_seen.broken_args,
            "lasting attack: the query runs, its lock isn't taken");
      // the classes with other tables for some boxes: goes past only where the enemy's own table decides
      struct Class { uint32_t own, request, flags; bool past; const char* what; };
      for (const Class& k : {Class{0x82254240, 0x900, 1, true, "script enemy, body"}, {0x82254240, 0x901, 1, false, "script enemy, other box"},
                             {0x823028A0, 0x900, 1, false, "Dullahan, body"}, {0x823028A0, 0x901, 1, true, "Dullahan, shield"},
                             {0x8230F268, 0x900, 1, true, "Final Guard, body"}, {0x8230F268, 0x901, 0x11, false, "Final Guard, part"},
                             {0x822AEEA8, 0x900, 1, true, "Puppet Master, body"}, {0x822AEEA8, 0x902, 1, false, "Puppet Master, other"},
                             {0x822A98A8, 0x900, 1, false, "Menace"}, {0x822BB528, 0x900, 1, true, "Death"}}) {
        tables(k.own, 0x825BD770, k.request, 0x900, k.flags);
        ev_frame_mark();
        const uint32_t before = g_query_waits;
        query();
        CHECK(g_query_waits == before + !k.past && g_seen.looks == 1 && g_seen.refused == 1, k.what);
      }
      tables(0x82484918, 0x82484788);   // (a weapon's or a shot's own query: asks no handler)
      ev_frame_mark();
      g_attacks = {kBox};
      const uint32_t before = g_query_waits;
      query();
      CHECK(g_query_waits == before && !g_seen.looks && g_seen.hits == 1 && !g_seen.broken_args, "a collider's own query: no look, no wait");
      g_attacks = {kLasting};
      tables();
      CHECK(!feat::behaviour_look_pass(nullptr, g_base, kRequest, kLasting), "the game's own look goes past nothing");
    }
    // ... and then a real hit in the same frame, while the mod is still busy: it needs the allowance
    g_answer_wait_ms = 100;
    for (int now = 0; now < 2; now++) {
      g_look_past = now != 0;
      ev_frame_mark();
      const int64_t t0 = qpc_now();
      Holder h(a, 400);
      g_attacks = {kLasting};
      query();
      while (qpc_to_ms(qpc_now() - t0) < 340) Sleep(1);
      g_attacks = {kBox};
      query();
      if (now) CHECK(g_seen.hits == 1 && g_seen.amount == 20, "a hit after a lasting attack in the same frame: both answers");
      else CHECK(g_seen.hits == 1 && g_seen.amount == 95, "without the fix the lasting attack uses the allowance up (the bug)");
    }
    g_answer_wait_ms = 2000;
    ev_frame_mark();
    {
      Holder h(a, 10);
      g_attacks = {kLasting, kBox};
      query();
      CHECK(g_seen.looks == 1 && g_seen.refused == 1 && g_seen.hits == 1 && g_seen.amount == 20 && !g_seen.broken_args,
            "a lasting attack and one that hits in one query: both answers");
    }
    g_attacks = {kBox};
    CHECK(all_free(), "lasting attacks: everything free after");
    // the cases that go straight through
    g_empty = true;
    query();
    CHECK(g_seen.looks == 1 && !g_seen.hits, "nothing found: the look is the answer");
    g_empty = false;
    query(true, 0x40000003u);
    CHECK(g_seen.looks == 1 && !g_seen.hits, "the game's own look: once, nothing kept");
    g_seen.nested = true;
    query();
    CHECK(g_seen.looks == 1 && g_seen.hits == 2 && g_seen.amount == 20 && all_free(), "a query inside a query: no second look, all free once");
    CHECK(modlock_acquire(n->mod.lock, &n->mod, WAIT_OTHER) == LOCK_OK, "a handler of a third mod runs");
    query();
    CHECK(!g_seen.looks && g_seen.hits == 1 && g_seen.amount == 100, "a query from a handler: as before, no other mod inside it");
    CHECK(ts()->held_mod == &n->mod && !ts()->kept, "a query from a handler: its lock stays its own");
    modlock_release(n->mod.lock);
    CHECK(modlock_acquire(a->mod.lock, &a->mod, WAIT_OTHER) == LOCK_OK, "a handler of a hearing mod runs");
    query();
    CHECK(a->mod.lock.owner.load() == GetCurrentThreadId() && a->mod.lock.depth == 1, "a query from it doesn't free its lock");
    modlock_release(a->mod.lock);
    CHECK(all_free(), "all free after the handlers");
    // depth and held_mod count from the kept lock
    ThreadState* t = ts();
    CHECK(modlock_keep(a->mod.lock, t) && modlock_keep(b->mod.lock, t) && modlock_keep(a->mod.lock, t), "keep: again is no second time");
    CHECK(!t->held_mod, "keep: no handler runs yet");
    bool deep = true;
    for (int i = 0; i < kMaxModDepth; i++) deep = deep && modlock_acquire(a->mod.lock, &a->mod, WAIT_TRY) == LOCK_OK;
    CHECK(deep && modlock_acquire(a->mod.lock, &a->mod, WAIT_TRY) == LOCK_DEPTH, "kept: four entries, the fifth refused");
    CHECK(t->held_mod == &a->mod && modlock_acquire(b->mod.lock, &b->mod, WAIT_TRY) == LOCK_OTHER, "kept: no second mod inside a handler");
    for (int i = 0; i < kMaxModDepth; i++) modlock_release(a->mod.lock);
    CHECK(!t->held_mod && a->mod.lock.kept && a->mod.lock.depth == 1, "kept: the handlers end, the lock stays");
    modlock_give_back(t);
    CHECK(all_free(), "given back");
    a->mod.off = true;
    {
      Holder h(b, 3);
      query();
      CHECK(g_seen.amount == 95 && all_free(), "a mod that is off isn't kept");
    }
    a->mod.off = false;
    // a mod that goes off while it is waited for (a reload)
    ev_frame_mark();
    {
      Holder h(a, 5000);
      std::thread off([&] { Sleep(5); a->mod.off = true; });
      int64_t q = qpc_now();
      query();
      CHECK(qpc_to_ms(qpc_now() - q) < 500 && g_seen.amount == 95, "off while waited for: no more wait");
      off.join();
    }
    a->mod.off = false;
    CHECK(all_free(), "off while waited for: free after");
  }
  g_answer_wait_ms = 4;
  CHECK(load("qn", 1), "only a mod that doesn't hear hits");
  query();
  CHECK(!g_seen.looks && g_seen.hits == 1, "nobody hears hits: no look");
}

// The hook table: the row is there for every mod (no `when`), outside the collision lock's; hit_filter leaves our bit out
static void source() {
  std::ifstream f("..\\..\\features.h", std::ios::binary);
  std::stringstream ss;
  ss << f.rdbuf();
  const std::string s = ss.str();
  std::smatch m;
  CHECK(std::regex_search(s, m, std::regex("\\{\"behaviour\", 0x823C5098, [^}]*?, (\\d+), &behaviour_query, \"[^\"]*\"\\}")) &&
            atoi(m[1].str().c_str()) < 90, "features.h: the row, before the collision lock's, without a condition");
  const size_t at = s.find("static void behaviour_hit_filter(");
  CHECK(at != std::string::npos && s.substr(at, 900).find("if (bh::ts()->looking) mode &= ~kQueryLook;") != std::string::npos,
        "features.h: hit_filter sees the hit's own mask in a look");
}

// ---- 4 workers at 60 frames/s: each frame one ordinary handler of `hold` us (every 4th waits for the collision lock
// inside, as a handler that registers a shape does) and 4 hits at random moments
struct Out {
  std::atomic<uint32_t> hits{0}, lost{0};
  std::atomic<int64_t> worst{0};
};
static std::atomic<int64_t> g_beat{0};
static void spin_us(double us) {
  const int64_t e = qpc_now() + (int64_t)(us * g_clock.qpc_per_ms / 1000);
  while (qpc_now() < e) _mm_pause();
}
static double g_period = 16670;   // (one frame, us)
static void worker(int id, int frames, double hold, bool hook, Out* o) {
  std::mt19937 rng(id * 7919 + (int)hold);
  std::uniform_real_distribution<double> at(0, g_period * 0.85);
  g_result = kResult + 0x100 * (id + 1);
  LoadedMod* m = g_mods[0];
  const auto us = [](int64_t t0) { return (qpc_now() - t0) * 1000.0 / g_clock.qpc_per_ms; };
  for (int f = 0; f < frames; f++) {
    const int64_t t0 = qpc_now();
    if (id == 0) ev_frame_mark();
    std::pair<double, int> ev[5];
    for (int i = 0; i < 5; i++) ev[i] = {at(rng), i};
    std::sort(ev, ev + 5);
    for (auto& e : ev) {
      while (us(t0) < e.first) SwitchToThread();
      if (e.second) {
        const int64_t q0 = qpc_now();
        query(hook);
        o->hits++;
        if (g_seen.hits != 1 || g_seen.amount != 25 || g_seen.broken_args) o->lost++;
        int64_t d = qpc_now() - q0, w = o->worst.load();
        while (d > w && !o->worst.compare_exchange_weak(w, d)) {}
      } else if (modlock_acquire(m->mod.lock, &m->mod, WAIT_THINK) == LOCK_OK) {
        spin_us(hold / 2);
        if (f % 4 == 0 && hubcore::lock_for(hubcore::g_collision, 20)) spin_us(3), hubcore::unlock(hubcore::g_collision);
        spin_us(hold / 2);
        modlock_release(m->mod.lock);
      }
    }
    while (us(t0) < g_period) SwitchToThread();
    g_beat++;
  }
}
static double stress(double hold, bool hook, bool col, int frames) {
  g_with_collision = col;
  Out o;
  const int said = g_col_said.load();
  std::vector<std::thread> th;
  for (int i = 0; i < 4; i++) th.emplace_back(worker, i, frames, hold, hook, &o);
  for (auto& t : th) t.join();
  printf("handler %4.0f us, collision lock %-3s %-6s: hits %5u, answers lost %4u (%5.2f %%), longest query %.2f ms, 20 ms waits %d\n",
         hold, col ? "on," : "off,", hook ? "new" : "before", o.hits.load(), o.lost.load(), 100.0 * o.lost / o.hits,
         o.worst / g_clock.qpc_per_ms, g_col_said.load() - said);
  CHECK(all_free(), "stress: every lock free");
  // (a worker the system stops while it holds a lock can use an allowance up: that is no fault; before, some 10 % are lost)
  if (hook && hold <= 1040 && g_answer_wait_ms >= 4)
    CHECK(o.lost * 100 <= o.hits && g_col_said.load() == said, "stress: at most 1 % lost, no thread stuck at the collision lock");
  return (double)o.lost / o.hits;
}

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\query_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  g_base = (uint8_t*)VirtualAlloc(nullptr, 1u << 20, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
  tables();
  std::atomic<bool> over{false};
  std::thread dog([&] {   // (a dead lock ends the test)
    for (int i = 0; i < 1200 && !over; i++) Sleep(100);
    if (!over) printf("FAIL stuck: the test did not end in 120 s\n"), ExitProcess(3);
  });
  const bool measure = argc > 1 && !strcmp(argv[1], "measure");
  if (!measure) checks(), source();
  write_mod("qa", "hod.on('hurt', function(t, s, a) return {amount = a / 4} end)");
  CHECK(load("qa", 1), "stress: the mod loads");
  if (measure) {
    g_period = 8333;   // (120 FPS)
    for (double hold : {250.0, 660.0, 1040.0, 3000.0}) {
      stress(hold, false, true, 360);
      for (double cap : {2.0, 4.0, 8.0}) printf("cap %.0f ms: ", g_answer_wait_ms = cap), stress(hold, true, true, 360);
    }
  } else {
    CHECK(stress(700, false, true, 300) > 0, "stress: without the hook answers are lost (else this proves nothing)");
    for (int col = 0; col < 2; col++) stress(700, true, col != 0, 300);
    stress(3000, true, true, 200);
  }
  over = true;
  dog.join();
  printf("%d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
