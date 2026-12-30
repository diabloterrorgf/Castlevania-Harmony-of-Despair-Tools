// openhod: any number of sounds at once (src/hod/ports/soundcues.cpp) on the game's own sound engine code
// (gen/soundcues*.inc): the slots, the order ring and the engine's step run as the game has them; the heap and the XACT
// objects are fakes that log each call.
//
// 1. The game's own code, as it was: the 97th sound gets no handle, and of 300 plays in one step the last ones write
//    over the first; and of 256 plays by place, one at each place of the ring, those over its end lose their distance.
//    (What the hooks are for. If this stops failing, the test no longer runs the game's case.)
// 2. The hooks: random plays, stops, volumes and steps within the game's limits leave the same memory, the same handles
//    and the same XACT calls in the same order as the game's code whose ring is started anew after each step. None of the
//    256 plays by place loses an order.
// 3. 1000 sounds, with and without steps between them: each has its own handle, starts once, can be
//    stopped by its handle and asked for; all slots are free afterwards. Also with no memory to grow into, with the
//    engine refusing sounds (no decoder left), after sub_825921F0 and after a new launch.
// 4. The most slots there can be: the 65536th sound gets no handle, and the game's loops over the slots end.
// 5. Four threads that play while the engine's thread steps: nothing is lost.
#include "gen_harness.h"

#include <algorithm>
#include <atomic>
#include <map>
#include <mutex>
#include <random>
#include <set>
#include <string>
#include <thread>

#include "../ports/soundcues.h"

extern "C" REX_FUNC(rexshim_memcpy);
extern "C" REX_FUNC(rexshim_memset);
extern "C" REX_FUNC(sub_825CBF00);
extern "C" REX_FUNC(sub_82657A20);
extern "C" REX_FUNC(sub_82657AA8);
extern "C" REX_FUNC(sub_82657AB0);
extern "C" REX_FUNC(sub_82657B88);
extern "C" REX_FUNC(sub_82755380);
extern "C" REX_FUNC(sub_82755460);
extern "C" REX_FUNC(sub_82755D90);
extern "C" REX_FUNC(sub_827562B8);

extern "C" REX_FUNC(sub_825CCDE0);
extern "C" REX_FUNC(__savegprlr_29);
extern "C" REX_FUNC(__restgprlr_29);

#include "gen/soundcues.inc"
#include "gen/soundcues_play.inc"  // (apart, so that its order goes to the hook)

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace sc = hod::soundcues;

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(port_sub_825CE970);
FAKE(port_sub_825CCDE0);
FAKE(port_sub_825CD368);
FAKE(port_sub_825921F0);

namespace {

constexpr u32 kStacks = 0x70000000, kStackSize = 0x10000;  // one for each thread
constexpr u32 kHeap = 0x40000000, kHeapSize = 0x100000;    // sub_825CBF00: the engine's own lists
constexpr u32 kPool = 0x50000000, kPoolSize = 0xC000000;   // sub_826559D0: the hooks' blocks
constexpr u32 kEngine = 0x60000000, kBank = kEngine + 0x100, kBanks = kEngine + 0x200, kProps = kEngine + 0x400;
constexpr u32 kVtEngine = kEngine + 0x1000, kVtBank = kEngine + 0x1100, kVtCue = kEngine + 0x1200;
constexpr u32 kCues = kEngine + 0x10000, kCuesSize = 0x200000;
constexpr u32 kScratch = 0x61000000;  // a page for each thread
constexpr u32 kEnginePtr = 0x8291CCB0, kBankCap = 0x8291CCF4, kBankArray = 0x8291CCF8;
constexpr u32 kFn = 0xF0000000;  // + the number of a fake below

struct Cue {
  std::string name;
  int left;       // steps until it ends by itself
  bool stopped = false;
};
struct World {
  GuestMem m;
  bool ports = false;
  std::vector<std::string> log;
  std::map<u32, Cue> cues;  // the playing ones, by object
  u32 heap = kHeap, pool = kPool, cue = kCues;
  int length = 1 << 30;
  bool pool_empty = false, refuse = false;
  std::recursive_mutex mutex[2];
  std::atomic<int> held[2] = {0, 0};
};
World* g_w = nullptr;
thread_local u32 t_thread = 0;

std::string Str(u32 a) { return reinterpret_cast<const char*>(g_w->m.base() + a); }

template <typename F>
u32 Call(F fn, u32 r3 = 0, u32 r4 = 0) {
  PPCContext c = NewContext(kStacks + (t_thread + 1) * kStackSize - 0x100);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  fn(c, g_w->m.base());
  return c.r3.u32;
}

}  // namespace

#define ROUTE(name)                              \
  FAKE(__imp__##name) { gen_##name(ctx, base); } \
  FAKE(name) { (g_w->ports ? port_##name : gen_##name)(ctx, base); }
ROUTE(sub_825CE970)
ROUTE(sub_825CCDE0)
ROUTE(sub_825CD368)
ROUTE(sub_825921F0)
FAKE(sub_825CD040) {
  EXPECT(g_w->held[1] > 0, "a slot is set up without the slots' mutex");
  gen_sub_825CD040(ctx, base);
}

FAKE(__savegprlr_29) { gen___savegprlr_29(ctx, base); }
FAKE(__restgprlr_29) { gen___restgprlr_29(ctx, base); }

// ---- the two mutexes: 0x70 the ring's, 0x71 the slots'
FAKE(sub_82657A20) { ctx.r3.u64 = g_w->m.R32(sc::kRingMutex) == 0 ? 0x70 : 0x71; }
FAKE(sub_82657AA8) {
  const u32 k = ctx.r3.u32 - 0x70;
  EXPECT(k < 2 && ctx.r4.s32 == -1, "waits for %X", ctx.r3.u32);
  g_w->mutex[k & 1].lock();
  ++g_w->held[k & 1];
}
FAKE(sub_82657AB0) {
  const u32 k = ctx.r3.u32 - 0x70;
  EXPECT(k < 2 && g_w->held[k & 1] > 0, "releases %X", ctx.r3.u32);
  --g_w->held[k & 1];
  g_w->mutex[k & 1].unlock();
}
// ---- the heaps
FAKE(sub_825CBF00) {
  const u32 n = ctx.r3.u32;
  ctx.r3.u64 = g_w->heap;
  g_w->heap += (n + 0x7FF) & ~0x7FFu;
}
FAKE(sub_82657B88) { EXPECT(ctx.r3.u32 == kProps, "frees %X", ctx.r3.u32); }
FAKE(sub_826559D0) {
  const u32 n = ctx.r3.u32;
  EXPECT(g_w->ports && g_w->held[1] > 0, "a block is taken under the slots' mutex");
  ctx.r3.u64 = g_w->pool_empty ? 0 : g_w->pool;
  if (g_w->pool_empty) return;
  EXPECT(g_w->pool + n <= kPool + kPoolSize, "the test's pool is too small");
  std::memset(base + g_w->pool, 0xCD, n);
  g_w->pool += (n + 0xFFF) & ~0xFFFu;
}
// ---- the C library; no playing sound has channels here, so nothing asks for a sine
FAKE(rexshim_memset) { std::memset(base + ctx.r3.u32, ctx.r4.s32, ctx.r5.u32); }
FAKE(rexshim_memcpy) { std::memcpy(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
FAKE(sub_82755D90) {  // strncpy
  std::strncpy(reinterpret_cast<char*>(base + ctx.r3.u32), Str(ctx.r4.u32).c_str(), ctx.r5.u32);
}
FAKE(sub_82755380) { std::abort(); }
FAKE(sub_82755460) { std::abort(); }
FAKE(sub_827562B8) { std::abort(); }

// ---- the XACT objects
namespace {
FAKE(xact_ok) { ctx.r3.u64 = 0; }
FAKE(xact_find) { ctx.r3.u64 = Str(ctx.r4.u32).rfind("NONE", 0) == 0 ? 0xFFFF : 7; }  // (the number is not looked at)
std::string g_asked;   // the name of the last xact_find
FAKE(xact_find_name) {
  g_asked = Str(ctx.r4.u32);
  xact_find(ctx, base);
}
FAKE(xact_play) {
  if (g_w->refuse) {
    g_w->log.push_back("refused " + g_asked);
    ctx.r3.u64 = 0x8007000E;
    return;
  }
  const u32 o = g_w->cue;
  g_w->cue += 0x10;
  g_w->m.W32(o, kVtCue);
  g_w->cues[o] = {g_asked, g_w->length};
  g_w->log.push_back("play " + g_asked);
  REX_STORE_U32(ctx.r7.u32, o);
  ctx.r3.u64 = 0;
}
FAKE(xact_set) {  // (a variable of a sound: r4 the number xact_find gave, f1 the value)
  const float v = static_cast<float>(ctx.f1.f64);
  g_w->log.push_back("set " + g_w->cues.at(ctx.r3.u32).name + " " + std::to_string(v));
  ctx.r3.u64 = 0;
}
FAKE(xact_stop) {
  g_w->log.push_back("stop " + g_w->cues.at(ctx.r3.u32).name);
  g_w->cues.at(ctx.r3.u32).stopped = true;
  ctx.r3.u64 = 0;
}
FAKE(xact_state) {
  Cue& c = g_w->cues.at(ctx.r3.u32);
  REX_STORE_U32(ctx.r4.u32, c.stopped || c.left <= 0 ? 0x20 : 8);
  ctx.r3.u64 = 0;
}
FAKE(xact_end) {
  g_w->log.push_back("end " + g_w->cues.at(ctx.r3.u32).name);
  g_w->cues.erase(ctx.r3.u32);
  ctx.r3.u64 = 0;
}
FAKE(xact_props) {
  REX_STORE_U32(ctx.r4.u32, kProps);
  ctx.r3.u64 = 0;
}
PPCFunc* const kFakes[] = {xact_ok, xact_find_name, xact_play, xact_stop, xact_state, xact_end, xact_props, xact_set};
PPCFunc* Resolve(u32 a) { return a >= kFn && (a - kFn) / 16 < std::size(kFakes) ? kFakes[(a - kFn) / 16] : nullptr; }

void SetFloat(u32 a, float f) {
  u32 v;
  std::memcpy(&v, &f, 4);
  g_w->m.W32(a, v);
}

void Setup(World& w, bool ports) {
  g_w = &w;
  w.ports = ports;
  sc::NewLaunch();
  GuestMem& m = w.m;
  m.Map(0x82900000, 0x40000);
  m.Map(0x82100000, 0x100000);  // (the constants the engine's code reads)
  m.Map(kStacks, 8 * kStackSize);
  m.Map(kHeap, kHeapSize);
  m.Map(kPool, kPoolSize);
  m.Map(kEngine, 0x10000 + kCuesSize);
  m.Map(kScratch, 8 * 0x1000);
  SetFloat(0x82102FDC, 1.0f);  // (0x821030C4 is 0.0: the full and the silent volume)
  m.W32(0x8291DA64, 1);        // (-9628: the engine's own heap is there)
  m.W32(kEnginePtr, kEngine), m.W32(kEngine, kVtEngine), m.W32(kBank, kVtBank);
  m.W32(kBankCap, 1), m.W32(kBankArray, kBanks), m.W32(kBanks + 256, kBank);
  for (u32 k = 0; k < 24; ++k) m.W32(kVtEngine + 4 * k, kFn), m.W32(kVtBank + 4 * k, kFn), m.W32(kVtCue + 4 * k, kFn);
  m.W32(kVtBank + 0, kFn + 16 * 1), m.W32(kVtBank + 12, kFn + 16 * 2), m.W32(kVtBank + 16, kFn + 16 * 2);
  m.W32(kVtCue + 4, kFn + 16 * 3), m.W32(kVtCue + 8, kFn + 16 * 4), m.W32(kVtCue + 12, kFn + 16 * 5);
  m.W32(kVtCue + 36, kFn + 16 * 6), m.W32(kVtCue + 24, kFn + 16 * 7);
  m.W32(kScratch, 96), m.W32(kScratch + 4, 16);  // sub_825CC430, as sub_82590ED0 asks it: 96 slots
  EXPECT(Call(gen_sub_825CD220, kScratch) == 0, "the engine's lists");
}

void Step() {
  Call(sub_825CD368);
  for (auto& [o, c] : g_w->cues) --c.left;
}
constexpr u32 kNone = 0xFFFFFFFF;
u32 Play(const std::string& name) {  // sub_82591818's first half
  const u32 at = kScratch + t_thread * 0x1000 + 0x100;
  std::strcpy(reinterpret_cast<char*>(g_w->m.base() + at), name.c_str());
  const u32 h = Call(sub_825CE970, at);
  if (h == kNone) return h;
  g_w->m.W32(at + 0x100, h), g_w->m.W32(at + 0x104, 0), g_w->m.W32(at + 0x108, 0);
  Call(gen_sub_825CEA80, at + 0x100);
  return h;
}
void Order(u32 type, u32 handle, u32 at144 = 0, u32 at152 = 0) {
  const u32 at = kScratch + t_thread * 0x1000 + 0x400;
  std::memset(g_w->m.base() + at, 0, sc::kOrderBytes);
  g_w->m.W32(at, type), g_w->m.W32(at + 4, handle), g_w->m.W32(at + 144, at144), g_w->m.W32(at + 152, at152);
  Call(sub_825CCDE0, at);
}
// A play by place as the game gives it: the start (sub_82591818), then sub_82591D70's orders: the distance for each of the
// five views (sub_825CC7D0: type, handle, the variable's name at +8, the value at +140), and the side.
u32 PlayAt(const std::string& name) {
  const u32 h = Play(name), at = kScratch + t_thread * 0x1000 + 0x400;
  for (u32 view = 0; view < 5; ++view) {
    std::memset(g_w->m.base() + at, 0, sc::kOrderBytes);
    g_w->m.W32(at, 0x8000000A), g_w->m.W32(at + 4, h);
    std::strcpy(reinterpret_cast<char*>(g_w->m.base() + at + 8), "Distance");
    SetFloat(at + 140, 1000.0f + view);
    Call(sub_825CCDE0, at);
  }
  Order(0x80000007, h, 0, 0);
  return h;
}
void Stop(u32 h) { Order(0x80000002, h, 1); }
void Volume(u32 h, u32 f) { Order(0x80000005, h, 0, f); }
bool Playing(u32 h) { return (Call(gen_sub_82591BF0, h) & 0xFF) != 0; }
u32 Taken() {
  u32 n = 0;
  for (u32 i = 0; i < g_w->m.R32(sc::kSlotCount); ++i) n += g_w->m.R32(g_w->m.R32(sc::kSlots) + i * sc::kSlotBytes) != 0;
  return n;
}
std::vector<std::string> Logged(const std::string& what) {
  std::vector<std::string> r;
  for (const std::string& s : g_w->log)
    if (s.rfind(what, 0) == 0) r.push_back(s.substr(what.size()));
  return r;
}

void TestStock() {
  {
    World w;
    Setup(w, false);
    for (int i = 0; i < 96; ++i) EXPECT(Play("S" + std::to_string(i)) != kNone, "the game: sound %d", i);
    EXPECT(Play("S96") == kNone, "the game: the 97th sound has a handle now");
  }
  World w;
  Setup(w, false);
  for (int i = 0; i < 40; ++i) Play("S" + std::to_string(i));
  for (int i = 0; i < 230; ++i) Volume(0x10000, 0x3F000000);
  Step();
  EXPECT(Logged("play ").size() == 26, "the game: %zu of 40 starts with 230 orders behind them", Logged("play ").size());
  EXPECT(Taken() == 40, "the game: the lost starts keep their slots");
}

// One play by place at each place of the ring; how many of them kept all five distances.
void TestRingEnd(bool ports) {
  World w;
  Setup(w, ports);
  int whole = 0, lost[5] = {0, 0, 0, 0, 0};
  for (u32 place = 0; place < sc::kRingOrders; ++place) {
    const std::string name = "S" + std::to_string(place) + " ";
    // (the game's ring is where the last step left it: other sounds' orders up to this play's place)
    for (u32 k = 0; !ports && g_w->m.R32(sc::kWrite) != place; ++k) {
      if (k == 200) Step(), k = 0;
      Volume(0x10000, 0);
    }
    if (!ports) Step();
    for (u32 k = 0; ports && k < place; ++k) Volume(0x10000, 0);  // (more than 256 orders with this play's: some wait)
    const u32 h = PlayAt(name);
    Step(), Step();
    const auto set = Logged("set " + name);
    whole += set.size() == 5;
    for (int view = 0; view < 5; ++view)
      lost[view] += !std::count(set.begin(), set.end(), " " + std::to_string(1000.0f + view));
    EXPECT(Logged("play " + name).size() == 1, "place %u: starts once", place);
    Stop(h);
    Step(), Step(), Step();
  }
  if (ports)
    EXPECT(whole == 256, "%d of 256 plays kept their distance", whole);
  else
    for (int view = 0; view < 5; ++view)
      EXPECT(lost[view] == view + 1, "the game: view %d's distance was lost %d times of 256", view, lost[view]);
}

void TestSame() {
  for (u32 seed = 1; seed <= 40; ++seed) {
    World a, b;
    World* const both[] = {&a, &b};
    Setup(a, false), Setup(b, true);
    std::mt19937 rng(seed);
    std::vector<u32> handles = {0x10000};
    u32 orders = 0, most = 0;
    for (int k = 0; k < 1500; ++k) {
      const u32 what = rng() % 12, x = rng(), h = handles[x % handles.size()];
      // (every other stretch steps only when the ring is full: 256 orders in a step, the most the game can take)
      const bool step = orders == sc::kRingOrders || (what >= 10 && k / 300 % 2 == 0);
      most = std::max(most, orders);
      const int length = 1 + static_cast<int>(rng() % 60);
      u32 r[2] = {0, 0};
      g_w = &a;
      const bool full = Taken() == 96;
      for (int i = 0; i < 2; ++i) {
        g_w = both[i];
        g_w->length = length;
        g_w->refuse = x % 17 == 0;
        if (step) {
          Step();
          if (i == 0) a.m.W32(sc::kWrite, 0);  // (the one change to the game's code; its ring is empty now)
        }
        else if (what < 6 && !full && (k / 300 % 2 == 0 || k % 8 == 0)) r[i] = Play((x % 11 == 0 ? "NONE" : "S") + std::to_string(k));
        else if (what < 8) Stop(h);
        else Volume(h, x);
      }
      orders = step ? 0 : orders + 1;
      EXPECT(r[0] == r[1], "seed %u: handle %X and %X", seed, r[0], r[1]);
      if (r[0]) handles.push_back(r[0]);
      if (rng() % 200 == 0 && k / 300 % 2 == 0) {
        for (World* w : both) g_w = w, Call(sub_825921F0), w->cues.clear();
        a.m.W32(sc::kWrite, 0);
        orders = 0;
      }
    }
    EXPECT(most == sc::kRingOrders, "seed %u: at most %u orders in a step", seed, most);
    u32 at = GuestMem::FirstDiff(a.m, b.m, 0x82900000, 0x40000);
    EXPECT(at == 0, "seed %u: the engine's data differ at %X", seed, at);
    at = GuestMem::FirstDiff(a.m, b.m, kHeap, kHeapSize);
    EXPECT(at == 0, "seed %u: the lists differ at %X", seed, at);
    EXPECT(a.log == b.log && a.log.size() > 300, "seed %u: the XACT calls (%zu, %zu)", seed, a.log.size(), b.log.size());
    EXPECT(b.pool == kPool, "seed %u: a block was taken within the limits", seed);
    if (g_fail) return;
  }
}

void TestMany(int every) {
  World w;
  Setup(w, true);
  constexpr int kMany = 1000;
  std::vector<u32> h;
  std::vector<std::string> names;
  for (int i = 0; i < kMany; ++i) {
    names.push_back("S" + std::to_string(i));
    h.push_back(Play(names.back()));
    if (every && i % every == 0) Step();
  }
  EXPECT(std::set<u32>(h.begin(), h.end()).size() == kMany && !std::count(h.begin(), h.end(), kNone), "own handles");
  EXPECT(every || sc::WaitingOutsideRing() == kMany - sc::kRingOrders, "%u wait", sc::WaitingOutsideRing());
  for (int i = 0; i < 5; ++i) Step();
  const std::vector<std::string> played = Logged("play ");
  EXPECT(played == names, "every %d: %zu start", every, played.size());
  EXPECT(sc::WaitingOutsideRing() == 0 && Taken() == kMany, "%u slots taken", Taken());
  for (const u32 x : h) EXPECT(Playing(x), "%X plays", x);
  EXPECT(w.m.R32(sc::kSlotCount) == 1536, "%u slots", w.m.R32(sc::kSlotCount));
  // a stop by handle reaches its sound: old slots, new slots
  for (const int i : {0, 95, 96, 191, 192, 999}) Stop(h[i]);
  Step();
  EXPECT((Logged("stop ") == std::vector<std::string>{"S0", "S95", "S96", "S191", "S192", "S999"}), "stops");
  EXPECT(!Playing(h[96]) && Playing(h[97]) && Taken() == kMany - 6, "stopped");
  // the oldest slot that is free is taken next, as in the game
  EXPECT((Play("AGAIN") & 0xFFFF) == 0, "the first free slot");
  for (const u32 x : h) Stop(x);
  Order(0x80000002, h[0], 1);
  for (int i = 0; i < 6; ++i) Step();
  EXPECT(Taken() == 1 && w.cues.size() == 1, "%u left", Taken());
  EXPECT(w.held[0] == 0 && w.held[1] == 0, "the mutexes are free");
}

void TestEdges() {
  {  // no memory: as in the game, and it goes on
    World w;
    Setup(w, true);
    w.pool_empty = true;
    for (int i = 0; i < 96; ++i) Play("S");
    EXPECT(Play("S") == kNone && w.m.R32(sc::kSlotCount) == 96, "no memory");
    w.pool_empty = false;
    EXPECT((Play("S") & 0xFFFF) == 96, "memory again");
  }
  {  // no decoder is left: the slots are free again
    World w;
    Setup(w, true);
    for (int i = 0; i < 320; ++i) Play("S");
    for (int i = 0; i < 3; ++i) Step();
    w.refuse = true;
    for (int i = 0; i < 100; ++i) Play("T");
    Step();
    EXPECT(Taken() == 320 && Logged("refused ").size() == 100, "%u slots after 100 refused sounds", Taken());
  }
  {  // sub_825921F0 forgets what waits too; so does a new launch
    World w;
    Setup(w, true);
    for (int i = 0; i < 100; ++i) Play("S");
    Call(sub_825921F0);
    EXPECT(w.m.R32(sc::kWrite) == 0, "forgotten with a part of the ring written: it starts anew");
    for (int i = 0; i < 400; ++i) Play("S");
    EXPECT(sc::WaitingOutsideRing() == 144, "%u wait", sc::WaitingOutsideRing());
    Call(sub_825921F0);
    EXPECT(w.m.R32(sc::kWrite) == 0, "the next order goes in at the ring's start");
    Step(), Step();
    EXPECT(sc::WaitingOutsideRing() == 0 && Taken() == 0 && w.log.empty(), "all forgotten");
    Play("NEXT"), Step();
    EXPECT(w.log == std::vector<std::string>{"play NEXT"}, "the next one plays");
    for (int i = 0; i < 400; ++i) Volume(0x10000, 0);
    sc::NewLaunch();
    EXPECT(sc::WaitingOutsideRing() == 0, "a new launch");
  }
  {  // the most slots a handle can name
    World w;
    Setup(w, true);
    u32 n = 0;
    for (;;) {
      const u32 have = w.m.R32(sc::kSlotCount), at = w.m.R32(sc::kSlots);
      for (; n < have; ++n) w.m.W32(at + n * sc::kSlotBytes, kNone);
      if (have == sc::kMostSlots) break;
      const u32 h = Play("S");
      EXPECT((h & 0xFFFF) == have, "%X after %u", h, have);
      ++n;
    }
    EXPECT(Play("S") == kNone, "past the last number");
    Step();
    EXPECT(Playing(kNone), "the game's question whether anything plays");
    Call(sub_825921F0);
    EXPECT(Taken() == 0 && !Playing(kNone), "all free");
  }
}

void TestThreads() {
  World w;
  Setup(w, true);
  constexpr int kThreads = 4, kEach = 400;
  std::atomic<bool> done{false};
  std::vector<std::vector<u32>> handles(kThreads);
  std::vector<std::thread> players;
  std::thread engine([&] {
    t_thread = 7;
    while (!done) Call(sub_825CD368);
  });
  for (int t = 0; t < kThreads; ++t)
    players.emplace_back([&, t] {
      t_thread = 1 + t;
      for (int i = 0; i < kEach; ++i) handles[t].push_back(Play("T" + std::to_string(t) + "_" + std::to_string(i)));
    });
  for (std::thread& p : players) p.join();
  done = true;
  engine.join();
  for (int i = 0; i < 8; ++i) Step();
  std::set<u32> all;
  for (const auto& h : handles) all.insert(h.begin(), h.end());
  EXPECT(all.size() == kThreads * kEach && !all.count(kNone), "%zu handles", all.size());
  EXPECT(w.cues.size() == kThreads * kEach, "%zu play", w.cues.size());
  const auto played = Logged("play ");
  EXPECT(std::set<std::string>(played.begin(), played.end()).size() == kThreads * kEach, "each once");
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  gen_harness::g_resolve = Resolve;
  std::printf("stock\n"), TestStock();
  std::printf("the ring's end\n"), TestRingEnd(false), TestRingEnd(true);
  std::printf("same\n"), TestSame();
  for (const int every : {0, 1, 37, 300}) std::printf("many, a step every %d\n", every), TestMany(every);
  std::printf("edges\n"), TestEdges();
  std::printf("threads\n"), TestThreads();
  if (g_fail) return std::printf("test_soundcues: %d FAILED\n", g_fail), 1;
  std::printf("test_soundcues: OK\n");
  return 0;
}
