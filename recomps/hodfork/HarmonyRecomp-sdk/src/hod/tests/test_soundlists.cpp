// openhod: the sound lists' ports (src/hod/ports/soundlists.cpp) on the game's own loader code
// (gen/soundlists_*.inc): the bank load sub_825912B8, the loader's step sub_8258FED8 and the sound engine's bank
// arrays run as the game has them; files, the heap and the XACT objects are fakes that log each call.
//
// 1. The game's own code, as it was: 17 banks to unload at a stage's end hang the loader, and the 33rd bank is
//    missing. (What the ports are for. If this stops failing, the test no longer runs the game's case.)
// 2. The ports: random loads, unloads and loader steps that stay within the game's limits leave the same memory, the
//    same results and the same log of file, heap and XACT calls in the same order.
// 3. The ports with 100 and 1000 banks: every one loads, the stage end finishes, everything is freed, stage after
//    stage; also with the loader held up meanwhile, and with no memory to grow into.
// 4. Lists past 64 entries as their readers see them: an enemy's own bank (hodai_sound.h, as an enemy module has it and,
//    with HOD_FORK_HOST, as the behaviour engine has it), a mod's cue lookup (bh_soundfind.h) and Character Select's
//    voices (selvoice.cpp, on the calls selvoice_game.cpp makes).
#include "gen_harness.h"

#include <functional>
#include <map>
#include <random>
#include <string>

#include "../behaviour/proxy/enemyai/hodai_sound.h"
#include "../behaviour/proxy/hodproxy/behaviour/bh_soundfind.h"
#include "../chars/selvoice.h"
#include "../ports/soundlists.h"

// every function the copies call
extern "C" REX_FUNC(__restgprlr_17);
extern "C" REX_FUNC(__restgprlr_21);
extern "C" REX_FUNC(__restgprlr_22);
extern "C" REX_FUNC(__restgprlr_26);
extern "C" REX_FUNC(__restgprlr_27);
extern "C" REX_FUNC(__restgprlr_28);
extern "C" REX_FUNC(__savegprlr_17);
extern "C" REX_FUNC(__savegprlr_21);
extern "C" REX_FUNC(__savegprlr_22);
extern "C" REX_FUNC(__savegprlr_26);
extern "C" REX_FUNC(__savegprlr_27);
extern "C" REX_FUNC(__savegprlr_28);
extern "C" REX_FUNC(rexshim_memset);
extern "C" REX_FUNC(sub_8258FED8);
extern "C" REX_FUNC(sub_82590550);
extern "C" REX_FUNC(sub_82590680);
extern "C" REX_FUNC(sub_82590788);
extern "C" REX_FUNC(sub_82590AC8);
extern "C" REX_FUNC(sub_82590B58);
extern "C" REX_FUNC(sub_82591BF0);
extern "C" REX_FUNC(sub_82591CB8);
extern "C" REX_FUNC(sub_825921F0);
extern "C" REX_FUNC(sub_825CBF00);
extern "C" REX_FUNC(sub_825CC968);
extern "C" REX_FUNC(sub_825CED10);
extern "C" REX_FUNC(sub_825CEE48);
extern "C" REX_FUNC(sub_825CEFA0);
extern "C" REX_FUNC(sub_825CF0D8);
extern "C" REX_FUNC(sub_825CF188);
extern "C" REX_FUNC(sub_826563B8);
extern "C" REX_FUNC(sub_826563C8);
extern "C" REX_FUNC(sub_82656DF0);
extern "C" REX_FUNC(sub_82656E38);
extern "C" REX_FUNC(sub_82657030);
extern "C" REX_FUNC(sub_82657098);
extern "C" REX_FUNC(sub_82657128);
extern "C" REX_FUNC(sub_826572A8);
extern "C" REX_FUNC(sub_82657628);
extern "C" REX_FUNC(sub_82657A20);
extern "C" REX_FUNC(sub_82657AA8);
extern "C" REX_FUNC(sub_82657AB0);
extern "C" REX_FUNC(sub_827551C0);
extern "C" REX_FUNC(sub_82755C60);
extern "C" REX_FUNC(sub_82755D50);
extern "C" REX_FUNC(sub_82755D90);

#include "gen/soundlists_abi.inc"
#include "gen/soundlists_engine.inc"
#include "gen/soundlists_table.inc"
#include "gen/soundlists_worker.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace sl = hod::soundlists;

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(port_sub_82590550);
FAKE(port_sub_82590680);
FAKE(port_sub_82590788);
FAKE(port_sub_8258FED8);
FAKE(port_sub_825CEFA0);
FAKE(port_sub_825CED10);
FAKE(port_sub_825CEE48);

namespace {

constexpr u32 kStack = 0x70000000, kStackSize = 0x10000, kTop = kStack + kStackSize - 0x100;
constexpr u32 kHeap = 0x40000000, kHeapSize = 0x1000000;   // sub_82590AC8 and sub_825CBF00 (what they return)
constexpr u32 kPool = 0x50000000, kPoolSize = 0x1000000;   // sub_826559D0: the ports' own blocks
constexpr u32 kEngine = 0x60000000;                        // the XACT engine and its banks: objects, one vtable each
constexpr u32 kScratch = 0x61000000;                       // a path
constexpr u32 kVtEngine = kEngine + 0x1000, kVtSound = kEngine + 0x1100, kVtWave = kEngine + 0x1200;
constexpr u32 kFnNewSound = 0xF0000010, kFnNewWave = 0xF0000020, kFnEndSound = 0xF0000030, kFnEndWave = 0xF0000040,
              kFnWaveState = 0xF0000050;

struct World {
  GuestMem m;
  bool ports = false;
  std::vector<std::string> log;
  u32 heap = kHeap, pool = kPool, object = kEngine + 0x10000, file = 0x100;
  std::map<u32, std::string> files;   // open files
  std::map<u32, std::string> data;    // heap block -> the file read into it
  std::map<u32, std::string> banks;   // XACT object -> its file
  int locks = 0;
  bool pool_empty = false;
  int busy = 0;   // the next so many reads are not finished when asked
  std::function<void()> on_open;   // (run while the loader has its mutex free)
};
World* g_w = nullptr;

std::string Str(u32 a) { return reinterpret_cast<const char*>(g_w->m.base() + a); }
std::string Hex(u32 v) {
  char b[12];
  std::snprintf(b, sizeof b, "%X", v);
  return b;
}
void Log(const std::string& s) { g_w->log.push_back(s); }

u32 Call(void (*fn)(PPCContext&, u8*), u32 r3 = 0, u32 r4 = 0, u32 r5 = 0) {
  PPCContext c = NewContext(kTop);
  c.r3.u64 = r3;
  c.r4.s64 = static_cast<i32>(r4);
  c.r5.u64 = r5;
  fn(c, g_w->m.base());
  return c.r3.u32;
}

}  // namespace

// ---- the functions with a port: the world says which one runs
#define ROUTE(name)                         \
  FAKE(__imp__##name) { gen_##name(ctx, base); } \
  FAKE(name) { (g_w->ports ? port_##name : gen_##name)(ctx, base); }
ROUTE(sub_82590550)
ROUTE(sub_82590680)
ROUTE(sub_82590788)
ROUTE(sub_8258FED8)
ROUTE(sub_825CEFA0)
ROUTE(sub_825CED10)
ROUTE(sub_825CEE48)
FAKE(sub_825CF0D8) { gen_sub_825CF0D8(ctx, base); }
FAKE(sub_825CF188) { gen_sub_825CF188(ctx, base); }
FAKE(sub_825CC968) { gen_sub_825CC968(ctx, base); }

// ---- the mutex
FAKE(sub_82657AA8) {
  EXPECT(ctx.r3.u32 == g_w->m.R32(sl::kMutex), "waits for %X, not the loader's mutex", ctx.r3.u32);
  ++g_w->locks;
}
FAKE(sub_82657AB0) {
  EXPECT(ctx.r3.u32 == g_w->m.R32(sl::kMutex) && g_w->locks > 0, "releases %X (%d held)", ctx.r3.u32, g_w->locks);
  --g_w->locks;
}
// ---- set-up: the mutex and the thread
FAKE(sub_82657A20) { ctx.r3.u64 = 0x77; }
FAKE(sub_826563B8) { ctx.r3.u64 = 0x78; }
FAKE(sub_82657628) { ctx.r3.u64 = 1; }
FAKE(sub_826563C8) { ctx.r3.u64 = 0; }
// ---- files: every one opens and is 0x100 bytes
FAKE(sub_82656E38) {
  const std::string name = Str(ctx.r3.u32);
  Log("open " + name);
  if (name.find("MISSING") != std::string::npos) {
    ctx.r3.s64 = -1;
    return;
  }
  if (g_w->on_open) {
    auto f = std::move(g_w->on_open);
    g_w->on_open = nullptr;
    const PPCContext keep = ctx;
    f();
    ctx = keep;
  }
  g_w->files[g_w->file] = name;
  ctx.r3.u64 = g_w->file++;
}
FAKE(sub_82657030) { ctx.r3.u64 = 0x100; }
FAKE(sub_82657098) {
  g_w->data[ctx.r4.u32] = g_w->files[ctx.r3.u32];
  ctx.r3.u64 = 1;
}
FAKE(sub_82657128) { std::printf("FAIL: a read that waits\n"), std::abort(); }
FAKE(sub_826572A8) {
  if (g_w->busy > 0) {
    --g_w->busy;
    REX_STORE_U32(ctx.r5.u32, 0);
  } else {
    REX_STORE_U32(ctx.r5.u32, 0x100);
  }
  ctx.r3.u64 = 1;
}
FAKE(sub_82656DF0) {
  EXPECT(g_w->files.erase(ctx.r3.u32) == 1, "closes %X, which is not open", ctx.r3.u32);
  ctx.r3.u64 = 1;
}
// ---- the heaps
FAKE(sub_82590AC8) {
  ctx.r3.u64 = g_w->heap;
  Log("alloc " + Hex(g_w->heap));
  g_w->heap += 0x800;
}
FAKE(sub_82590B58) {
  Log("free " + Hex(ctx.r3.u32));
  ctx.r3.u64 = g_w->data.erase(ctx.r3.u32);
}
FAKE(sub_825CBF00) {
  const u32 n = ctx.r3.u32;
  ctx.r3.u64 = g_w->heap;
  g_w->heap += (n + 0x7FF) & ~0x7FFu;
}
FAKE(sub_826559D0) {
  const u32 n = ctx.r3.u32;
  EXPECT(g_w->ports && g_w->locks == 1, "a block is taken under the mutex (%d held)", g_w->locks);
  ctx.r3.u64 = g_w->pool_empty ? 0 : g_w->pool;
  if (!g_w->pool_empty) {
    std::memset(g_w->m.base() + g_w->pool, 0xCD, n);
    g_w->pool += (n + 0xFFF) & ~0xFFFu;
  }
}
// ---- cues still playing: none
FAKE(sub_82591BF0) { ctx.r3.u64 = 0; }
FAKE(sub_82591CB8) { ctx.r3.u64 = 0; }
FAKE(sub_825921F0) { ctx.r3.s64 = -1; }
// ---- the C library
FAKE(rexshim_memset) { std::memset(base + ctx.r3.u32, ctx.r4.s32, ctx.r5.u32); }
FAKE(sub_827551C0) { std::strcpy(reinterpret_cast<char*>(base + ctx.r3.u32), Str(ctx.r4.u32).c_str()); }
FAKE(sub_82755D90) {  // strncpy
  std::strncpy(reinterpret_cast<char*>(base + ctx.r3.u32), Str(ctx.r4.u32).c_str(), ctx.r5.u32);
}
FAKE(sub_82755C60) {  // strrchr
  const size_t k = Str(ctx.r3.u32).rfind(static_cast<char>(ctx.r4.u32));
  ctx.r3.u64 = k == std::string::npos ? 0 : ctx.r3.u32 + static_cast<u32>(k);
}
FAKE(sub_82755D50) {  // strchr
  const size_t k = Str(ctx.r3.u32).find(static_cast<char>(ctx.r4.u32));
  ctx.r3.u64 = k == std::string::npos ? 0 : ctx.r3.u32 + static_cast<u32>(k);
}

// ---- the XACT objects
namespace {
void NewBank(PPCContext& ctx, u8* base, u32 vt) {
  const u32 o = g_w->object;
  g_w->object += 0x10;
  g_w->m.W32(o, vt);
  g_w->banks[o] = g_w->data[ctx.r4.u32];
  Log("bank " + g_w->banks[o]);
  REX_STORE_U32(ctx.r8.u32, o);
  ctx.r3.u64 = 0;
}
void EndBank(PPCContext& ctx) {
  Log("end " + g_w->banks[ctx.r3.u32]);
  EXPECT(g_w->banks.erase(ctx.r3.u32) == 1, "ends %X, which is no bank", ctx.r3.u32);
  ctx.r3.u64 = 0;
}
FAKE(xact_new_sound) { NewBank(ctx, base, kVtSound); }
FAKE(xact_new_wave) { NewBank(ctx, base, kVtWave); }
FAKE(xact_end) { EndBank(ctx); }
FAKE(xact_wave_state) {
  REX_STORE_U32(ctx.r4.u32, 4);  // prepared
  ctx.r3.u64 = 0;
}
PPCFunc* Resolve(u32 a) {
  switch (a) {
    case kFnNewSound: return xact_new_sound;
    case kFnNewWave: return xact_new_wave;
    case kFnEndSound:
    case kFnEndWave: return xact_end;
    case kFnWaveState: return xact_wave_state;
    default: return nullptr;
  }
}

void Setup(World& w, bool ports) {
  g_w = &w;
  w.ports = ports;
  sl::ResetForTest();
  GuestMem& m = w.m;
  m.Map(0x82900000, 0x40000);
  m.Map(0x82000000, 0x250000);   // (the strings the loader's code reads)
  m.Map(kStack, kStackSize);
  m.Map(kHeap, kHeapSize);
  m.Map(kPool, kPoolSize);
  m.Map(kEngine, 0x200000);
  m.Map(kScratch, 0x1000);
  // the strings sub_825912B8 compares and appends (the addresses are its own; BGM: music, VX: voices)
  const auto put = [&](u32 a, const char* s) { std::strcpy(reinterpret_cast<char*>(m.base() + a), s); };
  put(0x821F3BE0, "BGM"), put(0x821F3BE4, "VX"), put(0x821F3BFC, ".xsb"), put(0x821F3C04, ".xwb");
  put(kScratch + 0x800, "D:\\");
  m.W32(0x8291CCB0, kEngine), m.W32(kEngine, kVtEngine);
  m.W32(kVtEngine + 32, kFnNewSound), m.W32(kVtEngine + 36, kFnNewWave);
  m.W32(kVtSound + 24, kFnEndSound), m.W32(kVtWave + 0, kFnEndWave), m.W32(kVtWave + 28, kFnWaveState);
  m.W32(0x8291DA64, 1);   // (-9628: the engine's own heap is there)
  EXPECT(Call(gen_sub_8258FDB0, kScratch + 0x800) == 1, "the loader's set-up");
  m.W32(kScratch + 0x900, 64), m.W32(kScratch + 0x904, 64);   // sub_82590ED0: 64 sound and 64 wave banks
  EXPECT(Call(gen_sub_825CEBD8, kScratch + 0x900) == 0, "the engine's arrays");
}

// one tick of the loader's thread (sub_82590930)
void Step() {
  ++g_w->locks;
  Call(sub_8258FED8);
  --g_w->locks;
}
bool Busy() { return (Call(gen_sub_82591728) & 0xFF) != 0; }
bool RunUntilIdle(int steps) {
  for (int i = 0; i < steps; ++i) {
    if (!Busy()) return true;
    Step();
  }
  return !Busy();
}
void LoadBank(const std::string& name) {   // the bank load the game and the mods call
  std::strcpy(reinterpret_cast<char*>(g_w->m.base() + kScratch), ("D:\\data\\sound\\" + name).c_str());
  Call(gen_sub_825912B8, kScratch);
}
// state 21 of the stage task (sub_82479998, 0x8247B834): the next state waits while the loader is busy
void StageEnd() {
  for (u32 group = 2; group <= 3; ++group)
    for (u32 kind = 1; kind <= 2; ++kind)
      if ((Call(sub_82590788, group, kind) & 0xFF) == 0) return;
  Call(gen_sub_82590878);
}
std::string Name(int i) { return "VX_ENEMY_" + std::to_string(i); }
u32 InList(u32 cap_at, u32 array_at) {
  u32 n = 0;
  for (u32 i = 0; i < g_w->m.R32(cap_at); ++i) n += g_w->m.R32(g_w->m.R32(array_at) + i * sl::kBank + 0x100) != 0;
  return n;
}
u32 Sounds() { return InList(sl::kSoundCap, sl::kSounds); }
u32 Waves() { return InList(sl::kWaveCap, sl::kWaves); }

void TheGameAsItWas() {
  {
    World w;
    Setup(w, false);
    for (int i = 0; i < 16; ++i) LoadBank(Name(i)), RunUntilIdle(1000);
    EXPECT(Sounds() == 16 && Waves() == 16, "the game: 16 banks load (%u, %u)", Sounds(), Waves());
    StageEnd();
    EXPECT(RunUntilIdle(10000) && Sounds() == 0 && Waves() == 0, "the game: 16 banks unload");
  }
  {
    World w;
    Setup(w, false);
    for (int i = 0; i < 17; ++i) LoadBank(Name(i)), RunUntilIdle(1000);
    EXPECT(Sounds() == 17 && Waves() == 17, "the game: 17 banks load (%u, %u)", Sounds(), Waves());
    StageEnd();
    const bool done = RunUntilIdle(100000);
    EXPECT(!done && w.m.R32(sl::kState) == 1 && w.m.R32(sl::kRequests) == 32 && Sounds() == 17,
           "the game: 17 banks at a stage's end should hang (done %d, state %u)", done, w.m.R32(sl::kState));
    std::printf("the game's code: 17 banks to unload: still waiting after 100000 steps (state %u, %u requests)\n",
                w.m.R32(sl::kState), w.m.R32(sl::kRequests));
  }
  {
    World w;
    Setup(w, false);
    for (int i = 0; i < 33; ++i) LoadBank(Name(i)), RunUntilIdle(1000);
    EXPECT(Sounds() == 32 && Waves() == 32, "the game: the 33rd bank should be missing (%u, %u)", Sounds(), Waves());
    std::printf("the game's code: 33 banks asked for: %u loaded\n", Sounds());
  }
}

// The lists' memory: the ring, the job table, the loader's state and the engine's arrays.
u32 Diff(const World& a, const World& b) {
  if (u32 d = GuestMem::FirstDiff(a.m, b.m, 0x82902000, 0x1000)) return d;
  if (u32 d = GuestMem::FirstDiff(a.m, b.m, 0x8291A000, 0x4000)) return d;
  return GuestMem::FirstDiff(a.m, b.m, kHeap, 0x20000);
}

void SameWithinTheLimits() {
  long ops = 0, refused = 0;
  for (u32 seed = 1; seed <= 300; ++seed) {
    World a, b;
    Setup(b, false);
    Setup(a, true);
    std::mt19937 rng(seed);
    int next = 0;
    for (int i = 0; i < 250; ++i) {
      const u32 what = rng() % 12, live = a.m.R32(sl::kRequests);
      u32 used = 0;
      for (u32 j = 0; j < sl::kStockJobs; ++j) used += a.m.R32(sl::kJobs + j * sl::kJob) != 0xFFFFFFFF;
      const u32 id = rng() % 50, kind = 1 + rng() % 2, group = 1 + rng() % 4, busy = rng() % 3;
      const bool missing = rng() % 8 == 0, any_kind = rng() % 2 == 0;
      if (live + used > 32 && what != 10 && what != 11) {   // (an unload may ask for every file: it has to fit)
        ++refused;
        continue;
      }
      u32 r[2];
      World* ws[2] = {&a, &b};
      for (int k = 0; k < 2; ++k) {
        g_w = ws[k];
        r[k] = 0;
        g_w->busy = static_cast<int>(busy);
        if (what < 4)
          LoadBank((missing ? "VX_MISSING" : what == 0 ? "BGM_" : "VX_") + std::to_string(next));
        else if (what < 6)
          r[k] = Call(sub_82590550, id, kind, group);
        else if (what < 7)
          r[k] = Call(sub_82590788, group, any_kind ? 0xFFFFFFFF : kind);
        else if (what < 8)
          StageEnd();
        else if (what < 9)
          Call(gen_sub_82590878);
        else
          Step();
      }
      ++next, ++ops;
      const u32 d = Diff(a, b);
      if (r[0] != r[1] || d != 0 || a.log != b.log) {
        EXPECT(false, "seed %u step %d op %u: results %u/%u, first difference %08X, logs %zu/%zu", seed, i, what, r[0],
               r[1], d, a.log.size(), b.log.size());
        return;
      }
    }
    EXPECT(sl::WaitingOutsideRing() == 0 && sl::JobRecords() == 64, "seed %u went past the game's limits", seed);
  }
  std::printf("the ports as the game: %ld operations the same (%ld left out: past the game's limits)\n", ops, refused);
}

void ManyBanks(int n, bool held) {
  World w;
  Setup(w, true);
  for (int stage = 0; stage < 3; ++stage) {
    w.log.clear();
    for (int i = 0; i < n; ++i) {
      LoadBank(Name(i));
      if (!held) RunUntilIdle(1000);
    }
    if (held) EXPECT(w.m.R32(sl::kRequests) == 2u * n && sl::WaitingOutsideRing() == 2u * n - 32, "requests count");
    EXPECT(RunUntilIdle(100 * n), "%d banks: the loads finish", n);
    EXPECT(Sounds() == u32(n) && Waves() == u32(n), "%d banks: %u sound and %u wave banks", n, Sounds(), Waves());
    std::vector<std::string> opened;
    for (const std::string& s : w.log)
      if (s.rfind("open ", 0) == 0) opened.push_back(s);
    bool order = opened.size() == 2u * n;
    for (int i = 0; order && i < 2 * n; ++i)
      order = opened[i] == "open D:\\data\\sound\\" + Name(i / 2) + (i % 2 ? ".xwb" : ".xsb");
    EXPECT(order, "%d banks load in the order asked for (%zu files)", n, opened.size());
    w.log.clear();
    StageEnd();
    EXPECT(Busy(), "the stage end waits for the unloads");
    EXPECT(RunUntilIdle(100 * n), "%d banks: the stage end finishes", n);
    std::vector<std::string> ended;
    for (const std::string& s : w.log)
      if (s.rfind("end ", 0) == 0) ended.push_back(s);
    order = ended.size() == 2u * n;   // (every sound bank, then every wave bank, each in the table's order)
    for (int i = 0; order && i < 2 * n; ++i)
      order = ended[i] == "end D:\\data\\sound\\" + Name(i % n) + (i < n ? ".xsb" : ".xwb");
    EXPECT(order, "%d banks unload in the table's order (%zu)", n, ended.size());
    EXPECT(Sounds() == 0 && Waves() == 0 && w.data.empty() && w.banks.empty() && w.files.empty() && w.locks == 0 &&
               w.m.R32(sl::kRequests) == 0 && sl::WaitingOutsideRing() == 0,
           "%d banks: nothing is left (%u, %u, %zu blocks)", n, Sounds(), Waves(), w.data.size());
  }
  std::printf("the ports: %d banks loaded and unloaded, 3 stages%s (%u files, %u and %u bank entries)\n", n,
              held ? ", asked for at once" : "", sl::JobRecords(), w.m.R32(sl::kSoundCap), w.m.R32(sl::kWaveCap));
}

void AskedAgainAndMeanwhile() {
  World w;
  Setup(w, true);
  for (int i = 0; i < 40; ++i) LoadBank(Name(i));
  // a second unload of the same files is not queued twice, also when the first one waits outside the ring
  StageEnd();
  const u32 asked = w.m.R32(sl::kRequests);
  EXPECT(asked == 160, "40 loads and 40 unloads, two files each: %u", asked);
  StageEnd();
  EXPECT(w.m.R32(sl::kRequests) == asked, "asked again: %u", w.m.R32(sl::kRequests));
  // another thread's load while the loader opens a file (its mutex is free then)
  w.on_open = [] { LoadBank("VX_LATE"); };
  EXPECT(RunUntilIdle(10000) && Sounds() == 1 && Waves() == 1, "only the late bank is left (%u)", Sounds());
}

void NoMemory() {
  World w;
  Setup(w, true);
  w.pool_empty = true;
  for (int i = 0; i < 40; ++i) LoadBank(Name(i));
  EXPECT(RunUntilIdle(10000) && Sounds() == 32, "no memory to grow: the game's 32 banks (%u)", Sounds());
  StageEnd();
  EXPECT(RunUntilIdle(10000) && Sounds() == 0, "no memory to grow: the stage end still finishes");
  // a bank whose second file has no record: the first one was queued and must not stay unkicked
  for (int i = 0; i < 31; ++i) LoadBank(Name(i)), RunUntilIdle(1000);
  Call(sub_82590550, 5, 1, 2);
  Call(gen_sub_82590878);
  RunUntilIdle(1000);
  LoadBank(Name(99));
  EXPECT(RunUntilIdle(10000), "no memory for a bank's second file: the loader goes on");
}

// ---- the readers of the lists
auto Lists() {
  const auto ok = [](u32 a, u32 n) { return a != 0 && n <= 0xFFFFFFFFu - a; };
  return hodsnd::Game<decltype(ok)>{g_w->m.base(), ok};
}
void SetStage(float elapsed) {
  constexpr u32 kManager = kScratch + 0xA00;
  u32 bits;
  std::memcpy(&bits, &elapsed, 4);
  g_w->m.W32(hodsnd::kStageMgr, kManager);
  g_w->m.W32(kManager + hodsnd::kMgrElapsed, bits);
  g_w->m.W32(kManager + hodsnd::kMgrFlags, hodsnd::kStageRunning);
}
// An enemy with a bank of its own thinks once a frame until its bank is ready. The frames it took, or -1.
int EnemyBank(const std::string& name, float from) {
  hodsnd::Bank bank;
  const std::string path = "D:\\data\\sound\\" + name;
  for (int frame = 0; frame < 300; ++frame) {
    SetStage(from + frame / 60.0f);
    auto g = Lists();
    if (hodsnd::want_load(bank, g, path.c_str())) LoadBank(name);
    if (bank.ready) return frame;
    Step();
  }
  return -1;
}
constexpr u32 kFnFindCue = 0xF0000060;
// What an XACT sound bank's method 0 answers: the bank named X has the cue X.
struct CueGuest {
  bool rd32(u32 a, u32* v) { return *v = g_w->m.R32(a), true; }
  bool call(u32 fn, u32 bank, u32 cue, u64* r3) {
    EXPECT(fn == kFnFindCue, "the lookup is method 0 (%X)", fn);
    *r3 = g_w->banks[bank].ends_with("\\" + Str(cue) + ".xsb") ? 0 : bhsnd::kNotFound;
    return true;
  }
};
int HasCue(const std::string& cue) {
  constexpr u32 kCue = kScratch + 0xB00;
  std::strcpy(reinterpret_cast<char*>(g_w->m.base() + kCue), cue.c_str());
  CueGuest g;
  return bhsnd::cue_in_banks(g, kCue);
}
// selvoice_game.cpp's calls, on this world
struct SelectGame : hod::chars::selvoice::Game {
  std::vector<std::string> played;
  std::string Path(const hod::chars::selvoice::Bank& b) override { return "DLC30:\\data\\sound\\" + b.name; }
  bool Queue(uint32_t kind, const std::string& path) override {
    std::strcpy(reinterpret_cast<char*>(g_w->m.base() + kScratch), path.c_str());
    return Call(sub_82590680, kScratch, kind, 3) != 0;
  }
  void Kick() override { Call(gen_sub_82590878); }
  bool Unload() override {
    bool all = true;
    for (u32 kind = 1; kind <= 2 && all; ++kind) all = (Call(sub_82590788, 3, kind) & 0xFF) != 0;
    Kick();
    return all;
  }
  bool Loaded(const std::string& path) override {
    auto g = Lists();
    return g.in_list(hodsnd::kSbCap, hodsnd::kSbPtr, (path + ".xsb").c_str()) &&
           g.in_list(hodsnd::kWbCap, hodsnd::kWbPtr, (path + ".xwb").c_str());
  }
  bool Idle() override { return g_w->m.R32(hodsnd::kLive) == 0; }
  bool VoicePlaying() override { return false; }
  void Play(const std::string& cue) override { played.push_back(cue); }
  void Log(const std::string&) override {}
};

void ReadersPastTheLimits() {
  World w;
  Setup(w, true);
  w.m.W32(kVtSound + 0, kFnFindCue);
  // enemies with a bank each, to past the 64 files and then past the 64 entries of each list
  int slowest = 0;
  for (int i = 0; i < 100; ++i) {
    const int frames = EnemyBank(Name(i), i * 10.0f);
    if (frames < 0) {
      EXPECT(false, "enemy %d's own bank is never ready (%u sound banks in room for %u)", i, Sounds(), w.m.R32(sl::kSoundCap));
      return;
    }
    slowest = frames > slowest ? frames : slowest;
  }
  EXPECT(Sounds() == 100 && Waves() == 100 && w.m.R32(sl::kSoundCap) == 128 && w.m.R32(sl::kWaveCap) == 128,
         "100 enemies' banks (%u, %u)", Sounds(), Waves());
  EXPECT(HasCue(Name(0)) == 1 && HasCue(Name(99)) == 1 && HasCue("VX_NONE") == 0, "the cue lookup finds the last bank");
  // Character Select: the cursor rests on 200 characters, each is confirmed and heard
  namespace sv = hod::chars::selvoice;
  SelectGame g;
  sv::Player p;
  uint64_t now = 1000;
  for (int i = 0; i < 200; ++i) {
    const sv::Bank b{30, "VX_K" + std::to_string(i)};
    for (int k = 0; k < 20; ++k) p.Tick(g, true, &b, now += 16), Step();
    p.Confirm(b, b.name, now);
    for (int k = 0; k < 20; ++k) p.Tick(g, true, &b, now += 16), Step();
    EXPECT(int(g.played.size()) == i + 1 && g.played.back() == b.name, "voice %d is heard (%zu)", i, g.played.size());
  }
  EXPECT(p.Count() == 200 && Sounds() == 300, "all voices stay loaded (%zu, %u)", p.Count(), Sounds());
  EXPECT(HasCue("VX_K199") == 1, "the cue lookup finds a voice");
  for (int k = 0; k < 100; ++k) p.Tick(g, false, nullptr, now += 16);
  EXPECT(RunUntilIdle(100000) && Sounds() == 100 && !p.Busy(), "the select closes: its banks go (%u)", Sounds());
  StageEnd();
  EXPECT(RunUntilIdle(100000) && Sounds() == 0 && Waves() == 0, "the stage end unloads the rest");
#if defined(HOD_FORK_HOST)
  const char* as = "the behaviour engine";
#else
  const char* as = "an enemy module";
#endif
  std::printf("the readers (as %s): 100 enemies' own banks ready in %d frames at most, 200 select voices heard\n", as, slowest);
}

}  // namespace

// the save and restore helpers: the copies
#define ABI(n)                                              \
  FAKE(__savegprlr_##n) { gen___savegprlr_##n(ctx, base); } \
  FAKE(__restgprlr_##n) { gen___restgprlr_##n(ctx, base); }
ABI(17) ABI(21) ABI(22) ABI(26) ABI(27) ABI(28)

int main() {
  gen_harness::g_resolve = Resolve;
  TheGameAsItWas();
  SameWithinTheLimits();
  ManyBanks(100, false);
  ManyBanks(100, true);
  ManyBanks(1000, true);
  AskedAgainAndMeanwhile();
  NoMemory();
  ReadersPastTheLimits();
  if (g_fail) return std::printf("test_soundlists: %d FAILED\n", g_fail), 1;
  std::printf("test_soundlists: OK\n");
  return 0;
}
